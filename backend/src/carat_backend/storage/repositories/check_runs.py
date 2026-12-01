import uuid

from carat_algorithms.core import CheckResult
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from carat_backend.domain.errors import NotFoundError
from carat_backend.domain.models import CheckRun, Product
from carat_backend.storage.tables import CheckRunRow, ProductRow

PRODUCT_SNAPSHOT = TypeAdapter(Product)
CHECK_RESULTS = TypeAdapter(list[CheckResult])


class CheckRunRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, product: Product, results: list[CheckResult]) -> None:
        parent_id = self._session.scalar(
            select(ProductRow.id).where(ProductRow.id == product.id).with_for_update(read=True, key_share=True)
        )
        if parent_id is None:
            raise NotFoundError(f"Product {product.id} not found")
        self._session.add(
            CheckRunRow(
                product_id=product.id,
                product_snapshot=PRODUCT_SNAPSHOT.dump_python(product, mode="json"),
                results=CHECK_RESULTS.dump_python(results, mode="json"),
            )
        )

    def list(self, product_id: uuid.UUID) -> list[CheckRun]:
        rows = self._session.scalars(
            select(CheckRunRow)
            .where(CheckRunRow.product_id == product_id)
            .order_by(CheckRunRow.checked_at.desc(), CheckRunRow.id.desc())
        )
        return [
            CheckRun(
                id=row.id,
                checked_at=row.checked_at,
                product=PRODUCT_SNAPSHOT.validate_python(row.product_snapshot),
                results=CHECK_RESULTS.validate_python(row.results),
            )
            for row in rows
        ]
