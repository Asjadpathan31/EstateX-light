"""Add AIZAD's sourced development-project directory."""
from alembic import op
import sqlalchemy as sa

revision = "0014_pune_project_directory"
down_revision = "0013_avatar_image_assets"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "project_data_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("base_url", sa.String(2048)),
        sa.Column("terms_reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "development_projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("project_data_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("external_id", sa.String(160), nullable=False),
        sa.Column("name", sa.String(220), nullable=False),
        sa.Column("developer_name", sa.String(220)),
        sa.Column("rera_number", sa.String(100)),
        sa.Column("rera_status", sa.String(30), nullable=False, server_default="unknown"),
        sa.Column("project_status", sa.String(30), nullable=False, server_default="unknown"),
        sa.Column("locality", sa.String(160), nullable=False),
        sa.Column("city", sa.String(100), nullable=False, server_default="Pune"),
        sa.Column("region", sa.String(80), nullable=False, server_default="Pune Metro"),
        sa.Column("address", sa.String(500)),
        sa.Column("property_types", sa.String(300)),
        sa.Column("possession_date", sa.Date()),
        sa.Column("description", sa.Text()),
        sa.Column("source_url", sa.String(2048), nullable=False),
        sa.Column("source_checked_at", sa.DateTime(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("source_id", "external_id", name="uq_development_project_source_external"),
    )
    op.create_index("ix_development_projects_locality_status", "development_projects", ["locality", "project_status"])
    op.create_index("ix_development_projects_rera", "development_projects", ["rera_number"])
    op.create_table(
        "project_offers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("development_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("offer_type", sa.String(20), nullable=False),
        sa.Column("configuration", sa.String(80), nullable=False, server_default="unspecified"),
        sa.Column("area_sqft", sa.Integer()),
        sa.Column("price_min", sa.BigInteger()),
        sa.Column("price_max", sa.BigInteger()),
        sa.Column("monthly_rent", sa.Integer()),
        sa.Column("deposit", sa.Integer()),
        sa.Column("availability_status", sa.String(24), nullable=False, server_default="unknown"),
        sa.Column("availability_note", sa.String(500)),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("project_data_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_url", sa.String(2048), nullable=False),
        sa.Column("source_checked_at", sa.DateTime(), nullable=False),
        sa.Column("availability_checked_at", sa.DateTime()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("project_id", "source_id", "offer_type", "configuration", name="uq_project_offer_source_config"),
    )
    op.create_index("ix_project_offers_type_availability", "project_offers", ["offer_type", "availability_status"])
    op.create_index("ix_project_offers_project_active", "project_offers", ["project_id", "active"])
    op.create_table(
        "project_ingestion_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("project_data_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("rows_seen", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("projects_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("projects_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("offers_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("offers_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors_json", sa.Text()),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime()),
    )


def downgrade():
    op.drop_table("project_ingestion_runs")
    op.drop_index("ix_project_offers_project_active", table_name="project_offers")
    op.drop_index("ix_project_offers_type_availability", table_name="project_offers")
    op.drop_table("project_offers")
    op.drop_index("ix_development_projects_rera", table_name="development_projects")
    op.drop_index("ix_development_projects_locality_status", table_name="development_projects")
    op.drop_table("development_projects")
    op.drop_table("project_data_sources")
