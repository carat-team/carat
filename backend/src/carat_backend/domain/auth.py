"""People and access: who can log in and what they may do."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    USER = "user"


@dataclass(frozen=True)
class User:
    id: uuid.UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime
    # Never printed: a hash in a log or a failed test is still a leak
    password_hash: str = field(repr=False)


@dataclass(frozen=True)
class AccessToken:
    token: str
    expires_in: int  # seconds
