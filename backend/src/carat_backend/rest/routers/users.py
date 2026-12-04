import uuid

from fastapi import APIRouter

from carat_backend.domain.auth import Role
from carat_backend.rest.dependencies import ServicesDependency
from carat_backend.rest.schemas.users import PasswordChange, UserCreate, UserOut, UserUpdate
from carat_backend.rest.security import AdminUser, CurrentUser

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me")
def get_me(user: CurrentUser) -> UserOut:
    return UserOut.from_domain(user)


@router.post("/me/password", status_code=204)
def change_password(body: PasswordChange, services: ServicesDependency, user: CurrentUser) -> None:
    services.users.change_password(user.id, body.current_password, body.new_password)


@router.get("")
def list_users(services: ServicesDependency, admin: AdminUser) -> list[UserOut]:
    return [UserOut.from_domain(user) for user in services.users.list()]


@router.post("", status_code=201)
def create_user(body: UserCreate, services: ServicesDependency, admin: AdminUser) -> UserOut:
    """Only an administrator creates accounts: there is no open sign-up."""
    return UserOut.from_domain(services.users.create(body.email, body.password, Role(body.role)))


@router.patch("/{user_id}")
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    services: ServicesDependency,
    admin: AdminUser,
) -> UserOut:
    role = Role(body.role) if body.role is not None else None
    return UserOut.from_domain(services.users.update(user_id, admin.id, is_active=body.is_active, role=role))
