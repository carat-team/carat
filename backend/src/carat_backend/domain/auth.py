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
class TokenPair:
    """What a login or a refresh hands out: a short access token and a long refresh token."""

    access_token: str
    expires_in: int  # seconds
    refresh_token: str
    refresh_expires_in: int  # seconds


@dataclass(frozen=True)
class RefreshToken:
    """A stored refresh token. Only a hash of the token is kept, never the token itself."""

    id: uuid.UUID
    user_id: uuid.UUID
    # Every token handed out by one login belongs to one family; reuse of a spent token ends the whole family
    family_id: uuid.UUID
    session_started_at: datetime
    expires_at: datetime
    rotated_at: datetime | None
    revoked_at: datetime | None


def visible_owner_id(actor: User | None) -> uuid.UUID | None:
    """An ordinary user may only see and touch their own cards; admins and service keys see all."""
    if actor is None or actor.role is Role.ADMIN:
        return None
    return actor.id
