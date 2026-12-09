import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from carat_backend.domain.auth import Role, User
from carat_backend.domain.errors import ConflictError
from carat_backend.storage.tables import UserRow


class UserRepository:
    """Users. Returns domain models, never ORM rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list(self) -> list[User]:
        rows = self._session.scalars(select(UserRow).order_by(UserRow.created_at.desc(), UserRow.id.desc()))
        return [_user(row) for row in rows]

    def get(self, user_id: uuid.UUID) -> User | None:
        row = self._session.get(UserRow, user_id)
        return _user(row) if row else None

    def get_by_email(self, email: str) -> User | None:
        row = self._session.scalars(select(UserRow).where(UserRow.email == email)).first()
        return _user(row) if row else None

    def add(self, email: str, password_hash: str, role: Role) -> User:
        row = UserRow(email=email, password_hash=password_hash, role=role.value)
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as error:
            # The unique index on the e-mail also catches two requests that race past a check
            raise ConflictError("A user with this e-mail already exists") from error
        self._session.refresh(row)
        return _user(row)

    def update(self, user_id: uuid.UUID, *, is_active: bool | None = None, role: Role | None = None) -> User | None:
        row = self._session.get(UserRow, user_id)
        if row is None:
            return None
        if is_active is not None:
            row.is_active = is_active
        if role is not None:
            row.role = role.value
        self._session.flush()
        return _user(row)

    def set_password_hash(self, user_id: uuid.UUID, password_hash: str) -> User | None:
        row = self._session.get(UserRow, user_id)
        if row is None:
            return None
        row.password_hash = password_hash
        self._session.flush()
        return _user(row)


def _user(row: UserRow) -> User:
    return User(
        id=row.id,
        email=row.email,
        role=Role(row.role),
        is_active=row.is_active,
        created_at=row.created_at,
        password_hash=row.password_hash,
    )
