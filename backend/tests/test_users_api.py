import getpass
import io
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, text

from carat_backend.domain.auth import Role, User
from carat_backend.rest.app import create_app
from carat_backend.scripts.create_admin import main as create_admin
from carat_backend.services.users import UserService
from carat_backend.settings import AuthSettings, JwtSettings, Settings
from carat_backend.storage.database import create_session_factory

PASSWORD = "correct horse battery"
CREDENTIALS_ERROR = {"detail": "Invalid or missing credentials"}
LOGIN_ERROR = {"detail": "Incorrect email or password"}
CREATE_ADMIN_LOGGER = "carat_backend.scripts.create_admin"

# PyJWT's `key` type needs the optional `cryptography` package to resolve; the tests only use plain str keys
_encode = cast(Callable[..., str], jwt.encode)  # pyright: ignore[reportUnknownMemberType]


@pytest.fixture
def users(database_url: str) -> UserService:
    return UserService(create_session_factory(database_url))


def new_email() -> str:
    return f"{uuid.uuid4().hex[:12]}@example.com"


def create_user(users: UserService, role: Role = Role.USER) -> User:
    return users.create(new_email(), PASSWORD, role)


def log_in(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    """Logs in and returns the Authorization header for the next requests."""
    response = client.post("/api/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def drop_api_key(client: TestClient) -> None:
    """From here on the client is a person with a token only, like a browser after login."""
    del client.headers["X-API-Key"]


def set_active(database_url: str, user_id: uuid.UUID, active: bool) -> None:
    with create_engine(database_url).begin() as connection:
        connection.execute(
            text("UPDATE users SET is_active = :active WHERE id = :id"), {"active": active, "id": user_id}
        )


def test_login_returns_a_bearer_token(client: TestClient, users: UserService) -> None:
    user = create_user(users)

    response = client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD})

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["access_token"]


def test_login_needs_no_api_key_and_ignores_the_case_of_the_email(client: TestClient, users: UserService) -> None:
    users.create("Mixed.Case@Example.com", PASSWORD)
    drop_api_key(client)

    response = client.post("/api/auth/login", data={"username": "mixed.case@example.COM", "password": PASSWORD})

    assert response.status_code == 200


def test_every_failed_login_gets_the_same_answer(client: TestClient, users: UserService, database_url: str) -> None:
    user = create_user(users)
    inactive = create_user(users)
    set_active(database_url, inactive.id, False)
    attempts = [
        {"username": user.email, "password": "wrong password"},
        {"username": new_email(), "password": PASSWORD},
        {"username": inactive.email, "password": PASSWORD},
    ]

    for form in attempts:
        response = client.post("/api/auth/login", data=form)

        assert response.status_code == 401, form
        assert response.json() == LOGIN_ERROR
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_a_token_opens_the_api_without_the_api_key(client: TestClient, users: UserService) -> None:
    headers = log_in(client, create_user(users).email)
    drop_api_key(client)

    response = client.get("/api/products", headers=headers)

    assert response.status_code == 200


