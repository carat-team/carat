import io
import uuid
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from unittest.mock import Mock, patch

import pytest
import urllib3
from fastapi.testclient import TestClient
from minio import Minio
from minio.datatypes import Object
from minio.error import S3Error
from PIL import Image
from sqlalchemy import select

from carat_backend.domain.errors import PhotoObjectMissingError
from carat_backend.services.photo_cleanup import PhotoCleanupService
from carat_backend.settings import ObjectStorageSettings
from carat_backend.storage.database import create_session_factory
from carat_backend.storage.object_store import PhotoObjectStore, create_cleanup_store, create_photo_object_store
from carat_backend.storage.repositories.photo_deletions import PhotoDeletionRepository
from carat_backend.storage.tables import PhotoDeletionRow


def test_scan_only_returns_old_carat_objects_and_advances_past_other_files() -> None:
    client = Mock(spec=Minio)
    store = PhotoObjectStore(client, "photos")
    before = datetime.now(UTC) - timedelta(days=1)
    old = before - timedelta(seconds=1)
    key = f"products/{uuid.uuid4()}/{uuid.uuid4()}.jpg"
    fresh = f"products/{uuid.uuid4()}/{uuid.uuid4()}.png"
    client.list_objects.return_value = iter(
        [
            Object("photos", key, old),
            Object("photos", fresh, datetime.now(UTC)),
            Object("photos", "products/other.jpg", old),
        ]
    )
    with patch("carat_backend.storage.object_store._SCAN_SIZE", 3):
        assert store.old_photo_keys(before, None) == ([key], "products/other.jpg")


def test_orphan_scan_preserves_linked_photo_even_if_already_queued(client: TestClient, database_url: str) -> None:
    product_id = client.post("/api/products").json()["id"]
    path = f"/api/products/{product_id}"
    image = io.BytesIO()
    Image.new("RGB", (1, 1)).save(image, format="PNG")
    photo = client.post(
        f"{path}/photos", files={"file": ("file.png", image.getvalue(), "image/png")}, data={"perspective": "front"}
    ).json()
    linked = f"products/{product_id}/{photo['id']}.png"
    orphan = f"products/{product_id}/{uuid.uuid4()}.png"
    factory = create_session_factory(database_url)
    with factory.begin() as session:
        PhotoDeletionRepository(session).enqueue([linked])
    store = Mock(spec=PhotoObjectStore)
    store.old_photo_keys.return_value = ([linked, orphan], None)
    PhotoCleanupService(factory, store, retry_seconds=300).run_once()
    store.delete.assert_called_once_with(orphan)
    assert client.get(photo["url"]).content == image.getvalue()


@pytest.mark.parametrize("delete_card", [True, False])
def test_delete_commits_metadata_and_retries_object_cleanup(
    client: TestClient, database_url: str, storage_settings: ObjectStorageSettings, delete_card: bool
) -> None:
    product_id = client.post("/api/products").json()["id"]
    card_path = f"/api/products/{product_id}"
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1)).save(buffer, format="PNG")
    response = client.post(
        f"{card_path}/photos",
        files={"file": ("photo.png", buffer.getvalue(), "image/png")},
        data={"perspective": "front"},
    )
    assert response.status_code == 201
    photo_id = response.json()["id"]
    path = card_path if delete_card else f"{card_path}/photos/{photo_id}"

    assert client.delete(path).status_code == 204
    if delete_card:
        assert client.get(card_path).status_code == 404
        assert client.get(f"{card_path}/check/history").status_code == 404
    else:
        assert client.get(card_path).json()["photos"] == []

    key = f"products/{product_id}/{photo_id}.png"
    factory = create_session_factory(database_url)
    store = Mock(spec=PhotoObjectStore)
    store.old_photo_keys.side_effect = OSError("listing unavailable")
    store.delete.side_effect = OSError("storage unavailable")
    PhotoCleanupService(factory, store, retry_seconds=300).run_once()
    store.delete.assert_called_once_with(key)
    with factory.begin() as session:
        job = session.get(PhotoDeletionRow, key)
        assert job is not None
        assert job.retry_after > datetime.now(UTC)
        job.retry_after = datetime.now(UTC) - timedelta(seconds=1)

    # A new worker instance can pick up the committed job after a restart.
    actual_store = create_photo_object_store(storage_settings)
    assert actual_store.get(key) == buffer.getvalue()
    with patch.object(actual_store, "old_photo_keys", return_value=([], None)):
        PhotoCleanupService(factory, actual_store, retry_seconds=300).run_once()
    with pytest.raises(PhotoObjectMissingError):
        actual_store.get(key)
    with factory.begin() as session:
        assert session.scalar(select(PhotoDeletionRow)) is None


def test_retry_delay_grows_across_restarts_and_logs_only_the_code(
    client: TestClient, database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    factory = create_session_factory(database_url)
    key = "products/private-photo.jpg"
    with factory.begin() as session:
        PhotoDeletionRepository(session).enqueue([key])
    store = Mock(spec=PhotoObjectStore)
    store.old_photo_keys.side_effect = TimeoutError(key)
    store.delete.side_effect = S3Error(Mock(), "AccessDenied", key, key, None, None)
    for attempt, seconds in enumerate([300, 600, 1200, 2400, 4800, 9600, 19200, 19200], start=1):
        before = datetime.now(UTC)
        PhotoCleanupService(factory, store, retry_seconds=300).run_once()
        with factory.begin() as session:
            job = session.get(PhotoDeletionRow, key)
            assert job is not None
            assert job.failures == attempt
            delay = timedelta(seconds=seconds)
            assert before + delay <= job.retry_after <= datetime.now(UTC) + delay
            job.retry_after = before
    assert "AccessDenied" in caplog.text
    assert "TimeoutError" in caplog.text
    assert key not in caplog.text


def test_cleanup_stops_at_deadline_then_drains_more_than_twenty_jobs(client: TestClient, database_url: str) -> None:
    factory = create_session_factory(database_url)
    keys = [f"products/{i}.jpg" for i in range(25)]
    with factory.begin() as session:
        PhotoDeletionRepository(session).enqueue(keys)
    store = Mock(spec=PhotoObjectStore)
    store.old_photo_keys.return_value = ([], None)
    worker = PhotoCleanupService(factory, store, retry_seconds=300)
    with patch("carat_backend.services.photo_cleanup.monotonic", side_effect=[0, 1, 10]):
        worker.run_once()
    assert store.delete.call_count == 1
    with patch("carat_backend.services.photo_cleanup.monotonic", return_value=0):
        worker.run_once()
    assert store.delete.call_count == len(keys)
    assert {call.args[0] for call in store.delete.call_args_list} == set(keys)


def test_cleanup_does_not_retry_a_stalled_delete(storage_settings: ObjectStorageSettings) -> None:
    release = Event()
    requests: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            # MinIO resolves the bucket region before the first deletion.
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<LocationConstraint>us-east-1</LocationConstraint>")

        def do_DELETE(self) -> None:
            requests.append(self.path)
            release.wait(timeout=5)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            settings = storage_settings.model_copy(
                update={"endpoint": f"127.0.0.1:{server.server_port}", "secure": False}
            )
            store = create_cleanup_store(settings, timeout_seconds=1)
            with pytest.raises(urllib3.exceptions.MaxRetryError) as error:
                store.delete("products/stalled.jpg")
            assert isinstance(error.value.reason, urllib3.exceptions.ReadTimeoutError)
            assert len(requests) == 1
        finally:
            release.set()
            server.shutdown()
            thread.join()
