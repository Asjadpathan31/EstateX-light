"""Add explicit admin approval workflow for AIZAD project data sources."""
from alembic import op
import sqlalchemy as sa

revision = "0015_project_source_approval"
down_revision = "0014_pune_project_directory"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("project_data_sources", sa.Column(
        "approval_status", sa.String(20), nullable=False, server_default="pending"
    ))
    op.add_column("project_data_sources", sa.Column(
        "reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    ))
    op.add_column("project_data_sources", sa.Column("reviewed_at", sa.DateTime(), nullable=True))
    op.add_column("project_data_sources", sa.Column("review_note", sa.String(500), nullable=True))


def downgrade():
    op.drop_column("project_data_sources", "review_note")
    op.drop_column("project_data_sources", "reviewed_at")
    op.drop_column("project_data_sources", "reviewed_by")
    op.drop_column("project_data_sources", "approval_status")
