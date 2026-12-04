import os
import subprocess
import sys
from sqlalchemy import select
from test_m12_evidence import env, CASE1, CASE2, OBJ1, OBJ2, OBJ_OTHER, upload

URL = f"/api/v1/cases/{CASE1}/object-relations"


def payload(**changes):
    return {"sourceObjectId": OBJ1, "targetObjectId": OBJ2, "relationType": "CONTAINS", "description": "Manual observation", "materialIds": [], **changes}


def test_relations_crud_direction_materials_and_search(env):
    client, sessions, headers, _, _ = env
    owner = headers("m12-owner")
    material = upload(client, headers).json()["data"]["material"]["id"]
    created = client.post(URL, headers=owner, json=payload(materialIds=[material]))
    assert created.status_code == 201, created.text
    record = created.json()["data"]
    assert record["source"]["id"] == OBJ1 and record["target"]["id"] == OBJ2
    assert record["materials"][0]["id"] == material
    rid = record["id"]
    assert client.post(URL, headers=owner, json=payload()).status_code == 409
    second = client.post(URL, headers=owner, json=payload(relationType="CONTACT")).json()["data"]
    collision = client.put(f"/api/v1/object-relations/{second['id']}", headers=owner,
        json={"relationType": "CONTAINS", "description": "collision", "materialIds": []})
    assert collision.status_code == 409, collision.text
    assert client.delete(f"/api/v1/object-relations/{second['id']}", headers=owner).status_code == 200
    assert client.post(URL, headers=owner, json=payload(sourceObjectId=OBJ2, targetObjectId=OBJ1)).status_code == 201
    listing = client.get(URL, headers=owner, params={"objectId": OBJ1, "keyword": "Object 1", "limit": 1}).json()["data"]
    assert listing["total"] == 2 and len(listing["items"]) == 1 and listing["access"]["permission"] == "OWNER"
    updated = client.put(f"/api/v1/object-relations/{rid}", headers=owner, json={"relationType": "CONTACT", "description": "Updated", "materialIds": []})
    assert updated.status_code == 200 and updated.json()["data"]["materials"] == []
    assert client.delete(f"/api/v1/object-relations/{rid}", headers=owner).status_code == 200
    assert client.get(f"/api/v1/materials/{material}/content", headers=owner).status_code == 200
    from app.models.case import AuditLog
    with sessions() as db:
        actions = set(db.scalars(select(AuditLog.action)))
        assert {"OBJECT_RELATION_CREATED", "OBJECT_RELATION_UPDATED", "OBJECT_RELATION_DELETED"} <= actions


def test_validation_and_atomic_failure(env):
    client, _, headers, _, _ = env
    owner = headers("m12-owner")
    for changes in ({"targetObjectId": OBJ1}, {"targetObjectId": OBJ_OTHER}, {"materialIds": ["missing"]},
                    {"materialIds": ["missing", "missing"]}, {"relationType": "GUESS"}, {"inferred": True}):
        assert client.post(URL, headers=owner, json=payload(**changes)).status_code == 422
    assert client.get(URL, headers=owner).json()["data"]["total"] == 0
    assert client.get(URL, headers=owner, params={"objectId": OBJ_OTHER}).status_code == 422
    assert client.get(URL, headers=owner, params={"offset": -1}).status_code == 422


def test_permissions_revocation_and_archive(env):
    from app.models.scene_object import CaseAccessGrant
    client, sessions, headers, _, _ = env
    with sessions.begin() as db:
        db.add_all([CaseAccessGrant(case_id=CASE1, user_id=2, permission="EDIT", granted_by_id=1),
                    CaseAccessGrant(case_id=CASE1, user_id=3, permission="READ", granted_by_id=1)])
    owner, editor, reader = [headers("m12-" + name) for name in ("owner", "editor", "reader")]
    record = client.post(URL, headers=editor, json=payload()).json()["data"]
    rid = record["id"]
    assert client.get(URL, headers=reader).json()["data"]["access"]["canEdit"] is False
    assert client.post(URL, headers=reader, json=payload()).status_code == 403
    assert client.delete(f"/api/v1/object-relations/{rid}", headers=reader).status_code == 403
    for name in ("other", "teacher", "student"):
        assert client.get(URL, headers=headers("m12-" + name)).status_code == 403
        assert client.post(URL, headers=headers("m12-" + name), json=payload()).status_code == 403
    with sessions.begin() as db:
        db.delete(db.scalar(select(CaseAccessGrant).where(CaseAccessGrant.user_id == 2)))
    assert client.delete(f"/api/v1/object-relations/{rid}", headers=editor).status_code == 403
    assert client.post(f"/api/v1/scene-objects/{OBJ2}/archive", headers=owner).status_code == 200
    assert client.delete(f"/api/v1/object-relations/{rid}", headers=owner).status_code == 409
    assert client.get(URL, headers=owner).json()["data"]["items"][0]["target"]["status"] == "ARCHIVED"


def test_archived_supporting_material_history(env):
    client, _, headers, _, _ = env
    owner = headers("m12-owner")
    material = upload(client, headers).json()["data"]["material"]["id"]
    record = client.post(URL, headers=owner, json=payload(materialIds=[material])).json()["data"]
    client.post(f"/api/v1/materials/{material}/archive", headers=owner)
    assert client.put(f"/api/v1/object-relations/{record['id']}", headers=owner,
                      json={"relationType": "CONTAINS", "description": "History", "materialIds": [material]}).status_code == 200
    assert client.post(URL, headers=owner, json=payload(relationType="CONTACT", materialIds=[material])).status_code == 409


def test_m13_migration_upgrade_downgrade(tmp_path):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    environment = {**os.environ, "DATABASE_URL": "sqlite:///" + (tmp_path / "m13.sqlite").as_posix()}
    for args in (("upgrade", "202611270016"), ("upgrade", "head"), ("downgrade", "202611270016"), ("upgrade", "head")):
        result = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=root, env=environment, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
    from sqlalchemy import create_engine, inspect
    engine = create_engine(environment["DATABASE_URL"])
    assert {"object_relations", "object_relation_materials"} <= set(inspect(engine).get_table_names())
    engine.dispose()
