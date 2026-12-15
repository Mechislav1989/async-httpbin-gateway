"""End-to-end streaming tests on real sockets.

httpx.ASGITransport collects the whole response before returning it, so it cannot
show *when* the first byte arrives. Here the gateway and a fake upstream run on
real uvicorn servers inside the test's event loop.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
import pytest_asyncio
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import StreamingResponse
from starlette.routing import Route

from src.core.config import Settings
from src.main import create_app

FIRST = b"first-chunk;"
SECOND = b"second-chunk"
TIMEOUT = 5.0


@asynccontextmanager
async def serve(app) -> AsyncIterator[str]:
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="on")
    )
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            task.result()
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await task


@dataclass
class Setup:
    gateway_url: str
    release: asyncio.Event  # lets the upstream send its second chunk
    upstream_finished: asyncio.Event  # set when the upstream generator ends or is cancelled


@pytest_asyncio.fixture
async def setup() -> AsyncIterator[Setup]:
    release = asyncio.Event()
    upstream_finished = asyncio.Event()

    async def stream_bytes(request: Request) -> StreamingResponse:
        async def body() -> AsyncIterator[bytes]:
            try:
                yield FIRST
                await release.wait()
                yield SECOND
            finally:
                upstream_finished.set()

        return StreamingResponse(body(), media_type="application/octet-stream")

    upstream = Starlette(routes=[Route("/stream-bytes/{n:int}", stream_bytes)])
    async with serve(upstream) as upstream_url:
        settings = Settings(upstream_url=upstream_url, retry_backoff=0.0)
        async with serve(create_app(settings)) as gateway_url:
            yield Setup(gateway_url, release, upstream_finished)


async def test_first_bytes_reach_the_client_before_the_upstream_finishes(setup: Setup):
    async with (
        httpx.AsyncClient(timeout=TIMEOUT) as client,
        client.stream("GET", f"{setup.gateway_url}/stream/24") as response,
    ):
        assert response.status_code == 200
        chunks = response.aiter_raw()

        first = await asyncio.wait_for(anext(chunks), TIMEOUT)

        # We already hold the first bytes while the upstream is still mid-response.
        assert first == FIRST
        assert not setup.upstream_finished.is_set()

        setup.release.set()
        rest = b"".join([chunk async for chunk in chunks])

    assert rest == SECOND
    await asyncio.wait_for(setup.upstream_finished.wait(), TIMEOUT)


async def test_client_disconnect_closes_the_upstream_response(setup: Setup):
    async with (
        httpx.AsyncClient(timeout=TIMEOUT) as client,
        client.stream("GET", f"{setup.gateway_url}/stream/24") as response,
    ):
        first = await asyncio.wait_for(anext(response.aiter_raw()), TIMEOUT)
        assert first == FIRST
        assert not setup.upstream_finished.is_set()
    # Leaving the block closed the client connection. `release` is never set, so the
    # upstream can only finish if the gateway released its side of the connection.

    await asyncio.wait_for(setup.upstream_finished.wait(), TIMEOUT)
