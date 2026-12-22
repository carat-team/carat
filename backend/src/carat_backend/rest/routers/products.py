import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Query, status

from carat_backend.rest.dependencies import ServicesDependency
from carat_backend.rest.schemas.products import (
    ModerationAction,
    ModerationRejection,
    ModerationSubmissionRef,
    ProductCreate,
    ProductListItem,
    ProductOut,
    ProductOwnerUpdate,
    ProductStatusHistoryOut,
    ProductUpdate,
)
from carat_backend.rest.security import AccessPrincipal, AdminUser, ManufacturerUser

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("")
def list_products(
    services: ServicesDependency,
    principal: AccessPrincipal,
    owner_id: Annotated[uuid.UUID | None, Query(alias="ownerId")] = None,
) -> list[ProductListItem]:
    return [
        ProductListItem.from_domain(product) for product in services.products.list(principal.user, owner_id=owner_id)
    ]


@router.post("", status_code=201)
def create_product(
    services: ServicesDependency,
    principal: AccessPrincipal,
    body: Annotated[ProductCreate | None, Body()] = None,
) -> ProductOut:
    attributes = (body or ProductCreate()).attributes.model_dump(by_alias=True, exclude_none=True)
    return ProductOut.from_domain(services.products.create(attributes, principal.user))


@router.get("/{product_id}")
def get_product(product_id: uuid.UUID, services: ServicesDependency, principal: AccessPrincipal) -> ProductOut:
    return ProductOut.from_domain(services.products.get(product_id, principal.user))


@router.patch("/{product_id}")
def update_product(
    product_id: uuid.UUID,
    body: ProductUpdate,
    services: ServicesDependency,
    principal: AccessPrincipal,
) -> ProductOut:
    changes = body.attributes.model_dump(by_alias=True, exclude_unset=True)
    return ProductOut.from_domain(services.products.update(product_id, changes, principal.user))


@router.put("/{product_id}/owner")
def set_product_owner(
    product_id: uuid.UUID,
    body: ProductOwnerUpdate,
    services: ServicesDependency,
    _admin: AdminUser,
) -> ProductOut:
    return ProductOut.from_domain(services.products.set_owner(product_id, body.owner_id))


@router.post("/{product_id}/submit")
def submit_product(
    product_id: uuid.UUID,
    services: ServicesDependency,
    manufacturer: ManufacturerUser,
) -> ProductOut:
    """Send a card for moderation. Only its owner may do so: an administrator of another card does not qualify."""
    return ProductOut.from_domain(services.products.submit_for_moderation(product_id, manufacturer))


@router.post("/{product_id}/approve")
def approve_product(
    product_id: uuid.UUID,
    body: ModerationAction,
    services: ServicesDependency,
    moderator: AdminUser,
) -> ProductOut:
    return ProductOut.from_domain(services.products.approve(product_id, body.submission_id, moderator, body.comment))


@router.post("/{product_id}/reject")
def reject_product(
    product_id: uuid.UUID,
    body: ModerationRejection,
    services: ServicesDependency,
    moderator: AdminUser,
) -> ProductOut:
    return ProductOut.from_domain(services.products.reject(product_id, body.submission_id, moderator, body.reason))


@router.post("/{product_id}/withdraw")
def withdraw_product(
    product_id: uuid.UUID,
    body: ModerationSubmissionRef,
    services: ServicesDependency,
    manufacturer: ManufacturerUser,
) -> ProductOut:
    return ProductOut.from_domain(services.products.withdraw(product_id, body.submission_id, manufacturer))


@router.get("/{product_id}/status-history")
def get_product_status_history(
    product_id: uuid.UUID,
    services: ServicesDependency,
    principal: AccessPrincipal,
) -> list[ProductStatusHistoryOut]:
    return [
        ProductStatusHistoryOut.from_domain(change)
        for change in services.products.status_history(product_id, principal.user)
    ]


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: uuid.UUID, services: ServicesDependency, principal: AccessPrincipal) -> None:
    services.products.delete(product_id, principal.user)
