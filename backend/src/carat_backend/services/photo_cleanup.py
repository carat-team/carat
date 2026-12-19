import logging
from datetime import UTC, datetime, timedelta
from time import monotonic

from minio.error import S3Error

from carat_backend.storage.database import SessionFactory
from carat_backend.storage.object_store import PhotoObjectStore
from carat_backend.storage.repositories.photo_deletions import PhotoDeletionRepository

logger = logging.getLogger(__name__)
DRAIN_SECONDS = 10
MAX_BACKOFF_EXPONENT = 6
ORPHAN_GRACE = timedelta(days=1)


def cleanup_error_code(error: Exception) -> str:
    # Exception messages and tracebacks may contain object keys or SQL parameters.
    if isinstance(error, S3Error) and error.code:
        return error.code
    return type(error).__name__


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
        except Exception as error:
            logger.warning("Photo orphan scan failed (%s); will retry", cleanup_error_code(error))

        deadline = monotonic() + DRAIN_SECONDS
        while monotonic() < deadline:
            with self._session_factory.begin() as session:
                queue = PhotoDeletionRepository(session)
                job = queue.claim_next()
                if job is None:
                    return
                key, failures = job
                if not queue.is_linked(key):
                    try:
                        self._store.delete(key)
                    except Exception as error:
                        delay = self._retry_delay * (2 ** min(failures, MAX_BACKOFF_EXPONENT))
                        queue.postpone(key, delay)
                        logger.warning(
                            "Photo deletion failed (%s), attempt %d; retry in %d seconds",
                            cleanup_error_code(error),
                            failures + 1,
                            delay.total_seconds(),
                        )
                        continue
                queue.finish(key)
