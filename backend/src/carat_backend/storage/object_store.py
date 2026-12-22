import io
import logging
import re
from collections.abc import Iterator
from datetime import datetime
from itertools import islice

import certifi
import urllib3
from minio import Minio
from minio.datatypes import Object
from minio.error import S3Error

from carat_backend.domain.errors import PhotoObjectMissingError
from carat_backend.settings import ObjectStorageSettings

logger = logging.getLogger(__name__)
_UUID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
_PHOTO_KEY = re.compile(rf"products/{_UUID}/{_UUID}\.(?:jpg|png|webp)")
_SCAN_SIZE = 1000

# Another request created the bucket between our check and our create
_BUCKET_RACE_CODES = {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}


class PhotoObjectStore:
    """Photo bytes in an S3-compatible bucket (MinIO locally, any S3 service in production)."""

    def __init__(self, client: Minio, bucket: str) -> None:
        self._client = client
        self._bucket = bucket
        self._bucket_ready = False

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self._ensure_bucket()
        self._client.put_object(
            bucket_name=self._bucket,
            object_name=key,
            data=io.BytesIO(content),
            length=len(content),
            content_type=content_type,
        )

    def get(self, key: str) -> bytes:
        try:
            response = self._client.get_object(bucket_name=self._bucket, object_name=key)
        except S3Error as error:
            if error.code == "NoSuchKey":
                logger.warning("Photo object missing on read")
                raise PhotoObjectMissingError() from None
            raise
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def delete(self, key: str) -> None:
        try:
            self._client.remove_object(bucket_name=self._bucket, object_name=key)
        except S3Error as error:
            if error.code != "NoSuchKey":
                raise

            logger.warning("Photo object already missing on delete")

    def old_photo_keys(self, before: datetime, after: str | None) -> tuple[list[str], str | None]:
        """Advance by scanned objects, including recent and unrelated keys."""
        objects: Iterator[Object] = self._client.list_objects(
            self._bucket, prefix="products/", recursive=True, start_after=after
        )
        keys: list[str] = []
        cursor = None
        try:
            for index, obj in enumerate(islice(objects, _SCAN_SIZE), start=1):
                key = obj.object_name
                if index == _SCAN_SIZE:
                    cursor = key
                if key and _PHOTO_KEY.fullmatch(key) and obj.last_modified and obj.last_modified < before:
                    keys.append(key)
        except S3Error as error:
            if error.code != "NoSuchBucket":
                raise
            return [], None
        return keys, cursor

    def _ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        if not self._client.bucket_exists(bucket_name=self._bucket):
            try:
                self._client.make_bucket(bucket_name=self._bucket)
            except S3Error as error:
                if error.code not in _BUCKET_RACE_CODES:
                    raise
        self._bucket_ready = True


def create_bounded_s3_client(settings: ObjectStorageSettings, timeout_seconds: int) -> Minio:
    http_client = urllib3.PoolManager(
        timeout=urllib3.Timeout(connect=timeout_seconds, read=timeout_seconds),
        # No retries: the default client retries with backoff, which is minutes for an unreachable endpoint
        retries=urllib3.Retry(total=0),
        cert_reqs="CERT_REQUIRED",
        ca_certs=certifi.where(),
    )
    return Minio(
        endpoint=settings.endpoint,
        access_key=settings.access_key,
        secret_key=settings.secret_key,
        secure=settings.secure,
        http_client=http_client,
    )


def create_cleanup_store(settings: ObjectStorageSettings, timeout_seconds: int) -> PhotoObjectStore:
    # Cleanup holds a row lock during DELETE. Only the queue should retry a failed request.
    return PhotoObjectStore(create_bounded_s3_client(settings, timeout_seconds), settings.bucket)


def create_photo_object_store(settings: ObjectStorageSettings) -> PhotoObjectStore:
    client = Minio(
        endpoint=settings.endpoint,
        access_key=settings.access_key,
        secret_key=settings.secret_key,
        secure=settings.secure,
    )
    return PhotoObjectStore(client, settings.bucket)
