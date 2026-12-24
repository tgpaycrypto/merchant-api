# tgpaycrypto/merchant-api — PHP client for the TgPay Crypto Merchant API

Accept crypto payments inside Telegram: create an invoice, send the payer the
link, get a signed webhook when it is paid. Payers pay from their
[@tgpaycryptobot](https://t.me/tgpaycryptobot) wallet. The same API sends
payouts and checks, withdraws the app balance on-chain, exchanges it and runs
recurring subscriptions.

- Every Merchant API method, with typed and documented arguments, generated
  from the [OpenAPI spec](https://docs.tgpaycrypto.com/crypto-pay-openapi.json)
- Webhook signature verification
- No dependencies: the `curl` and `json` extensions. PHP 8.1+

Documentation: https://docs.tgpaycrypto.com/

## Install

```bash
composer require tgpaycrypto/merchant-api
```

## Create an invoice

Get a token in [@tgpaycryptobot](https://t.me/tgpaycryptobot) → **Merchant API** → create an app.
To try it with coins that have no value, do the same in
[@tgpaycrypto_testnet_bot](https://t.me/tgpaycrypto_testnet_bot) and pass `testnet: true`.

```php
<?php

require 'vendor/autoload.php';

use TgPayCrypto\Client;

$api = new Client((string) getenv('TGPAY_API_TOKEN'), testnet: true);

$invoice = $api->createInvoice(
    asset: 'USDT',
    amount: '5',                        // a decimal string, in whole coins
    description: 'Order #1001',
    payload: 'order-1001',              // comes back in the webhook
    client_invoice_id: 'order-1001',    // a repeat returns the same invoice
);
echo $invoice['mini_app_invoice_url'];  // send this link to the payer
```

Methods and arguments are named exactly as in the
[reference](https://docs.tgpaycrypto.com/crypto-pay-api-reference/): `createInvoice`,
`client_invoice_id`. Pass arguments by name. A method returns the `result` of
the API answer: an object is an array keyed by field name, and lists come as
`['items' => [...]]`, newest first.

## Receive the webhook

Verify the raw bytes before parsing them. The secret is the app's signing
secret (`whsec_…`, created in the bot under your app → Webhook); without one,
deliveries are signed with the app's primary API token.

```php
<?php

require 'vendor/autoload.php';

use TgPayCrypto\Exception\InvalidSignatureException;
use TgPayCrypto\Webhook;

$rawBody = file_get_contents('php://input');           // the bytes as they arrived
$signature = $_SERVER['HTTP_TGPAYCRYPTO_API_SIGNATURE'] ?? null;

try {
    $update = Webhook::parseUpdate($webhookSecret, $rawBody, $signature);
} catch (InvalidSignatureException) {
    http_response_code(401);
    exit;
}
if (!alreadySeen($update['update_id']) && $update['update_type'] === 'invoice_paid') {
    $invoice = $update['payload'];
    // check the paid amount and asset against YOUR order before fulfilling
    fulfil($invoice['payload']);
}
http_response_code(200);                               // any 2xx acknowledges the delivery
```

A retried delivery keeps its `update_id` — deduplicate on it. In Laravel and
Symfony take the body from `$request->getContent()` and the signature from
`$request->headers->get(Webhook::SIGNATURE_HEADER)`: a body that was parsed
and encoded again no longer matches its signature.

## Pay out

```php
$api->transfer(user_id: 123456789, asset: 'USDT', amount: '12.50', spend_id: 'payout-77');
```

`spend_id` is your idempotency key: repeating the call with the same key and
the same arguments returns the first result instead of paying twice. The
client retries nothing on its own — after a timeout, repeat the call with the
same `spend_id`.

Amounts are decimal strings: `'12.50'`, never `12.5` — a float cannot hold
every amount (`0.1 + 0.2` is not `0.3`). The amount arguments are typed
`string`, so under `declare(strict_types=1)` PHP itself refuses a number
there; without it PHP converts a float to a string for you, rounded — keep
amounts as strings from the start. Inside nested values (the items of
`transferBatch`) and in `request()` the client refuses every float, and a
number in an amount field, with an `InvalidArgumentException` before a request
is sent. Whole numbers are fine for ids and counts.

## Errors

```php
use TgPayCrypto\Exception\ApiException;

try {
    $api->transfer(user_id: 123456789, asset: 'USDT', amount: '500', spend_id: 'payout-78');
} catch (ApiException $e) {
    if ($e->errorName === 'insufficient_funds') {
        // …
    } elseif ($e->errorName === 'rate_limited') {
        // wait longer before the next try
    } else {
        throw $e;
    }
}
```

`ApiException` carries `errorName` (branch on it), `getCode()` (the HTTP
status) and `method`. An answer without the API envelope — a proxy page, a
malformed request rejected before the API — is an `UnexpectedResponseException`
with `status` and the start of the `body`. No answer at all — no connection, a
request longer than `timeout` (30 seconds unless you set it) — is a
`TransportException`. All three extend `TgPayCryptoException`.

## A method this version does not have yet

```php
$api->request('POST', 'someNewMethod', ['asset' => 'USDT']);
```

## Options

```php
use TgPayCrypto\Client;
use TgPayCrypto\CurlTransport;

new Client(
    $token,
    testnet: false,       // true: https://testnet.tgpaycrypto.com/pay/api
    baseUrl: null,        // another address; wins over testnet
    timeout: 30.0,        // seconds
    transport: new CurlTransport([CURLOPT_PROXY => 'http://10.0.0.1:3128']),
);
```

`transport` is anything that implements `TgPayCrypto\Transport` — one method
that takes a request and returns the status and the body. Leave it out for
plain cURL.

## Development

The package lives in a repository with the API's spec and its other clients;
`composer.json` is at the repository root.

```bash
composer install
composer check-spec               # live spec vs the copy in this repository vs the SDK
composer check-spec -- --update   # take the live spec and regenerate the methods
composer test                     # the generated file is fresh, then PHPUnit
```

`check-spec` exits 1 when a method or an argument was added, removed, became
required or changed its type — the moment a new version is due (bump
`Client::VERSION`; a release is a `v…` tag of the same number). Reworded
descriptions are reported and do not fail it; `--strict` makes them fail too.
The methods are never written by hand: `tools/gen.php` builds
`src/Methods.php` from `openapi.json`, and a test fails when the file is stale.

## When the API changes

- A new field in an answer needs nothing: results are returned as they came.
- A new method works at once through `$api->request(...)` and gets its own
  wrapper in the next version.
- A new optional argument needs the next version; older code keeps working.
- A removed or newly required argument is a breaking change of the API
  itself; the version that follows it is a new major version.

MIT. The TgPay Crypto service itself is governed by its
[terms](https://tgpaycrypto.com/en/terms/).
