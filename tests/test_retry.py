import httpx

from tests.helpers import ChunkStream, httpbin_get, httpbin_post


class Flaky:
    """Fails `failures` times with `fail`, then answers like httpbin."""

    def __init__(self, failures: int, fail) -> None:
        self.calls = 0
        self._failures = failures
        self._fail = fail

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.calls <= self._failures:
            return self._fail(request)
        return httpbin_get(request)


def _status(code: int):
    return lambda request: httpx.Response(code)


def _connect_error(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


async def test_get_recovers_from_transient_connect_errors(make_client):
    handler = Flaky(failures=2, fail=_connect_error)
    async with make_client(handler, retry_attempts=3) as client:
        response = await client.get("/get")

    assert response.status_code == 200
    assert handler.calls == 3


async def test_get_recovers_from_transient_503(make_client):
    handler = Flaky(failures=1, fail=_status(503))
    async with make_client(handler, retry_attempts=3) as client:
        response = await client.get("/get")

    assert response.status_code == 200
    assert handler.calls == 2


async def test_get_gives_up_after_retry_attempts(make_client):
    handler = Flaky(failures=99, fail=_connect_error)
    async with make_client(handler, retry_attempts=3) as client:
        response = await client.get("/get")

    assert response.status_code == 503
    assert handler.calls == 3


async def test_timeouts_are_not_retried(make_client):
    # Retrying a timeout multiplies the latency the client has to wait.
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    handler = Flaky(failures=99, fail=timeout)
    async with make_client(handler, retry_attempts=3) as client:
        response = await client.get("/get")

    assert response.status_code == 504
    assert handler.calls == 1


async def test_client_errors_from_upstream_are_not_retried(make_client):
    handler = Flaky(failures=99, fail=_status(404))
    async with make_client(handler, retry_attempts=3) as client:
        response = await client.get("/get")

    assert response.status_code == 502
    assert handler.calls == 1


async def test_post_is_never_retried(make_client):
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("refused", request=request)

    async with make_client(handler, retry_attempts=3) as client:
        response = await client.post("/post", json={"a": 1})

    assert response.status_code == 503
    assert calls == 1


async def test_post_works_through_the_same_client_after_failures(make_client):
    async with make_client(httpbin_post, retry_attempts=3) as client:
        assert (await client.post("/post", json={"a": 1})).status_code == 200


async def test_stream_open_is_retried_before_the_first_byte(make_client):
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503)
        return httpx.Response(200, stream=ChunkStream([b"ok"]))

    async with make_client(handler, retry_attempts=3) as client:
        response = await client.get("/stream/2")

    assert response.status_code == 200
    assert response.content == b"ok"
    assert calls == 2
