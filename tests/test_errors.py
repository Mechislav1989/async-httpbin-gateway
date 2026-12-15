from typing import Any

import httpx
import pytest

from tests.helpers import httpbin_get, httpbin_post

ENDPOINTS = [
    pytest.param("GET", "/get", None, id="get"),
    pytest.param("POST", "/post", {"a": 1}, id="post"),
    pytest.param("GET", "/html", None, id="html"),
    pytest.param("GET", "/stream/5", None, id="stream"),
]


def _raise(exc_type: type[httpx.HTTPError]):
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc_type("simulated", request=request)

    return handler


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
@pytest.mark.parametrize(
    ("exc_type", "status", "code"),
    [
        (httpx.ConnectError, 503, "upstream_unavailable"),
        (httpx.ConnectTimeout, 504, "upstream_timeout"),
        (httpx.ReadTimeout, 504, "upstream_timeout"),
        (httpx.WriteTimeout, 504, "upstream_timeout"),
        (httpx.PoolTimeout, 503, "gateway_overloaded"),
        (httpx.RemoteProtocolError, 502, "upstream_bad_response"),
    ],
)
async def test_transport_errors_map_to_5xx_not_500(
    make_client, method: str, path: str, body: Any, exc_type, status: int, code: str
):
    async with make_client(_raise(exc_type)) as client:
        response = await client.request(method, path, json=body)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]


async def test_pool_exhaustion_asks_the_client_to_retry_later(make_client):
    async with make_client(_raise(httpx.PoolTimeout)) as client:
        response = await client.get("/get")

    assert response.status_code == 503
    assert response.headers["retry-after"] == "1"


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
@pytest.mark.parametrize("upstream_status", [400, 404, 500, 502, 503])
async def test_upstream_error_status_becomes_502(
    make_client, method: str, path: str, body: Any, upstream_status: int
):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(upstream_status, text="upstream failure details")

    async with make_client(handler) as client:
        response = await client.request(method, path, json=body)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_bad_response"
    # Upstream internals must not leak to our clients.
    assert "upstream failure details" not in response.text


@pytest.mark.parametrize(
    "upstream_response",
    [
        pytest.param(httpx.Response(200, text="<html>not json</html>"), id="invalid-json"),
        pytest.param(httpx.Response(200, json=[1, 2, 3]), id="json-array"),
        pytest.param(httpx.Response(200, json={"unexpected": "shape"}), id="wrong-shape"),
    ],
)
@pytest.mark.parametrize(("method", "path", "body"), [ENDPOINTS[0], ENDPOINTS[1]])
async def test_broken_upstream_payload_becomes_502(
    make_client, method: str, path: str, body: Any, upstream_response: httpx.Response
):
    async with make_client(lambda request: upstream_response) as client:
        response = await client.request(method, path, json=body)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_bad_response"


async def test_healthz_does_not_depend_on_the_upstream(make_client):
    async with make_client(_raise(httpx.ConnectError)) as client:
        response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_happy_path_still_works_after_errors(make_client):
    # Sanity check for the helpers used above.
    async with make_client(httpbin_get) as client:
        assert (await client.get("/get")).status_code == 200
    async with make_client(httpbin_post) as client:
        assert (await client.post("/post", json={})).status_code == 200
