"""Manual directed scene object relationships and supporting materials."""
from alembic import op
import sqlalchemy as sa

revision = "202612040017"
down_revision = "202611270016"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("object_relations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_object_id", sa.String(36), sa.ForeignKey("scene_objects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_object_id", sa.String(36), sa.ForeignKey("scene_objects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(20), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("source_object_id", "target_object_id", "relation_type", name="uq_object_relation_direction_type"),
        sa.CheckConstraint("source_object_id <> target_object_id", name="ck_object_relation_distinct"))
    for column in ("case_id", "source_object_id", "target_object_id"):
        op.create_index(f"ix_object_relations_{column}", "object_relations", [column])
    op.create_table("object_relation_materials",
        sa.Column("relation_id", sa.String(36), sa.ForeignKey("object_relations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("material_id", sa.String(36), sa.ForeignKey("evidence_materials.id", ondelete="RESTRICT"), primary_key=True))
    op.create_index("ix_object_relation_materials_material_id", "object_relation_materials", ["material_id"])


def downgrade():
    op.drop_table("object_relation_materials")
    op.drop_table("object_relations")
