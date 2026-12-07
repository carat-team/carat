import uuid
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from carat_backend.domain.auth import RefreshToken
from carat_backend.storage.tables import RefreshTokenRow


class RefreshTokenRepository:
    """Refresh tokens by hash. Returns domain models, never ORM rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        user_id: uuid.UUID,
        family_id: uuid.UUID,
        token_hash: str,
        session_started_at: datetime,
        expires_at: datetime,
    ) -> None:
        self._session.add(
            RefreshTokenRow(
                user_id=user_id,
                family_id=family_id,
                token_hash=token_hash,
                session_started_at=session_started_at,
                expires_at=expires_at,
            )
        )
        self._session.flush()

    def get_for_update(self, token_hash: str) -> RefreshToken | None:
        """Finds a token and locks its row until the transaction ends.

        Two requests that arrive with the same token take turns here: the second one sees the token already
        spent instead of both getting a new pair.
        """
        statement = select(RefreshTokenRow).where(RefreshTokenRow.token_hash == token_hash).with_for_update()
        row = self._session.scalars(statement).first()
        if row is None:
            return None
        return RefreshToken(
            id=row.id,
            user_id=row.user_id,
            family_id=row.family_id,
            session_started_at=row.session_started_at,
            expires_at=row.expires_at,
            rotated_at=row.rotated_at,
            revoked_at=row.revoked_at,
        )

    def mark_rotated(self, token_id: uuid.UUID, now: datetime) -> None:
        self._session.execute(update(RefreshTokenRow).where(RefreshTokenRow.id == token_id).values(rotated_at=now))

    def revoke_family(self, family_id: uuid.UUID, now: datetime) -> None:
        self._session.execute(
            update(RefreshTokenRow)
            .where(RefreshTokenRow.family_id == family_id, RefreshTokenRow.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    def revoke_user(self, user_id: uuid.UUID, now: datetime) -> None:
        self._session.execute(
            update(RefreshTokenRow)
            .where(RefreshTokenRow.user_id == user_id, RefreshTokenRow.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    def purge_expired(self, before: datetime) -> None:
        self._session.execute(delete(RefreshTokenRow).where(RefreshTokenRow.expires_at < before))
