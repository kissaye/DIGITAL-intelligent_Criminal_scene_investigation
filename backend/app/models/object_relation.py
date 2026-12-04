from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.case import new_uuid


class ObjectRelation(Base):
    __tablename__ = "object_relations"
    __table_args__ = (
        UniqueConstraint("source_object_id", "target_object_id", "relation_type", name="uq_object_relation_direction_type"),
        CheckConstraint("source_object_id <> target_object_id", name="ck_object_relation_distinct"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    source_object_id: Mapped[str] = mapped_column(ForeignKey("scene_objects.id", ondelete="CASCADE"), index=True)
    target_object_id: Mapped[str] = mapped_column(ForeignKey("scene_objects.id", ondelete="CASCADE"), index=True)
    relation_type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text(), default="", server_default="")
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RelationMaterial(Base):
    __tablename__ = "object_relation_materials"
    relation_id: Mapped[str] = mapped_column(ForeignKey("object_relations.id", ondelete="CASCADE"), primary_key=True)
    material_id: Mapped[str] = mapped_column(ForeignKey("evidence_materials.id", ondelete="RESTRICT"), primary_key=True, index=True)