def test_bad_tokens_are_rejected(client: TestClient, users: UserService, jwt_secret: str) -> None:
    user = create_user(users)
    now = datetime.now(UTC)
    later = now + timedelta(minutes=5)
    sub = str(user.id)
    tokens = {
        "garbage": "not-a-token",
        "signed with another secret": _encode({"sub": sub, "exp": later}, "x" * 40, algorithm="HS256"),
        "expired": _encode({"sub": sub, "exp": now - timedelta(minutes=1)}, jwt_secret, algorithm="HS256"),
        "no expiry": _encode({"sub": sub}, jwt_secret, algorithm="HS256"),
        "unknown user": _encode({"sub": str(uuid.uuid4()), "exp": later}, jwt_secret, algorithm="HS256"),
        "subject is not an id": _encode({"sub": "admin", "exp": later}, jwt_secret, algorithm="HS256"),
        "algorithm none": _encode({"sub": sub, "exp": later}, "", algorithm="none"),
        "another algorithm": _encode({"sub": sub, "exp": later}, jwt_secret, algorithm="HS512"),
    }
    drop_api_key(client)

    for name, token in tokens.items():
        response = client.get("/api/products", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 401, name
        assert response.json() == CREDENTIALS_ERROR, name


def test_a_bad_token_is_not_rescued_by_a_good_api_key(client: TestClient) -> None:
    response = client.get("/api/products", headers={"Authorization": "Bearer not-a-token"})

    assert response.status_code == 401


def test_deactivating_a_user_cuts_off_a_token_that_is_still_valid(
    client: TestClient, users: UserService, database_url: str
) -> None:
    user = create_user(users)
    headers = log_in(client, user.email)
    drop_api_key(client)
    assert client.get("/api/products", headers=headers).status_code == 200

    set_active(database_url, user.id, False)

    assert client.get("/api/products", headers=headers).status_code == 401


def test_me_returns_the_account_without_any_password_data(client: TestClient, users: UserService) -> None:
    user = create_user(users)
    headers = log_in(client, user.email)
    drop_api_key(client)

    response = client.get("/api/users/me", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"id", "email", "role", "isActive", "createdAt"}
    assert body["email"] == user.email
    assert body["role"] == "user"
    assert "password" not in response.text.lower()


def test_me_needs_a_person_and_the_api_key_alone_is_not_enough(client: TestClient) -> None:
    response = client.get("/api/users/me")

    assert response.status_code == 403
    assert response.json() == {"detail": "A user login is required, the API key is not enough"}


def create_body(**overrides: object) -> dict[str, object]:
    return {"email": new_email(), "password": PASSWORD, **overrides}


def test_an_admin_creates_a_user_who_can_log_in(client: TestClient, users: UserService) -> None:
    headers = log_in(client, create_user(users, Role.ADMIN).email)
    drop_api_key(client)
    body = create_body(email="  New.Person@Example.com ")

    response = client.post("/api/users", json=body, headers=headers)

    assert response.status_code == 201
    created = response.json()
    assert created["email"] == "new.person@example.com"
    assert created["role"] == "user"
    assert created["isActive"] is True
    assert "password" not in response.text.lower()
    assert log_in(client, "new.person@example.com")


def test_an_admin_can_create_another_admin(client: TestClient, users: UserService) -> None:
    headers = log_in(client, create_user(users, Role.ADMIN).email)
    drop_api_key(client)

    response = client.post("/api/users", json=create_body(role="admin"), headers=headers)

    assert response.status_code == 201
    assert response.json()["role"] == "admin"


def test_an_ordinary_user_and_the_api_key_cannot_create_users(client: TestClient, users: UserService) -> None:
    headers = log_in(client, create_user(users).email)

    as_user = client.post("/api/users", json=create_body(), headers=headers)
    with_key_only = client.post("/api/users", json=create_body())

    assert as_user.status_code == 403
    assert as_user.json() == {"detail": "Administrator rights are required"}
    assert with_key_only.status_code == 403


def test_a_taken_email_is_a_conflict_whatever_its_case(client: TestClient, users: UserService) -> None:
    headers = log_in(client, create_user(users, Role.ADMIN).email)
    drop_api_key(client)
    taken = create_user(users)

    response = client.post("/api/users", json=create_body(email=taken.email.upper()), headers=headers)

    assert response.status_code == 409
    assert response.json() == {"detail": "A user with this e-mail already exists"}


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({"email": "not-an-email", "password": PASSWORD}, {"email": "Неверный формат"}),
        ({"email": "a@example.com", "password": "short"}, {"password": "Пароль должен быть не короче 8 символов"}),
        ({"email": "a@example.com", "password": "x" * 129}, {"password": "Слишком длинное значение"}),
        ({"email": "a@example.com", "password": PASSWORD, "role": "root"}, {"role": "Недопустимое значение"}),
        ({"email": "a@example.com", "password": PASSWORD, "isStaff": True}, {"isStaff": "Неизвестное поле"}),
        ({}, {"email": "Обязательное поле", "password": "Обязательное поле"}),
    ],
)
def test_bad_user_bodies_are_422_with_the_field_names(
    client: TestClient, users: UserService, body: dict[str, Any], fields: dict[str, str]
) -> None:
    headers = log_in(client, create_user(users, Role.ADMIN).email)
    drop_api_key(client)

    response = client.post("/api/users", json=body, headers=headers)

    assert response.status_code == 422
    assert response.json() == {"error": "VALIDATION_ERROR", "fields": fields}


def test_only_a_hash_of_the_password_is_stored(users: UserService, database_url: str) -> None:
    user = create_user(users)

    with create_engine(database_url).connect() as connection:
        stored = connection.execute(
            text("SELECT password_hash FROM users WHERE id = :id"), {"id": user.id}
        ).scalar_one()

    assert stored.startswith("$argon2")
    assert PASSWORD not in stored
    assert PASSWORD not in repr(user) and user.password_hash not in repr(user)


def test_docs_offer_the_login_to_swagger(client: TestClient) -> None:
    drop_api_key(client)

    schemes = client.get("/openapi.json").json()["components"]["securitySchemes"].values()

    assert any(
        scheme["type"] == "oauth2" and scheme["flows"]["password"]["tokenUrl"] == "/api/auth/login"
        for scheme in schemes
    )


