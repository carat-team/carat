from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from carat_backend.domain.errors import ConflictError
from carat_backend.domain.models import (
    PRODUCT_STATUS_TRANSITIONS,
    Photo,
    Product,
    ProductStatus,
    ProductStatusChange,
)
from carat_backend.storage.tables import (
    PhotoRow,
    ProductAttributeRow,
    ProductRow,
    ProductStatusHistoryRow,
)


class ProductRepository:
    """Products with their attributes, photos and status history. Returns domain models, never ORM rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list(self, owner_id: uuid.UUID | None = None) -> list[Product]:
        statement = select(ProductRow).order_by(ProductRow.created_at.desc())
        if owner_id is not None:
            statement = statement.where(ProductRow.owner_id == owner_id)
        rows = self._session.scalars(statement)
        return [_product(row) for row in rows]

    def get(self, product_id: uuid.UUID, owner_id: uuid.UUID | None = None) -> Product | None:
        # A check needs the product and its relationships from the same PostgreSQL statement snapshot.
        row = self._session.get(
            ProductRow, product_id, options=(joinedload(ProductRow.attributes), joinedload(ProductRow.photos))
        )
        if row is None or (owner_id is not None and row.owner_id != owner_id):
            return None
        return _product(row)

    def create(
        self, attributes: dict[str, Any], owner_id: uuid.UUID | None = None, actor_id: uuid.UUID | None = None
    ) -> Product:
        row = ProductRow(
            owner_id=owner_id,
            attributes=[ProductAttributeRow(attribute_key=key, value_json=value) for key, value in attributes.items()],
            photos=[],
        )
        self._session.add(row)
        self._session.flush()
        self._session.add(
            ProductStatusHistoryRow(
                product_id=row.id,
                from_status=None,
                to_status=ProductStatus.DRAFT.value,
                actor_id=actor_id,
                comment="Карточка создана",
            )
        )
        self._session.flush()
        self._session.refresh(row)
        return _product(row)

    def update_attributes(
        self,
        product_id: uuid.UUID,
        changes: dict[str, Any],
        owner_id: uuid.UUID | None = None,
        actor_id: uuid.UUID | None = None,
    ) -> Product | None:
        """Apply changed fields atomically; an actual edit withdraws a card from moderation or publication."""
        row = self._locked_product(product_id)
        if row is None or (owner_id is not None and row.owner_id != owner_id):
            return None
        current = {attribute.attribute_key: attribute for attribute in row.attributes}
        changed = False
        for key, value in changes.items():
            if value is None:
                if key in current:
                    row.attributes.remove(current[key])
                    changed = True
            elif key in current:
                if current[key].value_json != value:
                    current[key].value_json = value
                    changed = True
            else:
                row.attributes.append(ProductAttributeRow(attribute_key=key, value_json=value))
                changed = True
        if not changed:
            return _product(row)
        self._return_to_draft(row, actor_id, "Карточка изменена")
        return self._touch(row)

    def set_owner(self, product_id: uuid.UUID, owner_id: uuid.UUID | None) -> Product | None:
        row = self._session.get(ProductRow, product_id, with_for_update=True)
        if row is None:
            return None
        row.owner_id = owner_id
        return self._touch(row)

    def transition_status(
        self,
        product_id: uuid.UUID,
        expected_status: ProductStatus,
        new_status: ProductStatus,
        *,
        owner_id: uuid.UUID | None,
        actor_id: uuid.UUID,
        moderation_id: uuid.UUID | None,
        expected_moderation_id: uuid.UUID | None = None,
        comment: str | None = None,
    ) -> Product | None:
        """Apply one explicit lifecycle transition while holding a row lock."""
        if new_status not in PRODUCT_STATUS_TRANSITIONS[expected_status]:
            raise ValueError(f"Unsupported product status transition: {expected_status.value} -> {new_status.value}")
        if (new_status is ProductStatus.ON_MODERATION) != (moderation_id is not None):
            raise ValueError("A moderation id must exist exactly while the product is on moderation")
        row = self._locked_product(product_id)
        if row is None or (owner_id is not None and row.owner_id != owner_id):
            return None
        if ProductStatus(row.status) is not expected_status:
            raise ConflictError(f"Cannot change product status from {row.status} to {new_status.value}")
        if expected_status is ProductStatus.ON_MODERATION:
            if expected_moderation_id is None or row.moderation_id != expected_moderation_id:
                raise ConflictError("The moderation submission is no longer current")
        elif expected_moderation_id is not None:
            raise ConflictError("A moderation submission id is only valid for a card on moderation")

        previous_status = ProductStatus(row.status)
        row.status = new_status.value
        row.moderation_id = moderation_id
        self._session.add(
            ProductStatusHistoryRow(
                product_id=row.id,
                from_status=previous_status.value,
                to_status=new_status.value,
                submission_id=expected_moderation_id or moderation_id,
                actor_id=actor_id,
                comment=comment,
            )
        )
        return self._touch(row)

    def status_history(self, product_id: uuid.UUID) -> list[ProductStatusChange]:
        rows = self._session.scalars(
            select(ProductStatusHistoryRow)
            .where(ProductStatusHistoryRow.product_id == product_id)
            .order_by(ProductStatusHistoryRow.created_at, ProductStatusHistoryRow.id)
        )
        return [_status_change(row) for row in rows]

    def delete(self, product_id: uuid.UUID, owner_id: uuid.UUID | None = None) -> tuple[str, ...] | None:
        row = self._locked_product(product_id)
        if row is None or (owner_id is not None and row.owner_id != owner_id):
            return None
        photo_keys = tuple(photo.object_key for photo in row.photos)
        self._session.delete(row)
        return photo_keys

    def add_photo(
        self, photo: Photo, owner_id: uuid.UUID | None = None, actor_id: uuid.UUID | None = None
    ) -> Photo | None:
        row = self._locked_product(photo.product_id)
        if row is None or (owner_id is not None and row.owner_id != owner_id):
            return None
        row.photos.append(
            PhotoRow(
                id=photo.id,
                perspective=photo.perspective,
                package_id=photo.package_id,
                content_type=photo.content_type,
                size_bytes=photo.size_bytes,
                object_key=photo.object_key,
            )
        )
        self._return_to_draft(row, actor_id, "Фотографии карточки изменены")
        self._touch(row)
        return photo

    def get_photo(self, product_id: uuid.UUID, photo_id: uuid.UUID, owner_id: uuid.UUID | None = None) -> Photo | None:
        row = self._session.get(PhotoRow, photo_id)
        if row is None or row.product_id != product_id:
            return None
        if owner_id is not None:
            product = self._session.get(ProductRow, product_id)
            if product is None or product.owner_id != owner_id:
                return None
        return _photo(row)

    def delete_photo(
        self,
        product_id: uuid.UUID,
        photo_id: uuid.UUID,
        owner_id: uuid.UUID | None = None,
        actor_id: uuid.UUID | None = None,
    ) -> Photo | None:
        product = self._locked_product(product_id)
        if product is None or (owner_id is not None and product.owner_id != owner_id):
            return None
        row = self._session.get(PhotoRow, photo_id)
        if row is None or row.product_id != product_id:
            return None
        photo = _photo(row)
        self._session.delete(row)
        self._return_to_draft(product, actor_id, "Фотографии карточки изменены")
        self._touch(product)
        return photo

    def _locked_product(self, product_id: uuid.UUID) -> ProductRow | None:
        return self._session.scalar(select(ProductRow).where(ProductRow.id == product_id).with_for_update())

    def _return_to_draft(self, row: ProductRow, actor_id: uuid.UUID | None, comment: str) -> None:
        current_status = ProductStatus(row.status)
        if current_status is ProductStatus.DRAFT:
            return
        if ProductStatus.DRAFT not in PRODUCT_STATUS_TRANSITIONS[current_status]:
            raise ValueError(f"Unsupported product status transition: {current_status.value} -> draft")
        self._session.add(
            ProductStatusHistoryRow(
                product_id=row.id,
                from_status=current_status.value,
                to_status=ProductStatus.DRAFT.value,
                submission_id=row.moderation_id,
                actor_id=actor_id,
                comment=comment,
            )
        )
        row.status = ProductStatus.DRAFT.value
        row.moderation_id = None

    def _touch(self, row: ProductRow) -> Product:
        # Attribute and photo rows change without touching the products row, so bump updated_at by hand
        row.updated_at = func.now()  # pyright: ignore[reportAttributeAccessIssue]
        self._session.flush()
        self._session.refresh(row)
        return _product(row)


def _product(row: ProductRow) -> Product:
    return Product(
        id=row.id,
        status=ProductStatus(row.status),
        created_at=row.created_at,
        updated_at=row.updated_at,
        attributes={attribute.attribute_key: attribute.value_json for attribute in row.attributes},
        photos=tuple(_photo(photo) for photo in row.photos),
        owner_id=row.owner_id,
        moderation_id=row.moderation_id,
    )


def _photo(row: PhotoRow) -> Photo:
    return Photo(
        id=row.id,
        product_id=row.product_id,
        perspective=row.perspective,
        package_id=row.package_id,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
        object_key=row.object_key,
    )


def _status_change(row: ProductStatusHistoryRow) -> ProductStatusChange:
    return ProductStatusChange(
        id=row.id,
        product_id=row.product_id,
        from_status=ProductStatus(row.from_status) if row.from_status is not None else None,
        to_status=ProductStatus(row.to_status),
        submission_id=row.submission_id,
        actor_id=row.actor_id,
        comment=row.comment,
        created_at=row.created_at,
    )
