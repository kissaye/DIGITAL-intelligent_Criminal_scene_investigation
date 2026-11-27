"""M11 scene object records, spatial bindings, and case access grants."""
from alembic import op
import sqlalchemy as sa

revision = "202611250015"
down_revision = "202611170014"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "case_access_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("permission", sa.String(10), nullable=False),
        sa.Column("granted_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("case_id", "user_id", name="uq_case_access_grants_case_user"),
    )
    op.create_index("ix_case_access_grants_case_id", "case_access_grants", ["case_id"])
    op.create_index("ix_case_access_grants_user_id", "case_access_grants", ["user_id"])

    op.create_table(
        "scene_objects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("object_code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("object_type", sa.String(20), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("case_id", "object_code", name="uq_scene_objects_case_code"),
    )
    op.create_index("ix_scene_objects_case_id", "scene_objects", ["case_id"])
    op.create_index("ix_scene_objects_object_type", "scene_objects", ["object_type"])
    op.create_index("ix_scene_objects_status", "scene_objects", ["status"])

    op.create_table(
        "object_spatial_bindings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("object_id", sa.String(36), sa.ForeignKey("scene_objects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("case_version_id", sa.String(36), sa.ForeignKey("case_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("geometry", sa.JSON(), nullable=False),
        sa.Column("viewer_state", sa.JSON()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("object_id", "case_version_id", name="uq_object_bindings_object_version"),
    )
    op.create_index("ix_object_spatial_bindings_object_id", "object_spatial_bindings", ["object_id"])
    op.create_index("ix_object_spatial_bindings_case_version_id", "object_spatial_bindings", ["case_version_id"])


def downgrade():
    op.drop_index("ix_object_spatial_bindings_case_version_id", table_name="object_spatial_bindings")
    op.drop_index("ix_object_spatial_bindings_object_id", table_name="object_spatial_bindings")
    op.drop_table("object_spatial_bindings")
    op.drop_index("ix_scene_objects_status", table_name="scene_objects")
    op.drop_index("ix_scene_objects_object_type", table_name="scene_objects")
    op.drop_index("ix_scene_objects_case_id", table_name="scene_objects")
    op.drop_table("scene_objects")
    op.drop_index("ix_case_access_grants_user_id", table_name="case_access_grants")
    op.drop_index("ix_case_access_grants_case_id", table_name="case_access_grants")
    op.drop_table("case_access_grants")
