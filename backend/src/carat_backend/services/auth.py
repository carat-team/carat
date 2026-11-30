import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import jwt
from pydantic import SecretStr

from carat_backend.domain.auth import AccessToken, User
from carat_backend.domain.errors import AuthenticationError
from carat_backend.services.users import UserService

ALGORITHM = "HS256"
CREDENTIALS_MESSAGE = "Invalid or missing credentials"

# PyJWT types its `key` with classes from the optional `cryptography` package. Without that package pyright (strict)
# cannot resolve them and reports every call as partially unknown. We only sign with HS256 and a str key, so the two
# calls get their real types here, in one place.
_jwt_encode = cast(Callable[..., str], jwt.encode)  # pyright: ignore[reportUnknownMemberType]
_jwt_decode = cast(Callable[..., dict[str, Any]], jwt.decode)  # pyright: ignore[reportUnknownMemberType]


class AuthService:
    """Logs people in and turns their token back into a user.

    The token carries only who the user is. Role and active flag are read from the database on every request,
    so deactivating a user or changing a role takes effect at once, not when the token expires.
    """

    def __init__(self, users: UserService, secret: SecretStr, lifetime: timedelta) -> None:
        self._users = users
        self._secret = secret.get_secret_value()
        self._lifetime = lifetime

    def login(self, email: str, password: str) -> AccessToken:
        user = self._users.authenticate(email, password)
        now = datetime.now(UTC)
        claims = {"sub": str(user.id), "iat": now, "exp": now + self._lifetime}
        token = _jwt_encode(claims, self._secret, algorithm=ALGORITHM)
        return AccessToken(token=token, expires_in=int(self._lifetime.total_seconds()))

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
