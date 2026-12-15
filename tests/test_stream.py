import httpx
import pytest

from src.core.upstream import translate_error
from src.gateway.domain.exceptions import UpstreamBadResponseError
from tests.helpers import ChunkStream


async def test_stream_passes_bytes_through_and_closes_upstream(make_client):
    body = ChunkStream([b"abc", b"defg", b"h"])
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200, headers={"Content-Type": "application/octet-stream"}, stream=body
        )

    async with make_client(handler) as client:
        response = await client.get("/stream/8")

    assert response.status_code == 200
    assert response.content == b"abcdefgh"
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["cache-control"] == "no-store"
    assert seen[0].url.path == "/stream-bytes/8"
    assert body.closed


async def test_stream_does_not_forward_upstream_framing_headers(make_client):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Length": "999", "Transfer-Encoding": "identity"},
            stream=ChunkStream([b"xyz"]),
        )

    async with make_client(handler) as client:
        response = await client.get("/stream/3")

    assert response.content == b"xyz"
    assert response.headers.get("content-length") != "999"


@pytest.mark.parametrize("n", ["-1", "abc", "1.5", "102401", "999999999"])
async def test_stream_validates_n_without_calling_upstream(make_client, n: str):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, content=b"")

    async with make_client(handler) as client:
        response = await client.get(f"/stream/{n}")

    assert response.status_code == 422
    assert calls == []


async def test_stream_upstream_error_status_becomes_502_before_any_byte(make_client):
    body = ChunkStream([b"never sent"])

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, stream=body)

    async with make_client(handler, retry_attempts=1) as client:
        response = await client.get("/stream/5")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_bad_response"
    assert body.closed  # the failed upstream response must not leak a connection


async def test_stream_failure_mid_body_aborts_instead_of_finishing_quietly(make_client):
    body = ChunkStream([b"first", b"second"], fail_after=1)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=body)

    async with make_client(handler) as client:
        # The 200 is already sent when the upstream breaks, so the only honest
        # option is to abort: the error must reach the server, not be swallowed.
        with pytest.raises((UpstreamBadResponseError, RuntimeError)):
            await client.get("/stream/10")

    assert body.closed


def test_translate_error_keeps_unknown_transport_errors_as_bad_response():
    error = translate_error(httpx.ReadError("boom"))
    assert isinstance(error, UpstreamBadResponseError)
