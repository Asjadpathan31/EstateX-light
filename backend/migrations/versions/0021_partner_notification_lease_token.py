"""Add unique per-claim lease tokens to partner notification events."""
from alembic import op
import sqlalchemy as sa

revision = "0021_partner_notification_lease_token"
down_revision = "0020_partner_notification_outbox"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("partner_notification_outbox") as batch_op:
        batch_op.add_column(sa.Column("lease_token", sa.String(length=64), nullable=True))
        batch_op.create_unique_constraint(
            "uq_partner_notification_lease_token", ["lease_token"]
        )


def downgrade():
    with op.batch_alter_table("partner_notification_outbox") as batch_op:
        batch_op.drop_constraint("uq_partner_notification_lease_token", type_="unique")
        batch_op.drop_column("lease_token")
