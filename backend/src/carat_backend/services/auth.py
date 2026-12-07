import hashlib
import math
import secrets
import threading
import time
import uuid
from collections import OrderedDict, deque
from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import jwt
from pydantic import SecretStr

from carat_backend.domain.auth import TokenPair, User
from carat_backend.domain.errors import AuthenticationError, InvalidInputError, RateLimitExceededError
from carat_backend.services.users import UserService, normalize_email
from carat_backend.storage.database import SessionFactory
from carat_backend.storage.repositories.refresh_tokens import RefreshTokenRepository
from carat_backend.storage.repositories.users import UserRepository

ALGORITHM = "HS256"
CREDENTIALS_MESSAGE = "Invalid or missing credentials"
TOO_MANY_ATTEMPTS_MESSAGE = "Too many login attempts, try again later"
MAX_TRACKED_BUCKETS = 10_000

# PyJWT types its `key` with classes from the optional `cryptography` package. Without that package pyright (strict)
# cannot resolve them and reports every call as partially unknown. We only sign with HS256 and a str key, so the two
# calls get their real types here, in one place.
_jwt_encode = cast(Callable[..., str], jwt.encode)  # pyright: ignore[reportUnknownMemberType]
_jwt_decode = cast(Callable[..., dict[str, Any]], jwt.decode)  # pyright: ignore[reportUnknownMemberType]
# Rows of tokens that ran out this long ago are deleted on the next login, so the table does not grow for ever
PURGE_AFTER = timedelta(days=1)


