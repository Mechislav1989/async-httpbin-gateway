from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx
import pytest

from src.core.config import Settings
from src.main import create_app

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def make_client() -> Callable[..., AsyncIterator[httpx.AsyncClient]]:
    """Factory: an httpx client that talks to the gateway app over ASGI,
    with the upstream replaced by a MockTransport handler."""

    @asynccontextmanager
    async def _make_client(
        handler: Handler,
        *,
        retry_attempts: int = 3,
        retry_backoff: float = 0.0,
    ) -> AsyncIterator[httpx.AsyncClient]:
        settings = Settings(
            upstream_url="http://upstream.test",
            retry_attempts=retry_attempts,
            retry_backoff=retry_backoff,
        )
        app = create_app(settings, httpx.MockTransport(handler))
        # ASGITransport does not run the lifespan, so start it explicitly:
        # this creates the shared upstream client and app.state.service.
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://gateway.test",
            ) as client,
        ):
            yield client

    return _make_client

