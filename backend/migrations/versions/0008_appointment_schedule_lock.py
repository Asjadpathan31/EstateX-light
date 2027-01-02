"""Add per-seller appointment serialization version."""
from alembic import op
import sqlalchemy as sa

revision = "0008_appointment_schedule_lock"
down_revision = "0007_property_appointments"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "appointment_lock_version",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )


def downgrade():
    op.drop_column("users", "appointment_lock_version")
