# tgpaycrypto — Python client for the TgPay Crypto Merchant API

Accept crypto payments inside Telegram: create an invoice, send the payer the
link, get a signed webhook when it is paid. Payers pay from their
[@tgpaycryptobot](https://t.me/tgpaycryptobot) wallet. The same API sends
payouts and checks, withdraws the app balance on-chain, exchanges it and runs
recurring subscriptions.

- Every Merchant API method, sync and asyncio, generated from the
  [OpenAPI spec](https://docs.tgpaycrypto.com/crypto-pay-openapi.json)
- Webhook signature verification
- Typed arguments, one dependency (`httpx`), Python 3.9+

Documentation: https://docs.tgpaycrypto.com/

## Install

```bash
pip install tgpaycrypto
```

## Create an invoice

Get a token in [@tgpaycryptobot](https://t.me/tgpaycryptobot) → **Merchant API** → create an app.
To try it with coins that have no value, do the same in
[@tgpaycrypto_testnet_bot](https://t.me/tgpaycrypto_testnet_bot) and pass `testnet=True`.

```python
import os
from tgpaycrypto import TgPayCrypto

with TgPayCrypto(os.environ["TGPAY_API_TOKEN"], testnet=True) as api:
    invoice = api.create_invoice(
        asset="USDT",
        amount="5",                       # a decimal string, in whole coins
        description="Order #1001",
        payload="order-1001",             # comes back in the webhook
        client_invoice_id="order-1001",   # a repeat returns the same invoice
    )
    print(invoice["mini_app_invoice_url"])  # send this link to the payer
```

A method returns the `result` of the API answer as plain `dict` / `list`
objects, named exactly as in the [reference](https://docs.tgpaycrypto.com/crypto-pay-api-reference/).
Lists come as `{"items": [...]}`, newest first.

## Receive the webhook

Verify the raw bytes before parsing them. The secret is the app's signing
secret (`whsec_…`, created in the bot under your app → Webhook); without one,
deliveries are signed with the app's primary API token.

```python
from tgpaycrypto import InvalidSignature, SIGNATURE_HEADER, parse_update

def handle(raw_body: bytes, headers) -> int:
    try:
        update = parse_update(WEBHOOK_SECRET, raw_body, headers.get(SIGNATURE_HEADER))
    except InvalidSignature:
        return 401
    if already_seen(update["update_id"]):   # a retried delivery keeps its update_id
        return 200
    if update["update_type"] == "invoice_paid":
        invoice = update["payload"]
        # check the paid amount and asset against YOUR order before fulfilling
        fulfil(invoice["payload"])
    return 200                              # any 2xx acknowledges the delivery
```

## Pay out

```python
from decimal import Decimal

api.transfer(user_id=123456789, asset="USDT", amount=Decimal("12.50"), spend_id="payout-77")
```

`spend_id` is your idempotency key: repeating the call with the same key and
the same arguments returns the first result instead of paying twice. The
client retries nothing on its own — after a timeout, repeat the call with the
same `spend_id`.

Amounts are strings or `decimal.Decimal`. A `float` is refused with a
`TypeError` before any request is sent.

## Errors

```python
from tgpaycrypto import ApiError

try:
    api.transfer(user_id=123456789, asset="USDT", amount="500", spend_id="payout-78")
except ApiError as err:
    if err.name == "insufficient_funds":
        ...
    elif err.name == "rate_limited":
        ...                               # wait longer before the next try
    else:
        raise
```

`ApiError` carries `name` (branch on it), `code` (the HTTP status) and
`method`. An answer without the API envelope — a proxy page, a malformed
request rejected before the API — raises `UnexpectedResponse`.

## asyncio

```python
from tgpaycrypto import AsyncTgPayCrypto

async with AsyncTgPayCrypto(token) as api:
    balance = await api.get_balance()
```

## A method this version does not have yet

```python
api.request("POST", "someNewMethod", {"asset": "USDT"})
```

## Development

```bash
python tools/gen_methods.py     # after openapi.json changes
pytest
```

MIT. The TgPay Crypto service itself is governed by its
[terms](https://tgpaycrypto.com/en/terms/).
