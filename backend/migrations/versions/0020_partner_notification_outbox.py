"""Create durable outbox records for partner submission alerts."""
from alembic import op
import sqlalchemy as sa

revision = "0020_partner_notification_outbox"
down_revision = "0019_partner_notification_status"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "partner_notification_outbox",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey(
            "project_partner_submissions.id", ondelete="RESTRICT"
        ), nullable=False),
        sa.Column("event_type", sa.String(length=60),
                  server_default="partner_submission_received", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("available_at", sa.DateTime(), nullable=False),
        sa.Column("locked_at", sa.DateTime(), nullable=True),
        sa.Column("locked_by", sa.String(length=120), nullable=True),
        sa.Column("last_error", sa.String(length=300), nullable=True),
        sa.Column("provider_message_id", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("submission_id", "event_type",
                            name="uq_partner_notification_submission_event"),
    )
    op.create_index("ix_partner_notification_ready", "partner_notification_outbox",
                    ["status", "available_at", "id"])


def downgrade():
    op.drop_index("ix_partner_notification_ready", table_name="partner_notification_outbox")
    op.drop_table("partner_notification_outbox")
