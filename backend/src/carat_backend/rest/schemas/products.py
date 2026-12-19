"""Product bodies. Field names, types and formats follow docs/api.md (CARAT_MVP, sheets 01 and 03)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from carat_backend.domain.models import Product, ProductStatus, ProductStatusChange
from carat_backend.rest.schemas.common import ApiModel
from carat_backend.rest.schemas.photos import PhotoOut, photo_url

CountryCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]


class Volume(ApiModel):
    value: float = Field(gt=0)
    unit: Literal["л", "мл", "г"]


class ProductAttributes(ApiModel):
    """Format checks only: any field may be missing in a draft, dictionary values are not restricted."""

    full_name: str | None = Field(default=None, max_length=250)
    tn_ved_code: str | None = None
    tn_ved_code10: str | None = Field(default=None, pattern=r"^\d{10}$")
    gtin: str | None = None
    brand: str | None = None
    country: list[CountryCode] | None = None
    perfumery_type: str | None = None
    volume: Volume | None = None
    package_type: str | None = None
    pack_material: str | None = None
    standard_number: list[str] | None = None


class ProductCreate(ApiModel):
    attributes: ProductAttributes = Field(default_factory=ProductAttributes)


class ProductUpdate(ApiModel):
    """Only the attributes present in the request change; null removes an attribute."""

    attributes: ProductAttributes


class ProductOwnerUpdate(ApiModel):
    """Assign a card to a user, or pass null to leave it without an owner."""

    owner_id: uuid.UUID | None


class ProductOut(ApiModel):
    id: uuid.UUID
    owner_id: uuid.UUID | None
    status: ProductStatus
    created_at: datetime
    updated_at: datetime
    moderation_id: uuid.UUID | None
    attributes: dict[str, Any]
    photos: list[PhotoOut]

    @classmethod
    def from_domain(cls, product: Product) -> "ProductOut":
        return cls(
            id=product.id,
            owner_id=product.owner_id,
            status=product.status,
            created_at=product.created_at,
            updated_at=product.updated_at,
            moderation_id=product.moderation_id,
            attributes=product.attributes,
            photos=[PhotoOut.from_domain(photo) for photo in product.photos],
        )


class ProductListItem(ApiModel):
    """One catalog row: the MVP fields (id, name, status) plus what the catalog table shows."""

    id: uuid.UUID
    name: str | None
    status: ProductStatus
    gtin: str | None
    brand: str | None
    created_at: datetime
    photo_url: str | None

    @classmethod
    def from_domain(cls, product: Product) -> "ProductListItem":
        return cls(
            id=product.id,
            name=product.attributes.get("fullName"),
            status=product.status,
            gtin=product.attributes.get("gtin"),
            brand=product.attributes.get("brand"),
            created_at=product.created_at,
            photo_url=photo_url(product.photos[0]) if product.photos else None,
        )


class ModerationAction(ApiModel):
    submission_id: uuid.UUID
    comment: str | None = Field(default=None, max_length=2000)


class ModerationSubmissionRef(ApiModel):
    submission_id: uuid.UUID


class ModerationRejection(ApiModel):
    submission_id: uuid.UUID
    reason: str = Field(min_length=1, max_length=2000)


class ProductStatusHistoryOut(ApiModel):
    id: uuid.UUID
    product_id: uuid.UUID
    from_status: ProductStatus | None
    to_status: ProductStatus
    submission_id: uuid.UUID | None
    actor_id: uuid.UUID | None
    comment: str | None
    created_at: datetime

    @classmethod
    def from_domain(cls, change: ProductStatusChange) -> "ProductStatusHistoryOut":
        return cls(
            id=change.id,
            product_id=change.product_id,
            from_status=change.from_status,
            to_status=change.to_status,
            submission_id=change.submission_id,
            actor_id=change.actor_id,
            comment=change.comment,
            created_at=change.created_at,
        )
