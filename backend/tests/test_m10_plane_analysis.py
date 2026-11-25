"""M10.1 calculation and contract regression coverage (Open3D executes in Docker)."""
import math
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.schemas.plane_analysis import PlaneAnalysisCreate
from app.services.plane_geometry import analyse_planes, canonical_plane, plane_boundary


def test_plane_request_rejects_unknown_or_out_of_bounds_fields():
    assert PlaneAnalysisCreate(distanceThreshold=0.1, maxPlanes=2).max_planes == 2
    invalid = [
        {"distanceThreshold": 0}, {"distanceThreshold": float("nan")},
        {"numIterations": 99}, {"numIterations": 10001},
        {"minInliers": 2}, {"maxPlanes": 21}, {"voxelSize": 0},
        {"filePath": "/etc/passwd"}, {"result": []},
        {"distanceThreshold": "0.1"}, {"maxPlanes": True},
    ]
    for payload in invalid:
        with pytest.raises(ValidationError):
            PlaneAnalysisCreate(**payload)


def test_real_open3d_horizontal_sloped_planes_and_noise():
    pytest.importorskip("open3d")
    horizontal = [(1_000_000.0 + x, 2_000_000.0 + y, 3_000_002.0) for x in range(10) for y in range(10)]
    sloped = [(1_000_000.0 + x, 2_000_000.0 + y, 5_000_009.0 + x + 2 * y) for x in range(10) for y in range(10)]
    noise = [(900_000.0 + i, 1_900_000.0 - i, 2_900_000.0 + i * i) for i in range(10)]
    rows = analyse_planes(horizontal + sloped + noise, {"distanceThreshold": 0.01, "numIterations": 1500, "minInliers": 50, "maxPlanes": 2, "voxelSize": 0.1})
    assert len(rows) == 2
    assert all(row["inlier_count"] >= 50 for row in rows)
    assert all(len(row["boundary_polygon"]) == 4 for row in rows)
    assert all(math.isclose(math.sqrt(sum(row["equation"][key] ** 2 for key in ("a", "b", "c"))), 1.0, rel_tol=1e-7) for row in rows)
    # Canonical sign is stable: the dominant normal component is non-negative.
    for row in rows:
        normal = [row["equation"][key] for key in ("a", "b", "c")]
        assert normal[max(range(3), key=lambda i: abs(normal[i]))] >= 0
        for point in row["boundary_polygon"]:
            residual = sum(row["equation"][key] * point[axis] for key, axis in zip(("a", "b", "c"), ("x", "y", "z"))) + row["equation"]["d"]
            assert abs(residual) < 1e-5
        assert 0 < row["inlier_ratio"] <= 1


def test_empty_and_insufficient_point_sets_are_successful_empty_results():
    pytest.importorskip("open3d")
    parameters = {"distanceThreshold": 0.1, "numIterations": 100, "minInliers": 5, "maxPlanes": 2, "voxelSize": 0.1}
    assert analyse_planes([], parameters) == []
    assert analyse_planes([(0.0, 0.0, 0.0)] * 4, parameters) == []


def test_large_coordinate_equation_is_restored_and_canonical():
    # Translated model z'=0 with origin z=3,000,002 becomes z-3,000,002=0.
    normal, d = canonical_plane([0.0, 0.0, -2.0, 0.0], np.array([1_000_000.0, 2_000_000.0, 3_000_002.0]))
    assert normal == pytest.approx([0.0, 0.0, 1.0])
    assert d == pytest.approx(-3_000_002.0)
    assert sum(normal[i] * [1_000_100.0, 2_000_200.0, 3_000_002.0][i] for i in range(3)) + d == pytest.approx(0.0)


def test_boundary_is_a_finite_polygon_on_plane_not_an_aabb():
    points = np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 2.0], [2.0, 3.0, 2.0], [0.0, 3.0, 0.0]])
    normal = [-1 / math.sqrt(2), 0.0, 1 / math.sqrt(2)]
    polygon, bounds = plane_boundary(points, normal, 0.0)
    assert len(polygon) == 4
    assert bounds == {"min": [0.0, 0.0, 0.0], "max": [2.0, 3.0, 2.0]}
    assert all(abs(normal[0] * p["x"] + normal[2] * p["z"]) < 1e-9 for p in polygon)


def test_controlled_source_rejects_traversal_and_symlinks(tmp_path, monkeypatch):
    from app.services import plane_analysis as service
    root = tmp_path / "storage"
    safe = root / "cases" / "case" / "raw" / "source.las"
    safe.parent.mkdir(parents=True)
    safe.write_bytes(b"synthetic")
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(storage_root=str(root)))
    version = SimpleNamespace(source_file=SimpleNamespace(storage_key="cases/case/raw/source.las"))
    assert service._safe_source(version) == safe.resolve()
    outside = tmp_path / "outside.las"; outside.write_bytes(b"outside")
    version.source_file.storage_key = "../outside.las"
    with pytest.raises(RuntimeError, match="controlled storage"):
        service._safe_source(version)
    link = safe.parent / "link.las"
    link.symlink_to(outside)
    version.source_file.storage_key = "cases/case/raw/link.las"
    with pytest.raises(RuntimeError, match="symbolic link|controlled storage"):
        service._safe_source(version)


def test_missing_pdal_is_an_explicit_failure(tmp_path, monkeypatch):
    from app.services import plane_analysis as service
    root = tmp_path / "storage"
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(pdal_path="/missing/pdal", storage_root=str(root)))
    monkeypatch.setattr(service, "_tool_error", lambda *_: "PDAL is unavailable: configured path was not found")
    with pytest.raises(RuntimeError, match="PDAL is unavailable"):
        service._load_points(tmp_path / "source.las", 0.05)
    raw_path = root / "cases" / "secret" / "raw" / "source.las"
    message = service._safe_failure_message(RuntimeError(f"PDAL failed for {raw_path}"))
    assert str(raw_path) not in message
    assert "controlled-point-cloud-source" in message


