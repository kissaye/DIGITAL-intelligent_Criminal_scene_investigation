from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.scene_object import CurrentAccessData, ObjectSummary

MaterialCategory = Literal["PHOTO", "REPORT", "IDENTIFICATION", "STATEMENT", "OTHER"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, str_strip_whitespace=True)


class MaterialUploadFields(StrictModel):
    material_code: str = Field(alias="materialCode", min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    category: MaterialCategory
    description: str = Field(default="", max_length=4000)
    source: str = Field(default="", max_length=4000)
    material_date: date | None = Field(default=None, alias="materialDate")
    initial_object_id: str | None = Field(default=None, alias="initialObjectId", max_length=36)
    relation_note: str = Field(default="", alias="relationNote", max_length=2000)

    @field_validator("material_date", "initial_object_id", mode="before")
    @classmethod
    def blank_is_none(cls, value):
        return None if value == "" else value


class MaterialUpdate(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    category: MaterialCategory
    description: str = Field(default="", max_length=4000)
    source: str = Field(default="", max_length=4000)
    material_date: date | None = Field(default=None, alias="materialDate")

    @field_validator("material_date", mode="before")
    @classmethod
    def blank_is_none(cls, value):
        return None if value == "" else value


class MaterialSummary(BaseModel):
    id: str
    material_code: str = Field(serialization_alias="materialCode")
    title: str
    category: str
    status: str
    original_name: str = Field(serialization_alias="originalName")
    content_type: str = Field(serialization_alias="contentType")
    size_bytes: int = Field(serialization_alias="sizeBytes")
    material_date: date | None = Field(serialization_alias="materialDate")


class MaterialData(MaterialSummary):
    case_id: str = Field(serialization_alias="caseId")
    description: str
    source: str
    sha256: str
    object_count: int = Field(serialization_alias="objectCount")
    uploaded_by_id: int = Field(serialization_alias="uploadedById")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")


class MaterialListData(BaseModel):
    items: list[MaterialData]
    total: int
    access: CurrentAccessData


class MaterialLinkCreate(StrictModel):
    material_id: str = Field(alias="materialId", min_length=36, max_length=36)
    relation_note: str = Field(default="", alias="relationNote", max_length=2000)


class MaterialLinkUpdate(StrictModel):
    relation_note: str = Field(default="", alias="relationNote", max_length=2000)


class ObjectMaterialLinkData(BaseModel):
    link_id: str = Field(serialization_alias="linkId")
    relation_note: str = Field(serialization_alias="relationNote")
    linked_at: datetime = Field(serialization_alias="linkedAt")
    material: MaterialSummary


class MaterialObjectLinkData(BaseModel):
    link_id: str = Field(serialization_alias="linkId")
    relation_note: str = Field(serialization_alias="relationNote")
    linked_at: datetime = Field(serialization_alias="linkedAt")
    object: ObjectSummary


class ObjectMaterialListData(BaseModel):
    items: list[ObjectMaterialLinkData]
    total: int


class MaterialObjectListData(BaseModel):
    items: list[MaterialObjectLinkData]
    total: int


class UploadResult(BaseModel):
    material: MaterialData
    initial_link: ObjectMaterialLinkData | None = Field(serialization_alias="initialLink")
