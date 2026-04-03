"""add area hourly scores table

Revision ID: 20260401_01
Revises: 20260329_01
Create Date: 2026-04-01 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "20260401_01"
down_revision = "20260329_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "area_hourly_scores",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("dow", sa.Integer(), nullable=False),
        sa.Column("hour", sa.Integer(), nullable=False),
        sa.Column("crowd_score", sa.Integer(), nullable=False),
        sa.Column("noise_score", sa.Integer(), nullable=False),
        sa.Column("crowd_confidence", sa.Float(), nullable=False),
        sa.Column("noise_confidence", sa.Float(), nullable=False),
        sa.Column("source_mix", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_area_hourly_scores_id", "area_hourly_scores", ["id"], unique=False)
    op.create_index(
        "idx_area_hourly_scores_lat_lng", "area_hourly_scores", ["latitude", "longitude"], unique=False
    )
    op.create_index("idx_area_hourly_scores_dow_hour", "area_hourly_scores", ["dow", "hour"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_area_hourly_scores_dow_hour", table_name="area_hourly_scores")
    op.drop_index("idx_area_hourly_scores_lat_lng", table_name="area_hourly_scores")
    op.drop_index("ix_area_hourly_scores_id", table_name="area_hourly_scores")
    op.drop_table("area_hourly_scores")
