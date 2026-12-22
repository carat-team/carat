"""Composition root: builds the services once from settings.

Every API adapter (the REST app today, a gRPC server later) gets its services from build_services(),
so the adapters stay thin and share one behaviour.
"""

from dataclasses import dataclass
from datetime import timedelta

from carat_algorithms.core import get_checks

from carat_backend.services.auth import AuthService, LoginRateLimiter
from carat_backend.services.checks import CheckRunner, CheckService
from carat_backend.services.health import HealthService
from carat_backend.services.photo_cleanup import PhotoCleanupService
from carat_backend.services.photos import PhotoService
from carat_backend.services.products import ProductService
from carat_backend.services.users import UserService
from carat_backend.settings import Settings
from carat_backend.storage.database import create_session_factory
from carat_backend.storage.health import create_database_probe, create_object_store_probe
from carat_backend.storage.object_store import create_cleanup_store, create_photo_object_store


@dataclass(frozen=True)
class Services:
    products: ProductService
    photos: PhotoService
    checks: CheckService
    health: HealthService
    users: UserService
    auth: AuthService
    photo_cleanup: PhotoCleanupService


def build_services(settings: Settings) -> Services:
    session_factory = create_session_factory(settings.database.url)
    store = create_photo_object_store(settings.object_storage)
    products = ProductService(session_factory)
    users = UserService(session_factory)
    probe_timeout = settings.health.timeout_seconds
    return Services(
        products=products,
        photos=PhotoService(session_factory, store, settings.photos.max_size_mb * 1024 * 1024),
        photo_cleanup=PhotoCleanupService(
            session_factory,
            create_cleanup_store(settings.object_storage, settings.photos.cleanup_timeout_seconds),
            settings.photos.cleanup_retry_seconds,
        ),
        checks=CheckService(
            products, store, CheckRunner(get_checks(settings.weights.dir)), session_factory, settings.checks.concurrency
        ),
        health=HealthService(
            {
                "database": create_database_probe(settings.database.url, probe_timeout),
                "object_storage": create_object_store_probe(settings.object_storage, probe_timeout),
            },
            probe_timeout,
        ),
        users=users,
        auth=AuthService(
            users,
            session_factory,
            settings.jwt.secret,
            timedelta(minutes=settings.tokens.access_token_minutes),
            timedelta(days=settings.tokens.refresh_token_days),
            timedelta(days=settings.tokens.session_max_days),
            LoginRateLimiter(
                settings.login.max_attempts,
                settings.login.max_ip_attempts,
                settings.login.window_seconds,
            ),
        ),
    )
