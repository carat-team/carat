import uuid

from carat_algorithms.core import CheckResult
from fastapi import APIRouter

from carat_backend.rest.dependencies import ServicesDependency
from carat_backend.rest.schemas.checks import CheckRunOut
from carat_backend.rest.security import AccessPrincipal

router = APIRouter(prefix="/api/products/{product_id}/check", tags=["checks"])


@router.post("")
def check_product(
    product_id: uuid.UUID,
    services: ServicesDependency,
    principal: AccessPrincipal,
) -> list[CheckResult]:
    return services.checks.check(product_id, principal.user)


@router.get("/history")
def get_check_history(
    product_id: uuid.UUID,
    services: ServicesDependency,
    principal: AccessPrincipal,
) -> list[CheckRunOut]:
    """Return recorded check runs, newest first, with the card and photo metadata from each run."""
    return [CheckRunOut.from_domain(run) for run in services.checks.history(product_id, principal.user)]
