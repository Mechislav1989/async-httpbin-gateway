import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.gateway.application.schemas import ErrorDetail, ErrorResponse
from src.gateway.domain.exceptions import (
    GatewayError,
    GatewayOverloadedError,
    UpstreamBadResponseError,
    UpstreamTimeoutError,
    UpstreamUnavailableError,
)

logger = logging.getLogger(__name__)

_STATUS: dict[type[GatewayError], int] = {
    UpstreamBadResponseError: 502,
    UpstreamUnavailableError: 503,
    GatewayOverloadedError: 503,
    UpstreamTimeoutError: 504,
}

UPSTREAM_ERRORS: dict[int | str, dict[str, Any]] = {
    502: {"model": ErrorResponse, "description": "Upstream error or bad response"},
    503: {"model": ErrorResponse, "description": "Upstream unavailable or gateway overloaded"},
    504: {"model": ErrorResponse, "description": "Upstream timed out"},
}


async def gateway_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, GatewayError)
    status = _STATUS.get(type(exc), 502)
    logger.warning("request failed: %s (%s)", exc.code, exc.message)
    headers = {"Retry-After": "1"} if isinstance(exc, GatewayOverloadedError) else None
    body = ErrorResponse(error=ErrorDetail(code=exc.code, message=exc.message))
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(GatewayError, gateway_error_handler)
