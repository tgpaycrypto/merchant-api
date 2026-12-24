"""Webhook signature verification.

A delivery carries ``TgPayCrypto-API-Signature``: the lowercase hex
HMAC-SHA256 of the RAW request body, keyed with the SHA-256 digest of the
app's signing secret (``whsec_…``) — or of the app's primary API token when
no signing secret was created. Verify the bytes you received, before parsing.
"""
import hashlib
import hmac
import json
import re
from typing import Any, Dict, Union

from .errors import InvalidSignature

SIGNATURE_HEADER = "TgPayCrypto-API-Signature"
_HEX64 = re.compile(r"[0-9a-f]{64}")


def signing_key(secret: str) -> bytes:
    return hashlib.sha256(secret.encode()).digest()


def verify_signature(secret: str, raw_body: bytes, signature: Union[str, None]) -> bool:
    """True when ``signature`` is the delivery's signature for ``raw_body``."""
    got = (signature or "").strip().lower()
    if not _HEX64.fullmatch(got):
        return False
    expected = hmac.new(signing_key(secret), raw_body, hashlib.sha256).digest()
    return hmac.compare_digest(expected, bytes.fromhex(got))


def parse_update(secret: str, raw_body: bytes, signature: Union[str, None]) -> Dict[str, Any]:
    """Verify a delivery and return the update.

    Raises :class:`InvalidSignature` for a wrong signature and for a body that
    is not an update. Deduplicate on ``update["update_id"]``: a retried
    delivery keeps it.
    """
    if not verify_signature(secret, raw_body, signature):
        raise InvalidSignature("the signature does not match the body")
    try:
        update = json.loads(raw_body)
    except ValueError:
        raise InvalidSignature("the body is not JSON") from None
    if not isinstance(update, dict) or "update_id" not in update:
        raise InvalidSignature("the body is not a webhook update")
    return update
