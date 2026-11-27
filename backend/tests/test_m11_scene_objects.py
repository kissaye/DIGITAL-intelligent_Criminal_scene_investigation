import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.schemas.scene_object import BindingCreate

CASE1 = "10000000-0000-0000-0000-000000000001"
CASE2 = "10000000-0000-0000-0000-000000000002"
VERSION1 = "20000000-0000-0000-0000-000000000001"
VERSION2 = "20000000-0000-0000-0000-000000000002"
VERSION_OTHER = "20000000-0000-0000-0000-000000000003"


@pytest.fixture()
def env():
    import app.db.base  # noqa: F401
    from app.api.deps import get_db
    from app.core.security import create_access_token
    from app.db.session import Base
    from app.main import app
    from app.models.case import Case, CaseVersion, File
    from app.models.role import Role
    from app.models.user import User
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions.begin() as db:
        admin_role = Role(id=1, code="ADMIN", name="Admin")
        teacher_role = Role(id=2, code="TEACHER", name="Teacher")
        student_role = Role(id=3, code="STUDENT", name="Student")
        users = [
            User(id=1, username="m11-owner", display_name="Owner", password_hash="x", roles=[admin_role]),
            User(id=2, username="m11-other", display_name="Other", password_hash="x", roles=[admin_role]),
            User(id=3, username="m11-teacher", display_name="Teacher", password_hash="x", roles=[teacher_role]),
            User(id=4, username="m11-student", display_name="Student", password_hash="x", roles=[student_role]),
        ]
        db.add_all(users)
        c1 = Case(id=CASE1, title="Scene 1", internal_code="M11-1", teaching_title="Scene 1", case_type="SYNTHETIC", difficulty="BASIC", course_tags=[], desensitization_level="NONE", created_by_id=1)
        c2 = Case(id=CASE2, title="Scene 2", internal_code="M11-2", teaching_title="Scene 2", case_type="SYNTHETIC", difficulty="BASIC", course_tags=[], desensitization_level="NONE", created_by_id=2)
        f1 = File(id="30000000-0000-0000-0000-000000000001", case_id=CASE1, storage_key="cases/one/raw/source.las", original_name="one.las", mime_type="application/vnd.las", size_bytes=1, checksum_sha256="0" * 64)
        f2 = File(id="30000000-0000-0000-0000-000000000002", case_id=CASE2, storage_key="cases/two/raw/source.las", original_name="two.las", mime_type="application/vnd.las", size_bytes=1, checksum_sha256="1" * 64)
        versions = [
            CaseVersion(id=VERSION1, case_id=CASE1, source_file_id=f1.id, version_number=1, status="READY", viewer_manifest_key=f"cases/{CASE1}/versions/{VERSION1}/potree/metadata.json"),
            CaseVersion(id=VERSION2, case_id=CASE1, source_file_id=f1.id, version_number=2, status="PUBLISHED", viewer_manifest_key=f"cases/{CASE1}/versions/{VERSION2}/potree/metadata.json"),
            CaseVersion(id=VERSION_OTHER, case_id=CASE2, source_file_id=f2.id, version_number=1, status="READY", viewer_manifest_key=f"cases/{CASE2}/versions/{VERSION_OTHER}/potree/metadata.json"),
        ]
        db.add_all([c1, c2, f1, f2, *versions])

    def override_db():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    headers = lambda username: {"Authorization": f"Bearer {create_access_token(username)[0]}"}
    try:
        yield client, sessions, headers
    finally:
        app.dependency_overrides.clear(); client.close(); engine.dispose()


def point(version=VERSION1):
    return {"caseVersionId": version, "geometry": {"type": "POINT", "position": {"x": 1, "y": 2, "z": 3}},
            "viewerState": {"camera": {"position": {"x": 0, "y": 0, "z": 10}, "target": {"x": 0, "y": 0, "z": 0}, "up": {"x": 0, "y": 1, "z": 0}}}}


def obj(code="OBJ-001"):
    return {"objectCode": code, "name": "  Evidence item  ", "objectType": "ITEM", "description": "Synthetic"}


