"""Make unapproved project data sources disabled by default."""

from alembic import op
import sqlalchemy as sa

revision = "0021_project_source_disabled_default"
down_revision = "0020_partner_notification_outbox"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("project_data_sources") as batch_op:
            batch_op.alter_column(
                "enabled",
                existing_type=sa.Boolean(),
                existing_nullable=False,
                server_default=sa.false(),
            )
    else:
        op.alter_column(
            "project_data_sources",
            "enabled",
            existing_type=sa.Boolean(),
            existing_nullable=False,
            server_default=sa.false(),
        )

    # Preserve explicitly approved and enabled sources, but shut off every
    # source that has not completed both independent review gates.
    op.execute(sa.text("""
        UPDATE project_data_sources
        SET enabled = false
        WHERE approval_status <> 'approved' OR terms_reviewed = false
    """))


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("project_data_sources") as batch_op:
            batch_op.alter_column(
                "enabled",
                existing_type=sa.Boolean(),
                existing_nullable=False,
                server_default=sa.true(),
            )
    else:
        op.alter_column(
            "project_data_sources",
            "enabled",
            existing_type=sa.Boolean(),
            existing_nullable=False,
            server_default=sa.true(),
        )
