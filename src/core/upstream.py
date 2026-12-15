import asyncio
import json
import logging
import random
from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx

from src.gateway.domain.exceptions import (
    GatewayError,
    GatewayOverloadedError,
    UpstreamBadResponseError,
    UpstreamTimeoutError,
    UpstreamUnavailableError,
)

logger = logging.getLogger(__name__)

DEFAULT_CONTENT_TYPE = "application/octet-stream"


def translate_error(error: httpx.HTTPError) -> GatewayError:
    """Map an httpx error to a domain error. Order matters (subclasses first)."""
    if isinstance(error, httpx.PoolTimeout):
        return GatewayOverloadedError("no free upstream connection")
    if isinstance(error, httpx.TimeoutException):
        return UpstreamTimeoutError("upstream timed out")
    if isinstance(error, httpx.ConnectError):
        return UpstreamUnavailableError("upstream is unavailable")
    return UpstreamBadResponseError("upstream connection failed")


class UpstreamStream:
    """An opened upstream response whose body has not been read yet."""

    def __init__(self, response: httpx.Response) -> None:
        self._response = response
        self._closed = False

    @property
    def content_type(self) -> str:
        return str(self._response.headers.get("content-type", DEFAULT_CONTENT_TYPE))

    async def chunks(self) -> AsyncIterator[bytes]:
        """Yield the body chunk by chunk; the next chunk is read only after the
        previous one has been forwarded, so memory use is bounded by one chunk."""
        try:
            async for chunk in self._response.aiter_bytes():
                yield chunk
        except httpx.HTTPError as e:
            logger.warning(f"upstream stream broke mid-body: {e}")
            raise translate_error(e) from e
        finally:
            await self.aclose()

    async def aclose(self) -> None:
        """Close the upstream response. Idempotent, so it is safe to call both
        from the generator's `finally` and from the response background task."""
        if self._closed:
            return
        self._closed = True
        await self._response.aclose()


class HttpbinClient:
    """Async httpbin client with retries where they are safe."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        retry_attempts: int = 3,
        retry_backoff_factor: float = 0.1,
    ) -> None:
        self._client = client
        self._retry_attempts = retry_attempts
        self._retry_backoff_factor = retry_backoff_factor

    async def get_json(self, path: str, params: Sequence[tuple[str, str]] = ()) -> dict[str, Any]:
        response = await self._request("GET", path, params=httpx.QueryParams(list(params)), retry=True)
        return self._json_object(response)

    async def post_json(self, path: str, payload: Any) -> dict[str, Any]:
        response = await self._request(
            "POST",
            path,
            content=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        return self._json_object(response)

    async def get_text(self, path: str) -> str:
        response = await self._request("GET", path, retry=True)
        return response.text

    async def open_stream(self, path: str) -> UpstreamStream:
        """Open the upstream response without reading its body: the first byte
        can already be forwarded while the upstream is still producing."""
        response = await self._request("GET", path, stream=True, retry=True)
        return UpstreamStream(response)

    @staticmethod
    def _json_object(response: httpx.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise UpstreamBadResponseError("upstream returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise UpstreamBadResponseError("upstream returned a non-object JSON")
        return data

    async def _request(
        self,
        method: str,
        path: str,
        params: httpx.QueryParams | None = None,
        content: bytes | None = None,
        headers: dict[str, str] | None = None,
        stream: bool = False,
        retry: bool = False,
    ) -> httpx.Response:
        attempts = self._retry_attempts if retry else 1
        attempt = 1

        while True:
            try:
                return await self._attempt(method, path, params, content, headers, stream)
            except GatewayError as exc:
                if attempt >= attempts or not exc.retryable:
                    raise
                delay = self._backoff(attempt)
                logger.warning(
                    f"upstream {method} {path} failed ({exc.code}); retry {attempt}/{attempts - 1} in {delay}"
                )
                await asyncio.sleep(delay)
                attempt += 1

    async def _attempt(
        self,
        method: str,
        path: str,
        params: httpx.QueryParams | None,
        content: bytes | None,
        headers: dict[str, str] | None,
        stream: bool,
    ) -> httpx.Response:
        request = self._client.build_request(method, path, params=params, content=content, headers=headers)
        try:
            response = await self._client.send(request, stream=stream)
        except httpx.HTTPError as e:
            raise translate_error(e) from e
        if not response.is_success:
            await response.aclose()
            raise UpstreamBadResponseError(
                f"upstream answered with status {response.status_code}",
                upstream_status=response.status_code,
            )
        return response

    def _backoff(self, attempt: int) -> float:
        """Exponential backoff with jitter (random is fine: not a security use)."""
        base = self._retry_backoff_factor * 2.0 ** (attempt - 1)
        return base * random.uniform(0.5, 1.5)
