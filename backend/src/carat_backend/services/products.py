from __future__ import annotations

import uuid
from typing import Any

from carat_backend.domain.auth import User, visible_owner_id
from carat_backend.domain.errors import InvalidInputError, NotFoundError, PermissionDeniedError
from carat_backend.domain.models import Product, ProductStatus, ProductStatusChange
from carat_backend.storage.database import SessionFactory
from carat_backend.storage.repositories.photo_deletions import PhotoDeletionRepository
from carat_backend.storage.repositories.products import ProductRepository
from carat_backend.storage.repositories.users import UserRepository

# Perfumery only: the TN VED group is filled in automatically (CARAT_MVP, sheet 01)
DEFAULT_ATTRIBUTES: dict[str, Any] = {"tnVedCode": "3303"}


class ProductService:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def delete(self, product_id: uuid.UUID, actor: User | None = None) -> None:
        with self._session_factory.begin() as session:
            photo_keys = ProductRepository(session).delete(product_id, visible_owner_id(actor))
            if photo_keys is None:
                raise NotFoundError(f"Product {product_id} not found")
            PhotoDeletionRepository(session).enqueue(photo_keys)

    def list(self, actor: User | None = None, *, owner_id: uuid.UUID | None = None) -> list[Product]:
        visible = visible_owner_id(actor)
        if visible is not None and owner_id is not None and owner_id != visible:
            raise PermissionDeniedError("Administrator rights are required")
        effective_owner_id = visible if visible is not None else owner_id
        with self._session_factory.begin() as session:
            return ProductRepository(session).list(effective_owner_id)

    def get(self, product_id: uuid.UUID, actor: User | None = None) -> Product:
        with self._session_factory.begin() as session:
            product = ProductRepository(session).get(product_id, visible_owner_id(actor))
        if product is None:
            raise NotFoundError(f"Product {product_id} not found")
        return product

    def create(self, attributes: dict[str, Any], actor: User | None = None) -> Product:
        """Create a draft. Any attribute may be missing: the form decides what is required."""
        owner_id = actor.id if actor is not None else None
        with self._session_factory.begin() as session:
            return ProductRepository(session).create(
                {**DEFAULT_ATTRIBUTES, **attributes}, owner_id=owner_id, actor_id=actor.id if actor else None
            )

    def update(self, product_id: uuid.UUID, changes: dict[str, Any], actor: User | None = None) -> Product:
        """Merge changed attributes into the card; a None value removes the attribute.

        An actual edit of a card that is not a draft returns it to draft and ends its moderation attempt.
        """
        visible = visible_owner_id(actor)
        with self._session_factory.begin() as session:
            product = ProductRepository(session).update_attributes(
                product_id, changes, visible, actor_id=actor.id if actor is not None else None
            )
        if product is None:
            raise NotFoundError(f"Product {product_id} not found")
        return product

    def set_owner(self, product_id: uuid.UUID, owner_id: uuid.UUID | None) -> Product:
        with self._session_factory.begin() as session:
            if owner_id is not None and UserRepository(session).get(owner_id) is None:
                raise NotFoundError(f"User {owner_id} not found")
            product = ProductRepository(session).set_owner(product_id, owner_id)
        if product is None:
            raise NotFoundError(f"Product {product_id} not found")
        return product

    def submit_for_moderation(self, product_id: uuid.UUID, actor: User) -> Product:
        """Submit a draft and issue an id for this exact moderation attempt. Only the owner's card qualifies."""
        submission_id = uuid.uuid4()
        return self._transition(
            product_id,
            expected_status=ProductStatus.DRAFT,
            new_status=ProductStatus.ON_MODERATION,
            actor=actor,
            moderation_id=submission_id,
            comment="Карточка отправлена на модерацию",
        )

    def approve(
        self,
        product_id: uuid.UUID,
        submission_id: uuid.UUID,
        actor: User,
        comment: str | None = None,
    ) -> Product:
        """Record an explicit moderator approval; check results do not decide this transition."""
        return self._transition(
            product_id,
            expected_status=ProductStatus.ON_MODERATION,
            new_status=ProductStatus.PUBLISHED,
            actor=actor,
            expected_moderation_id=submission_id,
            moderation_id=None,
            comment=_optional_comment(comment),
        )

    def reject(
        self,
        product_id: uuid.UUID,
        submission_id: uuid.UUID,
        actor: User,
        reason: str,
    ) -> Product:
        """Record an explicit moderator rejection and the explanation shown to the manufacturer."""
        reason = reason.strip()
        if not reason:
            raise InvalidInputError({"reason": "Укажите причину отклонения карточки"})
        return self._transition(
            product_id,
            expected_status=ProductStatus.ON_MODERATION,
            new_status=ProductStatus.REJECTED,
            actor=actor,
            expected_moderation_id=submission_id,
            moderation_id=None,
            comment=reason,
        )

    def withdraw(self, product_id: uuid.UUID, submission_id: uuid.UUID, actor: User) -> Product:
        """Withdraw the current moderation attempt and return the card to draft."""
        return self._transition(
            product_id,
            expected_status=ProductStatus.ON_MODERATION,
            new_status=ProductStatus.DRAFT,
            actor=actor,
            expected_moderation_id=submission_id,
            moderation_id=None,
            comment="Производитель отозвал карточку с модерации",
        )

    def status_history(self, product_id: uuid.UUID, actor: User | None = None) -> list[ProductStatusChange]:
        with self._session_factory.begin() as session:
            repository = ProductRepository(session)
            if repository.get(product_id, visible_owner_id(actor)) is None:
                raise NotFoundError(f"Product {product_id} not found")
            return repository.status_history(product_id)

    def _transition(
        self,
        product_id: uuid.UUID,
        *,
        expected_status: ProductStatus,
        new_status: ProductStatus,
        actor: User,
        moderation_id: uuid.UUID | None,
        expected_moderation_id: uuid.UUID | None = None,
        comment: str | None = None,
    ) -> Product:
        with self._session_factory.begin() as session:
            product = ProductRepository(session).transition_status(
                product_id,
                expected_status,
                new_status,
                owner_id=visible_owner_id(actor),
                actor_id=actor.id,
                moderation_id=moderation_id,
                expected_moderation_id=expected_moderation_id,
                comment=comment,
            )
        if product is None:
            raise NotFoundError(f"Product {product_id} not found")
        return product


def _optional_comment(comment: str | None) -> str | None:
    if comment is None:
        return None
    normalized = comment.strip()
    return normalized or None
