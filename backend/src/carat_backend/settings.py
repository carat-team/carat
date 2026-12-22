"""Backend settings.

Non-secret settings live in a TOML file (backend/settings.toml, or the file named by SETTINGS_FILE).
The database and object storage connections come from environment variables (.env).
"""

import os
import tomllib
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict
from sqlalchemy import URL

DEFAULT_SETTINGS_FILE = Path("settings.toml")


class DatabaseSettings(BaseSettings):
    """DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD."""

    model_config = SettingsConfigDict(env_prefix="DB_")

    host: str = "localhost"
    port: int = 5432
    name: str = "carat"
    user: str = "carat"
    password: str = ""

    @property
    def url(self) -> URL:
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
        )


class ObjectStorageSettings(BaseSettings):
    """S3_ENDPOINT (host:port), S3_BUCKET, S3_SECURE, S3_ACCESS_KEY, S3_SECRET_KEY."""

    model_config = SettingsConfigDict(env_prefix="S3_")

    endpoint: str = "localhost:9000"
    bucket: str = "carat-photos"
    secure: bool = False
    access_key: str = ""
    secret_key: str = ""


class AuthSettings(BaseSettings):
    """API_KEY lets a service in without a login (an integration, for example). Empty means this way is off."""

    model_config = SettingsConfigDict(env_prefix="API_")

    # SecretStr keeps the key out of repr(), logs and test failure output
    key: SecretStr = SecretStr("")


class JwtSettings(BaseSettings):
    """JWT_SECRET signs the login tokens (at least 32 characters). The backend does not start without it."""

    model_config = SettingsConfigDict(env_prefix="JWT_")

    secret: SecretStr = SecretStr("")


class PhotoSettings(BaseModel):
    max_size_mb: int = 10
    cleanup_interval_seconds: int = Field(default=30, gt=0)
    cleanup_timeout_seconds: int = Field(default=3, gt=0)
    cleanup_retry_seconds: int = Field(default=300, gt=0)


class WeightsSettings(BaseSettings):
    """[weights] dir: the algorithms/weights/ directory; each model picks its own subdirectory."""

    model_config = SettingsConfigDict(env_prefix="WEIGHTS_", env_ignore_empty=True)

    dir: Path = Path("../algorithms/weights")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # WEIGHTS_DIR beats the settings file, the Docker image relies on it
        return env_settings, init_settings


class CheckSettings(BaseModel):
    # How many cards may run checks at the same time; heavy checks share one process
    concurrency: int = 2


class HealthSettings(BaseModel):
    # Time limit for each dependency probe of GET /health/ready, in seconds (libpq accepts 2 at the least)
    timeout_seconds: int = Field(default=3, ge=2)


class TokenSettings(BaseModel):
    # The access token is short, so a stolen one stops working soon; the refresh token keeps people logged in
    access_token_minutes: int = Field(default=15, ge=1)
    refresh_token_days: int = Field(default=7, ge=1)
    session_max_days: int = Field(default=30, ge=1)


class LoginSettings(BaseModel):
    # Caps failed password guesses within window_seconds before Argon2 runs
    max_attempts: int = Field(default=5, ge=1)
    max_ip_attempts: int = Field(default=20, ge=1)
    window_seconds: int = Field(default=300, ge=1)


class Settings(BaseModel):
    auth: AuthSettings = Field(default_factory=AuthSettings)
    jwt: JwtSettings = Field(default_factory=JwtSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    object_storage: ObjectStorageSettings = Field(default_factory=ObjectStorageSettings)
    photos: PhotoSettings = PhotoSettings()
    weights: WeightsSettings = Field(default_factory=WeightsSettings)
    checks: CheckSettings = CheckSettings()
    health: HealthSettings = HealthSettings()
    tokens: TokenSettings = TokenSettings()
    login: LoginSettings = LoginSettings()


def load_settings(path: Path) -> Settings:
    """Read a settings TOML file. A relative weights directory resolves against the file's directory."""
    settings = Settings.model_validate(tomllib.loads(path.read_text()))
    if settings.weights.dir.is_absolute():
        return settings
    weights = settings.weights.model_copy(update={"dir": path.parent / settings.weights.dir})
    return settings.model_copy(update={"weights": weights})


@lru_cache
def get_settings() -> Settings:
    return load_settings(Path(os.environ.get("SETTINGS_FILE", DEFAULT_SETTINGS_FILE)))
