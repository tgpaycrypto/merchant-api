"""Sync and async clients for the TgPay Crypto Merchant API."""
from typing import Any, Dict, Mapping, Optional

import httpx

from ._encode import json_body, query
from ._methods import Methods
from ._version import __version__
from .errors import ApiError, UnexpectedResponse

PRODUCTION_URL = "https://app.tgpaycrypto.com/pay/api"
TESTNET_URL = "https://testnet.tgpaycrypto.com/pay/api"
TOKEN_HEADER = "TgPayCrypto-API-Token"


def _base(testnet: bool, base_url: Optional[str]) -> str:
    if base_url is not None:
        return base_url.rstrip("/")
    return TESTNET_URL if testnet else PRODUCTION_URL


def _headers(token: str) -> Dict[str, str]:
    if not isinstance(token, str) or not token.strip():
        raise ValueError("token: the app's API token is required")
    return {TOKEN_HEADER: token.strip(), "User-Agent": f"tgpaycrypto-python/{__version__}"}


def _unwrap(method: str, response: httpx.Response) -> Any:
    try:
        data = response.json()
    except ValueError:
        data = None
    if isinstance(data, dict) and data.get("ok") is True:
        return data.get("result")
    if isinstance(data, dict) and data.get("ok") is False and isinstance(data.get("error"), dict):
        error = data["error"]
        raise ApiError(method, int(error.get("code", response.status_code)), str(error.get("name", "")))
    raise UnexpectedResponse(method, response.status_code, response.text[:500])


def _http_method(http_method: str) -> str:
    verb = http_method.upper()
    if verb not in ("GET", "POST"):
        raise ValueError("http_method: GET or POST")
    return verb


class TgPayCrypto(Methods):
    """Blocking client.

        with TgPayCrypto(token, testnet=True) as api:
            invoice = api.create_invoice(asset="USDT", amount="5", client_invoice_id="order-1001")

    Every method returns the ``result`` of the API envelope and raises
    :class:`ApiError` for ``{"ok": false}``. Nothing is retried for you: a
    money-moving call is safe to repeat only with the same ``spend_id`` (or
    ``client_invoice_id`` for invoices).
    """

    def __init__(
        self,
        token: str,
        *,
        testnet: bool = False,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.base_url = _base(testnet, base_url)
        self._http = httpx.Client(headers=_headers(token), timeout=timeout, transport=transport)

    def request(self, http_method: str, method: str, params: Optional[Mapping[str, Any]] = None) -> Any:
        """Call a method by its API name — for one this version has no wrapper for."""
        return self._call(_http_method(http_method), method, dict(params or {}))

    def _call(self, http_method: str, method: str, params: Dict[str, Any]) -> Any:
        url = f"{self.base_url}/{method}"
        if http_method == "GET":
            response = self._http.get(url, params=query(params))
        else:
            response = self._http.post(url, json=json_body(params))
        return _unwrap(method, response)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "TgPayCrypto":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"TgPayCrypto(base_url={self.base_url!r})"


class AsyncTgPayCrypto(Methods):
    """Asyncio client: the same methods, awaited.

        async with AsyncTgPayCrypto(token, testnet=True) as api:
            invoice = await api.create_invoice(asset="USDT", amount="5")
    """

    def __init__(
        self,
        token: str,
        *,
        testnet: bool = False,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.base_url = _base(testnet, base_url)
        self._http = httpx.AsyncClient(headers=_headers(token), timeout=timeout, transport=transport)

    async def request(self, http_method: str, method: str, params: Optional[Mapping[str, Any]] = None) -> Any:
        """Call a method by its API name — for one this version has no wrapper for."""
        return await self._call(_http_method(http_method), method, dict(params or {}))

    async def _call(self, http_method: str, method: str, params: Dict[str, Any]) -> Any:
        url = f"{self.base_url}/{method}"
        if http_method == "GET":
            response = await self._http.get(url, params=query(params))
        else:
            response = await self._http.post(url, json=json_body(params))
        return _unwrap(method, response)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncTgPayCrypto":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    def __repr__(self) -> str:
        return f"AsyncTgPayCrypto(base_url={self.base_url!r})"
