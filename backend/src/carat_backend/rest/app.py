import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from starlette.concurrency import run_in_threadpool

from carat_backend.bootstrap import build_services
from carat_backend.rest.errors import register_error_handlers
from carat_backend.rest.routers import auth, checks, health, photos, products, users
from carat_backend.rest.security import require_access
from carat_backend.services.photo_cleanup import cleanup_error_code
from carat_backend.settings import Settings, get_settings

MIN_JWT_SECRET_LENGTH = 32
logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if len(settings.jwt.secret.get_secret_value()) < MIN_JWT_SECRET_LENGTH:
        raise RuntimeError(
            f"JWT_SECRET is missing or shorter than {MIN_JWT_SECRET_LENGTH} characters: login tokens could be forged. "
            "Set it in .env (openssl rand -hex 32)"
        )
    services = build_services(settings)
    cleanup_interval = settings.photos.cleanup_interval_seconds

    async def clean_photos() -> None:
        while True:
            await asyncio.sleep(cleanup_interval)
            try:
                await run_in_threadpool(services.photo_cleanup.run_once)
            except Exception as error:
                logger.warning("Photo cleanup cycle failed (%s); will retry", cleanup_error_code(error))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        task = asyncio.create_task(clean_photos())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="Carat", lifespan=lifespan)
    # An empty API key switches the key login off: then only people with a token get in
    app.state.api_key = settings.auth.key.get_secret_value().encode()
    app.state.services = services
    register_error_handlers(app)
    # Open: the health probes of an orchestrator cannot log in, and the login itself. The users router checks
    # the caller in each handler
    for module in (health, auth, users):
        app.include_router(module.router)
    # Everything else needs a login token or, when API_KEY is set, the key
    for module in (products, photos, checks):
        app.include_router(module.router, dependencies=[Depends(require_access)])
    return app
