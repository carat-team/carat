from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from carat_backend.storage.tables import PhotoDeletionRow, PhotoRow


class PhotoDeletionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def enqueue(self, keys: Sequence[str]) -> None:
        if keys:
            self._session.execute(
                insert(PhotoDeletionRow).on_conflict_do_nothing(), [{"object_key": key} for key in keys]
            )

    def enqueue_orphans(self, keys: Sequence[str]) -> None:
        if keys:
            linked = self._session.scalars(select(PhotoRow.object_key).where(PhotoRow.object_key.in_(keys)))
            self.enqueue(sorted(set(keys).difference(linked)))

    def claim_next(self) -> tuple[str, int] | None:
        job = self._session.execute(
            select(PhotoDeletionRow.object_key, PhotoDeletionRow.failures)
            .where(PhotoDeletionRow.retry_after <= func.now())
            .order_by(PhotoDeletionRow.retry_after, PhotoDeletionRow.object_key)
            .with_for_update(skip_locked=True)
            .limit(1)
        ).one_or_none()
        return (job.object_key, job.failures) if job is not None else None

    def is_linked(self, key: str) -> bool:
        return self._session.scalar(select(PhotoRow.id).where(PhotoRow.object_key == key).limit(1)) is not None

    def postpone(self, key: str, delay: timedelta) -> None:
        self._session.execute(
            update(PhotoDeletionRow)
            .where(PhotoDeletionRow.object_key == key)
            .values(failures=PhotoDeletionRow.failures + 1, retry_after=func.clock_timestamp() + delay)
        )

    def finish(self, key: str) -> None:
        self._session.execute(delete(PhotoDeletionRow).where(PhotoDeletionRow.object_key == key))
