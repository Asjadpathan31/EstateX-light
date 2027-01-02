"""Add unique per-claim lease tokens to partner notification events."""
from alembic import op
import sqlalchemy as sa

revision = "0021_partner_notification_lease_token"
down_revision = "0020_partner_notification_outbox"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "partner_notification_outbox",
        sa.Column("lease_token", sa.String(length=64), nullable=True),
    )
    op.create_unique_constraint(
        "uq_partner_notification_lease_token",
        "partner_notification_outbox",
        ["lease_token"],
    )


def downgrade():
    op.drop_constraint(
        "uq_partner_notification_lease_token",
        "partner_notification_outbox",
        type_="unique",
    )
    op.drop_column("partner_notification_outbox", "lease_token")
