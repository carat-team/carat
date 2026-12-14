import io
import uuid

import httpx2
from fastapi.testclient import TestClient
from PIL import Image

from carat_backend.settings import ObjectStorageSettings
from carat_backend.storage.object_store import create_photo_object_store


def encode_image(image_format: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1)).save(buffer, format=image_format)
    return buffer.getvalue()


PNG = encode_image("PNG")


def create_product(client: TestClient, headers: dict[str, str] | None = None) -> str:
    response = client.post("/api/products", headers=headers)
    assert response.status_code == 201, response.text
    product_id: str = response.json()["id"]
    return product_id


def upload(
    client: TestClient, product_id: str, content: bytes = PNG, content_type: str = "image/png"
) -> httpx2.Response:
    return client.post(
        f"/api/products/{product_id}/photos",
        files={"file": ("../../evil name.png", content, content_type)},
        data={"perspective": "front", "packageId": "main"},
    )


def test_upload_returns_url_that_serves_the_same_bytes(client: TestClient) -> None:
    product_id = create_product(client)

    response = upload(client, product_id)

    assert response.status_code == 201, response.text
    photo = response.json()
    assert photo["url"] == f"/api/products/{product_id}/photos/{photo['id']}/content"
    assert (photo["perspective"], photo["packageId"]) == ("front", "main")
    content = client.get(photo["url"])
    assert content.status_code == 200
    assert content.content == PNG
    assert content.headers["content-type"] == "image/png"
    assert client.get(f"/api/products/{product_id}").json()["photos"] == [photo]
    assert client.get("/api/products").json()[0]["photoUrl"] == photo["url"]


def test_wrong_type_empty_and_oversize_files_are_rejected(client: TestClient) -> None:
    product_id = create_product(client)

    responses = [
        upload(client, product_id, b"<html></html>", "text/html"),
        upload(client, product_id, b""),
        upload(client, product_id, b"\x00" * (1024 * 1024 + 1)),
        upload(client, product_id, b"\x89PNG\r\n\x1a\n" + b"\x00" * 64),
        upload(client, product_id, encode_image("JPEG")),
    ]

    assert [response.status_code for response in responses] == [422, 422, 422, 422, 422]
    assert all(list(response.json()["fields"]) == ["file"] for response in responses)
    assert client.get(f"/api/products/{product_id}").json()["photos"] == []


def test_missing_perspective_is_a_validation_error(client: TestClient) -> None:
    response = client.post(
        f"/api/products/{create_product(client)}/photos", files={"file": ("photo.png", PNG, "image/png")}
    )

    assert response.status_code == 422
    assert response.json()["fields"] == {"perspective": "Обязательное поле"}


def test_delete_removes_photo_and_its_content(client: TestClient) -> None:
    product_id = create_product(client)
    photo = upload(client, product_id).json()

    response = client.delete(f"/api/products/{product_id}/photos/{photo['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/products/{product_id}").json()["photos"] == []
    assert client.get(photo["url"]).status_code == 404


def test_unknown_product_or_photo_returns_404(client: TestClient) -> None:
    product_id = create_product(client)

    assert upload(client, str(uuid.uuid4())).status_code == 404
    assert client.get(f"/api/products/{product_id}/photos/{uuid.uuid4()}/content").status_code == 404
    assert client.delete(f"/api/products/{product_id}/photos/{uuid.uuid4()}").status_code == 404


def test_adding_or_removing_a_photo_returns_the_product_to_draft(client: TestClient, database_url: str) -> None:
    from carat_backend.domain.auth import Role
    from carat_backend.services.users import UserService
    from carat_backend.storage.database import create_session_factory

    password = "correct horse battery"
    users = UserService(create_session_factory(database_url))

    def login(role: Role) -> dict[str, str]:
        user = users.create(f"{uuid.uuid4().hex}@example.com", password, role)
        response = client.post("/api/auth/login", data={"username": user.email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    manufacturer_headers = login(Role.USER)
    moderator_headers = login(Role.ADMIN)
    # The manufacturer owns the card, so they are the ones who submit it and add photos to it
    product_id = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product_id}/submit", headers=manufacturer_headers).json()
    approved = client.post(
        f"/api/products/{product_id}/approve",
        headers=moderator_headers,
        json={"submissionId": submitted["moderationId"]},
    )
    assert approved.status_code == 200, approved.text

    first_photo = upload(client, product_id)
    assert first_photo.status_code == 201, first_photo.text
    assert client.get(f"/api/products/{product_id}").json()["status"] == "draft"

    submitted_again = client.post(f"/api/products/{product_id}/submit", headers=manufacturer_headers).json()
    deleted = client.delete(
        f"/api/products/{product_id}/photos/{first_photo.json()['id']}", headers=manufacturer_headers
    )

    assert deleted.status_code == 204
    current = client.get(f"/api/products/{product_id}").json()
    stale_decision = client.post(
        f"/api/products/{product_id}/approve",
        headers=moderator_headers,
        json={"submissionId": submitted_again["moderationId"]},
    )

    assert current["status"] == "draft"
    assert current["moderationId"] is None
    assert stale_decision.status_code == 409


def test_delete_product_removes_photo_and_check_history(client: TestClient) -> None:
    product_id = create_product(client)
    path = f"/api/products/{product_id}"
    photo_response = upload(client, product_id)
    assert photo_response.status_code == 201
    assert client.post(f"{path}/check").status_code == 200
    assert len(client.get(f"{path}/check/history").json()) == 1

    assert client.delete(path).status_code == 204

    assert client.get(path).status_code == 404
    assert client.get(photo_response.json()["url"]).status_code == 404
    assert client.get(f"{path}/check/history").status_code == 404
    assert client.get("/api/products").json() == []
    assert client.delete(path).status_code == 404


def test_missing_s3_object_returns_conflict_without_partial_history(
    client: TestClient, storage_settings: ObjectStorageSettings
) -> None:
    product_id = create_product(client)
    path = f"/api/products/{product_id}"
    photo = upload(client, product_id).json()
    create_photo_object_store(storage_settings).delete(f"products/{product_id}/{photo['id']}.png")
    assert client.get(photo["url"]).status_code == 404
    assert client.post(f"{path}/check").status_code == 409
    assert client.get(f"{path}/check/history").json() == []
    assert client.delete(f"{path}/photos/{photo['id']}").status_code == 204
