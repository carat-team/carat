from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from carat_backend.rest.dependencies import ServicesDependency
from carat_backend.rest.schemas.auth import TokenOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], services: ServicesDependency) -> TokenOut:
    """Log in with the e-mail in `username` and the password, both as a form. Returns a bearer token."""
    return TokenOut.from_domain(services.auth.login(form.username, form.password))
