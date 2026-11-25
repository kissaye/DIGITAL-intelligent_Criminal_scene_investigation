"""Create durable M10.1 Open3D plane-analysis tables."""
from alembic import op
import sqlalchemy as sa

revision = "202611170014"
down_revision = "202611120013"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "plane_analysis_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_version_id", sa.String(36), sa.ForeignKey("case_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("algorithm_version", sa.String(80), nullable=False),
        sa.Column("input_point_count", sa.BigInteger()),
        sa.Column("analysis_point_count", sa.BigInteger()),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_plane_analysis_jobs_version", "plane_analysis_jobs", ["case_version_id"])
    op.create_index("ix_plane_analysis_jobs_requester", "plane_analysis_jobs", ["requested_by_id"])
    op.create_index("ix_plane_analysis_jobs_status", "plane_analysis_jobs", ["status"])
    op.create_table(
        "plane_analysis_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("plane_analysis_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("equation", sa.JSON(), nullable=False),
        sa.Column("inlier_count", sa.BigInteger(), nullable=False),
        sa.Column("inlier_ratio", sa.Float(), nullable=False),
        sa.Column("boundary_polygon", sa.JSON(), nullable=False),
        sa.Column("bounds", sa.JSON(), nullable=False),
        sa.UniqueConstraint("job_id", "sequence", name="uq_plane_analysis_results_job_sequence"),
    )
    op.create_index("ix_plane_analysis_results_job", "plane_analysis_results", ["job_id"])


def downgrade():
    op.drop_index("ix_plane_analysis_results_job", table_name="plane_analysis_results")
    op.drop_table("plane_analysis_results")
    op.drop_index("ix_plane_analysis_jobs_status", table_name="plane_analysis_jobs")
    op.drop_index("ix_plane_analysis_jobs_requester", table_name="plane_analysis_jobs")
    op.drop_index("ix_plane_analysis_jobs_version", table_name="plane_analysis_jobs")
    op.drop_table("plane_analysis_jobs")
