"""Database schema: an EAV model with one row per card attribute (CARAT_MVP, sheet 04)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from carat_backend.domain.auth import Role
from carat_backend.domain.models import ProductStatus


class Base(DeclarativeBase):
    pass


class ProductRow(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'on_moderation', 'published', 'rejected')", name="ck_products_status"),
        CheckConstraint("(status = 'on_moderation') = (moderation_id IS NOT NULL)", name="ck_products_moderation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_products_owner_id_users", ondelete="SET NULL"), index=True, default=None
    )
    status: Mapped[str] = mapped_column(String(32), default=ProductStatus.DRAFT.value)
    moderation_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    attributes: Mapped[list["ProductAttributeRow"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="ProductAttributeRow.attribute_key"
    )
    photos: Mapped[list["PhotoRow"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="PhotoRow.created_at"
    )


class ProductAttributeRow(Base):
    """One card field: attribute_key is the API name (fullName, volume, ...), value_json its value."""

    __tablename__ = "product_attributes"

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    attribute_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_json: Mapped[Any] = mapped_column(JSONB)


class PhotoRow(Base):
    """Photo metadata. The image itself lives in object storage under object_key."""

    __tablename__ = "product_photos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    perspective: Mapped[str] = mapped_column(String(64))
    package_id: Mapped[str | None] = mapped_column(String(64))
    content_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    object_key: Mapped[str] = mapped_column(String(255), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProductStatusHistoryRow(Base):
    """An append-only record of every product status transition."""

    __tablename__ = "product_status_history"
    __table_args__ = (Index("ix_product_status_history_product_created", "product_id", "created_at", "id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32))
    submission_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())


class PhotoDeletionRow(Base):
    """A committed photo removal that still needs to reach object storage."""

    __tablename__ = "photo_deletions"

    object_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, server_default="0")
    retry_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class CheckRunRow(Base):
    """A snapshot of the card and the results produced by one check run."""

    __tablename__ = "product_check_runs"
    __table_args__ = (Index("ix_product_check_runs_product_id_checked_at_id", "product_id", "checked_at", "id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    product_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class UserRow(Base):
    """A person who can log in. The e-mail is stored in lower case; only a hash of the password is kept."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32), default=Role.USER.value)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RefreshTokenRow(Base):
    """A refresh token, stored as a SHA-256 hash. The token is random, so a plain hash is enough."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    session_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # Set when the token was exchanged for a new one; showing it again later means it was copied
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