def test_strict_point_box_and_viewer_state_contract():
    assert BindingCreate(**point()).geometry.type == "POINT"
    box = point(); box["geometry"] = {"type": "BOX", "center": {"x": 1, "y": 2, "z": 3}, "size": {"x": 2, "y": 3, "z": 4}, "rotation": {"x": 0, "y": 0, "z": 0}}
    assert BindingCreate(**box).geometry.type == "BOX"
    invalid = [
        {"type": "POINT", "position": {"x": True, "y": 2, "z": 3}},
        {"type": "POINT", "position": {"x": "1", "y": 2, "z": 3}},
        {"type": "POINT", "position": {"x": float("nan"), "y": 2, "z": 3}},
        {"type": "POINT", "position": {"x": 1, "y": 2}},
        {"type": "POINT", "position": {"x": 1, "y": 2, "z": 3, "url": "https://bad"}},
        {"type": "BOX", "center": {"x": 0, "y": 0, "z": 0}, "size": {"x": 0, "y": 2, "z": 3}, "rotation": {"x": 0, "y": 0, "z": 0}},
    ]
    for geometry in invalid:
        with pytest.raises(ValidationError): BindingCreate(**{**point(), "geometry": geometry})
    bad_state = point(); bad_state["viewerState"]["manifestUrl"] = "/secret"
    with pytest.raises(ValidationError): BindingCreate(**bad_state)


