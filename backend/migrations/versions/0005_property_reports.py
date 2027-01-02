"""Add property reports for moderation workflow."""
from alembic import op
import sqlalchemy as sa

revision = "0005_property_reports"
down_revision = "0004_revoked_tokens"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "property_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reason", sa.String(length=40), nullable=False),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("reporter_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("property_id", sa.Integer(), sa.ForeignKey("properties.id"), nullable=False),
        sa.UniqueConstraint("reporter_id", "property_id", name="uq_property_reporter_property"),
    )
    op.create_index("ix_property_reports_status", "property_reports", ["status"])
    op.create_index("ix_property_reports_reporter_id", "property_reports", ["reporter_id"])
    op.create_index("ix_property_reports_property_id", "property_reports", ["property_id"])


def downgrade():
    op.drop_index("ix_property_reports_property_id", table_name="property_reports")
    op.drop_index("ix_property_reports_reporter_id", table_name="property_reports")
    op.drop_index("ix_property_reports_status", table_name="property_reports")
    op.drop_table("property_reports")
