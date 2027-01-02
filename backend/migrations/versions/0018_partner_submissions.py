"""Create private AIZAD partner project submissions."""
from alembic import op
import sqlalchemy as sa

revision = "0018_partner_submissions"
down_revision = "0017_offer_import_timestamp"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "project_partner_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("contact_name", sa.String(length=160), nullable=False),
        sa.Column("organisation", sa.String(length=180), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("project_name", sa.String(length=220), nullable=False),
        sa.Column("locality", sa.String(length=160), nullable=False),
        sa.Column("rera_number", sa.String(length=100), nullable=True),
        sa.Column("project_url", sa.String(length=2048), nullable=True),
        sa.Column("message", sa.String(length=2000), nullable=True),
        sa.Column("confirms_authority", sa.Boolean(), nullable=False),
        sa.Column("confirms_data_rights", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("review_note", sa.String(length=500), nullable=True),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_project_partner_submissions_email", "project_partner_submissions", ["email"])
    op.create_index("ix_project_partner_submissions_status", "project_partner_submissions", ["status"])


def downgrade():
    op.drop_index("ix_project_partner_submissions_status", table_name="project_partner_submissions")
    op.drop_index("ix_project_partner_submissions_email", table_name="project_partner_submissions")
    op.drop_table("project_partner_submissions")
