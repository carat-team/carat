import re
import uuid
from datetime import UTC, datetime

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from carat_backend.domain.auth import Role, User
from carat_backend.domain.errors import AuthenticationError, ConflictError, InvalidInputError, NotFoundError
from carat_backend.storage.database import SessionFactory
from carat_backend.storage.repositories.refresh_tokens import RefreshTokenRepository
from carat_backend.storage.repositories.users import UserRepository

MIN_PASSWORD_LENGTH = 8
# One @, no spaces, a dot in the domain: enough to catch typos without pretending to validate every address
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# The same message for every failed login, so the answer never says which part was wrong
LOGIN_FAILED_MESSAGE = "Incorrect email or password"
CREDENTIALS_MESSAGE = "Invalid or missing credentials"

_hasher = PasswordHasher()
# Checked when the e-mail is unknown, so a login for a missing user takes as long as a wrong password
_DUMMY_HASH = _hasher.hash("password-that-belongs-to-nobody")


def _password_matches(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def normalize_email(email: str) -> str:
    return email.strip().lower()


class UserService:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def list(self) -> list[User]:
        with self._session_factory.begin() as session:
            return UserRepository(session).list()

    def create(self, email: str, password: str, role: Role = Role.USER) -> User:
        email = normalize_email(email)
        problems: dict[str, str] = {}
        if len(email) > 254 or not _EMAIL.match(email):
            problems["email"] = "Неверный формат"
        if len(password) < MIN_PASSWORD_LENGTH:
            problems["password"] = f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов"
        if problems:
            raise InvalidInputError(problems)
        password_hash = _hasher.hash(password)
        with self._session_factory.begin() as session:
            return UserRepository(session).add(email, password_hash, role)

    def get(self, user_id: uuid.UUID) -> User | None:
        with self._session_factory.begin() as session:
            return UserRepository(session).get(user_id)

    def update(
        self,
        user_id: uuid.UUID,
        actor_id: uuid.UUID,
        *,
        is_active: bool | None = None,
        role: Role | None = None,
    ) -> User:
        if user_id == actor_id:
            if is_active is False:
                raise ConflictError("An administrator cannot deactivate their own account")
            if role is Role.USER:
                raise ConflictError("An administrator cannot remove their own administrator rights")
        with self._session_factory.begin() as session:
            updated = UserRepository(session).update(user_id, is_active=is_active, role=role)
            if updated is None:
                raise NotFoundError(f"User {user_id} not found")
            if is_active is False:
                RefreshTokenRepository(session).revoke_user(user_id, datetime.now(UTC))
            return updated

    def authenticate(self, email: str, password: str) -> User:
        with self._session_factory.begin() as session:
            user = UserRepository(session).get_by_email(normalize_email(email))
        password_ok = _password_matches(password, user.password_hash if user else _DUMMY_HASH)
        if user is None or not password_ok or not user.is_active:
            raise AuthenticationError(LOGIN_FAILED_MESSAGE)
        return user

    def change_password(self, user_id: uuid.UUID, current_password: str, new_password: str) -> None:
        user = self.get(user_id)
        password_ok = _password_matches(current_password, user.password_hash if user else _DUMMY_HASH)
        if user is None or not user.is_active:
            raise AuthenticationError(CREDENTIALS_MESSAGE)
        problems: dict[str, str] = {}
        if not password_ok:
            problems["currentPassword"] = "Неверный текущий пароль"
        if len(new_password) < MIN_PASSWORD_LENGTH:
            problems["newPassword"] = f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов"
        if problems:
            raise InvalidInputError(problems)
        password_hash = _hasher.hash(new_password)
        with self._session_factory.begin() as session:
            updated = UserRepository(session).set_password_hash(user_id, password_hash)
            if updated is None or not updated.is_active:
                raise AuthenticationError(CREDENTIALS_MESSAGE)
            RefreshTokenRepository(session).revoke_user(user_id, datetime.now(UTC))