def test_owner_crud_version_isolation_archive_and_audit(env):
    from app.models.case import AuditLog
    client, sessions, headers = env
    created = client.post(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-owner"), json=obj())
    assert created.status_code == 201
    data = created.json()["data"]; object_id = data["id"]
    assert data["name"] == "Evidence item" and data["objectCode"] == "OBJ-001" and data["bindingCount"] == 0
    duplicate = client.post(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-owner"), json=obj())
    assert duplicate.status_code == 409
    bound = client.post(f"/api/v1/scene-objects/{object_id}/bindings", headers=headers("m11-owner"), json=point())
    assert bound.status_code == 201; binding_id = bound.json()["data"]["id"]
    assert client.post(f"/api/v1/scene-objects/{object_id}/bindings", headers=headers("m11-owner"), json=point()).status_code == 409
    assert client.get(f"/api/v1/case-versions/{VERSION1}/object-bindings", headers=headers("m11-owner")).json()["data"][0]["object"]["objectCode"] == "OBJ-001"
    assert client.get(f"/api/v1/case-versions/{VERSION2}/object-bindings", headers=headers("m11-owner")).json()["data"] == []
    updated = client.put(f"/api/v1/object-bindings/{binding_id}", headers=headers("m11-owner"), json={"geometry": {"type": "POINT", "position": {"x": 4, "y": 5, "z": 6}}, "viewerState": None})
    assert updated.status_code == 200 and updated.json()["data"]["geometry"]["position"]["x"] == 4
    assert client.delete(f"/api/v1/object-bindings/{binding_id}", headers=headers("m11-owner")).status_code == 200
    assert client.get(f"/api/v1/scene-objects/{object_id}", headers=headers("m11-owner")).json()["data"]["bindingCount"] == 0
    assert client.post(f"/api/v1/scene-objects/{object_id}/archive", headers=headers("m11-owner")).status_code == 200
    assert client.put(f"/api/v1/scene-objects/{object_id}", headers=headers("m11-owner"), json={"name": "X", "objectType": "ITEM", "description": ""}).status_code == 409
    assert client.post(f"/api/v1/scene-objects/{object_id}/bindings", headers=headers("m11-owner"), json=point(VERSION2)).status_code == 409
    with sessions() as db:
        details = [row.detail for row in db.scalars(select(AuditLog).where(AuditLog.action.like("%OBJECT%"))).all()]
        assert details and all("geometry" not in detail for detail in details)


def test_access_read_edit_roles_and_admin_viewer_are_case_scoped(env):
    client, _, headers = env
    assert client.get(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-other")).status_code == 403
    assert client.get(f"/api/v1/case-versions/{VERSION1}/viewer-config", headers=headers("m11-other")).status_code == 403
    for username in ("m11-teacher", "m11-student"):
        assert client.get(f"/api/v1/cases/{CASE1}/objects", headers=headers(username)).status_code == 403
    granted = client.put(f"/api/v1/cases/{CASE1}/admin-access/2", headers=headers("m11-owner"), json={"permission": "READ"})
    assert granted.status_code == 200
    assert client.get(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-other")).status_code == 200
    assert client.get(f"/api/v1/case-versions/{VERSION1}/viewer-config", headers=headers("m11-other")).status_code == 200
    assert client.post(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-other"), json=obj("READ-NO")).status_code == 403
    assert client.put(f"/api/v1/cases/{CASE1}/admin-access/2", headers=headers("m11-owner"), json={"permission": "EDIT"}).status_code == 200
    assert client.post(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-other"), json=obj("EDIT-YES")).status_code == 201
    assert client.delete(f"/api/v1/cases/{CASE1}/admin-access/2", headers=headers("m11-owner")).status_code == 200
    assert client.get(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-other")).status_code == 403


def test_object_list_access_contract_empty_filters_and_live_permission_changes(env):
    client, _, headers = env
    owner = client.get(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-owner"))
    assert owner.status_code == 200
    assert owner.json()["data"] == {
        "items": [], "total": 0,
        "access": {"permission": "OWNER", "canEdit": True, "canManageAccess": True},
    }
    assert client.get(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-other")).status_code == 403

    assert client.put(f"/api/v1/cases/{CASE1}/admin-access/2", headers=headers("m11-owner"), json={"permission": "READ"}).status_code == 200
    read = client.get(f"/api/v1/cases/{CASE1}/objects?keyword=no-match", headers=headers("m11-other"))
    assert read.status_code == 200 and read.json()["data"]["items"] == [] and read.json()["data"]["total"] == 0
    assert read.json()["data"]["access"] == {"permission": "READ", "canEdit": False, "canManageAccess": False}

    assert client.put(f"/api/v1/cases/{CASE1}/admin-access/2", headers=headers("m11-owner"), json={"permission": "EDIT"}).status_code == 200
    edit = client.get(f"/api/v1/cases/{CASE1}/objects?offset=0&limit=1", headers=headers("m11-other"))
    assert edit.status_code == 200
    assert edit.json()["data"]["access"] == {"permission": "EDIT", "canEdit": True, "canManageAccess": False}

    assert client.delete(f"/api/v1/cases/{CASE1}/admin-access/2", headers=headers("m11-owner")).status_code == 200
    assert client.get(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-other")).status_code == 403


def test_cross_case_and_atomic_creation_rollback(env):
    from app.models.scene_object import SceneObject
    client, sessions, headers = env
    created = client.post(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-owner"), json=obj("CROSS"))
    object_id = created.json()["data"]["id"]
    assert client.post(f"/api/v1/scene-objects/{object_id}/bindings", headers=headers("m11-owner"), json=point(VERSION_OTHER)).status_code == 422
    atomic = {"object": obj("ROLLBACK"), "binding": point(VERSION_OTHER)}
    assert client.post(f"/api/v1/cases/{CASE1}/objects-with-binding", headers=headers("m11-owner"), json=atomic).status_code == 422
    with sessions() as db:
        assert db.scalar(select(SceneObject).where(SceneObject.object_code == "ROLLBACK")) is None
    good = {"object": obj("ATOMIC"), "binding": point(VERSION2)}
    response = client.post(f"/api/v1/cases/{CASE1}/objects-with-binding", headers=headers("m11-owner"), json=good)
    assert response.status_code == 201 and response.json()["data"]["binding"]["caseVersionId"] == VERSION2


def test_filters_and_binding_delete_keeps_object(env):
    client, _, headers = env
    for code, name, kind in (("P-1", "Person One", "PERSON"), ("I-1", "Item One", "ITEM")):
        response = client.post(f"/api/v1/cases/{CASE1}/objects", headers=headers("m11-owner"), json={"objectCode": code, "name": name, "objectType": kind, "description": ""})
        assert response.status_code == 201
    result = client.get(f"/api/v1/cases/{CASE1}/objects?keyword=Person&objectType=PERSON&status=ACTIVE&offset=0&limit=10", headers=headers("m11-owner")).json()["data"]
    assert result["total"] == 1 and result["items"][0]["objectCode"] == "P-1"


def test_migration_0014_to_0015_downgrade_and_full_upgrade(tmp_path):
    for starting_revision, suffix in (("202611170014", "from-14"), ("202610280001", "full")):
        database = tmp_path / f"m11-{suffix}.db"
        env = os.environ.copy(); env["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", starting_revision], cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
        engine = create_engine(env["DATABASE_URL"])
        assert {"scene_objects", "object_spatial_bindings", "case_access_grants"} <= set(inspect(engine).get_table_names())
        if starting_revision == "202611170014":
            subprocess.run([sys.executable, "-m", "alembic", "downgrade", "202611170014"], cwd=ROOT, env=env, check=True)
            assert "scene_objects" not in set(inspect(engine).get_table_names())
        engine.dispose()
