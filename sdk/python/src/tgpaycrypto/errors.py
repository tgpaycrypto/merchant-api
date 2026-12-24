"""Exceptions raised by the client."""


class TgPayCryptoError(Exception):
    """Base class for every error of this package."""


class ApiError(TgPayCryptoError):
    """The API answered ``{"ok": false, "error": {"code", "name"}}``.

    Branch on ``name`` (for example ``insufficient_funds``, ``rate_limited``,
    ``idempotency_conflict``); ``code`` repeats the HTTP status.
    """

    def __init__(self, method: str, code: int, name: str) -> None:
        super().__init__(f"{method}: {code} {name}")
        self.method = method
        self.code = code
        self.name = name


class UnexpectedResponse(TgPayCryptoError):
    """The answer had no API envelope: a proxy page, a framework rejection, bad JSON."""

    def __init__(self, method: str, status_code: int, body: str) -> None:
        super().__init__(f"{method}: HTTP {status_code} without an API envelope")
        self.method = method
        self.status_code = status_code
        self.body = body


class InvalidSignature(TgPayCryptoError):
    """A webhook delivery whose signature does not match its body."""
