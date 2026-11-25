"""Bounded, durable Open3D RANSAC plane analysis for controlled LAS/LAZ data."""
import csv
import json
import math
import re
import stat
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.case import AuditLog, CaseVersion, PlaneAnalysisJob, PlaneAnalysisResult
from app.services.conversion import _read_pdal_metadata, _tool_error
from app.services.plane_geometry import analyse_planes

ALGORITHM_VERSION = "open3d-ransac-0.19.0"


def _safe_failure_message(error: Exception) -> str:
    """Keep durable diagnostics useful without exposing a storage key/path."""
    message = str(error)
    root = str(Path(get_settings().storage_root).resolve())
    if root:
        message = re.sub(re.escape(root) + r"[^\s]*", "[controlled-point-cloud-source]", message)
    return message[:4000]


def _safe_source(version: CaseVersion) -> Path:
    root = Path(get_settings().storage_root).resolve()
    candidate = root / version.source_file.storage_key
    raw = candidate.resolve()
    if root not in raw.parents or candidate.is_symlink() or not raw.is_file():
        raise RuntimeError("Plane-analysis source is missing or escapes controlled storage")
    if raw.suffix.lower() not in {".las", ".laz"}:
        raise RuntimeError("Plane analysis only accepts controlled LAS/LAZ source files")
    current = candidate
    while current != root:
        if current.is_symlink():
            raise RuntimeError("Plane-analysis source contains a symbolic link")
        current = current.parent
    if not stat.S_ISREG(raw.stat(follow_symlinks=False).st_mode):
        raise RuntimeError("Plane-analysis source is not a regular controlled file")
    return raw


def _load_points(raw: Path, voxel_size: float) -> tuple[list[tuple[float, float, float]], int]:
    """PDAL reads LAS/LAZ; Open3D is deliberately not asked to read those formats."""
    settings = get_settings()
    if _tool_error("PDAL", settings.pdal_path):
        raise RuntimeError(_tool_error("PDAL", settings.pdal_path))
    input_count, _ = _read_pdal_metadata(raw)
    if input_count <= 0:
        raise RuntimeError("Point cloud contains no points")
    if input_count > settings.plane_analysis_max_input_points:
        raise RuntimeError(f"Point cloud exceeds analysis input limit of {settings.plane_analysis_max_input_points} points")
    with TemporaryDirectory(prefix="plane-analysis-") as tmp:
        output = Path(tmp) / "points.csv"
        pipeline = {"pipeline": [str(raw), {"type": "filters.voxelcenternearestneighbor", "cell": voxel_size}, {"type": "writers.text", "filename": str(output), "format": "csv", "order": "X,Y,Z", "keep_unspecified": "false"}]}
        run = subprocess.run([settings.pdal_path, "pipeline", "--stdin"], input=json.dumps(pipeline), capture_output=True, text=True, timeout=settings.plane_analysis_timeout_seconds, check=False)
        if run.returncode != 0:
            raise RuntimeError(f"PDAL analysis read failed: {run.stderr.strip() or run.stdout.strip()}")
        points: list[tuple[float, float, float]] = []
        with output.open(newline="", encoding="utf-8") as stream:
            for row in csv.reader(stream):
                if not row:
                    continue
                if [value.strip().upper() for value in row[:3]] == ["X", "Y", "Z"]:
                    continue
                try:
                    point = tuple(float(v) for v in row[:3])
                except (ValueError, TypeError):
                    raise RuntimeError("PDAL analysis output contains invalid coordinates")
                if len(point) != 3 or not all(math.isfinite(v) for v in point):
                    raise RuntimeError("PDAL analysis output contains non-finite coordinates")
                points.append(point)
                if len(points) > settings.plane_analysis_max_points:
                    raise RuntimeError(f"Downsampled point cloud exceeds analysis limit of {settings.plane_analysis_max_points} points")
    return points, input_count


def run_plane_analysis(analysis_id: str) -> None:
    """RQ entrypoint. All ordinary worker errors are stored on the analysis job."""
    with SessionLocal.begin() as db:
        job = db.scalar(select(PlaneAnalysisJob).where(PlaneAnalysisJob.id == analysis_id).with_for_update())
        if job is None or job.status in {"SUCCEEDED", "FAILED"}:
            return
        version = db.get(CaseVersion, job.case_version_id)
        if version is None or version.status not in {"READY", "PUBLISHED"}:
            job.status, job.error_message, job.finished_at = "FAILED", "Version is no longer available for plane analysis", datetime.now(UTC)
            return
        job.status, job.started_at, job.error_message = "RUNNING", datetime.now(UTC), None
    try:
        with SessionLocal.begin() as db:
            job = db.scalar(select(PlaneAnalysisJob).where(PlaneAnalysisJob.id == analysis_id).with_for_update())
            version = db.get(CaseVersion, job.case_version_id)
            raw = _safe_source(version)
            points, source_count = _load_points(raw, job.parameters["voxelSize"])
            job.input_point_count, job.analysis_point_count = source_count, len(points)
            rows = analyse_planes(points, job.parameters)
            for row in rows:
                db.add(PlaneAnalysisResult(job_id=job.id, **row))
            job.status, job.finished_at = "SUCCEEDED", datetime.now(UTC)
            db.add(AuditLog(action="PLANE_ANALYSIS_SUCCEEDED", actor_id=job.requested_by_id, case_id=version.case_id, case_version_id=version.id, detail={"analysisId": job.id, "planes": len(rows), "analysisPointCount": len(points)}))
    except Exception as exc:
        message = _safe_failure_message(exc)
        with SessionLocal.begin() as db:
            job = db.get(PlaneAnalysisJob, analysis_id)
            if job:
                version = db.get(CaseVersion, job.case_version_id)
                job.status, job.error_message, job.finished_at = "FAILED", message, datetime.now(UTC)
                db.add(AuditLog(action="PLANE_ANALYSIS_FAILED", actor_id=job.requested_by_id, case_id=version.case_id if version else None, case_version_id=job.case_version_id, detail={"analysisId": job.id, "failureType": type(exc).__name__}))


def plane_analysis_failure(rq_job, connection, exception_type, exception_value, traceback) -> None:
    """RQ failure callback, including hard timeouts that bypass the worker body."""
    analysis_id = str(rq_job.id).removeprefix("plane-analysis-")
    message = _safe_failure_message(RuntimeError(f"{getattr(exception_type, '__name__', 'WorkerError')}: {exception_value}"))
    with SessionLocal.begin() as db:
        job = db.get(PlaneAnalysisJob, analysis_id)
        if job is None or job.status == "SUCCEEDED":
            return
        version = db.get(CaseVersion, job.case_version_id)
        job.status, job.error_message, job.finished_at = "FAILED", message, datetime.now(UTC)
        db.add(AuditLog(action="PLANE_ANALYSIS_FAILED", actor_id=job.requested_by_id, case_id=version.case_id if version else None, case_version_id=job.case_version_id, detail={"analysisId": job.id, "failureType": getattr(exception_type, "__name__", "WorkerError")}))
