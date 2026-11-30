from typing import Literal

from pydantic import BaseModel

from carat_backend.domain.auth import AccessToken


class TokenOut(BaseModel):
    """The OAuth2 token answer. Plain snake_case, not camelCase: Swagger and OAuth2 clients expect these names."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int

    @classmethod
    def from_domain(cls, token: AccessToken) -> "TokenOut":
        return cls(access_token=token.token, expires_in=token.expires_in)
