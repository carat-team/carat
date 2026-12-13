import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from carat_backend.domain.auth import User
from carat_backend.services.users import UserService
from carat_backend.storage.database import create_session_factory

PASSWORD = "correct horse battery"
CREDENTIALS_ERROR = {"detail": "Invalid or missing credentials"}


@pytest.fixture
def users(database_url: str) -> UserService:
    return UserService(create_session_factory(database_url))


def new_user(users: UserService) -> User:
    return users.create(f"{uuid.uuid4().hex[:12]}@example.com", PASSWORD)


def log_in(client: TestClient, user: User) -> dict[str, Any]:
    response = client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def refresh(client: TestClient, token: str) -> httpx2.Response:
    return client.post("/api/auth/refresh", json={"refresh_token": token})


def run_sql(database_url: str, statement: str, **params: object) -> None:
    with create_engine(database_url).begin() as connection:
        connection.execute(text(statement), params)


def test_login_hands_out_a_short_access_token_and_a_long_refresh_token(client: TestClient, users: UserService) -> None:
    body = log_in(client, new_user(users))

    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["refresh_expires_in"] == 7 * 24 * 3600
    assert len(body["refresh_token"]) >= 40
    assert body["refresh_token"] != body["access_token"]


def test_refresh_returns_a_new_pair_and_needs_no_other_credentials(client: TestClient, users: UserService) -> None:
    first = log_in(client, new_user(users))
    del client.headers["X-API-Key"]

    response = refresh(client, first["refresh_token"])

    assert response.status_code == 200
    second = response.json()
    assert second["access_token"] != first["access_token"]
    assert second["refresh_token"] != first["refresh_token"]
    assert second["expires_in"] == 15 * 60
    headers = {"Authorization": f"Bearer {second['access_token']}"}
    assert client.get("/api/users/me", headers=headers).status_code == 200


def test_a_spent_refresh_token_is_dead_and_takes_its_whole_session_with_it(
    client: TestClient, users: UserService
) -> None:
    first = log_in(client, new_user(users))
    second = refresh(client, first["refresh_token"]).json()

    reuse = refresh(client, first["refresh_token"])
    successor = refresh(client, second["refresh_token"])

    assert reuse.status_code == 401
    assert reuse.json() == CREDENTIALS_ERROR
    # Showing the spent token again means it was copied, so the token that replaced it is revoked as well
    assert successor.status_code == 401


def test_every_bad_refresh_token_gets_the_same_answer(client: TestClient) -> None:
    for token in ["", "x", "not-a-token", uuid.uuid4().hex * 4]:
        response = refresh(client, token)

        assert response.status_code == 401, token
        assert response.json() == CREDENTIALS_ERROR
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_an_access_token_is_not_a_refresh_token(client: TestClient, users: UserService) -> None:
    body = log_in(client, new_user(users))

    assert refresh(client, body["access_token"]).status_code == 401


def test_an_expired_refresh_token_is_rejected(client: TestClient, users: UserService, database_url: str) -> None:
    user = new_user(users)
    body = log_in(client, user)
    run_sql(
        database_url,
        "UPDATE refresh_tokens SET expires_at = now() - interval '1 minute' WHERE user_id = :id",
        id=user.id,
    )

    assert refresh(client, body["refresh_token"]).status_code == 401


def test_a_session_cannot_be_refreshed_past_its_maximum_lifetime(
    client: TestClient, users: UserService, database_url: str
) -> None:
    user = new_user(users)
    body = log_in(client, user)
    run_sql(
        database_url,
        "UPDATE refresh_tokens SET session_started_at = now() - interval '30 days 1 minute' WHERE user_id = :id",
        id=user.id,
    )

    response = refresh(client, body["refresh_token"])

    assert response.status_code == 401
    assert response.json() == CREDENTIALS_ERROR


