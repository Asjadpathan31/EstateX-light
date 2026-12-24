"""Make project source-check timestamps evidence-based."""
from alembic import op
import sqlalchemy as sa

revision = "0016_project_source_freshness"
down_revision = "0015_project_source_approval"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # SQLite needs a table rebuild to change a column's nullability.
        with op.batch_alter_table("development_projects") as batch_op:
            batch_op.alter_column(
                "source_checked_at",
                existing_type=sa.DateTime(),
                nullable=True,
            )
    else:
        op.alter_column(
            "development_projects",
            "source_checked_at",
            existing_type=sa.DateTime(),
            nullable=True,
        )


def downgrade():
    bind = op.get_bind()
    has_unverified_projects = bind.execute(
        sa.text(
            "SELECT 1 FROM development_projects "
            "WHERE source_checked_at IS NULL LIMIT 1"
        )
    ).first()
    if has_unverified_projects:
        raise RuntimeError(
            "Cannot downgrade project source freshness while unverified projects "
            "exist: assigning the current time would fabricate source-check evidence."
        )
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("development_projects") as batch_op:
            batch_op.alter_column(
                "source_checked_at",
                existing_type=sa.DateTime(),
                nullable=False,
            )
    else:
        op.alter_column(
            "development_projects",
            "source_checked_at",
            existing_type=sa.DateTime(),
            nullable=False,
        )
