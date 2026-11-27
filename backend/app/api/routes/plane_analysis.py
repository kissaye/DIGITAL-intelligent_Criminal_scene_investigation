"""Administrator-only M10.1 plane-analysis API."""
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_request_id, require_admin
from app.api.routes.viewer import _ready
from app.core.config import get_settings
from app.models.case import AuditLog, PlaneAnalysisJob, PlaneAnalysisResult
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.plane_analysis import PlaneAnalysisCreate, PlaneAnalysisData, PlaneAnalysisResultsData, PlaneResultData
from app.services.plane_analysis import ALGORITHM_VERSION, plane_analysis_failure, run_plane_analysis
from app.services.queue import get_queue

router = APIRouter(tags=["plane-analysis"])
settings = get_settings()


def _data(item: PlaneAnalysisJob, db: Session) -> PlaneAnalysisData:
    # Querying the relationship would cause an unnecessary result load for polling.
    result_count = db.scalar(select(func.count(PlaneAnalysisResult.id)).where(PlaneAnalysisResult.job_id == item.id)) or 0
    return PlaneAnalysisData(id=item.id, case_version_id=item.case_version_id, status=item.status, parameters=item.parameters,
                             algorithm_version=item.algorithm_version, coordinate_unit="UNKNOWN", input_point_count=item.input_point_count,
                             analysis_point_count=item.analysis_point_count, result_count=result_count, error_message=item.error_message,
                             created_at=item.created_at, started_at=item.started_at, finished_at=item.finished_at)


@router.post("/case-versions/{version_id}/plane-analyses", response_model=APIResponse[PlaneAnalysisData], status_code=status.HTTP_202_ACCEPTED)
def create_plane_analysis(version_id: str, payload: PlaneAnalysisCreate, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    version = _ready(db, version_id, admin)
    params = {"distanceThreshold": payload.distance_threshold, "numIterations": payload.num_iterations, "minInliers": payload.min_inliers, "maxPlanes": payload.max_planes, "voxelSize": payload.voxel_size}
    item = PlaneAnalysisJob(case_version_id=version.id, requested_by_id=admin.id, parameters=params, algorithm_version=ALGORITHM_VERSION, status="PENDING")
    db.add(item); db.flush()
    db.add(AuditLog(action="PLANE_ANALYSIS_REQUESTED", actor_id=admin.id, case_id=version.case_id, case_version_id=version.id, detail={"analysisId": item.id, "maxPlanes": payload.max_planes, "voxelSize": payload.voxel_size}))
    db.commit(); db.refresh(item)
    try:
        get_queue().enqueue(run_plane_analysis, item.id, job_id=f"plane-analysis-{item.id}", job_timeout=settings.plane_analysis_timeout_seconds, on_failure=plane_analysis_failure)
    except Exception as exc:
        item.status, item.error_message, item.finished_at = "FAILED", f"Plane-analysis queue unavailable: {exc}"[:4000], datetime.now(UTC)
        db.add(AuditLog(action="PLANE_ANALYSIS_FAILED", actor_id=admin.id, case_id=version.case_id, case_version_id=version.id, detail={"analysisId": item.id, "reason": "queue unavailable"}))
        db.commit(); db.refresh(item)
    return APIResponse(data=_data(item, db), request_id=request_id)


@router.get("/plane-analyses/{analysis_id}", response_model=APIResponse[PlaneAnalysisData])
def plane_analysis(analysis_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(PlaneAnalysisJob, analysis_id)
    if item is None:
        raise HTTPException(404, "Plane analysis not found")
    if item.requested_by_id != admin.id:
        raise HTTPException(403, "Only the requesting administrator may view this analysis")
    return APIResponse(data=_data(item, db), request_id=request_id)


@router.get("/plane-analyses/{analysis_id}/results", response_model=APIResponse[PlaneAnalysisResultsData])
def plane_analysis_results(analysis_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(PlaneAnalysisJob, analysis_id)
    if item is None:
        raise HTTPException(404, "Plane analysis not found")
    if item.requested_by_id != admin.id:
        raise HTTPException(403, "Only the requesting administrator may view this analysis")
    if item.status not in {"SUCCEEDED", "FAILED"}:
        raise HTTPException(409, "Plane analysis is not finished")
    rows = db.scalars(select(PlaneAnalysisResult).where(PlaneAnalysisResult.job_id == item.id).order_by(PlaneAnalysisResult.sequence)).all()
    planes = [PlaneResultData(id=row.id, sequence=row.sequence, equation=row.equation, inlier_count=row.inlier_count, inlier_ratio=row.inlier_ratio, boundary_polygon=row.boundary_polygon, bounds=row.bounds) for row in rows]
    return APIResponse(data=PlaneAnalysisResultsData(analysis_id=item.id, status=item.status, coordinate_unit="UNKNOWN", inlier_ratio_denominator="ANALYSIS_POINTS", error_message=item.error_message, planes=planes), request_id=request_id)
