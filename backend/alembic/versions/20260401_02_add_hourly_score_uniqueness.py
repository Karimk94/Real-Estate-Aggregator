"""add uniqueness for hourly score buckets

Revision ID: 20260401_02
Revises: 20260401_01
Create Date: 2026-04-01 00:30:00.000000
"""

from alembic import op


# revision identifiers, used by Alembic.
revision = "20260401_02"
down_revision = "20260401_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_area_hourly_scores_key",
        "area_hourly_scores",
        ["latitude", "longitude", "dow", "hour"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_area_hourly_scores_key", "area_hourly_scores", type_="unique")
