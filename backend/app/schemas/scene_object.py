import math
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, str_strip_whitespace=True)


class Point3D(StrictModel):
    x: float
    y: float
    z: float

    @field_validator("x", "y", "z", mode="before")
    @classmethod
    def finite_number(cls, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("coordinate must be a finite JSON number")
        return float(value)


class PositiveSize(Point3D):
    @field_validator("x", "y", "z")
    @classmethod
    def valid_size(cls, value):
        if value <= 1e-6 or value > 1_000_000:
            raise ValueError("size must be greater than 1e-6 and no more than 1000000")
        return value


class PointGeometry(StrictModel):
    type: Literal["POINT"]
    position: Point3D


class BoxGeometry(StrictModel):
    type: Literal["BOX"]
    center: Point3D
    size: PositiveSize
    rotation: Point3D


Geometry = Annotated[PointGeometry | BoxGeometry, Field(discriminator="type")]


class CameraSnapshot(StrictModel):
    position: Point3D
    target: Point3D
    up: Point3D


class ViewerState(StrictModel):
    camera: CameraSnapshot


ObjectType = Literal["PERSON", "VEHICLE", "ITEM", "EQUIPMENT", "STRUCTURE", "REGION", "OTHER"]


class ObjectCreate(StrictModel):
    object_code: str = Field(alias="objectCode", min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    object_type: ObjectType = Field(alias="objectType")
    description: str = Field(default="", max_length=4000)


class ObjectUpdate(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    object_type: ObjectType = Field(alias="objectType")
    description: str = Field(default="", max_length=4000)


class BindingCreate(StrictModel):
    case_version_id: str = Field(alias="caseVersionId", min_length=36, max_length=36)
    geometry: Geometry
    viewer_state: ViewerState | None = Field(default=None, alias="viewerState")


class BindingUpdate(StrictModel):
    geometry: Geometry
    viewer_state: ViewerState | None = Field(default=None, alias="viewerState")


class ObjectWithBindingCreate(StrictModel):
    object: ObjectCreate
    binding: BindingCreate


class AccessGrantUpdate(StrictModel):
    permission: Literal["READ", "EDIT"]


class ObjectSummary(BaseModel):
    id: str
    object_code: str = Field(serialization_alias="objectCode")
    name: str
    object_type: str = Field(serialization_alias="objectType")
    status: str


class ObjectData(ObjectSummary):
    case_id: str = Field(serialization_alias="caseId")
    description: str
    binding_count: int = Field(serialization_alias="bindingCount")
    created_by_id: int = Field(serialization_alias="createdById")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")


class CurrentAccessData(BaseModel):
    permission: Literal["OWNER", "EDIT", "READ"]
    can_edit: bool = Field(serialization_alias="canEdit")
    can_manage_access: bool = Field(serialization_alias="canManageAccess")


class ObjectListData(BaseModel):
    items: list[ObjectData]
    total: int
    access: CurrentAccessData


class BindingData(BaseModel):
    id: str
    object_id: str = Field(serialization_alias="objectId")
    case_version_id: str = Field(serialization_alias="caseVersionId")
    geometry: dict
    viewer_state: dict | None = Field(serialization_alias="viewerState")
    object: ObjectSummary
    created_by_id: int = Field(serialization_alias="createdById")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")
