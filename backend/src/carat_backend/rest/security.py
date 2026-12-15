"""Who may call the API: a service with the API key, or a person with a login token."""

import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer

from carat_backend.domain.auth import Role, User
from carat_backend.domain.errors import AuthenticationError, PermissionDeniedError
from carat_backend.rest.dependencies import ServicesDependency
from carat_backend.services.auth import CREDENTIALS_MESSAGE

API_KEY_HEADER = "X-API-Key"

# auto_error is off so that every failure gets the same answer, and both schemes show up in /docs
_api_key_header = APIKeyHeader(
    name=API_KEY_HEADER, auto_error=False, description="Only works when API_KEY is set on the server"
)
_bearer = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


@dataclass(frozen=True)
class Principal:
    """The caller: a person who logged in, or a service that came with the API key (then there is no user)."""

    user: User | None


def require_access(
    request: Request,
    services: ServicesDependency,
    token: Annotated[str | None, Security(_bearer)],
    api_key: Annotated[str | None, Security(_api_key_header)],
) -> Principal:
    # A token wins when both are sent; a bad token is never ignored in favour of a good key
    if token is not None:
        return Principal(user=services.auth.user_for_token(token))
    expected: bytes = request.app.state.api_key
    # No key configured means this way in is off; without the `expected` check an empty header would match an empty key.
    # compare_digest takes the same time whichever character differs, so the key cannot be guessed one by one
    if expected and api_key is not None and secrets.compare_digest(api_key.encode(), expected):
        return Principal(user=None)
    raise AuthenticationError(CREDENTIALS_MESSAGE)


def require_user(principal: Annotated[Principal, Depends(require_access)]) -> User:
    if principal.user is None:
        raise PermissionDeniedError("A user login is required, the API key is not enough")
    return principal.user


def require_admin(user: Annotated[User, Depends(require_user)]) -> User:
    if user.role is not Role.ADMIN:
        raise PermissionDeniedError("Administrator rights are required")
    return user


def require_manufacturer(user: Annotated[User, Depends(require_user)]) -> User:
    if user.role is not Role.USER:
        raise PermissionDeniedError("Manufacturer rights are required")
    return user


AccessPrincipal = Annotated[Principal, Depends(require_access)]
CurrentUser = Annotated[User, Depends(require_user)]
ManufacturerUser = Annotated[User, Depends(require_manufacturer)]
AdminUser = Annotated[User, Depends(require_admin)]
