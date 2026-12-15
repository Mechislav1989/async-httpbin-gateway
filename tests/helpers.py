from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx


class ChunkStream(httpx.AsyncByteStream):
    """A mocked upstream body that records whether it was closed."""

    def __init__(self, chunks: Sequence[bytes], fail_after: int | None = None) -> None:
        self._chunks = chunks
        self._fail_after = fail_after
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for index, chunk in enumerate(self._chunks):
            if index == self._fail_after:
                raise httpx.ReadError("connection reset by peer")
            yield chunk

    async def aclose(self) -> None:
        self.closed = True


def httpbin_get(request: httpx.Request, **extra: Any) -> httpx.Response:
    """What httpbin answers to GET /get."""
    return httpx.Response(
        200,
        json={
            "args": dict(request.url.params),
            "headers": {"Host": request.url.host},
            "origin": "1.2.3.4",
            "url": str(request.url),
            **extra,
        },
    )


def httpbin_post(request: httpx.Request) -> httpx.Response:
    """What httpbin answers to POST /post with a JSON body."""
    import json

    return httpx.Response(
        200,
        json={
            "args": {},
            "data": request.content.decode(),
            "files": {},
            "form": {},
            "headers": {"Content-Type": request.headers["content-type"]},
            "json": json.loads(request.content),
            "origin": "9.9.9.9",
            "url": str(request.url),
        },
    )
