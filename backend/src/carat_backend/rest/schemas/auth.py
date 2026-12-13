from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from carat_backend.domain.auth import TokenPair


class TokenOut(BaseModel):
    """The OAuth2 token answer. Plain snake_case, not camelCase: Swagger and OAuth2 clients expect these names."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    refresh_token: str
    refresh_expires_in: int

    @classmethod
    def from_domain(cls, pair: TokenPair) -> "TokenOut":
        return cls(
            access_token=pair.access_token,
            expires_in=pair.expires_in,
            refresh_token=pair.refresh_token,
            refresh_expires_in=pair.refresh_expires_in,
        )


class RefreshRequest(BaseModel):
    """The body of /refresh and /logout. snake_case like the token answer."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(max_length=512)
