import logging
import uuid
from typing import Any

from carat_backend.domain.auth import User, visible_owner_id
from carat_backend.domain.errors import NotFoundError, PermissionDeniedError
from carat_backend.domain.models import Product
from carat_backend.storage.database import SessionFactory
from carat_backend.storage.object_store import PhotoObjectStore
from carat_backend.storage.repositories.products import ProductRepository
from carat_backend.storage.repositories.users import UserRepository

logger = logging.getLogger(__name__)

# Perfumery only: the TN VED group is filled in automatically (CARAT_MVP, sheet 01)
DEFAULT_ATTRIBUTES: dict[str, Any] = {"tnVedCode": "3303"}


class ProductService:
    def __init__(self, session_factory: SessionFactory, store: PhotoObjectStore) -> None:
        self._session_factory = session_factory
        self._store = store

    def delete(self, product_id: uuid.UUID) -> None:
        with self._session_factory.begin() as session:
            photo_keys = ProductRepository(session).delete(product_id)
        if photo_keys is None:
            raise NotFoundError(f"Product {product_id} not found")

        # After the commit, storage failures cannot leave rows pointing to deleted files.
        for key in photo_keys:
            try:
                self._store.delete(key)
            except Exception:
                logger.warning("Could not remove photo object after product deletion")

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
            return ProductRepository(session).create({**DEFAULT_ATTRIBUTES, **attributes}, owner_id=owner_id)

    def update(self, product_id: uuid.UUID, changes: dict[str, Any], actor: User | None = None) -> Product:
        """Merge changed attributes into the card; a None value removes the attribute."""
        with self._session_factory.begin() as session:
            product = ProductRepository(session).update_attributes(product_id, changes, visible_owner_id(actor))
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