@pytest.mark.parametrize("secret", ["", "too-short"])
def test_the_app_refuses_to_start_without_a_long_enough_jwt_secret(secret: str) -> None:
    settings = Settings(auth=AuthSettings(key=SecretStr("an-api-key")), jwt=JwtSettings(secret=SecretStr(secret)))

    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        create_app(settings)


def test_create_admin_makes_an_administrator_who_can_log_in(
    client: TestClient, users: UserService, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=CREATE_ADMIN_LOGGER)
    email = new_email()

    assert create_admin([email, "--password-stdin"], users, io.StringIO(f"{PASSWORD}\n")) == 0

    assert email in caplog.text
    headers = log_in(client, email)
    drop_api_key(client)
    assert client.get("/api/users/me", headers=headers).json()["role"] == "admin"


def test_create_admin_reports_a_taken_email_and_a_weak_password(
    users: UserService, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=CREATE_ADMIN_LOGGER)
    email = new_email()
    assert create_admin([email, "--password-stdin"], users, io.StringIO(f"{PASSWORD}\n")) == 0
    caplog.clear()

    assert create_admin([email, "--password-stdin"], users, io.StringIO(f"{PASSWORD}\n")) == 1
    assert "already exists" in caplog.text

    caplog.clear()
    assert create_admin([new_email(), "--password-stdin"], users, io.StringIO("short\n")) == 1
    assert "password" in caplog.text


def test_create_admin_asks_twice_and_refuses_two_different_answers(
    users: UserService, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    answers = iter(["one password", "another password"])

    def fake_getpass(prompt: str = "") -> str:
        return next(answers)

    monkeypatch.setattr(getpass, "getpass", fake_getpass)
    caplog.set_level(logging.INFO, logger=CREATE_ADMIN_LOGGER)

    assert create_admin([new_email()], users) == 1

    assert "differ" in caplog.text


def test_a_user_can_change_their_password_and_old_refresh_tokens_are_revoked(
    client: TestClient, users: UserService
) -> None:
    user = create_user(users)
    first_login = client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD}).json()
    second_login = client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD}).json()
    headers = {"Authorization": f"Bearer {first_login['access_token']}"}
    drop_api_key(client)
    new_password = "new horse battery staple"

    response = client.post(
        "/api/users/me/password",
        json={"currentPassword": PASSWORD, "newPassword": new_password},
        headers=headers,
    )

    assert response.status_code == 204
    assert client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD}).status_code == 401
    assert client.post("/api/auth/login", data={"username": user.email, "password": new_password}).status_code == 200
    for session in (first_login, second_login):
        revoked = client.post("/api/auth/refresh", json={"refresh_token": session["refresh_token"]})
        assert revoked.status_code == 401


def test_password_change_needs_a_person_and_checks_both_fields(client: TestClient, users: UserService) -> None:
    assert (
        client.post("/api/users/me/password", json={"currentPassword": PASSWORD, "newPassword": PASSWORD}).status_code
        == 403
    )

    user = create_user(users)
    headers = log_in(client, user.email)
    drop_api_key(client)
    cases: list[tuple[dict[str, object], dict[str, str]]] = [
        (
            {"currentPassword": "wrong password", "newPassword": "new horse battery"},
            {"currentPassword": "Неверный текущий пароль"},
        ),
        (
            {"currentPassword": PASSWORD, "newPassword": "short"},
            {"newPassword": "Пароль должен быть не короче 8 символов"},
        ),
        (
            {"currentPassword": "wrong password", "newPassword": "short"},
            {
                "currentPassword": "Неверный текущий пароль",
                "newPassword": "Пароль должен быть не короче 8 символов",
            },
        ),
        (
            {"currentPassword": PASSWORD, "newPassword": "x" * 129},
            {"newPassword": "Слишком длинное значение"},
        ),
        (
            {"currentPassword": PASSWORD, "newPassword": PASSWORD, "confirm": PASSWORD},
            {"confirm": "Неизвестное поле"},
        ),
        ({}, {"currentPassword": "Обязательное поле", "newPassword": "Обязательное поле"}),
    ]

    for body, fields in cases:
        response = client.post("/api/users/me/password", json=body, headers=headers)

        assert response.status_code == 422, body
        assert response.json() == {"error": "VALIDATION_ERROR", "fields": fields}

    assert client.post("/api/auth/login", data={"username": user.email, "password": PASSWORD}).status_code == 200


