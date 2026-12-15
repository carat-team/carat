import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carat_backend.domain.auth import Role, User
from carat_backend.services.users import UserService
from carat_backend.storage.database import create_session_factory

PASSWORD = "correct horse battery"


def create_product(client: TestClient, headers: dict[str, str] | None = None) -> dict[str, Any]:
    """A card created by the manufacturer belongs to that manufacturer: only the owner submits it for moderation."""
    response = client.post(
        "/api/products",
        json={"attributes": {"fullName": "Тестовый товар", "brand": "Brand"}},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


@pytest.fixture
def users(database_url: str) -> UserService:
    return UserService(create_session_factory(database_url))


def user_headers(client: TestClient, users: UserService, role: Role) -> tuple[dict[str, str], User]:
    user = users.create(f"{uuid.uuid4().hex}@example.com", PASSWORD, role)
    response = client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    access_token = response.json()["access_token"]
    return {"Authorization": f"Bearer {access_token}"}, user


def test_user_can_submit_a_draft_and_get_a_unique_moderation_id(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    product = create_product(client, manufacturer_headers)

    response = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers)

    assert response.status_code == 200, response.text
    submitted = response.json()
    assert submitted["status"] == "on_moderation"
    assert uuid.UUID(submitted["moderationId"])
    assert submitted["moderationId"] != product["moderationId"]
    assert client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).status_code == 409


