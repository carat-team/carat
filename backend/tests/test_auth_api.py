import uuid
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from pydantic import SecretStr

from carat_backend.bootstrap import Services
from carat_backend.domain.errors import AuthenticationError, RateLimitExceededError
from carat_backend.rest.app import create_app
from carat_backend.rest.security import require_access
from carat_backend.services.auth import LoginRateLimiter
from carat_backend.services.users import UserService
from carat_backend.settings import JwtSettings, Settings
from carat_backend.storage.database import create_session_factory

PRODUCT_ID = uuid.uuid4()
PHOTO_ID = uuid.uuid4()

# Every route that needs a login; none of them may answer without one, whatever else is wrong with the request
PROTECTED_ROUTES = [
    ("GET", "/api/checks"),
    ("GET", "/api/products"),
    ("POST", "/api/products"),
    ("GET", f"/api/products/{PRODUCT_ID}"),
    ("PATCH", f"/api/products/{PRODUCT_ID}"),
    ("POST", f"/api/products/{PRODUCT_ID}/photos"),
    ("GET", f"/api/products/{PRODUCT_ID}/photos/{PHOTO_ID}/content"),
    ("DELETE", f"/api/products/{PRODUCT_ID}/photos/{PHOTO_ID}"),
    ("POST", f"/api/products/{PRODUCT_ID}/check"),
    ("GET", f"/api/products/{PRODUCT_ID}/check/history"),
    ("POST", f"/api/products/{PRODUCT_ID}/submit"),
    ("POST", f"/api/products/{PRODUCT_ID}/approve"),
    ("POST", f"/api/products/{PRODUCT_ID}/reject"),
    ("POST", f"/api/products/{PRODUCT_ID}/withdraw"),
    ("GET", f"/api/products/{PRODUCT_ID}/status-history"),
    ("GET", "/api/users/me"),
    ("POST", "/api/users/me/password"),
    ("GET", "/api/users"),
    ("POST", "/api/users"),
    ("PATCH", f"/api/users/{PRODUCT_ID}"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED_ROUTES)
def test_api_routes_reject_a_request_without_credentials(client: TestClient, method: str, path: str) -> None:
    del client.headers["X-API-Key"]

    response = client.request(method, path)

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or missing credentials"}
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_a_wrong_api_key_gets_the_same_answer_as_no_key(client: TestClient) -> None:
    key = client.headers["X-API-Key"]

    for wrong in ["", "wrong", key + "x", key[:-1], key.upper()]:
        response = client.get("/api/products", headers={"X-API-Key": wrong})

        assert response.status_code == 401, wrong
        assert response.json() == {"detail": "Invalid or missing credentials"}


def test_the_right_api_key_lets_a_service_through(client: TestClient) -> None:
    response = client.get("/api/products")

    assert response.status_code == 200
    assert response.json() == []


def test_without_an_api_key_on_the_server_the_key_login_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("API_KEY", raising=False)
    app = create_app(Settings(jwt=JwtSettings(secret=SecretStr("a-jwt-secret-with-at-least-32-characters"))))
    anonymous = TestClient(app)

    # An empty header must not match the empty key of a server that has none
    for value in ["", "anything", "None"]:
        response = anonymous.get("/api/products", headers={"X-API-Key": value})

        assert response.status_code == 401, value


def test_an_empty_key_never_matches_a_server_that_has_no_key() -> None:
    # FastAPI turns an empty header into "no header", so this is checked on the guard itself, not over HTTP
    request = cast(Request, SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(api_key=b""))))

    with pytest.raises(AuthenticationError):
        require_access(request, cast(Services, None), None, "")


def test_health_probes_need_no_credentials(client: TestClient) -> None:
    del client.headers["X-API-Key"]

    assert client.get("/health").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_docs_describe_both_ways_in_so_swagger_shows_the_authorize_button(client: TestClient) -> None:
    del client.headers["X-API-Key"]

    response = client.get("/openapi.json")

    assert response.status_code == 200
    schemes = list(response.json()["components"]["securitySchemes"].values())
    assert any(
        scheme["type"] == "apiKey" and scheme["in"] == "header" and scheme["name"] == "X-API-Key" for scheme in schemes
    )
    assert any(scheme["type"] == "oauth2" for scheme in schemes)


