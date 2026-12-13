"""Add product owner

Revision ID: 593e34e11c1e
Revises: 80dc04b50a8f
Create Date: 2026-12-04 10:38:59.114891
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "593e34e11c1e"
down_revision: str | Sequence[str] | None = "80dc04b50a8f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("products", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_products_owner_id"), "products", ["owner_id"], unique=False)
    op.create_foreign_key("fk_products_owner_id_users", "products", "users", ["owner_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("fk_products_owner_id_users", "products", type_="foreignkey")
    op.drop_index(op.f("ix_products_owner_id"), table_name="products")
    op.drop_column("products", "owner_id")
