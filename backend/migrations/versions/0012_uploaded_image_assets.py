"""Track owner-bound Cloudinary uploads and property associations."""
from alembic import op
import sqlalchemy as sa

revision = "0012_uploaded_image_assets"
down_revision = "0011_revoked_token_cleanup_index"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "uploaded_image_assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("property_id", sa.Integer(), sa.ForeignKey("properties.id", ondelete="SET NULL"), nullable=True),
        sa.Column("public_id", sa.String(length=255), nullable=False),
        sa.Column("secure_url", sa.String(length=2048), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("attached_at", sa.DateTime(), nullable=True),
        sa.Column("cleanup_after", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("public_id", name="uq_uploaded_image_assets_public_id"),
    )
    op.create_index("ix_uploaded_image_assets_owner_id", "uploaded_image_assets", ["owner_id"])
    op.create_index("ix_uploaded_image_assets_property_id", "uploaded_image_assets", ["property_id"])
    op.create_index("ix_uploaded_image_assets_status", "uploaded_image_assets", ["status"])
    op.create_index("ix_uploaded_image_assets_cleanup_after", "uploaded_image_assets", ["cleanup_after"])


def downgrade():
    op.drop_index("ix_uploaded_image_assets_cleanup_after", table_name="uploaded_image_assets")
    op.drop_index("ix_uploaded_image_assets_status", table_name="uploaded_image_assets")
    op.drop_index("ix_uploaded_image_assets_property_id", table_name="uploaded_image_assets")
    op.drop_index("ix_uploaded_image_assets_owner_id", table_name="uploaded_image_assets")
    op.drop_table("uploaded_image_assets")
