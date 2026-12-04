from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File as FastAPIFile, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_request_id, require_admin
from app.core.config import get_settings
from app.models.case import AuditLog
from app.models.evidence import EvidenceMaterial, ObjectMaterialLink
from app.models.scene_object import SceneObject
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.evidence import (
    MaterialData,
    MaterialCategory,
    MaterialLinkCreate,
    MaterialLinkUpdate,
    MaterialListData,
    MaterialObjectLinkData,
    MaterialObjectListData,
    MaterialSummary,
    MaterialUpdate,
    MaterialUploadFields,
    ObjectMaterialLinkData,
    ObjectMaterialListData,
    UploadResult,
)
from app.schemas.scene_object import CurrentAccessData, ObjectSummary
from app.services.case_access import require_case_access
from app.services.evidence_files import cleanup_file, controlled_path, safe_original_name, stream_upload, validate_file

router = APIRouter(tags=["evidence-materials"])
settings = get_settings()


async def material_upload_fields(
    request: Request,
    material_code: Annotated[str, Form(alias="materialCode", min_length=1, max_length=64)],
    title: Annotated[str, Form(min_length=1, max_length=200)],
    category: Annotated[MaterialCategory, Form()],
    description: Annotated[str, Form(max_length=4000)] = "",
    source: Annotated[str, Form(max_length=4000)] = "",
    material_date: Annotated[str | None, Form(alias="materialDate")] = None,
    initial_object_id: Annotated[str | None, Form(alias="initialObjectId", max_length=36)] = None,
    relation_note: Annotated[str, Form(alias="relationNote", max_length=2000)] = "",
) -> MaterialUploadFields:
    allowed = {"upload", "materialCode", "title", "category", "description", "source", "materialDate", "initialObjectId", "relationNote"}
    unknown = set((await request.form()).keys()) - allowed
    if unknown:
        raise HTTPException(422, f"Unknown multipart field: {sorted(unknown)[0]}")
    try:
        return MaterialUploadFields.model_validate({"materialCode": material_code, "title": title, "category": category,
                                                    "description": description, "source": source, "materialDate": material_date,
                                                    "initialObjectId": initial_object_id, "relationNote": relation_note})
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def _access(level: str) -> CurrentAccessData:
    return CurrentAccessData(permission=level, can_edit=level in {"OWNER", "EDIT"}, can_manage_access=level == "OWNER")


def _summary(item: EvidenceMaterial) -> MaterialSummary:
    return MaterialSummary(id=item.id, material_code=item.material_code, title=item.title, category=item.category,
                           status=item.status, original_name=item.original_name, content_type=item.content_type,
                           size_bytes=item.size_bytes, material_date=item.material_date)


def _material(db: Session, item: EvidenceMaterial) -> MaterialData:
    object_count = db.scalar(select(func.count(ObjectMaterialLink.id)).where(ObjectMaterialLink.material_id == item.id)) or 0
    return MaterialData(id=item.id, case_id=item.case_id, material_code=item.material_code, title=item.title,
                        category=item.category, description=item.description or "", source=item.source or "",
                        material_date=item.material_date, status=item.status, original_name=item.original_name,
                        content_type=item.content_type, size_bytes=item.size_bytes, sha256=item.checksum_sha256,
                        object_count=object_count, uploaded_by_id=item.uploaded_by_id,
                        created_at=item.created_at, updated_at=item.updated_at)


def _object_summary(item: SceneObject) -> ObjectSummary:
    return ObjectSummary(id=item.id, object_code=item.object_code, name=item.name, object_type=item.object_type, status=item.status)


def _object_link(link: ObjectMaterialLink, material: EvidenceMaterial) -> ObjectMaterialLinkData:
    return ObjectMaterialLinkData(link_id=link.id, relation_note=link.relation_note or "", linked_at=link.created_at, material=_summary(material))


def _material_link(link: ObjectMaterialLink, obj: SceneObject) -> MaterialObjectLinkData:
    return MaterialObjectLinkData(link_id=link.id, relation_note=link.relation_note or "", linked_at=link.created_at, object=_object_summary(obj))