class LoginRateLimiter:
    """In-process sliding-window cap on failed logins (the server runs a single worker).

    Tracks both the (client_ip, email) pair (stops guessing one person's password without letting an attacker on
    another IP lock the real owner out) and client_ip alone at a higher ceiling (stops spraying passwords across
    many accounts from one address). Keys are hashed so failed e-mails never sit in memory in plain text.
    """

    def __init__(
        self,
        max_attempts: int = 5,
        max_ip_attempts: int = 20,
        window_seconds: int = 300,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_attempts = max_attempts
        self._max_ip_attempts = max_ip_attempts
        self._window = float(window_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    @contextmanager
    def attempt(self, email: str, client_ip: str | None = None) -> Generator[None]:
        account_key = _account_bucket(email, client_ip)
        ip_key = _ip_bucket(client_ip)
        limits = [(account_key, self._max_attempts)]
        if ip_key is not None:
            limits.append((ip_key, self._max_ip_attempts))
        reserved_at = self._acquire(limits)
        try:
            yield
        except AuthenticationError:
            raise
        except BaseException:
            self._release([key for key, _ in limits], reserved_at)
            raise
        else:
            with self._lock:
                self._buckets.pop(account_key, None)
                if ip_key is not None:
                    self._discard(ip_key, reserved_at)

    @contextmanager
    def password_attempt(self, user_id: uuid.UUID) -> Generator[None]:
        user_key = _password_bucket(user_id)
        reserved_at = self._acquire([(user_key, self._max_attempts)])
        try:
            yield
        except AuthenticationError:
            raise
        except InvalidInputError as error:
            if "currentPassword" not in error.fields:
                with self._lock:
                    self._buckets.pop(user_key, None)
            raise
        except BaseException:
            self._release([user_key], reserved_at)
            raise
        else:
            with self._lock:
                self._buckets.pop(user_key, None)

    def _acquire(self, limits: list[tuple[str, int]]) -> float:
        now = self._clock()
        cutoff = now - self._window
        with self._lock:
            wait = 0
            for key, limit in limits:
                wait = max(wait, self._retry_after(key, limit, now, cutoff))
            if wait == 0:
                for key, _ in limits:
                    self._push(key, now, cutoff)
        if wait > 0:
            raise RateLimitExceededError(TOO_MANY_ATTEMPTS_MESSAGE, wait)
        return now

    def _release(self, keys: list[str], reserved_at: float) -> None:
        with self._lock:
            for key in keys:
                self._discard(key, reserved_at)

    def _discard(self, key: str, reserved_at: float) -> None:
        attempts = self._buckets.get(key)
        if attempts is None:
            return
        try:
            attempts.remove(reserved_at)
        except ValueError:
            return
        if not attempts:
            del self._buckets[key]

    def _retry_after(self, key: str, limit: int, now: float, cutoff: float) -> int:
        attempts = self._buckets.get(key)
        if attempts is None:
            return 0
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        if not attempts:
            del self._buckets[key]
            return 0
        if len(attempts) < limit:
            return 0
        blocking = attempts[len(attempts) - limit]
        return max(1, math.ceil(blocking + self._window - now))

    def _push(self, key: str, now: float, cutoff: float) -> None:
        attempts = self._buckets.get(key)
        if attempts is None:
            if len(self._buckets) >= MAX_TRACKED_BUCKETS:
                self._evict(cutoff)
            attempts = deque[float]()
            self._buckets[key] = attempts
        else:
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            self._buckets.move_to_end(key)
        attempts.append(now)

    def _evict(self, cutoff: float) -> None:
        expired = [key for key, queue in self._buckets.items() if not queue or queue[-1] <= cutoff]
        for key in expired:
            del self._buckets[key]
        while len(self._buckets) >= MAX_TRACKED_BUCKETS:
            self._buckets.popitem(last=False)


class AuthService:
    """Logs people in, keeps them logged in with refresh tokens, and turns an access token back into a user.

    The access token is a short-lived JWT that carries only who the user is. Role and active flag are read from the
    database on every request, so deactivating a user or changing a role takes effect at once.

    The refresh token is random, not a JWT. Only its hash is stored. Every refresh spends the token and hands out a
    new one of the same family; showing a spent token again means it was copied, so the whole family is revoked.
    """

    def __init__(
        self,
        users: UserService,
        session_factory: SessionFactory,
        secret: SecretStr,
        access_lifetime: timedelta,
        refresh_lifetime: timedelta,
        session_lifetime: timedelta = timedelta(days=30),
        limiter: LoginRateLimiter | None = None,
    ) -> None:
        self._users = users
        self._session_factory = session_factory
        self._secret = secret.get_secret_value()
        self._access_lifetime = access_lifetime
        self._refresh_lifetime = refresh_lifetime
        self._session_lifetime = session_lifetime
        self._limiter = limiter or LoginRateLimiter()

    def login(self, email: str, password: str, client_ip: str | None = None) -> TokenPair:
        with self._limiter.attempt(email, client_ip):
            user = self._users.authenticate(email, password)
        now = datetime.now(UTC)
        with self._session_factory.begin() as session:
            tokens = RefreshTokenRepository(session)
            tokens.purge_expired(now - PURGE_AFTER)
            return self._issue(tokens, user, uuid.uuid4(), now, now)

    def change_password(self, user_id: uuid.UUID, current_password: str, new_password: str) -> None:
        with self._limiter.password_attempt(user_id):
            self._users.change_password(user_id, current_password, new_password)

    def refresh(self, refresh_token: str) -> TokenPair:
        now = datetime.now(UTC)
        with self._session_factory.begin() as session:
            tokens = RefreshTokenRepository(session)
            stored = tokens.get_for_update(_hash(refresh_token))
            if (
                stored is None
                or stored.revoked_at is not None
                or stored.expires_at <= now
                or stored.session_started_at + self._session_lifetime <= now
            ):
                raise AuthenticationError(CREDENTIALS_MESSAGE)
            if stored.rotated_at is None:
                user = UserRepository(session).get(stored.user_id)
                if user is None or not user.is_active:
                    raise AuthenticationError(CREDENTIALS_MESSAGE)
                tokens.mark_rotated(stored.id, now)
                return self._issue(tokens, user, stored.family_id, stored.session_started_at, now)
            tokens.revoke_family(stored.family_id, now)
        # Only a reused token gets here, and the revoke above is committed by now. Raising inside the block
        # would have rolled it back
        raise AuthenticationError(CREDENTIALS_MESSAGE)

    def logout(self, refresh_token: str) -> None:
        """Ends the session the token belongs to. An unknown token is not an error: logging out twice is fine."""
        now = datetime.now(UTC)
        with self._session_factory.begin() as session:
            tokens = RefreshTokenRepository(session)
            stored = tokens.get_for_update(_hash(refresh_token))
            if stored is not None:
                tokens.revoke_family(stored.family_id, now)

    def user_for_token(self, token: str) -> User:
        try:
            # The algorithm is fixed here: a token that names another one, or "none", is rejected
            claims = _jwt_decode(token, self._secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
            user_id = uuid.UUID(claims["sub"])
        except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
            raise AuthenticationError(CREDENTIALS_MESSAGE) from None
        user = self._users.get(user_id)
        if user is None or not user.is_active:
            raise AuthenticationError(CREDENTIALS_MESSAGE)
        return user

    def _issue(
        self,
        tokens: RefreshTokenRepository,
        user: User,
        family_id: uuid.UUID,
        session_started_at: datetime,
        now: datetime,
    ) -> TokenPair:
        claims = {"sub": str(user.id), "iat": now, "exp": now + self._access_lifetime, "jti": uuid.uuid4().hex}
        access_token = _jwt_encode(claims, self._secret, algorithm=ALGORITHM)
        refresh_token = secrets.token_urlsafe(32)
        refresh_expires_at = min(now + self._refresh_lifetime, session_started_at + self._session_lifetime)
        tokens.add(user.id, family_id, _hash(refresh_token), session_started_at, refresh_expires_at)
        return TokenPair(
            access_token=access_token,
            expires_in=int(self._access_lifetime.total_seconds()),
            refresh_token=refresh_token,
            refresh_expires_in=max(1, int((refresh_expires_at - now).total_seconds())),
        )


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _account_bucket(email: str, client_ip: str | None) -> str:
    return "acct:" + _hash(f"{client_ip or ''}\0{normalize_email(email)}")


def _ip_bucket(client_ip: str | None) -> str | None:
    if not client_ip:
        return None
    return "ip:" + _hash(client_ip)


def _password_bucket(user_id: uuid.UUID) -> str:
    return "pwd:" + _hash(str(user_id))
