import asyncio
import json
from decimal import Decimal

import httpx
import pytest

from tgpaycrypto import (
    PRODUCTION_URL,
    TESTNET_URL,
    ApiError,
    AsyncTgPayCrypto,
    TgPayCrypto,
    UnexpectedResponse,
    __version__,
)


def recorder(reply):
    seen = []

    def handler(request):
        seen.append(request)
        return reply(request) if callable(reply) else reply

    return seen, httpx.MockTransport(handler)


def ok(result):
    return httpx.Response(200, json={"ok": True, "result": result})


def test_post_sends_json_body_token_and_user_agent():
    seen, transport = recorder(ok({"invoice_id": 7, "status": "active"}))
    with TgPayCrypto("tok_1", testnet=True, transport=transport) as api:
        invoice = api.create_invoice(
            asset="USDT",
            amount=Decimal("5.10"),
            open_amount=False,
            accepted_assets=["USDT", "GRAM"],
            client_invoice_id="order-1001",
        )
    assert invoice == {"invoice_id": 7, "status": "active"}
    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == f"{TESTNET_URL}/createInvoice"
    assert request.headers["TgPayCrypto-API-Token"] == "tok_1"
    assert request.headers["User-Agent"] == f"tgpaycrypto-python/{__version__}"
    assert json.loads(request.content) == {
        "asset": "USDT",
        "amount": "5.10",
        "open_amount": False,
        "accepted_assets": ["USDT", "GRAM"],
        "client_invoice_id": "order-1001",
    }


def test_get_sends_query_without_none_and_joins_lists():
    seen, transport = recorder(ok({"items": []}))
    api = TgPayCrypto("tok_1", transport=transport)
    assert api.get_invoices(status="paid", invoice_ids=[3, 5], count=2) == {"items": []}
    request = seen[0]
    assert request.method == "GET"
    assert request.url.copy_with(query=None) == httpx.URL(f"{PRODUCTION_URL}/getInvoices")
    assert dict(request.url.params) == {"status": "paid", "invoice_ids": "3,5", "count": "2"}
    assert request.content == b""


def test_post_without_arguments_sends_an_empty_object():
    seen, transport = recorder(ok({"app_id": 1}))
    TgPayCrypto("tok_1", transport=transport).update_app()
    assert json.loads(seen[0].content) == {}


def test_nested_items_keep_their_shape_and_decimals_become_strings():
    seen, transport = recorder(ok({"items": []}))
    TgPayCrypto("tok_1", transport=transport).transfer_batch(
        items=[{"user_id": 42, "asset": "USDT", "amount": Decimal("1.5"), "spend_id": "p-1", "comment": None}]
    )
    assert json.loads(seen[0].content) == {
        "items": [{"user_id": 42, "asset": "USDT", "amount": "1.5", "spend_id": "p-1", "comment": None}]
    }


def test_small_decimal_never_uses_an_exponent():
    seen, transport = recorder(ok({}))
    TgPayCrypto("tok_1", transport=transport).transfer(
        user_id=42, asset="BTC", amount=Decimal("1E-8"), spend_id="p-2"
    )
    assert json.loads(seen[0].content)["amount"] == "0.00000001"


@pytest.mark.parametrize("call", [
    lambda api: api.transfer(user_id=42, asset="USDT", amount=0.1, spend_id="p-3"),
    lambda api: api.get_exchange_estimate(asset_from="USDT", asset_to="GRAM", amount=0.1),
    lambda api: api.transfer_batch(items=[{"amount": 0.1}]),
])
def test_floats_are_refused_before_any_request(call):
    seen, transport = recorder(ok({}))
    with pytest.raises(TypeError, match="floats are not accepted"):
        call(TgPayCrypto("tok_1", transport=transport))
    assert seen == []


def test_error_envelope_raises_api_error():
    _, transport = recorder(
        httpx.Response(400, json={"ok": False, "error": {"code": 400, "name": "insufficient_funds"}})
    )
    with pytest.raises(ApiError) as caught:
        TgPayCrypto("tok_1", transport=transport).transfer(
            user_id=42, asset="USDT", amount="5", spend_id="p-4"
        )
    assert (caught.value.method, caught.value.code, caught.value.name) == ("transfer", 400, "insufficient_funds")
    assert str(caught.value) == "transfer: 400 insufficient_funds"


@pytest.mark.parametrize("response", [
    httpx.Response(502, text="<html>Bad gateway</html>"),
    httpx.Response(200, json=["not", "an", "envelope"]),
    httpx.Response(422, json={"detail": "bad query"}),
])
def test_answers_without_an_envelope_raise_unexpected_response(response):
    _, transport = recorder(response)
    with pytest.raises(UnexpectedResponse) as caught:
        TgPayCrypto("tok_1", transport=transport).get_me()
    assert caught.value.status_code == response.status_code


def test_request_reaches_a_method_without_a_wrapper():
    seen, transport = recorder(ok({"x": 1}))
    api = TgPayCrypto("tok_1", base_url="https://example.test/pay/api/", transport=transport)
    assert api.request("post", "someNewMethod", {"a": 1, "b": None}) == {"x": 1}
    assert str(seen[0].url) == "https://example.test/pay/api/someNewMethod"
    assert json.loads(seen[0].content) == {"a": 1}
    with pytest.raises(ValueError):
        api.request("DELETE", "someNewMethod")


@pytest.mark.parametrize("token", ["", "   ", None])
def test_token_is_required(token):
    with pytest.raises(ValueError):
        TgPayCrypto(token)


def test_token_is_not_in_repr():
    assert "tok_secret" not in repr(TgPayCrypto("tok_secret"))


def test_async_client_calls_the_same_methods():
    seen, transport = recorder(ok({"invoice_id": 9}))

    async def run():
        async with AsyncTgPayCrypto("tok_1", testnet=True, transport=transport) as api:
            created = await api.create_invoice(asset="USDT", amount="5")
            listed = await api.get_invoices(status="active")
            return created, listed

    created, listed = asyncio.run(run())
    assert created == {"invoice_id": 9} and listed == {"invoice_id": 9}
    assert [r.method for r in seen] == ["POST", "GET"]
    assert json.loads(seen[0].content) == {"asset": "USDT", "amount": "5"}
    assert dict(seen[1].url.params) == {"status": "active"}
