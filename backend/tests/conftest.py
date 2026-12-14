import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, make_url, text

from carat_backend.rest.app import create_app
from carat_backend.settings import (
    AuthSettings,
    DatabaseSettings,
    JwtSettings,
    ObjectStorageSettings,
    PhotoSettings,
    Settings,
)

BACKEND_DIR = Path(__file__).parent.parent
TEST_BUCKET = "carat-test-photos"
TEST_API_KEY = "test-api-key-for-the-api-tests"
TEST_JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; start the services with `just backend test-services`")
    # The migration under test builds the schema, so a broken migration fails every API test
    config = Config(BACKEND_DIR / "alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return url


@pytest.fixture(scope="session")
def object_storage_url() -> str:
    url = os.environ.get("TEST_OBJECT_STORAGE_URL")
    if not url:
        pytest.skip("TEST_OBJECT_STORAGE_URL is not set; start the services with `just backend test-services`")
    return url


@pytest.fixture(autouse=True)
def jwt_secret_in_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The app does not start without JWT_SECRET, so every test that builds it from the environment gets one."""
    monkeypatch.setenv("JWT_SECRET", TEST_JWT_SECRET)


@pytest.fixture
def jwt_secret() -> str:
    """The secret the test app signs tokens with, for tests that forge tokens."""
    return TEST_JWT_SECRET


@pytest.fixture
def storage_settings(object_storage_url: str) -> ObjectStorageSettings:
    storage = urlsplit(object_storage_url)
    return ObjectStorageSettings(
        endpoint=storage.netloc.rpartition("@")[2],
        bucket=TEST_BUCKET,
        secure=storage.scheme == "https",
        access_key=storage.username or "",
        secret_key=storage.password or "",
    )


@pytest.fixture
def client(database_url: str, storage_settings: ObjectStorageSettings) -> Iterator[TestClient]:
    with create_engine(database_url).begin() as connection:
        connection.execute(text("TRUNCATE products, photo_deletions CASCADE"))
    database = make_url(database_url)
    settings = Settings(
        auth=AuthSettings(key=SecretStr(TEST_API_KEY)),
        jwt=JwtSettings(secret=SecretStr(TEST_JWT_SECRET)),
        database=DatabaseSettings(
            host=database.host or "localhost",
            port=database.port or 5432,
            name=database.database or "",
            user=database.username or "",
            password=database.password or "",
        ),
        object_storage=storage_settings,
        photos=PhotoSettings(max_size_mb=1, cleanup_interval_seconds=3600),
    )
    # Every request carries the API key, so the older tests stay as they are; the auth tests take it off
    with TestClient(create_app(settings), headers={"X-API-Key": TEST_API_KEY}) as test_client:
        yield test_client