def _active(material: EvidenceMaterial) -> None:
    if material.status != "ACTIVE":
        raise HTTPException(409, "Archived materials cannot be modified")


def _linkable(material: EvidenceMaterial, obj: SceneObject) -> None:
    _active(material)
    if obj.status != "ACTIVE":
        raise HTTPException(409, "Archived scene objects cannot have material links modified")


def _audit(db: Session, action: str, admin: User, material: EvidenceMaterial, detail: dict) -> None:
    db.add(AuditLog(action=action, actor_id=admin.id, case_id=material.case_id,
                    detail={"materialId": material.id, "category": material.category, **detail}))


@router.get("/cases/{case_id}/materials", response_model=APIResponse[MaterialListData])
def list_materials(case_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                   request_id: Annotated[str, Depends(get_request_id)], keyword: str | None = None,
                   category: Literal["PHOTO", "REPORT", "IDENTIFICATION", "STATEMENT", "OTHER"] | None = None,
                   status_filter: Literal["ACTIVE", "ARCHIVED"] | None = Query(default=None, alias="status"),
                   offset: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=200)):
    _, level = require_case_access(db, case_id, admin)
    query = select(EvidenceMaterial).where(EvidenceMaterial.case_id == case_id)
    count_query = select(func.count(EvidenceMaterial.id)).where(EvidenceMaterial.case_id == case_id)
    conditions = []
    if keyword:
        term = f"%{keyword.strip()}%"
        conditions.append(or_(EvidenceMaterial.material_code.ilike(term), EvidenceMaterial.title.ilike(term), EvidenceMaterial.description.ilike(term)))
    if category: conditions.append(EvidenceMaterial.category == category)
    if status_filter: conditions.append(EvidenceMaterial.status == status_filter)
    for condition in conditions:
        query, count_query = query.where(condition), count_query.where(condition)
    total = db.scalar(count_query) or 0
    rows = db.scalars(query.order_by(EvidenceMaterial.created_at.desc()).offset(offset).limit(limit)).all()
    return APIResponse(data=MaterialListData(items=[_material(db, row) for row in rows], total=total, access=_access(level)), request_id=request_id)


