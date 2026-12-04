import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from carat_backend.domain.auth import Role, User
from carat_backend.rest.schemas.common import ApiModel


class UserCreate(ApiModel):
    """Format limits only; the e-mail format and the minimum password length are checked by the service."""

    email: str = Field(max_length=254)
    password: str = Field(max_length=128)
    role: Literal["admin", "user"] = "user"


class PasswordChange(ApiModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)


class UserOut(ApiModel):
    id: uuid.UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime

    @classmethod
    def from_domain(cls, user: User) -> "UserOut":
        return cls(id=user.id, email=user.email, role=user.role, is_active=user.is_active, created_at=user.created_at)