def test_refresh_clamps_the_new_token_to_the_remaining_session_lifetime(
    client: TestClient, users: UserService, database_url: str
) -> None:
    user = new_user(users)
    first = log_in(client, user)
    run_sql(
        database_url,
        "UPDATE refresh_tokens SET session_started_at = now() - interval '28 days' WHERE user_id = :id",
        id=user.id,
    )

    response = refresh(client, first["refresh_token"])

    assert response.status_code == 200
    second = response.json()
    # Two days remain of the 30-day session cap, less than the usual 7-day refresh window
    assert 24 * 3600 < second["refresh_expires_in"] <= 2 * 24 * 3600
    run_sql(
        database_url,
        "UPDATE refresh_tokens SET session_started_at = session_started_at - interval '3 days' WHERE user_id = :id",
        id=user.id,
    )
    assert refresh(client, second["refresh_token"]).status_code == 401


def test_a_deactivated_user_cannot_refresh(client: TestClient, users: UserService, database_url: str) -> None:
    user = new_user(users)
    body = log_in(client, user)
    run_sql(database_url, "UPDATE users SET is_active = false WHERE id = :id", id=user.id)

    assert refresh(client, body["refresh_token"]).status_code == 401


def test_logout_ends_the_session_and_can_be_repeated(client: TestClient, users: UserService) -> None:
    body = log_in(client, new_user(users))

    first = client.post("/api/auth/logout", json={"refresh_token": body["refresh_token"]})
    again = client.post("/api/auth/logout", json={"refresh_token": body["refresh_token"]})
    unknown = client.post("/api/auth/logout", json={"refresh_token": "never-issued"})

    assert [first.status_code, again.status_code, unknown.status_code] == [204, 204, 204]
    assert refresh(client, body["refresh_token"]).status_code == 401


def test_logout_ends_only_its_own_session(client: TestClient, users: UserService) -> None:
    user = new_user(users)
    laptop = log_in(client, user)
    phone = log_in(client, user)

    client.post("/api/auth/logout", json={"refresh_token": laptop["refresh_token"]})

    assert refresh(client, laptop["refresh_token"]).status_code == 401
    assert refresh(client, phone["refresh_token"]).status_code == 200


def test_only_a_hash_of_the_refresh_token_is_stored(client: TestClient, users: UserService, database_url: str) -> None:
    user = new_user(users)
    body = log_in(client, user)

    with create_engine(database_url).connect() as connection:
        rows = connection.execute(text("SELECT * FROM refresh_tokens WHERE user_id = :id"), {"id": user.id}).all()

    assert len(rows) == 1
    stored = [str(value) for value in rows[0]]
    assert body["refresh_token"] not in stored
    assert any(len(value) == 64 for value in stored)


def test_two_simultaneous_refreshes_of_one_token_let_only_one_through(client: TestClient, users: UserService) -> None:
    token = log_in(client, new_user(users))["refresh_token"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(future.result().status_code for future in [pool.submit(refresh, client, token) for _ in "ab"])

    assert statuses == [200, 401]


def test_old_expired_tokens_are_deleted_on_the_next_login(
    client: TestClient, users: UserService, database_url: str
) -> None:
    user = new_user(users)
    log_in(client, user)
    run_sql(
        database_url,
        "UPDATE refresh_tokens SET expires_at = now() - interval '3 days' WHERE user_id = :id",
        id=user.id,
    )

    log_in(client, user)

    with create_engine(database_url).connect() as connection:
        count = connection.execute(
            text("SELECT count(*) FROM refresh_tokens WHERE expires_at < now() AND user_id = :id"), {"id": user.id}
        ).scalar_one()
    assert count == 0


def test_the_refresh_body_is_checked(client: TestClient) -> None:
    missing = client.post("/api/auth/refresh", json={})
    extra = client.post("/api/auth/refresh", json={"refresh_token": "x", "scope": "all"})
    too_long = client.post("/api/auth/refresh", json={"refresh_token": "x" * 513})

    assert missing.json() == {"error": "VALIDATION_ERROR", "fields": {"refresh_token": "Обязательное поле"}}
    assert extra.json() == {"error": "VALIDATION_ERROR", "fields": {"scope": "Неизвестное поле"}}
    assert too_long.json() == {"error": "VALIDATION_ERROR", "fields": {"refresh_token": "Слишком длинное значение"}}
    assert {missing.status_code, extra.status_code, too_long.status_code} == {422}
