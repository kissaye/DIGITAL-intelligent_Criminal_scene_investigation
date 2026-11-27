from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_request_id, require_admin
from app.models.case import AuditLog, CaseVersion
from app.models.scene_object import CaseAccessGrant, ObjectSpatialBinding, SceneObject
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.scene_object import (
    AccessGrantUpdate,
    BindingCreate,
    BindingData,
    BindingUpdate,
    ObjectCreate,
    ObjectData,
    ObjectListData,
    ObjectSummary,
    ObjectUpdate,
    ObjectWithBindingCreate,
)
from app.services.case_access import require_case_access, require_version_access

router = APIRouter(tags=["scene-objects"])


def _object_data(db: Session, item: SceneObject) -> ObjectData:
    count = db.scalar(select(func.count(ObjectSpatialBinding.id)).where(ObjectSpatialBinding.object_id == item.id)) or 0
    return ObjectData(id=item.id, case_id=item.case_id, object_code=item.object_code, name=item.name,
                      object_type=item.object_type, description=item.description or "", status=item.status,
                      binding_count=count, created_by_id=item.created_by_id, created_at=item.created_at,
                      updated_at=item.updated_at)


def _summary(item: SceneObject) -> ObjectSummary:
    return ObjectSummary(id=item.id, object_code=item.object_code, name=item.name,
                         object_type=item.object_type, status=item.status)


def _binding_data(item: ObjectSpatialBinding, obj: SceneObject) -> BindingData:
    return BindingData(id=item.id, object_id=item.object_id, case_version_id=item.case_version_id,
                       geometry=item.geometry, viewer_state=item.viewer_state, object=_summary(obj),
                       created_by_id=item.created_by_id, created_at=item.created_at, updated_at=item.updated_at)


def _active(item: SceneObject) -> None:
    if item.status != "ACTIVE":
        raise HTTPException(409, "Archived scene objects cannot be modified")


def _binding_version(db: Session, version_id: str, case_id: str) -> CaseVersion:
    version = db.get(CaseVersion, version_id)
    if version is None:
        raise HTTPException(404, "Case version not found")
    if version.case_id != case_id:
        raise HTTPException(422, "The case version belongs to another case")
    if version.status not in {"READY", "PUBLISHED"}:
        raise HTTPException(409, "Object bindings require a READY or PUBLISHED case version")
    return version


def _audit(db: Session, action: str, admin: User, case_id: str, detail: dict, version_id: str | None = None) -> None:
    db.add(AuditLog(action=action, actor_id=admin.id, case_id=case_id, case_version_id=version_id, detail=detail))


def _duplicate(exc: IntegrityError, message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


@router.get("/cases/{case_id}/objects", response_model=APIResponse[ObjectListData])
def list_objects(case_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                 request_id: Annotated[str, Depends(get_request_id)], keyword: str | None = None,
                 object_type: str | None = Query(default=None, alias="objectType"), status_filter: str | None = Query(default=None, alias="status"),
                 offset: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=200)):
    _, access_level = require_case_access(db, case_id, admin)
    query = select(SceneObject).where(SceneObject.case_id == case_id)
    count_query = select(func.count(SceneObject.id)).where(SceneObject.case_id == case_id)
    filters = []
    if keyword:
        term = f"%{keyword.strip()}%"
        filters.append(or_(SceneObject.object_code.ilike(term), SceneObject.name.ilike(term), SceneObject.description.ilike(term)))
    if object_type:
        filters.append(SceneObject.object_type == object_type)
    if status_filter:
        filters.append(SceneObject.status == status_filter)
    for condition in filters:
        query, count_query = query.where(condition), count_query.where(condition)
    total = db.scalar(count_query) or 0
    rows = db.scalars(query.order_by(SceneObject.created_at.desc()).offset(offset).limit(limit)).all()
    access = {
        "permission": access_level,
        "can_edit": access_level in {"OWNER", "EDIT"},
        "can_manage_access": access_level == "OWNER",
    }
    return APIResponse(data=ObjectListData(items=[_object_data(db, row) for row in rows], total=total, access=access), request_id=request_id)


