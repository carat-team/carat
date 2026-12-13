"""Store product check history

Revision ID: a0b8e5dac001
Revises: a82f5d9e609e
Create Date: 2026-11-30 21:15:27.084886
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a0b8e5dac001"
down_revision: str | Sequence[str] | None = "a82f5d9e609e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "product_check_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("product_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("results", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_product_check_runs_product_id_checked_at_id",
        "product_check_runs",
        ["product_id", "checked_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_product_check_runs_product_id_checked_at_id", table_name="product_check_runs")
    op.drop_table("product_check_runs")
