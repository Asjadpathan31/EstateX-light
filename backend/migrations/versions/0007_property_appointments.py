"""Add property visit appointment workflow."""
from alembic import op
import sqlalchemy as sa

revision = "0007_property_appointments"
down_revision = "0006_moderation_audit"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "property_appointments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scheduled_at", sa.DateTime(), nullable=False),
        sa.Column("proposed_at", sa.DateTime(), nullable=True),
        sa.Column("note", sa.String(length=1000), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="requested"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("buyer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("seller_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("property_id", sa.Integer(), sa.ForeignKey("properties.id"), nullable=False),
    )
    op.create_index("ix_property_appointments_scheduled_at", "property_appointments", ["scheduled_at"])
    op.create_index("ix_property_appointments_status", "property_appointments", ["status"])
    op.create_index("ix_property_appointments_buyer_id", "property_appointments", ["buyer_id"])
    op.create_index("ix_property_appointments_seller_id", "property_appointments", ["seller_id"])
    op.create_index("ix_property_appointments_property_id", "property_appointments", ["property_id"])


def downgrade():
    op.drop_index("ix_property_appointments_property_id", table_name="property_appointments")
    op.drop_index("ix_property_appointments_seller_id", table_name="property_appointments")
    op.drop_index("ix_property_appointments_buyer_id", table_name="property_appointments")
    op.drop_index("ix_property_appointments_status", table_name="property_appointments")
    op.drop_index("ix_property_appointments_scheduled_at", table_name="property_appointments")
    op.drop_table("property_appointments")
