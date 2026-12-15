RETRYABLE_UPSTREAM_STATUSES = frozenset({502, 503, 504})


class GatewayError(Exception):
    """Base class for all errors the gateway reports to its clients."""

    code: str = "gateway_error"
    retryable: bool = False

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UpstreamUnavailableError(GatewayError):
    """The upstream cannot be reached (connection refused, DNS failure, ...)."""

    code = "upstream_unavailable"
    retryable = True


class UpstreamTimeoutError(GatewayError):
    """The upstream did not answer in time (connect, read or write timeout)."""

    code = "upstream_timeout"


class UpstreamBadResponseError(GatewayError):
    """The upstream answered with an error, a broken or an unexpected response."""

    code = "upstream_bad_response"

    def __init__(self, message: str, *, upstream_status: int | None = None) -> None:
        super().__init__(message)
        self.upstream_status = upstream_status
        self.retryable = upstream_status in RETRYABLE_UPSTREAM_STATUSES


class GatewayOverloadedError(GatewayError):
    """No free connection in the pool: the gateway itself is overloaded."""

    code = "gateway_overloaded"