def test_repeated_wrong_current_passwords_return_429(client: TestClient, users: UserService) -> None:
    alice = create_user(users)
    bob = create_user(users)
    alice_headers = log_in(client, alice.email)
    bob_headers = log_in(client, bob.email)
    drop_api_key(client)

    for _ in range(5):
        wrong = client.post(
            "/api/users/me/password",
            json={"currentPassword": "wrong password", "newPassword": "new horse battery"},
            headers=alice_headers,
        )
        assert wrong.status_code == 422

    blocked = client.post(
        "/api/users/me/password",
        json={"currentPassword": "wrong password", "newPassword": "new horse battery"},
        headers=alice_headers,
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert (
        client.post(
            "/api/users/me/password",
            json={"currentPassword": PASSWORD, "newPassword": "new horse battery"},
            headers=bob_headers,
        ).status_code
        == 204
    )


def test_only_an_admin_lists_users_newest_first_without_password_data(client: TestClient, users: UserService) -> None:
    admin = create_user(users, Role.ADMIN)
    ordinary = create_user(users)
    admin_headers = log_in(client, admin.email)
    user_headers = log_in(client, ordinary.email)

    assert client.get("/api/users").status_code == 403
    assert client.get("/api/users", headers=user_headers).status_code == 403
    drop_api_key(client)

    response = client.get("/api/users", headers=admin_headers)

    assert response.status_code == 200
    rows = response.json()
    ids = [row["id"] for row in rows]
    assert ids.index(str(ordinary.id)) < ids.index(str(admin.id))
    assert set(rows[0]) == {"id", "email", "role", "isActive", "createdAt"}
    assert "password" not in response.text.lower()


def test_an_admin_deactivates_and_reactivates_a_user_without_reviving_old_sessions(
    client: TestClient, users: UserService
) -> None:
    admin = create_user(users, Role.ADMIN)
    target = create_user(users)
    session = client.post("/api/auth/login", data={"username": target.email, "password": PASSWORD}).json()
    target_headers = {"Authorization": f"Bearer {session['access_token']}"}
    admin_headers = log_in(client, admin.email)
    drop_api_key(client)

    deactivated = client.patch(f"/api/users/{target.id}", json={"isActive": False}, headers=admin_headers)

    assert deactivated.status_code == 200
    assert deactivated.json()["isActive"] is False
    assert client.get("/api/products", headers=target_headers).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": session["refresh_token"]}).status_code == 401
    assert client.post("/api/auth/login", data={"username": target.email, "password": PASSWORD}).status_code == 401

    reactivated = client.patch(f"/api/users/{target.id}", json={"isActive": True}, headers=admin_headers)

    assert reactivated.status_code == 200
    assert reactivated.json()["isActive"] is True
    # Old refresh tokens stay dead even after the account is turned back on
    assert client.post("/api/auth/refresh", json={"refresh_token": session["refresh_token"]}).status_code == 401
    assert client.post("/api/auth/login", data={"username": target.email, "password": PASSWORD}).status_code == 200


def test_user_update_handles_roles_forbids_self_lockout_and_validates_body(
    client: TestClient, users: UserService
) -> None:
    admin = create_user(users, Role.ADMIN)
    ordinary = create_user(users)
    admin_headers = log_in(client, admin.email)
    user_headers = log_in(client, ordinary.email)

    assert client.patch(f"/api/users/{admin.id}", json={"isActive": False}).status_code == 403
    assert client.patch(f"/api/users/{admin.id}", json={"isActive": False}, headers=user_headers).status_code == 403
    drop_api_key(client)

    assert (
        client.patch(f"/api/users/{uuid.uuid4()}", json={"isActive": False}, headers=admin_headers).status_code == 404
    )
    assert client.patch(f"/api/users/{admin.id}", json={"isActive": False}, headers=admin_headers).status_code == 409
    assert client.patch(f"/api/users/{admin.id}", json={"role": "user"}, headers=admin_headers).status_code == 409

    promoted = client.patch(f"/api/users/{ordinary.id}", json={"role": "admin"}, headers=admin_headers)
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"
    assert client.get("/api/users", headers=user_headers).status_code == 200

    bad_cases: list[tuple[dict[str, object], dict[str, str]]] = [
        ({"isActive": None}, {"isActive": "Неверный тип значения"}),
        ({"isActive": "nope"}, {"isActive": "Неверный тип значения"}),
        ({"role": None}, {"role": "Недопустимое значение"}),
        ({"role": "owner"}, {"role": "Недопустимое значение"}),
        ({"email": "x@example.com"}, {"email": "Неизвестное поле"}),
    ]
    for body, fields in bad_cases:
        bad = client.patch(f"/api/users/{ordinary.id}", json=body, headers=admin_headers)
        assert bad.status_code == 422, body
        assert bad.json() == {"error": "VALIDATION_ERROR", "fields": fields}
