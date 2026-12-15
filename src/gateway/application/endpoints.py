from typing import Annotated

from fastapi import APIRouter, Body, Path, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import JsonValue
from starlette.background import BackgroundTask

from src.gateway.application.exception_handler import UPSTREAM_ERRORS
from src.gateway.application.schemas import (
    GetResponse,
    HealthResponse,
    PostResponse,
    _parse,
)
from src.gateway.dependencies import ServiceDep

router = APIRouter(tags=["Gateway"])

MAX_STREAM_BYTES = 100 * 1024


@router.get("/healthz", response_model=HealthResponse, tags=["service"])
async def healthz() -> HealthResponse:
    """Liveness probe. It deliberately does not touch the upstream."""
    return HealthResponse()


@router.get("/get", response_model=GetResponse, responses=UPSTREAM_ERRORS)
async def get_proxy(request: Request, service: ServiceDep) -> GetResponse:
    # multi_items() keeps repeated keys (?a=1&a=2); dict(query_params) would not.
    data = await service.get(request.query_params.multi_items())
    return _parse(GetResponse, data)


@router.post("/post", response_model=PostResponse, responses=UPSTREAM_ERRORS)
async def post_proxy(payload: Annotated[JsonValue, Body()], service: ServiceDep) -> PostResponse:
    data = await service.post(payload)
    return _parse(PostResponse, data)


@router.get("/html", response_class=HTMLResponse, responses=UPSTREAM_ERRORS)
async def html_proxy(service: ServiceDep) -> HTMLResponse:
    return HTMLResponse(await service.html())


@router.get(
    "/stream/{n}",
    response_class=StreamingResponse,
    responses={200: {"content": {"application/octet-stream": {}}}, **UPSTREAM_ERRORS},
)
async def stream_proxy(
    n: Annotated[int, Path(ge=0, le=MAX_STREAM_BYTES)], service: ServiceDep
) -> StreamingResponse:
    # Errors and bad statuses surface here, before any byte is sent to the client.
    upstream = await service.stream(n)
    return StreamingResponse(
        upstream.chunks(),
        media_type=upstream.content_type,
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(upstream.aclose),
    )
