import uuid
from datetime import datetime
from typing import Any

from carat_algorithms.core import CheckResult

from carat_backend.domain.models import CheckRun, ProductStatus
from carat_backend.rest.schemas.common import ApiModel


class CheckSelection(ApiModel):
    """Непустой список уникальных идентификаторов из GET /api/checks."""

    check_ids: list[str]


class PhotoSnapshotOut(ApiModel):
    id: uuid.UUID
    perspective: str
    package_id: str | None
    content_type: str
    size_bytes: int


class ProductSnapshotOut(ApiModel):
    id: uuid.UUID
    owner_id: uuid.UUID | None = None
    status: ProductStatus
    created_at: datetime
    updated_at: datetime
    moderation_id: uuid.UUID | None
    attributes: dict[str, Any]
    photos: list[PhotoSnapshotOut]


class CheckRunOut(ApiModel):
    id: uuid.UUID
    checked_at: datetime
    product: ProductSnapshotOut
    results: list[CheckResult]
    results_by_field: dict[str, list[CheckResult]]

    @classmethod
    def from_domain(cls, run: CheckRun) -> "CheckRunOut":
        results_by_field: dict[str, list[CheckResult]] = {field: [] for field in run.product.attributes}
        results_by_field["photos"] = []
        for result in run.results:
            for field in result.field_refs:
                results_by_field.setdefault(field, []).append(result)
        return cls(
            id=run.id,
            checked_at=run.checked_at,
            product=ProductSnapshotOut.model_validate(run.product, from_attributes=True),
            results=run.results,
            results_by_field=results_by_field,
        )
