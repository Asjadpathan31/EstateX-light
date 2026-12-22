"""Make project source-check timestamps evidence-based."""
from alembic import op
import sqlalchemy as sa

revision = "0016_project_source_freshness"
down_revision = "0015_project_source_approval"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "development_projects",
        "source_checked_at",
        existing_type=sa.DateTime(),
        nullable=True,
    )


def downgrade():
    op.execute(
        "UPDATE development_projects SET source_checked_at = CURRENT_TIMESTAMP "
        "WHERE source_checked_at IS NULL"
    )
    op.alter_column(
        "development_projects",
        "source_checked_at",
        existing_type=sa.DateTime(),
        nullable=False,
    )
