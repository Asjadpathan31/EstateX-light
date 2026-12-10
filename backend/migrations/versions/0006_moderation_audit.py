"""Record admin moderation actions."""
from alembic import op
import sqlalchemy as sa

revision = "0006_moderation_audit"
down_revision = "0005_property_reports"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "moderation_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("entity_type", sa.String(length=30), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("before_data", sa.Text(), nullable=True),
        sa.Column("after_data", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_moderation_audit_logs_actor_id", "moderation_audit_logs", ["actor_id"])
    op.create_index("ix_moderation_audit_logs_entity_id", "moderation_audit_logs", ["entity_id"])
    op.create_index("ix_moderation_audit_logs_created_at", "moderation_audit_logs", ["created_at"])


def downgrade():
    op.drop_index("ix_moderation_audit_logs_created_at", table_name="moderation_audit_logs")
    op.drop_index("ix_moderation_audit_logs_entity_id", table_name="moderation_audit_logs")
    op.drop_index("ix_moderation_audit_logs_actor_id", table_name="moderation_audit_logs")
    op.drop_table("moderation_audit_logs")
