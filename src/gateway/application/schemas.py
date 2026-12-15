import logging
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from src.gateway.domain.exceptions import UpstreamBadResponseError

logger = logging.getLogger(__name__)

MultiValueType = dict[str, str | list[str]]


def _parse[M: BaseModel](model: type[M], data: object) -> M:
    """Validate an upstream payload; a payload of the wrong shape is a 502, not a 500."""
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        logger.warning("unexpected upstream payload: %s", exc.errors(include_input=False))
        raise UpstreamBadResponseError("upstream returned an unexpected payload") from exc


class GetResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    args: MultiValueType
    headers: MultiValueType
    origin: str
    url: str
    patched: bool


class PostResponse(BaseModel):
    form: JsonValue
    origin: str


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
