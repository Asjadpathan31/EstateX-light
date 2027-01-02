"""Track delivery state for AIZAD partner submission alerts."""
from alembic import op
import sqlalchemy as sa

revision = "0019_partner_notification_status"
down_revision = "0018_partner_submissions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "project_partner_submissions",
        sa.Column("notification_status", sa.String(length=20), server_default="pending", nullable=False),
    )
    op.add_column(
        "project_partner_submissions",
        sa.Column("notification_attempted_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "project_partner_submissions",
        sa.Column("notification_error", sa.String(length=300), nullable=True),
    )


def downgrade():
    op.drop_column("project_partner_submissions", "notification_error")
    op.drop_column("project_partner_submissions", "notification_attempted_at")
    op.drop_column("project_partner_submissions", "notification_status")
