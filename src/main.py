import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI

from src.core.config import Settings, settings
from src.core.dependencies import build_client
from src.core.upstream import HttpbinClient
from src.gateway.application.endpoints import router
from src.gateway.application.exception_handler import register_exception_handlers
from src.gateway.service.gateway import GatewayService


def create_app(settings: Settings = settings, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """
    Create and return a FastAPI application instance.

    Returns:
        FastAPI: An instance of the FastAPI application.
    """
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # One shared client for the whole process: connections are pooled and reused.
        async with build_client(settings, transport) as client:
            upstream = HttpbinClient(
                client,
                retry_attempts=settings.retry_attempts,
                retry_backoff_factor=settings.retry_backoff,
            )
            app.state.service = GatewayService(upstream)
            yield

    app_configs: dict[str, Any] = {
        "title": "Asynchronous HTTPBin Gateway",
        "version": settings.version,
        "lifespan": lifespan,
    }

    app = FastAPI(**app_configs)

    # Additional configuration or middleware can be added here if needed

    app.include_router(router)
    register_exception_handlers(app)

    return app


app = create_app()
