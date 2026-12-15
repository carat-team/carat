import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from carat_algorithms.core import CheckResult


class ProductStatus(StrEnum):
    DRAFT = "draft"
    ON_MODERATION = "on_moderation"
    PUBLISHED = "published"
    REJECTED = "rejected"


PRODUCT_STATUS_TRANSITIONS: dict[ProductStatus, frozenset[ProductStatus]] = {
    ProductStatus.DRAFT: frozenset({ProductStatus.ON_MODERATION}),
    ProductStatus.ON_MODERATION: frozenset({ProductStatus.DRAFT, ProductStatus.PUBLISHED, ProductStatus.REJECTED}),
    ProductStatus.PUBLISHED: frozenset({ProductStatus.DRAFT}),
    ProductStatus.REJECTED: frozenset({ProductStatus.DRAFT}),
}


@dataclass(frozen=True)
class Photo:
    id: uuid.UUID
    product_id: uuid.UUID
    perspective: str
    package_id: str | None
    content_type: str
    size_bytes: int
    object_key: str


@dataclass(frozen=True)
class Product:
    id: uuid.UUID
    status: ProductStatus
    created_at: datetime
    updated_at: datetime
    # Card fields keyed by their API names (fullName, volume, ...), values as stored JSON
    attributes: dict[str, Any]
    photos: tuple[Photo, ...]
    owner_id: uuid.UUID | None = None
    # Non-null only while this exact version is waiting for a moderator
    moderation_id: uuid.UUID | None = None


@dataclass(frozen=True)
class ProductStatusChange:
    id: uuid.UUID
    product_id: uuid.UUID
    from_status: ProductStatus | None
    to_status: ProductStatus
    submission_id: uuid.UUID | None
    actor_id: uuid.UUID | None
    comment: str | None
    created_at: datetime


@dataclass(frozen=True)
class CheckRun:
    id: uuid.UUID
    checked_at: datetime
    product: Product
    results: list[CheckResult]
