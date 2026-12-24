import hashlib
import hmac
import json

import pytest

from tgpaycrypto import SIGNATURE_HEADER, InvalidSignature, parse_update, verify_signature

SECRET = "whsec_test_secret"
BODY = json.dumps({"update_id": 11, "update_type": "invoice_paid", "payload": {"invoice_id": 7}}).encode()


def sign(secret, body):
    return hmac.new(hashlib.sha256(secret.encode()).digest(), body, hashlib.sha256).hexdigest()


def test_header_name():
    assert SIGNATURE_HEADER == "TgPayCrypto-API-Signature"


def test_fixed_vector():
    signature = "de989fd0d306d190c4bf94fe7dcc47413a2af444e443ee199713438bfa423081"
    assert verify_signature("whsec_abc", b'{"update_id":1}', signature)
    assert not verify_signature("whsec_abc", b'{"update_id":2}', signature)


def test_valid_signature_passes_in_any_case_and_with_whitespace():
    signature = sign(SECRET, BODY)
    assert verify_signature(SECRET, BODY, signature)
    assert verify_signature(SECRET, BODY, f"  {signature.upper()}\n")


@pytest.mark.parametrize("signature", [None, "", "abc", "z" * 64, "0" * 64, "0" * 63])
def test_wrong_or_malformed_signature_fails(signature):
    assert not verify_signature(SECRET, BODY, signature)


def test_changed_body_or_other_secret_fails():
    signature = sign(SECRET, BODY)
    assert not verify_signature(SECRET, BODY + b" ", signature)
    assert not verify_signature("whsec_other", BODY, signature)


def test_parse_update_returns_the_update():
    update = parse_update(SECRET, BODY, sign(SECRET, BODY))
    assert update["update_id"] == 11 and update["payload"] == {"invoice_id": 7}


@pytest.mark.parametrize("body", [b"not json", b"[1, 2]", b'{"no_id": 1}'])
def test_parse_update_refuses_a_signed_body_that_is_not_an_update(body):
    with pytest.raises(InvalidSignature):
        parse_update(SECRET, body, sign(SECRET, body))


def test_parse_update_refuses_a_wrong_signature():
    with pytest.raises(InvalidSignature):
        parse_update(SECRET, BODY, "0" * 64)
