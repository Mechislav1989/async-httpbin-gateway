import json
from typing import Any

import httpx
import pytest

from tests.helpers import httpbin_post


@pytest.mark.parametrize(
    "payload",
    [
        {"a": 1, "nested": {"b": [1, 2, {"c": None}]}, "text": "привіт"},
        [1, "two", 3.5, None],
        "just a string",
        42,
        {},
    ],
)
async def test_post_returns_form_and_origin_only(make_client, payload: Any):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpbin_post(request)

    async with make_client(handler) as client:
        response = await client.post("/post", json=payload)

    assert response.status_code == 200
    assert response.json() == {"form": payload, "origin": "9.9.9.9"}
    assert seen[0].method == "POST"
    assert seen[0].url.path == "/post"
    assert seen[0].headers["content-type"] == "application/json"
    assert json.loads(seen[0].content) == payload


async def test_post_falls_back_to_upstream_form(make_client):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"form": {"x": "1"}, "origin": "5.5.5.5"})

    async with make_client(handler) as client:
        response = await client.post("/post", json={"x": "1"})

    assert response.json() == {"form": {"x": "1"}, "origin": "5.5.5.5"}


@pytest.mark.parametrize("raw", ["{not json", ""])
async def test_post_rejects_invalid_body_without_calling_upstream(make_client, raw: str):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpbin_post(request)

    async with make_client(handler) as client:
        response = await client.post(
            "/post", content=raw, headers={"Content-Type": "application/json"}
        )

    assert response.status_code == 422
    assert calls == []
