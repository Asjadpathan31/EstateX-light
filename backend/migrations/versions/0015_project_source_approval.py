"""Add explicit admin approval workflow for AIZAD project data sources."""
from alembic import op
import sqlalchemy as sa

revision = "0015_project_source_approval"
down_revision = "0014_pune_project_directory"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # SQLite cannot add a REFERENCES column with ALTER TABLE reliably.
        # Batch mode rebuilds the table and preserves the foreign-key constraint.
        with op.batch_alter_table("project_data_sources") as batch_op:
            batch_op.add_column(sa.Column(
                "approval_status", sa.String(20), nullable=False, server_default="pending"
            ))
            batch_op.add_column(sa.Column("reviewed_by", sa.Integer(), nullable=True))
            batch_op.add_column(sa.Column("reviewed_at", sa.DateTime(), nullable=True))
            batch_op.add_column(sa.Column("review_note", sa.String(500), nullable=True))
            batch_op.create_foreign_key(
                "fk_project_data_sources_reviewed_by_users",
                "users",
                ["reviewed_by"],
                ["id"],
                ondelete="SET NULL",
            )
    else:
        op.add_column("project_data_sources", sa.Column(
            "approval_status", sa.String(20), nullable=False, server_default="pending"
        ))
        op.add_column("project_data_sources", sa.Column("reviewed_by", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_project_data_sources_reviewed_by_users",
            "project_data_sources",
            "users",
            ["reviewed_by"],
            ["id"],
            ondelete="SET NULL",
        )
        op.add_column("project_data_sources", sa.Column("reviewed_at", sa.DateTime(), nullable=True))
        op.add_column("project_data_sources", sa.Column("review_note", sa.String(500), nullable=True))


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("project_data_sources") as batch_op:
            batch_op.drop_constraint("fk_project_data_sources_reviewed_by_users", type_="foreignkey")
            batch_op.drop_column("review_note")
            batch_op.drop_column("reviewed_at")
            batch_op.drop_column("reviewed_by")
            batch_op.drop_column("approval_status")
    else:
        op.drop_constraint(
            "fk_project_data_sources_reviewed_by_users",
            "project_data_sources",
            type_="foreignkey",
        )
        op.drop_column("project_data_sources", "review_note")
        op.drop_column("project_data_sources", "reviewed_at")
        op.drop_column("project_data_sources", "reviewed_by")
        op.drop_column("project_data_sources", "approval_status")
