import logging
from datetime import UTC, datetime, timedelta

from carat_backend.storage.database import SessionFactory
from carat_backend.storage.object_store import PhotoObjectStore
from carat_backend.storage.repositories.photo_deletions import PhotoDeletionRepository

logger = logging.getLogger(__name__)
BATCH_SIZE = 20
ORPHAN_GRACE = timedelta(days=1)


class PhotoCleanupService:
    def __init__(self, session_factory: SessionFactory, store: PhotoObjectStore, retry_seconds: int) -> None:
        self._session_factory = session_factory
        self._store = store
        self._retry_delay = timedelta(seconds=retry_seconds)
        self._cursor: str | None = None

    def run_once(self) -> None:
        # A failed listing must not block committed DELETE jobs.
        try:
            keys, cursor = self._store.old_photo_keys(datetime.now(UTC) - ORPHAN_GRACE, self._cursor)
            if keys:
                with self._session_factory.begin() as session:
                    PhotoDeletionRepository(session).enqueue_orphans(keys)
            self._cursor = cursor
        except Exception:
            logger.warning("Photo orphan scan failed; will retry")

        for _ in range(BATCH_SIZE):
            with self._session_factory.begin() as session:
                queue = PhotoDeletionRepository(session)
                key = queue.claim_next()
                if key is None:
                    return
                if not queue.is_linked(key):
                    try:
                        self._store.delete(key)
                    except Exception:
                        logger.warning("Photo storage deletion failed; will retry")
                        queue.postpone(key, self._retry_delay)
                        continue
                queue.finish(key)
