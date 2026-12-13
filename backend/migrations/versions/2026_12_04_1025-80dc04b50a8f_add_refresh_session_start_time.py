"""Add refresh session start time

Revision ID: 80dc04b50a8f
Revises: d7b3f9a1e402
Create Date: 2026-12-04 10:25:21.889847
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "80dc04b50a8f"
down_revision: str | Sequence[str] | None = "d7b3f9a1e402"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "refresh_tokens",
        sa.Column("session_started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.execute(
        sa.text(
            """
            UPDATE refresh_tokens AS target
            SET session_started_at = family.started_at
            FROM (
                SELECT family_id, min(created_at) AS started_at
                FROM refresh_tokens
                GROUP BY family_id
            ) AS family
            WHERE target.family_id = family.family_id
            """
        )
    )


def downgrade() -> None:
    op.drop_column("refresh_tokens", "session_started_at")
