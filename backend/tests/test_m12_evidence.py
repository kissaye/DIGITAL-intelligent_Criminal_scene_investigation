import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CASE1 = "10000000-0000-0000-0000-000000000001"
CASE2 = "10000000-0000-0000-0000-000000000002"
OBJ1 = "20000000-0000-0000-0000-000000000001"
OBJ2 = "20000000-0000-0000-0000-000000000002"
OBJ_OTHER = "20000000-0000-0000-0000-000000000003"


def pdf(): return b"%PDF-1.7\nsynthetic\n%%EOF"
def jpeg(): return b"\xff\xd8\xff\xe0synthetic\xff\xd9"
def png(): return b"\x89PNG\r\n\x1a\nsynthetic" + b"\x00\x00\x00\x00IEND\xaeB`\x82"


def ooxml(kind: str) -> bytes:
    output = io.BytesIO()
    if kind == "docx":
        main = "word/document.xml"
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
    else:
        main = "xl/workbook.xml"
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", f'<Types><Override PartName="/{main}" ContentType="{mime}"/></Types>')
        package.writestr(main, "<root/>")
    return output.getvalue()


@pytest.fixture()
def env(tmp_path, monkeypatch):
    import app.db.base  # noqa: F401
    from app.api.deps import get_db
    from app.api.routes import evidence as routes
    from app.core.security import create_access_token
    from app.db.session import Base
    from app.main import app
    from app.models.case import Case
    from app.models.role import Role
    from app.models.scene_object import SceneObject
    from app.models.user import User

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions.begin() as db:
        admin_role = Role(id=1, code="ADMIN", name="Admin")
        teacher_role = Role(id=2, code="TEACHER", name="Teacher")
        student_role = Role(id=3, code="STUDENT", name="Student")
        db.add_all([
            User(id=1, username="m12-owner", display_name="Owner", password_hash="x", roles=[admin_role]),
            User(id=2, username="m12-editor", display_name="Editor", password_hash="x", roles=[admin_role]),
            User(id=3, username="m12-reader", display_name="Reader", password_hash="x", roles=[admin_role]),
            User(id=4, username="m12-other", display_name="Other", password_hash="x", roles=[admin_role]),
            User(id=5, username="m12-teacher", display_name="Teacher", password_hash="x", roles=[teacher_role]),
            User(id=6, username="m12-student", display_name="Student", password_hash="x", roles=[student_role]),
        ])
        db.add_all([
            Case(id=CASE1, title="Scene", internal_code="M12-1", teaching_title="Scene", case_type="SYNTHETIC", difficulty="BASIC", course_tags=[], desensitization_level="NONE", created_by_id=1),
            Case(id=CASE2, title="Other", internal_code="M12-2", teaching_title="Other", case_type="SYNTHETIC", difficulty="BASIC", course_tags=[], desensitization_level="NONE", created_by_id=4),
        ])
        db.add_all([
            SceneObject(id=OBJ1, case_id=CASE1, object_code="OBJ-1", name="Object 1", object_type="ITEM", description="", created_by_id=1),
            SceneObject(id=OBJ2, case_id=CASE1, object_code="OBJ-2", name="Object 2", object_type="ITEM", description="", created_by_id=1),
            SceneObject(id=OBJ_OTHER, case_id=CASE2, object_code="OTHER", name="Other", object_type="ITEM", description="", created_by_id=4),
        ])

    storage = tmp_path / "storage"
    monkeypatch.setattr(routes, "settings", SimpleNamespace(storage_root=str(storage), evidence_max_upload_size_bytes=1024 * 1024))

    def override_db():
        with sessions() as db: yield db

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    headers = lambda username: {"Authorization": f"Bearer {create_access_token(username)[0]}"}
    try:
        yield client, sessions, headers, storage, routes
    finally:
        app.dependency_overrides.clear(); client.close(); engine.dispose()


def form(code="MAT-001", **changes):
    data = {"materialCode": code, "title": "Synthetic material", "category": "REPORT", "description": "", "source": "synthetic", "materialDate": "2026-11-27", "relationNote": ""}
    data.update(changes)
    return data


