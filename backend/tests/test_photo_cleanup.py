import io
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from carat_backend.services.photo_cleanup import PhotoCleanup
from carat_backend.storage.database import SessionFactory, create_session_factory
from carat_backend.storage.object_store import PhotoObjectStore
from carat_backend.storage.tables import PhotoDeletionRow


def test_cleanup_reschedules_a_failed_delete() -> None:
    job = PhotoDeletionRow(object_key="photo.png")
    factory = MagicMock(spec=SessionFactory)
    session = factory.begin.return_value.__enter__.return_value
    session.scalar.side_effect = [job, None, job, None]
    store = Mock(spec=PhotoObjectStore)
    store.delete.side_effect = [OSError("storage unavailable"), None]
    cleanup = PhotoCleanup(factory, store, retry_seconds=300)

    cleanup.run_once()

    assert job.retry_after > datetime.now(UTC)
    session.delete.assert_not_called()

    cleanup.run_once()

    assert store.delete.call_count == 2
    session.delete.assert_called_once_with(job)


@pytest.mark.parametrize("delete_card", [True, False])
def test_delete_commits_metadata_and_retries_object_cleanup(
    client: TestClient, database_url: str, delete_card: bool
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
    store.delete.side_effect = OSError("storage unavailable")
    PhotoCleanup(factory, store, retry_seconds=300).run_once()
    store.delete.assert_called_once_with(key)
    with factory.begin() as session:
        job = session.get(PhotoDeletionRow, key)
        assert job is not None
        assert job.retry_after > datetime.now(UTC)
        job.retry_after = datetime.now(UTC) - timedelta(seconds=1)

    # A new worker instance can pick up the committed job after a restart.
    store.delete.side_effect = None
    PhotoCleanup(factory, store, retry_seconds=300).run_once()
    assert store.delete.call_count == 2
    with factory.begin() as session:
        assert session.scalar(select(PhotoDeletionRow)) is None
