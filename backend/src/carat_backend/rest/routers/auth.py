from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm

from carat_backend.rest.dependencies import ServicesDependency
from carat_backend.rest.schemas.auth import RefreshRequest, TokenOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    services: ServicesDependency,
) -> TokenOut:
    """Log in with the e-mail in `username` and the password, both as a form. Returns an access and a refresh token."""
    client_ip = request.client.host if request.client else None
    return TokenOut.from_domain(services.auth.login(form.username, form.password, client_ip=client_ip))


@router.post("/refresh")
def refresh(body: RefreshRequest, services: ServicesDependency) -> TokenOut:
    """Exchange a refresh token for a new pair. The old refresh token stops working at once."""
    return TokenOut.from_domain(services.auth.refresh(body.refresh_token))


@router.post("/logout", status_code=204)
def logout(body: RefreshRequest, services: ServicesDependency) -> None:
    """End the session of this refresh token. The access token works until it runs out, at most a few minutes."""
    services.auth.logout(body.refresh_token)
