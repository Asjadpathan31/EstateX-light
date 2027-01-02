"""Create buyer-to-seller inquiry records."""
from alembic import op
import sqlalchemy as sa

revision = "0003_inquiries"
down_revision = "0002_unique_user_property"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "inquiries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("buyer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("seller_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("property_id", sa.Integer(), sa.ForeignKey("properties.id"), nullable=False),
    )
    op.create_index("ix_inquiries_buyer_id", "inquiries", ["buyer_id"])
    op.create_index("ix_inquiries_seller_id", "inquiries", ["seller_id"])
    op.create_index("ix_inquiries_property_id", "inquiries", ["property_id"])


def downgrade():
    op.drop_index("ix_inquiries_property_id", table_name="inquiries")
    op.drop_index("ix_inquiries_seller_id", table_name="inquiries")
    op.drop_index("ix_inquiries_buyer_id", table_name="inquiries")
    op.drop_table("inquiries")