@router.post("/cases/{case_id}/objects", status_code=status.HTTP_201_CREATED)
def create_object(case_id: str, payload: ObjectCreate, admin: Annotated[User, Depends(require_admin)],
                  db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    require_case_access(db, case_id, admin, "EDIT")
    item = SceneObject(case_id=case_id, object_code=payload.object_code, name=payload.name,
                       object_type=payload.object_type, description=payload.description, created_by_id=admin.id)
    db.add(item)
    try:
        db.flush()
        _audit(db, "SCENE_OBJECT_CREATED", admin, case_id, {"objectId": item.id, "objectCode": item.object_code})
        db.commit(); db.refresh(item)
    except IntegrityError as exc:
        db.rollback(); raise _duplicate(exc, "The object code already exists in this case") from exc
    return APIResponse(data=_object_data(db, item), request_id=request_id)


@router.get("/scene-objects/{object_id}")
def get_object(object_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
               request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(SceneObject, object_id)
    if item is None: raise HTTPException(404, "Scene object not found")
    require_case_access(db, item.case_id, admin)
    return APIResponse(data=_object_data(db, item), request_id=request_id)


@router.put("/scene-objects/{object_id}")
def update_object(object_id: str, payload: ObjectUpdate, admin: Annotated[User, Depends(require_admin)],
                  db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(SceneObject, object_id)
    if item is None: raise HTTPException(404, "Scene object not found")
    require_case_access(db, item.case_id, admin, "EDIT"); _active(item)
    item.name, item.object_type, item.description = payload.name, payload.object_type, payload.description
    _audit(db, "SCENE_OBJECT_UPDATED", admin, item.case_id, {"objectId": item.id, "objectCode": item.object_code})
    db.commit(); db.refresh(item)
    return APIResponse(data=_object_data(db, item), request_id=request_id)


@router.post("/scene-objects/{object_id}/archive")
def archive_object(object_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                   request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(SceneObject, object_id)
    if item is None: raise HTTPException(404, "Scene object not found")
    require_case_access(db, item.case_id, admin, "EDIT"); _active(item)
    item.status = "ARCHIVED"
    _audit(db, "SCENE_OBJECT_ARCHIVED", admin, item.case_id, {"objectId": item.id, "objectCode": item.object_code})
    db.commit(); db.refresh(item)
    return APIResponse(data=_object_data(db, item), request_id=request_id)


@router.get("/case-versions/{version_id}/object-bindings")
def list_bindings(version_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                  request_id: Annotated[str, Depends(get_request_id)]):
    version = require_version_access(db, version_id, admin)
    rows = db.execute(select(ObjectSpatialBinding, SceneObject).join(SceneObject, SceneObject.id == ObjectSpatialBinding.object_id)
                      .where(ObjectSpatialBinding.case_version_id == version.id).order_by(ObjectSpatialBinding.created_at)).all()
    return APIResponse(data=[_binding_data(binding, obj) for binding, obj in rows], request_id=request_id)


@router.post("/scene-objects/{object_id}/bindings", status_code=status.HTTP_201_CREATED)
def create_binding(object_id: str, payload: BindingCreate, admin: Annotated[User, Depends(require_admin)],
                   db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    obj = db.get(SceneObject, object_id)
    if obj is None: raise HTTPException(404, "Scene object not found")
    require_case_access(db, obj.case_id, admin, "EDIT"); _active(obj)
    _binding_version(db, payload.case_version_id, obj.case_id)
    item = ObjectSpatialBinding(object_id=obj.id, case_version_id=payload.case_version_id,
                                geometry=payload.geometry.model_dump(), viewer_state=payload.viewer_state.model_dump() if payload.viewer_state else None,
                                created_by_id=admin.id)
    db.add(item)
    try:
        db.flush(); _audit(db, "OBJECT_BINDING_CREATED", admin, obj.case_id,
                           {"bindingId": item.id, "objectId": obj.id, "geometryType": item.geometry["type"]}, item.case_version_id)
        db.commit(); db.refresh(item)
    except IntegrityError as exc:
        db.rollback(); raise _duplicate(exc, "This object is already bound to this case version") from exc
    return APIResponse(data=_binding_data(item, obj), request_id=request_id)


@router.put("/object-bindings/{binding_id}")
def update_binding(binding_id: str, payload: BindingUpdate, admin: Annotated[User, Depends(require_admin)],
                   db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(ObjectSpatialBinding, binding_id)
    if item is None: raise HTTPException(404, "Object binding not found")
    obj = db.get(SceneObject, item.object_id)
    require_case_access(db, obj.case_id, admin, "EDIT"); _active(obj)
    item.geometry = payload.geometry.model_dump()
    item.viewer_state = payload.viewer_state.model_dump() if payload.viewer_state else None
    _audit(db, "OBJECT_BINDING_UPDATED", admin, obj.case_id,
           {"bindingId": item.id, "objectId": obj.id, "geometryType": item.geometry["type"]}, item.case_version_id)
    db.commit(); db.refresh(item)
    return APIResponse(data=_binding_data(item, obj), request_id=request_id)


@router.delete("/object-bindings/{binding_id}")
def delete_binding(binding_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                   request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(ObjectSpatialBinding, binding_id)
    if item is None: raise HTTPException(404, "Object binding not found")
    obj = db.get(SceneObject, item.object_id)
    require_case_access(db, obj.case_id, admin, "EDIT"); _active(obj)
    _audit(db, "OBJECT_BINDING_DELETED", admin, obj.case_id,
           {"bindingId": item.id, "objectId": obj.id, "geometryType": item.geometry["type"]}, item.case_version_id)
    db.delete(item); db.commit()
    return APIResponse(data={}, request_id=request_id)


@router.post("/cases/{case_id}/objects-with-binding", status_code=status.HTTP_201_CREATED)
def create_object_with_binding(case_id: str, payload: ObjectWithBindingCreate, admin: Annotated[User, Depends(require_admin)],
                               db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    require_case_access(db, case_id, admin, "EDIT")
    _binding_version(db, payload.binding.case_version_id, case_id)
    obj = SceneObject(case_id=case_id, object_code=payload.object.object_code, name=payload.object.name,
                      object_type=payload.object.object_type, description=payload.object.description, created_by_id=admin.id)
    db.add(obj)
    try:
        db.flush()
        binding = ObjectSpatialBinding(object_id=obj.id, case_version_id=payload.binding.case_version_id,
                                       geometry=payload.binding.geometry.model_dump(),
                                       viewer_state=payload.binding.viewer_state.model_dump() if payload.binding.viewer_state else None,
                                       created_by_id=admin.id)
        db.add(binding); db.flush()
        _audit(db, "SCENE_OBJECT_CREATED", admin, case_id, {"objectId": obj.id, "objectCode": obj.object_code})
        _audit(db, "OBJECT_BINDING_CREATED", admin, case_id,
               {"bindingId": binding.id, "objectId": obj.id, "geometryType": binding.geometry["type"]}, binding.case_version_id)
        db.commit(); db.refresh(obj); db.refresh(binding)
    except IntegrityError as exc:
        db.rollback(); raise _duplicate(exc, "The object code or object-version binding already exists") from exc
    return APIResponse(data={"object": _object_data(db, obj), "binding": _binding_data(binding, obj)}, request_id=request_id)


@router.get("/cases/{case_id}/admin-access")
def list_case_access(case_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                     request_id: Annotated[str, Depends(get_request_id)]):
    case, _ = require_case_access(db, case_id, admin, "OWNER")
    grants = db.execute(select(CaseAccessGrant, User).join(User, User.id == CaseAccessGrant.user_id)
                        .where(CaseAccessGrant.case_id == case.id).order_by(User.username)).all()
    owner = db.get(User, case.created_by_id)
    items = [{"userId": owner.id, "username": owner.username, "displayName": owner.display_name, "permission": "OWNER"}]
    items.extend({"userId": user.id, "username": user.username, "displayName": user.display_name, "permission": grant.permission}
                 for grant, user in grants)
    return APIResponse(data={"items": items, "total": len(items)}, request_id=request_id)


@router.put("/cases/{case_id}/admin-access/{user_id}")
def put_case_access(case_id: str, user_id: int, payload: AccessGrantUpdate, admin: Annotated[User, Depends(require_admin)],
                    db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    case, _ = require_case_access(db, case_id, admin, "OWNER")
    user = db.get(User, user_id)
    if user is None: raise HTTPException(404, "User not found")
    if user.id == case.created_by_id: raise HTTPException(409, "The case creator already has OWNER access")
    if not user.is_active or "ADMIN" not in {role.code for role in user.roles}:
        raise HTTPException(422, "Case access can only be granted to an active administrator")
    grant = db.scalar(select(CaseAccessGrant).where(CaseAccessGrant.case_id == case_id, CaseAccessGrant.user_id == user_id))
    if grant is None:
        grant = CaseAccessGrant(case_id=case_id, user_id=user_id, permission=payload.permission, granted_by_id=admin.id); db.add(grant)
    else:
        grant.permission, grant.granted_by_id = payload.permission, admin.id
    _audit(db, "CASE_ACCESS_GRANTED", admin, case_id, {"userId": user_id, "permission": payload.permission})
    db.commit(); db.refresh(grant)
    return APIResponse(data={"userId": user.id, "username": user.username, "displayName": user.display_name, "permission": grant.permission}, request_id=request_id)


@router.delete("/cases/{case_id}/admin-access/{user_id}")
def delete_case_access(case_id: str, user_id: int, admin: Annotated[User, Depends(require_admin)],
                       db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    require_case_access(db, case_id, admin, "OWNER")
    grant = db.scalar(select(CaseAccessGrant).where(CaseAccessGrant.case_id == case_id, CaseAccessGrant.user_id == user_id))
    if grant is None: raise HTTPException(404, "Case access grant not found")
    _audit(db, "CASE_ACCESS_REVOKED", admin, case_id, {"userId": user_id, "permission": grant.permission})
    db.delete(grant); db.commit()
    return APIResponse(data={}, request_id=request_id)
