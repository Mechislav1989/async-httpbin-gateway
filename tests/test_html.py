import httpx
import pytest

from src.gateway.service.html import mask_so


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("<p>so it goes</p>", "<p>#so# it goes</p>"),
        ("<p>so, so and so.</p>", "<p>#so#, #so# and #so#.</p>"),
        ("<p>also, sober, soup, so-called</p>", "<p>also, sober, soup, #so#-called</p>"),
        ("<p>So it begins</p>", "<p>So it begins</p>"),  # case-sensitive by design
        ('<a class="so" href="/so">so</a>', '<a class="so" href="/so">#so#</a>'),
        ("<!-- so --><p>so</p>", "<!-- so --><p>#so#</p>"),
        ("<script>var so = 1;</script><p>so</p>", "<script>var so = 1;</script><p>#so#</p>"),
        ("<style>.so { color: red }</style>so", "<style>.so { color: red }</style>#so#"),
        ("<p>#so#</p>", "<p>#so#</p>"),  # idempotent
        ("<p>без змін, так</p>", "<p>без змін, так</p>"),
    ],
)
def test_mask_so(source: str, expected: str):
    assert mask_so(source) == expected


async def test_html_endpoint_replaces_and_sets_headers(make_client):
    page = "<html><body><h1 class='so'>Привіт</h1><p>so what, so?</p></body></html>"
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        # Upstream headers (e.g. Content-Length) must not leak into our response.
        return httpx.Response(200, text=page, headers={"Content-Type": "text/html; charset=utf-8"})

    async with make_client(handler) as client:
        response = await client.get("/html")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.text == (
        "<html><body><h1 class='so'>Привіт</h1><p>#so# what, #so#?</p></body></html>"
    )
    assert int(response.headers["content-length"]) == len(response.content)
    assert seen[0].url.path == "/html"
