from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.scene_object import CurrentAccessData, ObjectSummary
from app.schemas.evidence import MaterialSummary

RelationType = Literal["ASSOCIATED", "OWNERSHIP", "CONTAINS", "CONTACT", "OTHER"]


class RelationFields(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, str_strip_whitespace=True)
    relation_type: RelationType = Field(alias="relationType")
    description: str = Field(default="", max_length=2000)
    material_ids: list[str] = Field(default_factory=list, alias="materialIds", max_length=50)


class RelationCreate(RelationFields):
    source_object_id: str = Field(alias="sourceObjectId", min_length=1, max_length=36)
    target_object_id: str = Field(alias="targetObjectId", min_length=1, max_length=36)


class RelationData(BaseModel):
    id: str
    case_id: str = Field(serialization_alias="caseId")
    source: ObjectSummary
    target: ObjectSummary
    relation_type: str = Field(serialization_alias="relationType")
    description: str
    materials: list[MaterialSummary]
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")


class RelationPage(BaseModel):
    items: list[RelationData]
    total: int
    access: CurrentAccessData
