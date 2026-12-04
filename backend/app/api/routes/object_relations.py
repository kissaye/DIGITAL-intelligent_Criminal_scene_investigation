from typing import Annotated
from datetime import datetime, UTC

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_request_id, require_admin
from app.api.routes.evidence import _summary as material_summary
from app.models.case import AuditLog
from app.models.evidence import EvidenceMaterial
from app.models.object_relation import ObjectRelation, RelationMaterial
from app.models.scene_object import SceneObject
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.object_relation import RelationCreate, RelationFields, RelationData, RelationPage, RelationType
from app.schemas.scene_object import ObjectSummary, CurrentAccessData
from app.services.case_access import require_case_access

router = APIRouter(tags=["object-relations"])
DB = Annotated[Session, Depends(get_db)]
Admin = Annotated[User, Depends(require_admin)]
RequestId = Annotated[str, Depends(get_request_id)]


def object_in_case(db, object_id, case_id):
    obj = db.get(SceneObject, object_id)
    if obj is None or obj.case_id != case_id:
        raise HTTPException(422, "Object is not in this case")
    return obj


def active_objects(db, relation):
    for object_id in (relation.source_object_id, relation.target_object_id):
        if object_in_case(db, object_id, relation.case_id).status != "ACTIVE":
            raise HTTPException(409, "Archived objects have read-only relationships")


def validate_materials(db, ids, case_id):
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "Duplicate material IDs")
    for material_id in ids:
        item = db.get(EvidenceMaterial, material_id)
        if item is None or item.case_id != case_id:
            raise HTTPException(422, "Supporting material is not in this case")
        if item.status != "ACTIVE":
            raise HTTPException(409, "Archived materials cannot be added to relationships")


def data(db, relation):
    def summary(object_id):
        obj = db.get(SceneObject, object_id)
        return ObjectSummary(id=obj.id, object_code=obj.object_code, name=obj.name, object_type=obj.object_type, status=obj.status)
    materials = db.scalars(select(EvidenceMaterial).join(RelationMaterial, RelationMaterial.material_id == EvidenceMaterial.id)
                           .where(RelationMaterial.relation_id == relation.id).order_by(EvidenceMaterial.material_code)).all()
    return RelationData(id=relation.id, case_id=relation.case_id, source=summary(relation.source_object_id),
                        target=summary(relation.target_object_id), relation_type=relation.relation_type,
                        description=relation.description, materials=[material_summary(m) for m in materials],
                        created_at=relation.created_at, updated_at=relation.updated_at)


def audit(db, action, relation, user):
    db.add(AuditLog(action=action, actor_id=user.id, case_id=relation.case_id,
        detail={"relationId": relation.id, "sourceObjectId": relation.source_object_id,
                "targetObjectId": relation.target_object_id, "relationType": relation.relation_type}))


def save(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "This directed relationship already exists") from exc


@router.get("/cases/{case_id}/object-relations", response_model=APIResponse[RelationPage])
def list_relations(case_id: str, db: DB, admin: Admin, request_id: RequestId,
                   object_id: str | None = Query(None, alias="objectId"),
                   relation_type: RelationType | None = Query(None, alias="relationType"),
                   keyword: str | None = Query(None, max_length=200),
                   offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    _, level = require_case_access(db, case_id, admin)
    conditions = [ObjectRelation.case_id == case_id]
    if object_id:
        object_in_case(db, object_id, case_id)
        conditions.append(or_(ObjectRelation.source_object_id == object_id, ObjectRelation.target_object_id == object_id))
    if relation_type:
        conditions.append(ObjectRelation.relation_type == relation_type)
    if keyword and keyword.strip():
        term = f"%{keyword.strip()}%"
        matches = select(SceneObject.id).where(SceneObject.case_id == case_id, or_(SceneObject.name.ilike(term), SceneObject.object_code.ilike(term)))
        conditions.append(or_(ObjectRelation.description.ilike(term), ObjectRelation.source_object_id.in_(matches), ObjectRelation.target_object_id.in_(matches)))
    total = db.scalar(select(func.count()).select_from(ObjectRelation).where(*conditions)) or 0
    rows = db.scalars(select(ObjectRelation).where(*conditions).order_by(ObjectRelation.created_at.desc(), ObjectRelation.id).offset(offset).limit(limit)).all()
    return APIResponse(data=RelationPage(items=[data(db, r) for r in rows], total=total,
        access=CurrentAccessData(permission=level, can_edit=level in {"OWNER", "EDIT"}, can_manage_access=level == "OWNER")), request_id=request_id)


@router.post("/cases/{case_id}/object-relations", response_model=APIResponse[RelationData], status_code=201)
def create_relation(case_id: str, payload: RelationCreate, db: DB, admin: Admin, request_id: RequestId):
    require_case_access(db, case_id, admin, "EDIT")
    if payload.source_object_id == payload.target_object_id:
        raise HTTPException(422, "A relationship requires two different objects")
    relation = ObjectRelation(case_id=case_id, source_object_id=payload.source_object_id,
        target_object_id=payload.target_object_id, relation_type=payload.relation_type,
        description=payload.description, created_by_id=admin.id)
    active_objects(db, relation)
    validate_materials(db, payload.material_ids, case_id)
    db.add(relation)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "This directed relationship already exists") from exc
    db.add_all([RelationMaterial(relation_id=relation.id, material_id=m) for m in payload.material_ids])
    audit(db, "OBJECT_RELATION_CREATED", relation, admin)
    save(db)
    return APIResponse(data=data(db, relation), request_id=request_id)


def editable_relation(db, relation_id, admin):
    relation = db.get(ObjectRelation, relation_id)
    if relation is None:
        raise HTTPException(404, "Relationship not found")
    require_case_access(db, relation.case_id, admin, "EDIT")
    active_objects(db, relation)
    return relation


@router.put("/object-relations/{relation_id}", response_model=APIResponse[RelationData])
def update_relation(relation_id: str, payload: RelationFields, db: DB, admin: Admin, request_id: RequestId):
    relation = editable_relation(db, relation_id, admin)
    # Archived supporting material may stay as history, but cannot be newly attached.
    old = set(db.scalars(select(RelationMaterial.material_id).where(RelationMaterial.relation_id == relation.id)))
    if len(payload.material_ids) != len(set(payload.material_ids)):
        raise HTTPException(422, "Duplicate material IDs")
    validate_materials(db, set(payload.material_ids) - old, relation.case_id)
    db.execute(delete(RelationMaterial).where(RelationMaterial.relation_id == relation.id))
    relation.relation_type, relation.description = payload.relation_type, payload.description
    relation.updated_at = datetime.now(UTC)
    db.add_all([RelationMaterial(relation_id=relation.id, material_id=m) for m in payload.material_ids])
    audit(db, "OBJECT_RELATION_UPDATED", relation, admin)
    save(db)
    return APIResponse(data=data(db, relation), request_id=request_id)


@router.delete("/object-relations/{relation_id}", response_model=APIResponse[dict])
def delete_relation(relation_id: str, db: DB, admin: Admin, request_id: RequestId):
    relation = editable_relation(db, relation_id, admin)
    audit(db, "OBJECT_RELATION_DELETED", relation, admin)
    db.execute(delete(RelationMaterial).where(RelationMaterial.relation_id == relation.id))
    db.delete(relation)
    save(db)
    return APIResponse(data={"id": relation_id}, request_id=request_id)
