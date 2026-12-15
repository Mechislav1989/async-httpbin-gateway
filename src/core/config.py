from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Global application settings."""

    # Base address of the upstream. The default is the httpbin from docker-compose.
    upstream_url: str = "http://httpbin"

    # Timeouts, seconds. They are per stage: for a streamed body `read_timeout`
    # is an idle timeout between chunks, not a deadline for the whole body.
    connect_timeout: float = Field(default=2.0, gt=0)
    read_timeout: float = Field(default=5.0, gt=0)
    write_timeout: float = Field(default=5.0, gt=0)
    pool_timeout: float = Field(default=1.0, gt=0)

    # Connection pool. When it is exhausted a request waits at most `pool_timeout`
    # and then fails fast (503) instead of queueing without bound.
    max_connections: int = Field(default=100, ge=1)
    max_keepalive_connections: int = Field(default=20, ge=0)

    # Retries apply only to idempotent GET requests and only to connection errors
    # and upstream 502/503/504. `retry_attempts` is the total number of attempts.
    retry_attempts: int = Field(default=3, ge=1)
    retry_backoff: float = Field(default=0.1, ge=0)

    log_level: str = "INFO"

    version: str = "1.0.0"

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)


settings = Settings()
