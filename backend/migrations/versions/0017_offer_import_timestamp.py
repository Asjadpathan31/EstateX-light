"""Rename offer source timestamp to clarify it records ingestion time."""
from alembic import op

revision = "0017_offer_import_timestamp"
down_revision = "0016_project_source_freshness"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "project_offers", "source_checked_at", new_column_name="source_imported_at"
    )


def downgrade():
    op.alter_column(
        "project_offers", "source_imported_at", new_column_name="source_checked_at"
    )
