"""Add account-wide JWT invalidation version."""
from alembic import op
import sqlalchemy as sa

revision = "0009_auth_token_version"
down_revision = "0008_appointment_schedule_lock"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column("auth_token_version", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_column("users", "auth_token_version")
