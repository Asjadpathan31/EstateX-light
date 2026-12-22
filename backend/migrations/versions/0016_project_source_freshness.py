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
    op.execute(
        "UPDATE development_projects SET source_checked_at = CURRENT_TIMESTAMP "
        "WHERE source_checked_at IS NULL"
    )
    bind = op.get_bind()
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