def test_migration_0013_to_0014_and_downgrade(tmp_path):
    database = tmp_path / "m10.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "202611120013"], cwd=ROOT, env=env, check=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "202611170014"], cwd=ROOT, env=env, check=True)
    engine = create_engine(env["DATABASE_URL"])
    tables = set(inspect(engine).get_table_names())
    assert {"plane_analysis_jobs", "plane_analysis_results"} <= tables
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "202611120013"], cwd=ROOT, env=env, check=True)
    tables = set(inspect(engine).get_table_names())
    assert "plane_analysis_jobs" not in tables and "plane_analysis_results" not in tables
    engine.dispose()


def test_full_migration_0001_to_0014(tmp_path):
    database = tmp_path / "m10-full.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "202610280001"], cwd=ROOT, env=env, check=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
    engine = create_engine(env["DATABASE_URL"])
    assert {"plane_analysis_jobs", "plane_analysis_results"} <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_http_contract_permissions_owner_and_queue_failure(monkeypatch):
    from fastapi.testclient import TestClient
    import app.db.base  # noqa: F401 - register every table
    from app.api.deps import get_db
    from app.api.routes import plane_analysis as routes
    from app.core.security import create_access_token
    from app.db.session import Base
    from app.main import app
    from app.models.case import AuditLog, Case, CaseVersion, File
    from app.models.role import Role
    from app.models.user import User

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions.begin() as db:
        admin_role, student_role = Role(id=1, code="ADMIN", name="Admin"), Role(id=2, code="STUDENT", name="Student")
        admin = User(id=1, username="plane-admin", display_name="Admin", password_hash="x", roles=[admin_role])
        other = User(id=2, username="plane-other", display_name="Other", password_hash="x", roles=[admin_role])
        student = User(id=3, username="plane-student", display_name="Student", password_hash="x", roles=[student_role])
        db.add_all([admin, other, student])
        case = Case(id="case-plane", title="Plane", internal_code="PLANE", teaching_title="Plane", case_type="SYNTHETIC", difficulty="BASIC", course_tags=[], desensitization_level="NONE", created_by_id=1)
        source = File(id="file-plane", case_id=case.id, storage_key="cases/case-plane/raw/source.las", original_name="source.las", mime_type="application/vnd.las", size_bytes=1, checksum_sha256="0" * 64)
        version = CaseVersion(id="version-plane", case_id=case.id, source_file_id=source.id, version_number=1, status="READY", viewer_manifest_key="cases/case-plane/versions/version-plane/potree/metadata.json")
        db.add_all([case, source, version])

    def override_db():
        with sessions() as db:
            yield db

    class Queue:
        def enqueue(self, *args, **kwargs):
            return None

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(routes, "get_queue", lambda: Queue())
    client = TestClient(app)
    headers = lambda username: {"Authorization": f"Bearer {create_access_token(username)[0]}"}
    try:
        created = client.post("/api/v1/case-versions/version-plane/plane-analyses", headers=headers("plane-admin"), json={"distanceThreshold": 0.02, "numIterations": 1000, "minInliers": 10, "maxPlanes": 2, "voxelSize": 0.05})
        assert created.status_code == 202
        assert created.json()["data"]["status"] == "PENDING"
        analysis_id = created.json()["data"]["id"]
        assert client.get(f"/api/v1/plane-analyses/{analysis_id}", headers=headers("plane-admin")).status_code == 200
        assert client.get(f"/api/v1/plane-analyses/{analysis_id}", headers=headers("plane-other")).status_code == 403
        assert client.post("/api/v1/case-versions/version-plane/plane-analyses", headers=headers("plane-student"), json={}).status_code == 403
        forged = client.post("/api/v1/case-versions/version-plane/plane-analyses", headers=headers("plane-admin"), json={"storageKey": "cases/secret.las"})
        assert forged.status_code == 422

        with sessions.begin() as db:
            db.get(CaseVersion, "version-plane").status = "PUBLISHED"
        assert client.post("/api/v1/case-versions/version-plane/plane-analyses", headers=headers("plane-admin"), json={}).status_code == 202
        with sessions.begin() as db:
            db.get(CaseVersion, "version-plane").status = "ARCHIVED"
        assert client.post("/api/v1/case-versions/version-plane/plane-analyses", headers=headers("plane-admin"), json={}).status_code == 409
        with sessions.begin() as db:
            db.get(CaseVersion, "version-plane").status = "READY"

        monkeypatch.setattr(routes, "get_queue", lambda: (_ for _ in ()).throw(RuntimeError("redis offline")))
        failed = client.post("/api/v1/case-versions/version-plane/plane-analyses", headers=headers("plane-admin"), json={})
        assert failed.status_code == 202
        assert failed.json()["data"]["status"] == "FAILED"
        assert "queue unavailable" in failed.json()["data"]["errorMessage"].lower()
        failed_id = failed.json()["data"]["id"]
        failed_results = client.get(f"/api/v1/plane-analyses/{failed_id}/results", headers=headers("plane-admin"))
        assert failed_results.status_code == 200
        assert failed_results.json()["data"]["planes"] == []
        assert "queue unavailable" in failed_results.json()["data"]["errorMessage"].lower()
        with sessions() as db:
            actions = {row.action for row in db.query(AuditLog).all()}
            assert {"PLANE_ANALYSIS_REQUESTED", "PLANE_ANALYSIS_FAILED"} <= actions
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
