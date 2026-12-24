import uuid

from carat_algorithms.core import CheckResult
from fastapi import APIRouter

from carat_backend.rest.dependencies import ServicesDependency
from carat_backend.rest.schemas.checks import CheckRunOut, CheckSelection
from carat_backend.rest.security import AccessPrincipal

router = APIRouter(prefix="/api", tags=["checks"])


@router.get("/checks")
def list_checks(services: ServicesDependency) -> list[str]:
    """Return the registered check IDs in execution order."""
    return services.checks.check_ids()


@router.post("/products/{product_id}/check")
def check_product(
    product_id: uuid.UUID,
    services: ServicesDependency,
    principal: AccessPrincipal,
    body: CheckSelection | None = None,
) -> list[CheckResult]:
    """Run only checkIds for this request. Omit the body to run every registered check."""
    return services.checks.check(product_id, principal.user, check_ids=body.check_ids if body else None)


@router.get("/products/{product_id}/check/history")
def get_check_history(
    product_id: uuid.UUID,
    services: ServicesDependency,
    principal: AccessPrincipal,
) -> list[CheckRunOut]:
    """Return recorded check runs, newest first, with the card and photo metadata from each run."""
    return [CheckRunOut.from_domain(run) for run in services.checks.history(product_id, principal.user)]
