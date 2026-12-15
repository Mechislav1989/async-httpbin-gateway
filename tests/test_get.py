import httpx

from tests.helpers import httpbin_get


async def test_get_adds_patched_and_keeps_the_rest(make_client):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpbin_get(request, extra_field="kept")

    async with make_client(handler) as client:
        response = await client.get("/get", params={"foo": "bar"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert body["patched"] is True
    assert body["args"] == {"foo": "bar"}
    assert body["origin"] == "1.2.3.4"
    assert body["extra_field"] == "kept"


async def test_get_forwards_query_params_including_duplicates(make_client):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpbin_get(request)

    async with make_client(handler) as client:
        response = await client.get("/get?a=1&a=2&b=%D1%84")

    assert response.status_code == 200
    assert seen[0].url.path == "/get"
    assert seen[0].url.params.multi_items() == [("a", "1"), ("a", "2"), ("b", "ф")]


async def test_get_accepts_list_values_in_upstream_args(make_client):
    # Some httpbin implementations return {"foo": ["bar"]} instead of {"foo": "bar"}.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "args": {"foo": ["bar"]},
                "headers": {"Host": ["upstream.test"]},
                "origin": "1.2.3.4",
                "url": "http://upstream.test/get?foo=bar",
            },
        )

    async with make_client(handler) as client:
        response = await client.get("/get?foo=bar")

    assert response.status_code == 200
    assert response.json()["args"] == {"foo": ["bar"]}
    assert response.json()["patched"] is True
