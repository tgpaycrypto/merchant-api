# Web shop: take crypto on a website

A small shop on [aiohttp](https://docs.aiohttp.org/) that sells three food items for US dollars,
paid in any cryptocurrency. The visitor picks how the buyer may pay: from a TgPay Crypto wallet in
Telegram, by a transfer to the invoice's address on a web page with no Telegram, or either. It runs live on the testnet at [demo.tgpaycrypto.com](https://demo.tgpaycrypto.com): no
real money is needed to try it.

What happens on **Buy**:

1. The shop's server creates an invoice priced in US dollars (`currency_type: "fiat"`) with
   `createInvoice`. The token never reaches the browser. `payload` carries the order id,
   `paid_btn_url` points back to the order page, `swap_to: "USDT"` credits the app balance in USDT
   whatever was paid. `payment_methods` carries the visitor's choice: `["wallet"]`, `["address"]`
   or both.
2. The buyer goes to `web_app_invoice_url` — the TgPay pay page, a plain web page with no account.
   They pick a currency and a network and send the exact amount to the address shown. On the
   testnet the page has a **Pay with test coins** button instead. For a wallet-only invoice the
   same field is the Telegram link: the buyer pays from their balance in the bot.
3. The `invoice_paid` webhook arrives. The shop verifies the signature over the raw body, drops a
   repeated `update_id`, checks that the invoice is paid, is the order's own and is priced as the
   order was, and marks the order paid — the update id and the status change in one transaction.
4. The order page shows every step as it happened: the API request and answer, the webhook body
   and whether its signature matched. While an order is unpaid and open, the page also reads
   `getInvoices` every few seconds, so a lost webhook never leaves a buyer waiting.

Orders and seen update ids live in SQLite (`DB_PATH`) and are dropped after a week.

## The merchant's side

`/dashboard` shows what the shop's owner sees. Its first block is four pictures of the screens every
app gets in the TgPay Crypto Mini App (the app itself, statistics, sales, buyers), with sample data.
Its second block is this shop, live: the balance (`getBalance`), the sales, the paid invoices and the
conversion of the last seven days (`getStats`) and the latest invoices (`getInvoices`). Under them the
page shows the same answers as code.

Three things in that code are worth copying into a dashboard of your own:

- **One answer for every visitor.** `dash_data()` keeps the three reads for 15 seconds, so the page
  costs the API the same at any traffic.
- **Chosen fields, never the answer itself.** An invoice carries the payer's Telegram id, its public
  hash and the order id in `payload`; the page draws the item, the amounts, the status and the time.
- **The order that brought the visitor is found on the server.** The paid order's page links to
  `/dashboard?order=<id>`; the row is marked by comparing the id with `payload`, which stays there.

## Run it

You need a public HTTPS address that reaches the shop's port.

1. In [@tgpaycrypto_testnet_bot](https://t.me/tgpaycrypto_testnet_bot) open **Merchant API**, create
   an app and copy its token. Switch on **Transfer to an address** (that is what gives an invoice
   its web pay page). In the app's **Webhook** section set the URL to
   `https://<your-host>/tgpay/store-webhook` and create a signing secret (`whsec_…`).
2. Fill in the environment:

   ```bash
   cp .env.example .env    # TGPAY_API_TOKEN, TGPAY_WEBHOOK_SECRET, PUBLIC_URL
   ```

3. Start it:

   ```bash
   docker compose up -d --build
   ```

   or without Docker (Python ≥ 3.10):

   ```bash
   pip install -r requirements.txt
   set -a; . ./.env; set +a
   python app.py
   ```

The shop listens on port 8080: the pages, `POST /tgpay/store-webhook` for deliveries and
`GET /healthz` for a health check. The compose file binds it to loopback — put a reverse proxy
with TLS in front, or a tunnel while developing.

## Going to production

Set `TGPAY_API=https://app.tgpaycrypto.com/pay/api` and use a token and a signing secret of an app
created in [@tgpaycryptobot](https://t.me/tgpaycryptobot), and drop the test-network wording from
the page's texts (`TEXTS` in `app.py`: `testnet`, `lead`, `cta_p`, `foot_about`, `pay_hint`,
`pay_hint_wallet`). Nothing else changes.

Fees are taken from what the app receives, never from the payer: a share of each paid invoice, and
the exchange spread when `swap_to` converts the payment. The current figures are in the app under
**Merchant API → your app → Accepting payments** and in the
[documentation](https://docs.tgpaycrypto.com/).