def test_only_an_admin_can_approve_a_current_submission(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, moderator = user_headers(client, users, Role.ADMIN)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()

    forbidden = client.post(
        f"/api/products/{product['id']}/approve",
        headers=manufacturer_headers,
        json={"submissionId": submitted["moderationId"]},
    )
    approved = client.post(
        f"/api/products/{product['id']}/approve",
        headers=moderator_headers,
        json={"submissionId": submitted["moderationId"], "comment": "Проверено"},
    )

    assert forbidden.status_code == 403
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "published"
    assert approved.json()["moderationId"] is None

    history = client.get(f"/api/products/{product['id']}/status-history").json()
    assert [change["toStatus"] for change in history] == ["draft", "on_moderation", "published"]
    assert history[-1]["fromStatus"] == "on_moderation"
    assert history[-1]["actorId"] == str(moderator.id)
    assert history[-1]["comment"] == "Проверено"
    assert history[-1]["submissionId"] == submitted["moderationId"]


def test_admin_rejects_a_submission_with_a_reason(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()

    response = client.post(
        f"/api/products/{product['id']}/reject",
        headers=moderator_headers,
        json={"submissionId": submitted["moderationId"], "reason": "Не соответствует требованиям к фото"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"
    history = client.get(f"/api/products/{product['id']}/status-history").json()
    assert history[-1]["comment"] == "Не соответствует требованиям к фото"
    assert history[-1]["toStatus"] == "rejected"


def test_rejection_requires_a_non_blank_reason(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()

    response = client.post(
        f"/api/products/{product['id']}/reject",
        headers=moderator_headers,
        json={"submissionId": submitted["moderationId"], "reason": "   "},
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": "VALIDATION_ERROR",
        "fields": {"reason": "Укажите причину отклонения карточки"},
    }
    assert client.get(f"/api/products/{product['id']}").json()["status"] == "on_moderation"


def test_editing_a_submitted_product_withdraws_it_and_invalidates_the_moderation_id(
    client: TestClient, users: UserService
) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()

    edited = client.patch(
        f"/api/products/{product['id']}",
        headers=manufacturer_headers,
        json={"attributes": {"brand": "Updated brand"}},
    )
    stale_decision = client.post(
        f"/api/products/{product['id']}/approve",
        headers=moderator_headers,
        json={"submissionId": submitted["moderationId"]},
    )

    assert edited.status_code == 200, edited.text
    assert edited.json()["status"] == "draft"
    assert edited.json()["moderationId"] is None
    assert stale_decision.status_code == 409


def test_a_previous_submission_cannot_decide_a_resubmitted_product(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    product = create_product(client, manufacturer_headers)
    first_submission = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()
    client.patch(
        f"/api/products/{product['id']}",
        headers=manufacturer_headers,
        json={"attributes": {"brand": "Updated brand"}},
    )
    second_submission = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()

    stale_decision = client.post(
        f"/api/products/{product['id']}/reject",
        headers=moderator_headers,
        json={"submissionId": first_submission["moderationId"], "reason": "Старое решение"},
    )
    current_decision = client.post(
        f"/api/products/{product['id']}/approve",
        headers=moderator_headers,
        json={"submissionId": second_submission["moderationId"]},
    )

    assert first_submission["moderationId"] != second_submission["moderationId"]
    assert stale_decision.status_code == 409
    assert current_decision.status_code == 200
    assert current_decision.json()["status"] == "published"


def test_manufacturer_can_withdraw_the_current_submission(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()

    response = client.post(
        f"/api/products/{product['id']}/withdraw",
        headers=manufacturer_headers,
        json={"submissionId": submitted["moderationId"]},
    )
    stale_decision = client.post(
        f"/api/products/{product['id']}/approve",
        headers=moderator_headers,
        json={"submissionId": submitted["moderationId"]},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "draft"
    assert response.json()["moderationId"] is None
    assert stale_decision.status_code == 409


def test_editing_published_or_rejected_product_returns_it_to_draft(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()
    rejected = client.post(
        f"/api/products/{product['id']}/reject",
        headers=moderator_headers,
        json={"submissionId": submitted["moderationId"], "reason": "Исправьте карточку"},
    ).json()

    fixed = client.patch(
        f"/api/products/{product['id']}", headers=manufacturer_headers, json={"attributes": {"brand": "Fixed"}}
    )
    submitted_again = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()
    published = client.post(
        f"/api/products/{product['id']}/approve",
        headers=moderator_headers,
        json={"submissionId": submitted_again["moderationId"]},
    ).json()
    edited_again = client.patch(
        f"/api/products/{product['id']}", headers=manufacturer_headers, json={"attributes": {"brand": "Final"}}
    )

    assert rejected["status"] == "rejected"
    assert fixed.json()["status"] == "draft"
    assert published["status"] == "published"
    assert edited_again.json()["status"] == "draft"


def test_editing_with_the_same_value_does_not_withdraw_a_submission(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()

    response = client.patch(
        f"/api/products/{product['id']}",
        headers=manufacturer_headers,
        json={"attributes": {"brand": "Brand"}},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "on_moderation"
    assert response.json()["moderationId"] == submitted["moderationId"]


def test_invalid_transition_and_unknown_product_are_reported(client: TestClient, users: UserService) -> None:
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    product = create_product(client, manufacturer_headers)

    conflict = client.post(
        f"/api/products/{product['id']}/approve",
        headers=moderator_headers,
        json={"submissionId": str(uuid.uuid4())},
    )
    missing = client.post(f"/api/products/{uuid.uuid4()}/submit", headers=manufacturer_headers)

    assert conflict.status_code == 409
    assert missing.status_code == 404


def test_automatic_checks_do_not_change_the_moderation_status(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers)
    assert submitted.status_code == 200, submitted.text

    check_response = client.post(f"/api/products/{product['id']}/check")
    current = client.get(f"/api/products/{product['id']}").json()
    history = client.get(f"/api/products/{product['id']}/status-history").json()

    assert check_response.status_code == 200, check_response.text
    assert current["status"] == "on_moderation"
    assert current["moderationId"] == submitted.json()["moderationId"]
    assert [change["toStatus"] for change in history] == ["draft", "on_moderation"]


def test_api_key_cannot_submit_or_moderate(client: TestClient) -> None:
    product = create_product(client)

    submit = client.post(f"/api/products/{product['id']}/submit")
    submission_id = str(uuid.uuid4())
    approve = client.post(f"/api/products/{product['id']}/approve", json={"submissionId": submission_id})
    reject = client.post(
        f"/api/products/{product['id']}/reject", json={"submissionId": submission_id, "reason": "Причина"}
    )

    assert submit.status_code == 403
    assert approve.status_code == 403
    assert reject.status_code == 403


def test_a_manufacturer_cannot_submit_or_withdraw_another_manufacturers_card(
    client: TestClient, users: UserService
) -> None:
    owner_headers, _ = user_headers(client, users, Role.USER)
    stranger_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    product = create_product(client, owner_headers)

    # The card belongs to someone else, so it does not exist for this manufacturer on any lifecycle route
    assert client.post(f"/api/products/{product['id']}/submit", headers=stranger_headers).status_code == 404

    submitted = client.post(f"/api/products/{product['id']}/submit", headers=owner_headers).json()
    assert client.get(f"/api/products/{product['id']}/status-history", headers=stranger_headers).status_code == 404
    assert (
        client.post(
            f"/api/products/{product['id']}/withdraw",
            headers=stranger_headers,
            json={"submissionId": submitted["moderationId"]},
        ).status_code
        == 404
    )

    # The card is still on moderation, untouched by the stranger's rejected requests
    assert client.get(f"/api/products/{product['id']}", headers=moderator_headers).json()["status"] == "on_moderation"


def test_only_one_concurrent_moderation_decision_can_win(client: TestClient, users: UserService) -> None:
    manufacturer_headers, _ = user_headers(client, users, Role.USER)
    moderator_headers, _ = user_headers(client, users, Role.ADMIN)
    product = create_product(client, manufacturer_headers)
    submitted = client.post(f"/api/products/{product['id']}/submit", headers=manufacturer_headers).json()

    def approve() -> int:
        response = client.post(
            f"/api/products/{product['id']}/approve",
            headers=moderator_headers,
            json={"submissionId": submitted["moderationId"]},
        )
        return response.status_code

    def reject() -> int:
        response = client.post(
            f"/api/products/{product['id']}/reject",
            headers=moderator_headers,
            json={"submissionId": submitted["moderationId"], "reason": "Отклонено"},
        )
        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(approve), pool.submit(reject)]
        statuses = sorted(future.result() for future in futures)

    assert statuses == [200, 409]
    assert client.get(f"/api/products/{product['id']}").json()["status"] in {"published", "rejected"}
