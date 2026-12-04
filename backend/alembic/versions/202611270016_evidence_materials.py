"""M12 controlled evidence materials and object links."""
from alembic import op
import sqlalchemy as sa

revision = "202611270016"
down_revision = "202611250015"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evidence_materials",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("material_code", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("source", sa.Text()),
        sa.Column("material_date", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(512), nullable=False, unique=True),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("checksum_sha256", sa.String(64), nullable=False),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("case_id", "material_code", name="uq_evidence_materials_case_code"),
    )
    op.create_index("ix_evidence_materials_case_id", "evidence_materials", ["case_id"])
    op.create_index("ix_evidence_materials_category", "evidence_materials", ["category"])
    op.create_index("ix_evidence_materials_status", "evidence_materials", ["status"])
    op.create_index("ix_evidence_materials_checksum_sha256", "evidence_materials", ["checksum_sha256"])
    op.create_table(
        "object_material_links",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("object_id", sa.String(36), sa.ForeignKey("scene_objects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("material_id", sa.String(36), sa.ForeignKey("evidence_materials.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_note", sa.Text()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("object_id", "material_id", name="uq_object_material_links_object_material"),
    )
    op.create_index("ix_object_material_links_object_id", "object_material_links", ["object_id"])
    op.create_index("ix_object_material_links_material_id", "object_material_links", ["material_id"])


def downgrade():
    op.drop_index("ix_object_material_links_material_id", table_name="object_material_links")
    op.drop_index("ix_object_material_links_object_id", table_name="object_material_links")
    op.drop_table("object_material_links")
    op.drop_index("ix_evidence_materials_checksum_sha256", table_name="evidence_materials")
    op.drop_index("ix_evidence_materials_status", table_name="evidence_materials")
    op.drop_index("ix_evidence_materials_category", table_name="evidence_materials")
    op.drop_index("ix_evidence_materials_case_id", table_name="evidence_materials")
    op.drop_table("evidence_materials")
