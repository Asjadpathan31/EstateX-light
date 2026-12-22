"""Create AIZAD Pune real-estate intelligence records."""
from alembic import op
import sqlalchemy as sa

revision = "0014_pune_market_intelligence"
down_revision = "0013_avatar_image_assets"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "real_estate_projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_key", sa.String(80), nullable=False),
        sa.Column("external_id", sa.String(120), nullable=False),
        sa.Column("name", sa.String(220), nullable=False),
        sa.Column("developer", sa.String(180)),
        sa.Column("rera_number", sa.String(80)),
        sa.Column("city", sa.String(100), nullable=False, server_default="Pune"),
        sa.Column("locality", sa.String(140), nullable=False),
        sa.Column("project_status", sa.String(30), nullable=False, server_default="unknown"),
        sa.Column("listing_type", sa.String(20), nullable=False, server_default="project"),
        sa.Column("availability_status", sa.String(30), nullable=False, server_default="unverified"),
        sa.Column("property_types", sa.String(180)),
        sa.Column("configurations", sa.String(180)),
        sa.Column("price_min", sa.Numeric(14, 2)),
        sa.Column("price_max", sa.Numeric(14, 2)),
        sa.Column("monthly_rent_min", sa.Numeric(12, 2)),
        sa.Column("monthly_rent_max", sa.Numeric(12, 2)),
        sa.Column("possession_date", sa.Date()),
        sa.Column("registered_on", sa.Date()),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("source_checked_at", sa.DateTime(), nullable=False),
        sa.Column("verification_status", sa.String(30), nullable=False, server_default="source_listed"),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_key", "external_id", name="uq_project_source_external"),
    )
    op.create_index("ix_real_estate_projects_rera_number", "real_estate_projects", ["rera_number"])
    op.create_index("ix_projects_city_locality", "real_estate_projects", ["city", "locality"])
    op.create_index("ix_projects_availability", "real_estate_projects", ["availability_status", "listing_type"])


def downgrade():
    op.drop_index("ix_projects_availability", table_name="real_estate_projects")
    op.drop_index("ix_projects_city_locality", table_name="real_estate_projects")
    op.drop_index("ix_real_estate_projects_rera_number", table_name="real_estate_projects")
    op.drop_table("real_estate_projects")
