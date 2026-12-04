"""Typed object profiles and searchable organization tags."""
from alembic import op
import sqlalchemy as sa

revision = "202612040018"
down_revision = "202612040017"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("scene_objects") as batch:
        batch.add_column(sa.Column("profile", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.create_table("scene_object_tags",
        sa.Column("object_id", sa.String(36), sa.ForeignKey("scene_objects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("tag", sa.String(32), primary_key=True))
    op.create_index("ix_scene_object_tags_tag", "scene_object_tags", ["tag"])


def downgrade():
    op.drop_table("scene_object_tags")
    with op.batch_alter_table("scene_objects") as batch:
        batch.drop_column("profile")
