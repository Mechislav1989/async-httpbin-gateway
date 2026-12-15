import logging
from collections.abc import Sequence
from typing import Any

from src.core.upstream import HttpbinClient, UpstreamStream
from src.gateway.service.html import mask_so

logger = logging.getLogger(__name__)


class GatewayService:
    def __init__(self, upstream_client: HttpbinClient) -> None:
        self.upstream_client = upstream_client

    async def get(self, params: Sequence[tuple[str, str]]) -> dict[str, Any]:
        data = await self.upstream_client.get_json("/get", params)
        return {**data, "patched": True}

    async def post(self, payload: Any) -> dict[str, Any]:
        data = await self.upstream_client.post_json("/post", payload)
        sent = data["json"] if "json" in data else data.get("form", {})
        return {"form": sent, "origin": data.get("origin")}

    async def html(self) -> str:
        return mask_so(await self.upstream_client.get_text("/html"))

    async def stream(self, n: int) -> UpstreamStream:
        return await self.upstream_client.open_stream(f"/stream-bytes/{n}")