@router.post("/cases/{case_id}/materials", response_model=APIResponse[UploadResult], status_code=status.HTTP_201_CREATED)
async def upload_material(case_id: str, fields: Annotated[MaterialUploadFields, Depends(material_upload_fields)],
                          upload: Annotated[UploadFile, FastAPIFile(...)], admin: Annotated[User, Depends(require_admin)],
                          db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    require_case_access(db, case_id, admin, "EDIT")
    if db.scalar(select(EvidenceMaterial.id).where(EvidenceMaterial.case_id == case_id, EvidenceMaterial.material_code == fields.material_code)):
        raise HTTPException(409, "The material code already exists in this case")
    initial_object = None
    if fields.initial_object_id:
        initial_object = db.get(SceneObject, fields.initial_object_id)
        if initial_object is None: raise HTTPException(404, "Initial scene object not found")
        if initial_object.case_id != case_id: raise HTTPException(422, "The initial scene object belongs to another case")
        if initial_object.status != "ACTIVE": raise HTTPException(409, "Archived scene objects cannot receive new materials")
    original_name, suffix = safe_original_name(upload.filename)
    material_id = str(uuid4())
    storage_key = f"cases/{case_id}/materials/{material_id}/content{suffix}"
    destination = controlled_path(settings.storage_root, storage_key, create_parent=True)
    size, checksum = await stream_upload(upload, destination, settings.evidence_max_upload_size_bytes)
    try:
        content_type = validate_file(destination, suffix)
    except Exception:
        cleanup_file(destination); raise
    material = EvidenceMaterial(id=material_id, case_id=case_id, material_code=fields.material_code,
                                title=fields.title, category=fields.category, description=fields.description,
                                source=fields.source, material_date=fields.material_date, original_name=original_name,
                                storage_key=storage_key, content_type=content_type, size_bytes=size,
                                checksum_sha256=checksum, uploaded_by_id=admin.id)
    db.add(material)
    link = None
    try:
        db.flush()
        if initial_object is not None:
            link = ObjectMaterialLink(object_id=initial_object.id, material_id=material.id,
                                      relation_note=fields.relation_note, created_by_id=admin.id)
            db.add(link); db.flush()
            _audit(db, "OBJECT_MATERIAL_LINK_CREATED", admin, material,
                   {"linkId": link.id, "objectId": initial_object.id})
        _audit(db, "MATERIAL_UPLOADED", admin, material, {"sizeBytes": size})
        db.commit(); db.refresh(material)
        if link is not None: db.refresh(link)
    except IntegrityError as exc:
        db.rollback(); cleanup_file(destination)
        raise HTTPException(409, "The material code or initial object link already exists") from exc
    except Exception:
        db.rollback(); cleanup_file(destination); raise
    initial = _object_link(link, material) if link is not None else None
    return APIResponse(data=UploadResult(material=_material(db, material), initial_link=initial), request_id=request_id)


@router.get("/materials/{material_id}", response_model=APIResponse[MaterialData])
def get_material(material_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                 request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(EvidenceMaterial, material_id)
    if item is None: raise HTTPException(404, "Material not found")
    require_case_access(db, item.case_id, admin)
    return APIResponse(data=_material(db, item), request_id=request_id)


@router.put("/materials/{material_id}", response_model=APIResponse[MaterialData])
def update_material(material_id: str, payload: MaterialUpdate, admin: Annotated[User, Depends(require_admin)],
                    db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(EvidenceMaterial, material_id)
    if item is None: raise HTTPException(404, "Material not found")
    require_case_access(db, item.case_id, admin, "EDIT"); _active(item)
    item.title, item.category, item.description = payload.title, payload.category, payload.description
    item.source, item.material_date = payload.source, payload.material_date
    _audit(db, "MATERIAL_UPDATED", admin, item, {})
    db.commit(); db.refresh(item)
    return APIResponse(data=_material(db, item), request_id=request_id)


@router.post("/materials/{material_id}/archive", response_model=APIResponse[MaterialData])
def archive_material(material_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                     request_id: Annotated[str, Depends(get_request_id)]):
    item = db.get(EvidenceMaterial, material_id)
    if item is None: raise HTTPException(404, "Material not found")
    require_case_access(db, item.case_id, admin, "EDIT"); _active(item)
    item.status = "ARCHIVED"
    _audit(db, "MATERIAL_ARCHIVED", admin, item, {})
    db.commit(); db.refresh(item)
    return APIResponse(data=_material(db, item), request_id=request_id)


@router.get("/materials/{material_id}/content")
def material_content(material_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    item = db.get(EvidenceMaterial, material_id)
    if item is None: raise HTTPException(404, "Material not found")
    require_case_access(db, item.case_id, admin)
    path = controlled_path(settings.storage_root, item.storage_key)
    _audit(db, "MATERIAL_CONTENT_ACCESSED", admin, item, {"sizeBytes": item.size_bytes})
    db.commit()
    disposition = "inline" if item.content_type in {"application/pdf", "image/jpeg", "image/png"} else "attachment"
    return FileResponse(path, media_type=item.content_type, filename=item.original_name,
                        content_disposition_type=disposition,
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.get("/materials/{material_id}/objects", response_model=APIResponse[MaterialObjectListData])
def material_objects(material_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                     request_id: Annotated[str, Depends(get_request_id)], offset: int = Query(default=0, ge=0),
                     limit: int = Query(default=50, ge=1, le=200)):
    material = db.get(EvidenceMaterial, material_id)
    if material is None: raise HTTPException(404, "Material not found")
    require_case_access(db, material.case_id, admin)
    base = select(ObjectMaterialLink, SceneObject).join(SceneObject, SceneObject.id == ObjectMaterialLink.object_id).where(ObjectMaterialLink.material_id == material.id)
    total = db.scalar(select(func.count(ObjectMaterialLink.id)).where(ObjectMaterialLink.material_id == material.id)) or 0
    rows = db.execute(base.order_by(ObjectMaterialLink.created_at).offset(offset).limit(limit)).all()
    return APIResponse(data=MaterialObjectListData(items=[_material_link(link, obj) for link, obj in rows], total=total), request_id=request_id)


@router.get("/scene-objects/{object_id}/materials", response_model=APIResponse[ObjectMaterialListData])
def object_materials(object_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                     request_id: Annotated[str, Depends(get_request_id)], offset: int = Query(default=0, ge=0),
                     limit: int = Query(default=50, ge=1, le=200)):
    obj = db.get(SceneObject, object_id)
    if obj is None: raise HTTPException(404, "Scene object not found")
    require_case_access(db, obj.case_id, admin)
    base = select(ObjectMaterialLink, EvidenceMaterial).join(EvidenceMaterial, EvidenceMaterial.id == ObjectMaterialLink.material_id).where(ObjectMaterialLink.object_id == obj.id)
    total = db.scalar(select(func.count(ObjectMaterialLink.id)).where(ObjectMaterialLink.object_id == obj.id)) or 0
    rows = db.execute(base.order_by(ObjectMaterialLink.created_at).offset(offset).limit(limit)).all()
    return APIResponse(data=ObjectMaterialListData(items=[_object_link(link, material) for link, material in rows], total=total), request_id=request_id)


@router.post("/scene-objects/{object_id}/material-links", response_model=APIResponse[ObjectMaterialLinkData], status_code=status.HTTP_201_CREATED)
def create_material_link(object_id: str, payload: MaterialLinkCreate, admin: Annotated[User, Depends(require_admin)],
                         db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    obj = db.get(SceneObject, object_id)
    if obj is None: raise HTTPException(404, "Scene object not found")
    require_case_access(db, obj.case_id, admin, "EDIT")
    material = db.get(EvidenceMaterial, payload.material_id)
    if material is None: raise HTTPException(404, "Material not found")
    if material.case_id != obj.case_id: raise HTTPException(422, "The material belongs to another case")
    _linkable(material, obj)
    link = ObjectMaterialLink(object_id=obj.id, material_id=material.id, relation_note=payload.relation_note, created_by_id=admin.id)
    db.add(link)
    try:
        db.flush(); _audit(db, "OBJECT_MATERIAL_LINK_CREATED", admin, material, {"linkId": link.id, "objectId": obj.id})
        db.commit(); db.refresh(link)
    except IntegrityError as exc:
        db.rollback(); raise HTTPException(409, "This material is already linked to this object") from exc
    return APIResponse(data=_object_link(link, material), request_id=request_id)


@router.put("/material-links/{link_id}", response_model=APIResponse[ObjectMaterialLinkData])
def update_material_link(link_id: str, payload: MaterialLinkUpdate, admin: Annotated[User, Depends(require_admin)],
                         db: Annotated[Session, Depends(get_db)], request_id: Annotated[str, Depends(get_request_id)]):
    link = db.get(ObjectMaterialLink, link_id)
    if link is None: raise HTTPException(404, "Material link not found")
    obj, material = db.get(SceneObject, link.object_id), db.get(EvidenceMaterial, link.material_id)
    require_case_access(db, material.case_id, admin, "EDIT"); _linkable(material, obj)
    link.relation_note = payload.relation_note
    _audit(db, "OBJECT_MATERIAL_LINK_UPDATED", admin, material, {"linkId": link.id, "objectId": obj.id})
    db.commit(); db.refresh(link)
    return APIResponse(data=_object_link(link, material), request_id=request_id)


@router.delete("/material-links/{link_id}")
def delete_material_link(link_id: str, admin: Annotated[User, Depends(require_admin)], db: Annotated[Session, Depends(get_db)],
                         request_id: Annotated[str, Depends(get_request_id)]):
    link = db.get(ObjectMaterialLink, link_id)
    if link is None: raise HTTPException(404, "Material link not found")
    obj, material = db.get(SceneObject, link.object_id), db.get(EvidenceMaterial, link.material_id)
    require_case_access(db, material.case_id, admin, "EDIT"); _linkable(material, obj)
    _audit(db, "OBJECT_MATERIAL_LINK_DELETED", admin, material, {"linkId": link.id, "objectId": obj.id})
    db.delete(link); db.commit()
    return APIResponse(data={}, request_id=request_id)