def test_image_extension_mismatch_has_actionable_error(env):
    client, _, headers, _, _ = env
    wrong_png = upload(client, headers, jpeg(), "wrong.png", "WRONG-PNG")
    assert wrong_png.status_code == 400 and "实际内容是 JPEG" in wrong_png.text
    wrong_jpeg = upload(client, headers, png(), "wrong.jpg", "WRONG-JPG")
    assert wrong_jpeg.status_code == 400 and "实际内容是 PNG" in wrong_jpeg.text
    trailing = upload(client, headers, jpeg() + b"extra-data", "trailing.jpg", "TRAILING-JPG")
    assert trailing.status_code == 400 and "结束标记异常" in trailing.text


def upload(client, headers, content=pdf(), name="sample.pdf", code="MAT-001", **changes):
    return client.post(f"/api/v1/cases/{CASE1}/materials", headers=headers("m12-owner"), data=form(code, **changes), files={"upload": (name, content, "application/x-fake")})


@pytest.mark.parametrize(("name", "content", "expected"), [
    ("a.pdf", pdf(), "application/pdf"), ("a.jpg", jpeg(), "image/jpeg"), ("a.png", png(), "image/png"),
    ("a.docx", ooxml("docx"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ("a.xlsx", ooxml("xlsx"), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
])
def test_valid_formats_ignore_client_mime_and_do_not_leak_storage(env, name, content, expected):
    client, _, headers, _, _ = env
    response = upload(client, headers, content, f"../../{name}")
    assert response.status_code == 201, response.text
    data = response.json()["data"]["material"]
    assert data["originalName"] == name and data["contentType"] == expected and data["sizeBytes"] == len(content)
    assert data["materialDate"] == "2026-11-27" and "storageKey" not in data and "path" not in data
    downloaded = client.get(f"/api/v1/materials/{data['id']}/content", headers=headers("m12-owner"))
    assert downloaded.status_code == 200 and downloaded.content == content
    expected_disposition = "inline" if expected in {"application/pdf", "image/jpeg", "image/png"} else "attachment"
    assert downloaded.headers["content-disposition"].startswith(expected_disposition)


def test_invalid_empty_oversize_extension_and_wrong_ooxml_are_rejected_and_cleaned(env):
    client, sessions, headers, storage, routes = env
    bad = [
        ("fake.pdf", b"not a pdf"), ("fake.png", b"not png"), ("fake.jpg", b"\xff\xd8\xffmissing-end"),
        ("fake.docx", ooxml("xlsx")), ("fake.xlsx", ooxml("docx")), ("bad.exe", b"MZ"), ("empty.pdf", b""),
    ]
    for index, (name, content) in enumerate(bad):
        response = upload(client, headers, content, name, f"BAD-{index}")
        assert response.status_code == 400
    routes.settings.evidence_max_upload_size_bytes = 8
    assert upload(client, headers, pdf(), "large.pdf", "TOO-LARGE").status_code == 413
    unknown = form("UNKNOWN"); unknown["extraField"] = "no"
    assert client.post(f"/api/v1/cases/{CASE1}/materials", headers=headers("m12-owner"), data=unknown, files={"upload": ("a.pdf", pdf(), "application/pdf")}).status_code == 422
    assert upload(client, headers, pdf(), "date.pdf", "BAD-DATE", materialDate="27/11/2026").status_code == 422
    from app.models.evidence import EvidenceMaterial
    with sessions() as db: assert db.scalar(select(EvidenceMaterial)) is None
    assert list(storage.rglob("*.*")) == []


def test_atomic_initial_link_cross_case_archive_and_failure_cleanup(env):
    client, sessions, headers, storage, _ = env
    cross = upload(client, headers, code="CROSS", initialObjectId=OBJ_OTHER)
    assert cross.status_code == 422 and list(storage.rglob("*.*")) == []
    from app.models.scene_object import SceneObject
    with sessions.begin() as db: db.get(SceneObject, OBJ1).status = "ARCHIVED"
    archived = upload(client, headers, code="ARCHIVED", initialObjectId=OBJ1)
    assert archived.status_code == 409 and list(storage.rglob("*.*")) == []
    with sessions.begin() as db: db.get(SceneObject, OBJ1).status = "ACTIVE"
    created = upload(client, headers, code="ATOMIC", initialObjectId=OBJ1, relationNote="summary only")
    assert created.status_code == 201 and created.json()["data"]["initialLink"]["relationNote"] == "summary only"
    duplicate = upload(client, headers, code="ATOMIC")
    assert duplicate.status_code == 409
    same_hash = upload(client, headers, code="SAME-HASH")
    assert same_hash.status_code == 201
    assert same_hash.json()["data"]["material"]["id"] != created.json()["data"]["material"]["id"]
    assert len(list(storage.rglob("content.pdf"))) == 2


def test_many_to_many_reverse_queries_duplicate_cross_case_and_unlink(env):
    client, _, headers, storage, _ = env
    created = upload(client, headers, code="MULTI", initialObjectId=OBJ1)
    material_id = created.json()["data"]["material"]["id"]
    second = client.post(f"/api/v1/scene-objects/{OBJ2}/material-links", headers=headers("m12-owner"), json={"materialId": material_id, "relationNote": "second"})
    assert second.status_code == 201; second_link = second.json()["data"]["linkId"]
    assert client.post(f"/api/v1/scene-objects/{OBJ2}/material-links", headers=headers("m12-owner"), json={"materialId": material_id, "relationNote": "duplicate"}).status_code == 409
    assert client.post(f"/api/v1/scene-objects/{OBJ_OTHER}/material-links", headers=headers("m12-other"), json={"materialId": material_id, "relationNote": "cross"}).status_code == 422
    objects = client.get(f"/api/v1/materials/{material_id}/objects", headers=headers("m12-owner")).json()["data"]
    assert objects["total"] == 2 and {row["object"]["id"] for row in objects["items"]} == {OBJ1, OBJ2}
    materials = client.get(f"/api/v1/scene-objects/{OBJ2}/materials", headers=headers("m12-owner")).json()["data"]
    assert materials["total"] == 1 and materials["items"][0]["material"]["id"] == material_id
    changed = client.put(f"/api/v1/material-links/{second_link}", headers=headers("m12-owner"), json={"relationNote": "changed"})
    assert changed.status_code == 200 and changed.json()["data"]["relationNote"] == "changed"
    assert client.delete(f"/api/v1/material-links/{second_link}", headers=headers("m12-owner")).status_code == 200
    assert client.get(f"/api/v1/materials/{material_id}/objects", headers=headers("m12-owner")).json()["data"]["total"] == 1
    assert len(list(storage.rglob("content.pdf"))) == 1


def test_metadata_update_database_failure_cleanup_and_controlled_path_security(env, monkeypatch, tmp_path):
    client, sessions, headers, storage, _ = env
    created = upload(client, headers, code="UPDATE")
    material_id = created.json()["data"]["material"]["id"]
    updated = client.put(f"/api/v1/materials/{material_id}", headers=headers("m12-owner"), json={"title": "Updated", "category": "PHOTO", "description": "D", "source": "S", "materialDate": None})
    assert updated.status_code == 200 and updated.json()["data"]["title"] == "Updated"
    assert updated.json()["data"]["materialCode"] == "UPDATE"

    from sqlalchemy.orm import Session
    original_commit = Session.commit
    monkeypatch.setattr(Session, "commit", lambda self: (_ for _ in ()).throw(RuntimeError("synthetic database failure")))
    with pytest.raises(RuntimeError, match="synthetic database failure"):
        upload(client, headers, code="DB-FAIL")
    monkeypatch.setattr(Session, "commit", original_commit)
    from app.models.evidence import EvidenceMaterial
    with sessions() as db: assert db.scalar(select(EvidenceMaterial).where(EvidenceMaterial.material_code == "DB-FAIL")) is None
    assert len(list(storage.rglob("content.pdf"))) == 1

    from fastapi import HTTPException
    from app.services.evidence_files import controlled_path
    with pytest.raises(HTTPException): controlled_path(str(storage), "../outside.pdf")
    with pytest.raises(HTTPException): controlled_path(str(storage), "cases\\..\\outside.pdf")
    outside = tmp_path / "outside"; outside.mkdir()
    link = storage / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not supported on this platform")
    with pytest.raises(HTTPException): controlled_path(str(storage), "linked/material/content.pdf", create_parent=True)


def test_access_list_content_revocation_archive_and_headers(env):
    client, _, headers, _, _ = env
    created = upload(client, headers, code="ACCESS", initialObjectId=OBJ1)
    material_id = created.json()["data"]["material"]["id"]
    owner_list = client.get(f"/api/v1/cases/{CASE1}/materials?keyword=no-match", headers=headers("m12-owner"))
    assert owner_list.json()["data"]["access"] == {"permission": "OWNER", "canEdit": True, "canManageAccess": True}
    assert client.get(f"/api/v1/cases/{CASE1}/materials", headers=headers("m12-other")).status_code == 403
    assert client.put(f"/api/v1/cases/{CASE1}/admin-access/2", headers=headers("m12-owner"), json={"permission": "EDIT"}).status_code == 200
    assert client.put(f"/api/v1/cases/{CASE1}/admin-access/3", headers=headers("m12-owner"), json={"permission": "READ"}).status_code == 200
    edit_list = client.get(f"/api/v1/cases/{CASE1}/materials", headers=headers("m12-editor")).json()["data"]
    read_list = client.get(f"/api/v1/cases/{CASE1}/materials", headers=headers("m12-reader")).json()["data"]
    assert edit_list["access"] == {"permission": "EDIT", "canEdit": True, "canManageAccess": False}
    assert read_list["access"] == {"permission": "READ", "canEdit": False, "canManageAccess": False}
    content = client.get(f"/api/v1/materials/{material_id}/content", headers=headers("m12-reader"))
    assert content.status_code == 200 and content.content == pdf()
    assert content.headers["content-type"].startswith("application/pdf") and content.headers["content-disposition"].startswith("inline")
    assert content.headers["x-content-type-options"] == "nosniff" and content.headers["cache-control"] == "private, no-store"
    assert client.delete(f"/api/v1/cases/{CASE1}/admin-access/3", headers=headers("m12-owner")).status_code == 200
    assert client.get(f"/api/v1/materials/{material_id}/content", headers=headers("m12-reader")).status_code == 403
    archived = client.post(f"/api/v1/materials/{material_id}/archive", headers=headers("m12-owner"))
    assert archived.status_code == 200 and archived.json()["data"]["status"] == "ARCHIVED"
    assert client.get(f"/api/v1/materials/{material_id}/content", headers=headers("m12-owner")).status_code == 200
    assert client.put(f"/api/v1/materials/{material_id}", headers=headers("m12-owner"), json={"title": "No", "category": "REPORT", "description": "", "source": "", "materialDate": None}).status_code == 409
    first_link = client.get(f"/api/v1/materials/{material_id}/objects", headers=headers("m12-owner")).json()["data"]["items"][0]["linkId"]
    assert client.put(f"/api/v1/material-links/{first_link}", headers=headers("m12-owner"), json={"relationNote": "no"}).status_code == 409
    assert client.delete(f"/api/v1/material-links/{first_link}", headers=headers("m12-owner")).status_code == 409


def test_teacher_student_read_only_and_unauthorized_are_rejected_and_audit_is_summary_only(env):
    client, sessions, headers, _, _ = env
    created = upload(client, headers, code="AUDIT", source="sensitive source", initialObjectId=OBJ1, relationNote="sensitive relation")
    material_id = created.json()["data"]["material"]["id"]
    for username in ("m12-teacher", "m12-student", "m12-other"):
        assert client.get(f"/api/v1/materials/{material_id}", headers=headers(username)).status_code == 403
    from app.models.case import AuditLog
    with sessions() as db:
        logs = db.scalars(select(AuditLog).where(AuditLog.action.in_(["MATERIAL_UPLOADED", "OBJECT_MATERIAL_LINK_CREATED"]))).all()
        assert logs
        text = repr([row.detail for row in logs])
        assert "sensitive source" not in text and "sensitive relation" not in text and "storage" not in text.lower()


def test_migration_0015_to_0016_full_upgrade_and_downgrade(tmp_path):
    for starting_revision, suffix in (("202611250015", "from-15"), ("202610280001", "full")):
        database = tmp_path / f"m12-{suffix}.db"
        env = os.environ.copy(); env["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", starting_revision], cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
        engine = create_engine(env["DATABASE_URL"])
        assert {"evidence_materials", "object_material_links"} <= set(inspect(engine).get_table_names())
        if starting_revision == "202611250015":
            subprocess.run([sys.executable, "-m", "alembic", "downgrade", "202611250015"], cwd=ROOT, env=env, check=True)
            assert "evidence_materials" not in set(inspect(engine).get_table_names())
        engine.dispose()