def test_the_secrets_come_from_the_environment_and_are_not_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY", "super-secret-value")
    monkeypatch.setenv("JWT_SECRET", "another-secret-value")

    settings = Settings()

    assert settings.auth.key.get_secret_value() == "super-secret-value"
    assert settings.jwt.secret.get_secret_value() == "another-secret-value"
    assert "super-secret-value" not in repr(settings)
    assert "another-secret-value" not in repr(settings)


def test_repeated_failed_logins_return_429_with_retry_after_while_other_users_can_still_log_in(
    client: TestClient, database_url: str
) -> None:
    users = UserService(create_session_factory(database_url))
    password = "correct horse battery"
    alice = users.create(f"{uuid.uuid4().hex[:12]}@example.com", password)
    bob = users.create(f"{uuid.uuid4().hex[:12]}@example.com", password)

    for attempt in range(5):
        email = alice.email.upper() if attempt % 2 else alice.email
        failed = client.post("/api/auth/login", data={"username": email, "password": "wrong password"})
        assert failed.status_code == 401

    blocked = client.post("/api/auth/login", data={"username": alice.email, "password": password})

    assert blocked.status_code == 429
    assert blocked.json() == {"detail": "Too many login attempts, try again later"}
    assert int(blocked.headers["Retry-After"]) >= 1
    assert client.post("/api/auth/login", data={"username": bob.email, "password": password}).status_code == 200


def test_login_limiter_isolates_ips_caps_password_spraying_and_expires() -> None:
    now = 100.0
    limiter = LoginRateLimiter(max_attempts=2, max_ip_attempts=3, window_seconds=60, clock=lambda: now)

    for email in ("admin@example.com", "ADMIN@example.com"):
        with pytest.raises(AuthenticationError), limiter.attempt(email, "203.0.113.10"):
            raise AuthenticationError("bad")

    with pytest.raises(RateLimitExceededError) as blocked, limiter.attempt("admin@example.com", "203.0.113.10"):
        pass
    assert blocked.value.retry_after == 60
    # Another IP trying the same account is not locked out by the attacker, and a good login refunds its slot
    with limiter.attempt("admin@example.com", "198.51.100.5"):
        pass

    # One more failure on a different account trips the per-IP spray cap (3 total from 203.0.113.10)
    with pytest.raises(AuthenticationError), limiter.attempt("other@example.com", "203.0.113.10"):
        raise AuthenticationError("bad")
    with pytest.raises(RateLimitExceededError), limiter.attempt("brand-new@example.com", "203.0.113.10"):
        pass

    # Once the window passes, attempts are allowed again
    now += 61.0
    with limiter.attempt("admin@example.com", "203.0.113.10"):
        pass
    with limiter.attempt("brand-new@example.com", "203.0.113.10"):
        pass


def test_login_limiter_reserves_slots_across_parallel_in_flight_requests() -> None:
    import threading
    from concurrent.futures import ThreadPoolExecutor

    limiter = LoginRateLimiter(max_attempts=3, max_ip_attempts=10, window_seconds=60)
    entered = threading.Barrier(4)
    release = threading.Event()

    def try_login() -> str:
        try:
            with limiter.attempt("alice@example.com", "203.0.113.10"):
                entered.wait(timeout=5)
                release.wait(timeout=5)
                raise AuthenticationError("bad")
        except RateLimitExceededError:
            return "limited"
        except AuthenticationError:
            return "failed"
        return "ok"

    with ThreadPoolExecutor(max_workers=8) as pool:
        first_three = [pool.submit(try_login) for _ in range(3)]
        entered.wait(timeout=5)
        extra = [pool.submit(try_login) for _ in range(5)]
        assert [future.result(timeout=5) for future in extra] == ["limited"] * 5
        release.set()
        assert [future.result(timeout=5) for future in first_three] == ["failed"] * 3
