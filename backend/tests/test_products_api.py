import io
import uuid
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

from carat_backend.domain.auth import Role
from carat_backend.services.users import UserService
from carat_backend.storage.database import create_session_factory

ATTRIBUTES: dict[str, Any] = {
    "fullName": "Духи тестовые 50 мл",
    "tnVedCode10": "3303001000",
    "gtin": "04748756756746",
    "brand": "шиккомпот",
    "country": ["RU"],
    "perfumeryType": "ДУХИ",
    "volume": {"value": 50, "unit": "мл"},
    "packageType": "ФЛАКОН",
    "packMaterial": "СТЕКЛО",
    "standardNumber": ["ТР ТС 009/2011"],
}


def create(client: TestClient, attributes: dict[str, Any] | None = None) -> dict[str, Any]:
    response = client.post("/api/products", json={"attributes": attributes or {}})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_create_without_body_makes_an_empty_draft(client: TestClient) -> None:
    response = client.post("/api/products")

    assert response.status_code == 201
    product = response.json()
    assert uuid.UUID(product["id"])
    assert product["status"] == "draft"
    assert product["attributes"] == {"tnVedCode": "3303"}
    assert product["photos"] == []


def test_create_stores_every_mvp_attribute(client: TestClient) -> None:
    product = create(client, ATTRIBUTES)

    assert product["attributes"] == {**ATTRIBUTES, "tnVedCode": "3303"}
    assert client.get(f"/api/products/{product['id']}").json() == product


def test_patch_merges_and_null_removes(client: TestClient) -> None:
    product = create(client, ATTRIBUTES)

    response = client.patch(
        f"/api/products/{product['id']}", json={"attributes": {"brand": "Example", "packageType": None}}
    )

    assert response.status_code == 200
    attributes = response.json()["attributes"]
    assert attributes["brand"] == "Example"
    assert "packageType" not in attributes
    assert attributes["gtin"] == ATTRIBUTES["gtin"]
    assert response.json()["updatedAt"] > product["updatedAt"]


def test_list_returns_catalog_rows_newest_first(client: TestClient) -> None:
    first = create(client, ATTRIBUTES)
    second = create(client)

    rows = client.get("/api/products").json()

    assert [row["id"] for row in rows] == [second["id"], first["id"]]
    assert rows[1] == {
        "id": first["id"],
        "name": ATTRIBUTES["fullName"],
        "status": "draft",
        "gtin": ATTRIBUTES["gtin"],
        "brand": ATTRIBUTES["brand"],
        "createdAt": first["createdAt"],
        "photoUrl": None,
    }


def test_format_errors_are_reported_by_field_path(client: TestClient) -> None:
    response = client.post(
        "/api/products",
        json={
            "attributes": {
                "fullName": "x" * 251,
                "tnVedCode10": "3303",
                "country": ["Russia"],
                "volume": {"value": -5, "unit": "кг"},
                "colour": "red",
            }
        },
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": "VALIDATION_ERROR",
        "fields": {
            "fullName": "Слишком длинное значение",
            "tnVedCode10": "Неверный формат",
            "country.0": "Неверный формат",
            "volume.value": "Значение должно быть положительным числом",
            "volume.unit": "Недопустимое значение",
            "colour": "Неизвестное поле",
        },
    }


def test_wrong_type_has_a_message(client: TestClient) -> None:
    response = client.post("/api/products", json={"attributes": {"volume": {"value": "много", "unit": "мл"}}})

    assert response.json()["fields"] == {"volume.value": "Неверный тип значения"}


def test_patch_requires_the_attributes_object(client: TestClient) -> None:
    product = create(client)

    response = client.patch(f"/api/products/{product['id']}", json={})

    assert response.status_code == 422
    assert response.json()["fields"] == {"attributes": "Обязательное поле"}


def test_unknown_product_returns_404(client: TestClient) -> None:
    missing = uuid.uuid4()

    assert client.get(f"/api/products/{missing}").status_code == 404
    assert client.patch(f"/api/products/{missing}", json={"attributes": {}}).status_code == 404


