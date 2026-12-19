"""Queue photo deletions after committing metadata changes."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f0dca291c109"
down_revision: str | Sequence[str] | None = "d9e7b4a1c2f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_product_photos_object_key", "product_photos", ["object_key"])
    op.create_table(
        "photo_deletions",
        sa.Column("object_key", sa.String(255), primary_key=True),
        sa.Column("failures", sa.Integer(), server_default="0", nullable=False),
        sa.Column("retry_after", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_photo_deletions_retry_after", "photo_deletions", ["retry_after"])


def downgrade() -> None:
    op.drop_index("ix_photo_deletions_retry_after", table_name="photo_deletions")
    op.drop_table("photo_deletions")
    op.drop_index("ix_product_photos_object_key", table_name="product_photos")
