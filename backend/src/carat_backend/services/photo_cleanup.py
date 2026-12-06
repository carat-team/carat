import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from carat_backend.storage.database import SessionFactory
from carat_backend.storage.object_store import PhotoObjectStore
from carat_backend.storage.tables import PhotoDeletionRow

logger = logging.getLogger(__name__)
BATCH_SIZE = 20


class PhotoCleanup:
    def __init__(self, session_factory: SessionFactory, store: PhotoObjectStore, retry_seconds: int) -> None:
        self._session_factory = session_factory
        self._store = store
        self._retry_delay = timedelta(seconds=retry_seconds)

    def run_once(self) -> None:
        for _ in range(BATCH_SIZE):
            with self._session_factory.begin() as session:
                job = session.scalar(
                    select(PhotoDeletionRow)
                    .where(PhotoDeletionRow.retry_after <= func.now())
                    .order_by(PhotoDeletionRow.retry_after, PhotoDeletionRow.object_key)
                    .with_for_update(skip_locked=True)
                    .limit(1)
                )
                if job is None:
                    return
                try:
                    self._store.delete(job.object_key)
                except Exception:
                    logger.warning("Photo storage deletion failed; will retry")
                    job.retry_after = datetime.now(UTC) + self._retry_delay
                else:
                    session.delete(job)