def test_users_only_see_and_edit_their_own_cards_while_admins_and_api_key_see_all(
    client: TestClient, database_url: str
) -> None:
    users = UserService(create_session_factory(database_url))
    password = "correct horse battery"
    alice = users.create(f"{uuid.uuid4().hex[:12]}@example.com", password)
    bob = users.create(f"{uuid.uuid4().hex[:12]}@example.com", password)
    admin = users.create(f"{uuid.uuid4().hex[:12]}@example.com", password, Role.ADMIN)

    def bearer(email: str) -> dict[str, str]:
        token = client.post("/api/auth/login", data={"username": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    alice_headers = bearer(alice.email)
    bob_headers = bearer(bob.email)
    admin_headers = bearer(admin.email)

    # A card created with the service API key has no user owner
    service_card = client.post("/api/products", json={"attributes": {"brand": "Service"}}).json()
    assert service_card["ownerId"] is None

    api_key = client.headers.pop("X-API-Key")
    alice_card = client.post("/api/products", json={"attributes": {"brand": "Alice"}}, headers=alice_headers).json()
    bob_card = client.post("/api/products", json={"attributes": {"brand": "Bob"}}, headers=bob_headers).json()
    assert alice_card["ownerId"] == str(alice.id)
    assert bob_card["ownerId"] == str(bob.id)

    image = io.BytesIO()
    Image.new("RGB", (1, 1)).save(image, format="PNG")
    png = image.getvalue()
    photo = client.post(
        f"/api/products/{alice_card['id']}/photos",
        files={"file": ("photo.png", png, "image/png")},
        data={"perspective": "front"},
        headers=alice_headers,
    ).json()
    assert client.post(f"/api/products/{alice_card['id']}/check", headers=alice_headers).status_code == 200

    # Ordinary users see only their own cards and get 404 on every route of another card
    assert [row["id"] for row in client.get("/api/products", headers=alice_headers).json()] == [alice_card["id"]]
    assert [row["id"] for row in client.get("/api/products", headers=bob_headers).json()] == [bob_card["id"]]
    for foreign_id in (alice_card["id"], service_card["id"]):
        assert client.get(f"/api/products/{foreign_id}", headers=bob_headers).status_code == 404
        assert (
            client.patch(
                f"/api/products/{foreign_id}", json={"attributes": {"brand": "Taken"}}, headers=bob_headers
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/products/{foreign_id}/photos",
                files={"file": ("photo.png", png, "image/png")},
                data={"perspective": "front"},
                headers=bob_headers,
            ).status_code
            == 404
        )
        assert client.post(f"/api/products/{foreign_id}/check", headers=bob_headers).status_code == 404
        assert client.get(f"/api/products/{foreign_id}/check/history", headers=bob_headers).status_code == 404
        assert client.delete(f"/api/products/{foreign_id}", headers=bob_headers).status_code == 404
    assert client.get(photo["url"], headers=bob_headers).status_code == 404
    assert (
        client.delete(f"/api/products/{alice_card['id']}/photos/{photo['id']}", headers=bob_headers).status_code == 404
    )

    # Alice's card and photo were not touched by Bob's rejected requests
    assert (
        client.get(f"/api/products/{alice_card['id']}", headers=alice_headers).json()["attributes"]["brand"] == "Alice"
    )
    assert client.get(photo["url"], headers=alice_headers).status_code == 200

    # Both an administrator and the service API key see and edit every card without taking ownership
    expected_ids = {bob_card["id"], alice_card["id"], service_card["id"]}
    assert {row["id"] for row in client.get("/api/products", headers=admin_headers).json()} == expected_ids
    edited = client.patch(
        f"/api/products/{alice_card['id']}",
        json={"attributes": {"brand": "Edited by admin"}},
        headers=admin_headers,
    )
    assert edited.status_code == 200
    assert edited.json()["ownerId"] == str(alice.id)
    assert client.get(photo["url"], headers=admin_headers).status_code == 200
    assert len(client.get(f"/api/products/{alice_card['id']}/check/history", headers=admin_headers).json()) == 1
    assert {row["id"] for row in client.get("/api/products", headers={"X-API-Key": api_key}).json()} == expected_ids
    assert [row["id"] for row in client.get(f"/api/products?ownerId={alice.id}", headers=admin_headers).json()] == [
        alice_card["id"]
    ]
    assert [
        row["id"] for row in client.get(f"/api/products?ownerId={bob.id}", headers={"X-API-Key": api_key}).json()
    ] == [bob_card["id"]]
    assert client.get(f"/api/products?ownerId={bob.id}", headers=alice_headers).status_code == 403


def test_admin_can_reassign_and_clear_product_owner(client: TestClient, database_url: str) -> None:
    users = UserService(create_session_factory(database_url))
    password = "correct horse battery"
    alice = users.create(f"{uuid.uuid4().hex[:12]}@example.com", password)
    bob = users.create(f"{uuid.uuid4().hex[:12]}@example.com", password)
    admin = users.create(f"{uuid.uuid4().hex[:12]}@example.com", password, Role.ADMIN)

    def bearer(email: str) -> dict[str, str]:
        token = client.post("/api/auth/login", data={"username": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    alice_headers = bearer(alice.email)
    bob_headers = bearer(bob.email)
    admin_headers = bearer(admin.email)

    service_card = client.post("/api/products", json={"attributes": {"brand": "Unowned"}}).json()
    api_key = client.headers.pop("X-API-Key")
    alice_card = client.post("/api/products", json={"attributes": {"brand": "Alice"}}, headers=alice_headers).json()

    # Neither ordinary users nor the service API key may change ownership
    assert (
        client.put(
            f"/api/products/{alice_card['id']}/owner",
            json={"ownerId": str(bob.id)},
            headers=alice_headers,
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/products/{alice_card['id']}/owner",
            json={"ownerId": str(bob.id)},
            headers={"X-API-Key": api_key},
        ).status_code
        == 403
    )

    # Validation and not-found cases
    assert client.put(f"/api/products/{alice_card['id']}/owner", json={}, headers=admin_headers).status_code == 422
    assert (
        client.put(
            f"/api/products/{alice_card['id']}/owner",
            json={"ownerId": str(uuid.uuid4())},
            headers=admin_headers,
        ).status_code
        == 404
    )
    assert (
        client.put(
            f"/api/products/{uuid.uuid4()}/owner",
            json={"ownerId": str(bob.id)},
            headers=admin_headers,
        ).status_code
        == 404
    )

    # Transfer Alice's card to Bob and assign the unowned card to Alice
    transferred = client.put(
        f"/api/products/{alice_card['id']}/owner",
        json={"ownerId": str(bob.id)},
        headers=admin_headers,
    )
    assert transferred.status_code == 200
    assert transferred.json()["ownerId"] == str(bob.id)
    assert client.get(f"/api/products/{alice_card['id']}", headers=alice_headers).status_code == 404
    assert client.get(f"/api/products/{alice_card['id']}", headers=bob_headers).status_code == 200

    assigned = client.put(
        f"/api/products/{service_card['id']}/owner",
        json={"ownerId": str(alice.id)},
        headers=admin_headers,
    )
    assert assigned.status_code == 200
    assert assigned.json()["ownerId"] == str(alice.id)
    assert client.get(f"/api/products/{service_card['id']}", headers=alice_headers).status_code == 200

    # Clearing ownership hides the card from ordinary users again
    cleared = client.put(
        f"/api/products/{alice_card['id']}/owner",
        json={"ownerId": None},
        headers=admin_headers,
    )
    assert cleared.status_code == 200
    assert cleared.json()["ownerId"] is None
    assert client.get(f"/api/products/{alice_card['id']}", headers=bob_headers).status_code == 404
    assert client.get(f"/api/products/{alice_card['id']}", headers=admin_headers).status_code == 200
