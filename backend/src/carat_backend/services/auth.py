import hashlib
import secrets
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import jwt
from pydantic import SecretStr

from carat_backend.domain.auth import TokenPair, User
from carat_backend.domain.errors import AuthenticationError
from carat_backend.services.users import UserService
from carat_backend.storage.database import SessionFactory
from carat_backend.storage.repositories.refresh_tokens import RefreshTokenRepository
from carat_backend.storage.repositories.users import UserRepository

ALGORITHM = "HS256"
CREDENTIALS_MESSAGE = "Invalid or missing credentials"

# PyJWT types its `key` with classes from the optional `cryptography` package. Without that package pyright (strict)
# cannot resolve them and reports every call as partially unknown. We only sign with HS256 and a str key, so the two
# calls get their real types here, in one place.
_jwt_encode = cast(Callable[..., str], jwt.encode)  # pyright: ignore[reportUnknownMemberType]
_jwt_decode = cast(Callable[..., dict[str, Any]], jwt.decode)  # pyright: ignore[reportUnknownMemberType]
# Rows of tokens that ran out this long ago are deleted on the next login, so the table does not grow for ever
PURGE_AFTER = timedelta(days=1)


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
    ) -> None:
        self._users = users
        self._session_factory = session_factory
        self._secret = secret.get_secret_value()
        self._access_lifetime = access_lifetime
        self._refresh_lifetime = refresh_lifetime
        self._session_lifetime = session_lifetime

    def login(self, email: str, password: str) -> TokenPair:
        user = self._users.authenticate(email, password)
        now = datetime.now(UTC)
        with self._session_factory.begin() as session:
            tokens = RefreshTokenRepository(session)
            tokens.purge_expired(now - PURGE_AFTER)
            return self._issue(tokens, user, uuid.uuid4(), now, now)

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
