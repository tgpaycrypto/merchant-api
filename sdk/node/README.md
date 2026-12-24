# tgpaycrypto — Node.js client for the TgPay Crypto Merchant API

Accept crypto payments inside Telegram: create an invoice, send the payer the
link, get a signed webhook when it is paid. Payers pay from their
[@tgpaycryptobot](https://t.me/tgpaycryptobot) wallet. The same API sends
payouts and checks, withdraws the app balance on-chain, exchanges it and runs
recurring subscriptions.

- Every Merchant API method, with TypeScript types for arguments and answers,
  generated from the [OpenAPI spec](https://docs.tgpaycrypto.com/crypto-pay-openapi.json)
- Webhook signature verification
- No dependencies: the built-in `fetch` and `node:crypto`. Node.js 18+, `import` and `require`

Documentation: https://docs.tgpaycrypto.com/

## Install

```bash
npm install tgpaycrypto
```

## Create an invoice

Get a token in [@tgpaycryptobot](https://t.me/tgpaycryptobot) → **Merchant API** → create an app.
To try it with coins that have no value, do the same in
[@tgpaycrypto_testnet_bot](https://t.me/tgpaycrypto_testnet_bot) and pass `testnet: true`.

```js
import { TgPayCrypto } from "tgpaycrypto";

const api = new TgPayCrypto(process.env.TGPAY_API_TOKEN, { testnet: true });

const invoice = await api.createInvoice({
  asset: "USDT",
  amount: "5",                      // a decimal string, in whole coins
  description: "Order #1001",
  payload: "order-1001",            // comes back in the webhook
  client_invoice_id: "order-1001",  // a repeat returns the same invoice
});
console.log(invoice.mini_app_invoice_url); // send this link to the payer
```

Methods and arguments are named exactly as in the
[reference](https://docs.tgpaycrypto.com/crypto-pay-api-reference/): `createInvoice`,
`client_invoice_id`. A method resolves to the `result` of the API answer.
Lists come as `{ items: [...] }`, newest first.

With `require`:

```js
const { TgPayCrypto } = require("tgpaycrypto");
```

## Receive the webhook

Verify the raw bytes before parsing them. The secret is the app's signing
secret (`whsec_…`, created in the bot under your app → Webhook); without one,
deliveries are signed with the app's primary API token.

```js
import { createServer } from "node:http";
import { InvalidSignature, SIGNATURE_HEADER, parseUpdate } from "tgpaycrypto";

createServer(async (req, res) => {
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const rawBody = Buffer.concat(chunks);            // the bytes as they arrived

  let update;
  try {
    update = parseUpdate(WEBHOOK_SECRET, rawBody, req.headers[SIGNATURE_HEADER.toLowerCase()]);
  } catch (err) {
    if (!(err instanceof InvalidSignature)) throw err;
    res.writeHead(401).end();
    return;
  }
  if (!alreadySeen(update.update_id) && update.update_type === "invoice_paid") {
    const invoice = update.payload;
    // check the paid amount and asset against YOUR order before fulfilling
    fulfil(invoice.payload);
  }
  res.writeHead(200).end();                         // any 2xx acknowledges the delivery
}).listen(8080);
```

A retried delivery keeps its `update_id` — deduplicate on it. In Express, read
the body with `express.raw({ type: "application/json" })` on the webhook route:
a body that was parsed and serialized again no longer matches its signature.

## Pay out

```js
await api.transfer({ user_id: 123456789, asset: "USDT", amount: "12.50", spend_id: "payout-77" });
```

`spend_id` is your idempotency key: repeating the call with the same key and
the same arguments returns the first result instead of paying twice. The
client retries nothing on its own — after a timeout, repeat the call with the
same `spend_id`.

Amounts are strings. A JavaScript number is a float (`0.1 + 0.2` is not
`0.3`), so a number in an amount field, and any number with a fraction, is
refused with a `TypeError` before a request is sent. Whole numbers are fine
for ids and counts; a `bigint` is sent as a string.

## Errors

```js
import { ApiError } from "tgpaycrypto";

try {
  await api.transfer({ user_id: 123456789, asset: "USDT", amount: "500", spend_id: "payout-78" });
} catch (err) {
  if (!(err instanceof ApiError)) throw err;
  if (err.errorName === "insufficient_funds") {
    // …
  } else if (err.errorName === "rate_limited") {
    // wait longer before the next try
  } else {
    throw err;
  }
}
```

`ApiError` carries `errorName` (branch on it), `code` (the HTTP status) and
`method`. An answer without the API envelope — a proxy page, a malformed
request rejected before the API — is an `UnexpectedResponse` with `status` and
the start of the `body`. A request that takes longer than `timeoutMs`
(30 seconds unless you set it) rejects with the `TimeoutError` of `fetch`.

## TypeScript

Arguments and answers are typed from the spec:

```ts
import { TgPayCrypto, type Invoice, type CreateInvoiceParams } from "tgpaycrypto";

const params: CreateInvoiceParams = { asset: "USDT", amount: "5" };
const invoice: Invoice = await api.createInvoice(params);
```

An answer type also accepts fields the spec does not name yet, as `unknown`.

## A method this version does not have yet

```js
await api.request("POST", "someNewMethod", { asset: "USDT" });
```

## Options

```js
new TgPayCrypto(token, {
  testnet: false,        // true: https://testnet.tgpaycrypto.com/pay/api
  baseUrl: undefined,    // another address; wins over testnet
  timeoutMs: 30_000,
  fetch: undefined,      // your own fetch — a proxy, a test double
});
```

## Development

```bash
npm install
npm run check-spec               # live spec vs the copy in this repository vs the SDK
npm run check-spec -- --update   # take the live spec and regenerate types and methods
npm test                         # build, then node --test
```

`check-spec` exits 1 when a method, an argument or a type changed — the moment
a new version is due (bump `package.json` and `src/version.ts`). Reworded
descriptions are reported and do not fail it; `--strict` makes them fail too.
Types and methods are never written by hand: `tools/gen.mjs` builds
`src/types.ts` and `src/methods.ts` from `openapi.json`, and a test fails when
either file is stale.

## When the API changes

- A new field in an answer needs nothing: results are returned as they came.
- A new method works at once through `api.request(...)` and gets its own
  wrapper in the next version.
- A new optional argument needs the next version; older code keeps working.
- A removed or newly required argument is a breaking change of the API
  itself; the version that follows it is a new major version.

MIT. The TgPay Crypto service itself is governed by its
[terms](https://tgpaycrypto.com/en/terms/).
