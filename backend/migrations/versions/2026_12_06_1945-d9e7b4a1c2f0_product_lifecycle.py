"""Add product moderation lifecycle and status history

Revision ID: d9e7b4a1c2f0
Revises: 593e34e11c1e
Create Date: 2026-12-06 19:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d9e7b4a1c2f0"
down_revision: str | Sequence[str] | None = "593e34e11c1e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("products", sa.Column("moderation_id", sa.Uuid(), nullable=True))
    # Preserve pre-existing cards that were already awaiting moderation when this migration is deployed.
    op.execute(
        "UPDATE products SET moderation_id = gen_random_uuid() WHERE status = 'on_moderation' AND moderation_id IS NULL"
    )
    op.create_check_constraint(
        "ck_products_status", "products", "status IN ('draft', 'on_moderation', 'published', 'rejected')"
    )
    op.create_check_constraint(
        "ck_products_moderation_id",
        "products",
        "(status = 'on_moderation') = (moderation_id IS NOT NULL)",
    )
    op.create_table(
        "product_status_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("clock_timestamp()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_product_status_history_product_created",
        "product_status_history",
        ["product_id", "created_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_product_status_history_product_created", table_name="product_status_history")
    op.drop_table("product_status_history")
    op.drop_constraint("ck_products_moderation_id", "products", type_="check")
    op.drop_constraint("ck_products_status", "products", type_="check")
    op.drop_column("products", "moderation_id")
