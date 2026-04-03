"""add hidden cost amenity flags to property listings

Revision ID: 20260329_01
Revises: 
Create Date: 2026-03-29 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260329_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "property_listings",
        sa.Column("chiller_free", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "property_listings",
        sa.Column("appliances_included", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "property_listings",
        sa.Column("bills_included", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("property_listings", "chiller_free", server_default=None)
    op.alter_column("property_listings", "appliances_included", server_default=None)
    op.alter_column("property_listings", "bills_included", server_default=None)


def downgrade() -> None:
    op.drop_column("property_listings", "bills_included")
    op.drop_column("property_listings", "appliances_included")
    op.drop_column("property_listings", "chiller_free")
