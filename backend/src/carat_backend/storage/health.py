"""Probes of the dependencies the API needs.

Each probe has its own connection settings and short timeouts. They do not share the pool or the client of the
request path: a busy pool or a long retry loop there must not make a probe wait, and a hung probe must not hold
a connection a request needs.
"""

from minio import Minio
from sqlalchemy import URL, Engine, create_engine, text

from carat_backend.settings import ObjectStorageSettings
from carat_backend.storage.object_store import create_bounded_s3_client


class DatabaseProbe:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def check(self) -> None:
        with self._engine.connect() as connection:
            connection.execute(text("SELECT 1"))


class ObjectStoreProbe:
    def __init__(self, client: Minio, bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    def check(self) -> None:
        # The bucket is created on the first upload, so a missing bucket is not a failure here. An unreachable
        # endpoint, a wrong key or a failing server raises.
        self._client.bucket_exists(bucket_name=self._bucket)


def create_database_probe(database_url: URL | str, timeout_seconds: int) -> DatabaseProbe:
    engine = create_engine(
        database_url,
        # libpq limits: connecting, and one query (milliseconds)
        connect_args={"connect_timeout": timeout_seconds, "options": f"-c statement_timeout={timeout_seconds * 1000}"},
        pool_size=2,
        max_overflow=0,
        pool_timeout=timeout_seconds,
        pool_pre_ping=True,
    )
    return DatabaseProbe(engine)


def create_object_store_probe(settings: ObjectStorageSettings, timeout_seconds: int) -> ObjectStoreProbe:
    client = create_bounded_s3_client(settings, timeout_seconds)
    return ObjectStoreProbe(client, settings.bucket)
