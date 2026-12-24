"""Python client for the TgPay Crypto Merchant API.

Docs: https://docs.tgpaycrypto.com/
"""
from ._version import __version__
from .client import PRODUCTION_URL, TESTNET_URL, AsyncTgPayCrypto, TgPayCrypto
from .errors import ApiError, InvalidSignature, TgPayCryptoError, UnexpectedResponse
from .webhook import SIGNATURE_HEADER, parse_update, verify_signature

__all__ = [
    "ApiError",
    "AsyncTgPayCrypto",
    "InvalidSignature",
    "PRODUCTION_URL",
    "SIGNATURE_HEADER",
    "TESTNET_URL",
    "TgPayCrypto",
    "TgPayCryptoError",
    "UnexpectedResponse",
    "__version__",
    "parse_update",
    "verify_signature",
]
