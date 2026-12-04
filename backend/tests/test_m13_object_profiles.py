import os
import subprocess
import sys
from pathlib import Path
from sqlalchemy import select
from test_m12_evidence import env, CASE1, OBJ1
from test_m11_scene_objects import env as binding_env, VERSION1

URL = f"/api/v1/cases/{CASE1}/objects"


def person(**changes):
    return {"objectCode": "P-001", "name": "合成人员", "objectType": "PERSON", "description": "", "profile": {"roleDescription": "现场观察人员"}, "tags": ["待核对", "入口区域"], **changes}


def update(record, **changes):
    return {"name": record["name"], "objectType": record["objectType"], "description": record["description"], **changes}


def test_profiles_tags_search_and_legacy_update(env):
    client, _, headers, _, _ = env
    owner = headers("m12-owner")
    templates = client.get(f"/api/v1/cases/{CASE1}/object-profile-templates", headers=owner).json()["data"]
    assert len(templates["templates"]) == 7 and templates["schemaVersion"] == 1
    old = client.get(f"/api/v1/scene-objects/{OBJ1}", headers=owner).json()["data"]
    assert old["profile"] == {} and old["tags"] == []
    response = client.post(URL, headers=owner, json=person(tags=["待核对", "入口区域", " 待核对 "]))
    assert response.status_code == 201, response.text
    record = response.json()["data"]
    assert record["tags"] == ["入口区域", "待核对"] and record["profileSchemaVersion"] == 1
    for query in ({"keyword": "观察人员"}, {"keyword": "入口区域"}, {"tag": "待核对"}):
        rows = client.get(URL, headers=owner, params=query).json()["data"]
        assert rows["total"] == 1 and rows["items"][0]["id"] == record["id"]
    saved = client.put(f"/api/v1/scene-objects/{record['id']}", headers=owner, json=update(record, name="新名称")).json()["data"]
    assert saved["profile"] == record["profile"] and saved["tags"] == record["tags"]
    changed_type = client.put(f"/api/v1/scene-objects/{record['id']}", headers=owner, json=update(record, objectType="VEHICLE"))
    assert changed_type.status_code == 422
    cleared = client.put(f"/api/v1/scene-objects/{record['id']}", headers=owner, json=update(record, objectType="VEHICLE", profile={}, tags=[]))
    assert cleared.status_code == 200 and cleared.json()["data"]["tags"] == []


def test_strict_fields_and_tags_are_atomic(env):
    client, _, headers, _, _ = env
    owner = headers("m12-owner")
    for invalid in ({"profile": {"registrationNumber": "wrong type"}}, {"profile": {"roleDescription": True}},
                    {"profile": {"roleDescription": "x" * 501}}, {"profile": None}, {"tags": None},
                    {"tags": ["x" * 33]}, {"tags": [False]}, {"tags": [" "]}, {"tags": [str(i) for i in range(11)]}):
        response = client.post(URL, headers=owner, json=person(**invalid))
        assert response.status_code == 422, response.text
    assert client.get(URL, headers=owner, params={"objectType": "PERSON"}).json()["data"]["total"] == 0
    assert client.get(URL, headers=owner, params={"sort": "DROP TABLE"}).status_code == 422
    assert client.get(URL, headers=owner, params={"tag": ""}).status_code == 422


def test_permission_archive_and_tag_sort(env):
    from app.models.scene_object import CaseAccessGrant
    client, sessions, headers, _, _ = env
    owner = headers("m12-owner")
    with sessions.begin() as db:
        db.add(CaseAccessGrant(case_id=CASE1, user_id=3, permission="READ", granted_by_id=1))
        db.add(CaseAccessGrant(case_id=CASE1, user_id=2, permission="EDIT", granted_by_id=1))
    record = client.post(URL, headers=owner, json=person()).json()["data"]
    reader = headers("m12-reader")
    editor = headers("m12-editor")
    assert client.put(f"/api/v1/scene-objects/{record['id']}", headers=editor, json=update(record, tags=["已核对"])).status_code == 200
    with sessions.begin() as db:
        db.delete(db.scalar(select(CaseAccessGrant).where(CaseAccessGrant.user_id == 2)))
    assert client.put(f"/api/v1/scene-objects/{record['id']}", headers=editor, json=update(record, tags=[])).status_code == 403
    assert client.get(f"/api/v1/scene-objects/{record['id']}", headers=reader).json()["data"]["profile"] == record["profile"]
    assert client.put(f"/api/v1/scene-objects/{record['id']}", headers=reader, json=update(record, tags=["changed"])).status_code == 403
    for name in ("other", "teacher", "student"):
        assert client.get(f"/api/v1/cases/{CASE1}/object-profile-templates", headers=headers("m12-" + name)).status_code == 403
    rows = client.get(URL, headers=owner, params={"sort": "code_asc"}).json()["data"]["items"]
    assert [o["objectCode"] for o in rows] == sorted(o["objectCode"] for o in rows)
    client.post(f"/api/v1/scene-objects/{record['id']}/archive", headers=owner)
    assert client.put(f"/api/v1/scene-objects/{record['id']}", headers=owner, json=update(record, profile={})).status_code == 409


def test_atomic_binding_keeps_profile_and_tags(binding_env):
    client, _, headers = binding_env
    owner = headers("m11-owner")
    response = client.post(f"/api/v1/cases/{CASE1}/objects-with-binding", headers=owner,
        json={"object": person(), "binding": {"caseVersionId": VERSION1, "geometry": {"type": "POINT", "position": {"x": 1, "y": 2, "z": 3}}}})
    assert response.status_code == 201, response.text
    assert response.json()["data"]["object"]["tags"] == ["入口区域", "待核对"]


def test_m18_migration_preserves_old_profiles(tmp_path):
    from sqlalchemy import create_engine, text, inspect
    root = Path(__file__).resolve().parents[1]
    environment = {**os.environ, "DATABASE_URL": "sqlite:///" + (tmp_path / "profiles.sqlite").as_posix()}
    for index, args in enumerate((("upgrade", "202612040017"), ("upgrade", "head"), ("downgrade", "202612040017"), ("upgrade", "head"))):
        result = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=root, env=environment, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        if index == 0:
            from app.models.user import User
            from app.models.case import Case
            old_engine = create_engine(environment["DATABASE_URL"])
            with old_engine.begin() as connection:
                connection.execute(User.__table__.insert().values(id=1, username="legacy", display_name="Legacy", password_hash="x"))
                connection.execute(Case.__table__.insert().values(id=CASE1, title="Legacy", created_by_id=1))
                connection.execute(text("INSERT INTO scene_objects (id,case_id,object_code,name,object_type,created_by_id) VALUES (:id,:case,'OLD','旧档案','ITEM',1)"), {"id": OBJ1, "case": CASE1})
            old_engine.dispose()
    engine = create_engine(environment["DATABASE_URL"])
    assert "scene_object_tags" in inspect(engine).get_table_names()
    assert "profile" in {c["name"] for c in inspect(engine).get_columns("scene_objects")}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT name, profile FROM scene_objects WHERE id=:id"), {"id": OBJ1}).one() == ("旧档案", "{}")
    engine.dispose()
