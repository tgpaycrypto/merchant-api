"""TgPay Crypto Merchant API demo: a web shop that takes crypto.

A buyer picks an item, the shop's SERVER creates an invoice priced in US
dollars (`createInvoice`) and sends the buyer to the TgPay pay page — a
plain web page, no account and no Telegram. The buyer picks a currency
and a network and pays; TgPay sends the shop a signed `invoice_paid`
webhook, the shop checks the signature and marks the order paid. The
order page shows every step as it happened: the API request and answer,
the webhook body and whether its signature matched.

Runs against the TESTNET by default: no real money moves, and the pay
page there has a «Pay with test coins» button.
"""

import asyncio
import hashlib
import hmac
import html
import json
import logging
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from aiohttp import ClientSession, ClientTimeout, web

API = os.environ.get("TGPAY_API", "https://testnet.tgpaycrypto.com/pay/api")
TGPAY_TOKEN = os.environ["TGPAY_API_TOKEN"]
# The signature key is the SHA-256 digest of the app's signing secret.
SIGNING_KEY = hashlib.sha256(os.environ["TGPAY_WEBHOOK_SECRET"].encode()).digest()
PUBLIC_URL = os.environ["PUBLIC_URL"].rstrip("/")
DB_PATH = os.environ.get("DB_PATH", "store.sqlite3")
PORT = int(os.environ.get("PORT", "8080"))
SOURCE_URL = os.environ.get("SOURCE_URL", "")
DOCS_URL = os.environ.get("DOCS_URL", "https://docs.tgpaycrypto.com")
SITE_URL = "https://tgpaycrypto.com"
BOT_URL = "https://t.me/tgpaycryptobot"
TEST_BOT_URL = "https://t.me/tgpaycrypto_testnet_bot"

# The look lives in static/: the stylesheet, the script, the fonts, the logo.
STATIC = Path(__file__).parent / "static"
ASSETS = hashlib.sha256(
    (STATIC / "store.css").read_bytes() + (STATIC / "store.js").read_bytes()
).hexdigest()[:8]  # in the links to both, so a new version is never read from a cache

INVOICE_TTL = 1800          # seconds to pay
ORDERS_PER_HOUR = 20        # per visitor IP; createInvoice allows 60 a minute per app
RECHECK_AFTER = 8           # seconds between API reads of one unpaid order, while it is fresh
RECHECK_LATER = 30          # the same once the order is a few minutes old
FRESH_FOR = 180             # seconds an order counts as fresh

# Prices are decimal STRINGS: the API refuses a JSON number for money.
PRODUCTS = {
    "espresso": {"price": "3", "glyph": "cup"},
    "croissant": {"price": "4", "glyph": "croissant"},
    "pizza": {"price": "12", "glyph": "pizza"},
}

# How the buyer may pay — `payment_methods` of createInvoice.
METHODS = {
    "both": ["wallet", "address"],
    "wallet": ["wallet"],
    "address": ["address"],
}

TEXTS = {
    "en": {
        "code": "en",
        "lang_other": "Русский",
        "title": "Demo Store",
        "brand_tag": "demo",
        "nav": "Main menu",
        "api": "Merchant API",
        "docs": "API documentation",
        "source": "Source code",
        # The test-network wording lives in these keys and in pay_hint / pay_hint_wallet.
        "testnet": "Test network",
        "h1": "A shop that takes crypto",
        "lead": "It runs on the TgPay Crypto Merchant API. Payments use test cryptocurrency: no real money "
                "moves, and the order page shows every step as it happens.",
        "methods_title": "How the buyer pays",
        "m_both": "Wallet or address",
        "m_both_sub": "The pay page offers both: a transfer from any crypto wallet or the TgPay Crypto balance.",
        "m_wallet": "Wallet only",
        "m_wallet_sub": "From the TgPay Crypto balance in Telegram.",
        "m_address": "Address only",
        "m_address_sub": "A transfer from any crypto wallet to the invoice's address, no Telegram.",
        "items_title": "Pick an item",
        "espresso": "Espresso",
        "espresso_sub": "A double shot, to go",
        "croissant": "Croissant",
        "croissant_sub": "Butter, baked this morning",
        "pizza": "Margherita pizza",
        "pizza_sub": "30 cm, delivered hot",
        "buy": "Buy for ${price}",
        "busy": "Creating the invoice…",
        "code_caption": "The request the shop's server will send",
        "code_note": "The token stays on the server: the browser never sees it.",
        "how_title": "How it works",
        "how_h2": "From a click to a paid order",
        "how_aside": "The same four steps the order page shows live, with the real requests and answers.",
        "how_1_t": "The shop creates an invoice",
        "how_1": "The shop's server creates an invoice in dollars with `createInvoice`; `payment_methods` sets "
                 "how it can be paid.",
        "how_2_t": "The buyer opens the pay page",
        "how_2": "The buyer pays from a TgPay Crypto wallet in Telegram or by a transfer to the invoice's "
                 "address on a web page.",
        "how_3_t": "Pays in any cryptocurrency",
        "how_3": "The buyer pays in any cryptocurrency the invoice accepts.",
        "how_4_t": "The shop gets a webhook",
        "how_4": "TgPay Crypto sends the shop a signed webhook, and the order is paid.",
        "cta_h": "Take crypto in your own shop",
        "cta_p": "Create an app in @tgpaycrypto_testnet_bot, get a token and issue your first invoice on the "
                 "test network.",
        "foot_about": "A sample shop on the TgPay Crypto Merchant API. Test network: no real money moves.",
        "foot_dev": "Developers",
        "test_bot": "Test bot",
        "bot": "Bot in Telegram",
        "order": "Order",
        "price": "Price",
        "method": "Payment method",
        "left": "Time left to pay",
        "status_new": "Waiting for payment",
        "status_paid": "Paid",
        "status_expired": "Invoice expired",
        "pay": "Pay ${price}",
        "pay_hint": "The pay page opens. On the test network it has a «Pay with test coins» button.",
        "pay_hint_wallet": "The TgPay Crypto test bot opens in Telegram. Tap «Get test coins» on its home "
                           "screen, then pay.",
        "live": "The page updates by itself",
        "paid_note": "Received {paid}. The shop's balance got {credited} USDT.",
        "expired_note": "The invoice was not paid in time. Start a new order.",
        "back": "Back to the shop",
        "again": "Buy something else",
        "step_create": "The shop creates the invoice",
        "step_create_sub": "`POST {api}/createInvoice` with the app's token in the `TgPayCrypto-API-Token` header.",
        "step_pay": "The buyer pays on the TgPay Crypto pay page",
        "step_pay_wait": "Waiting: open the pay page and pay.",
        "step_pay_done": "Paid at {when} UTC.",
        "step_hook": "TgPay Crypto sends the webhook",
        "step_hook_wait": "Comes right after the payment.",
        "step_hook_ok": "Signature valid: HMAC-SHA-256 of the raw body, keyed with SHA-256 of the app's secret.",
        "step_hook_api": "The shop saw the payment first through `getInvoices`; the webhook usually follows "
                         "within half a minute and will appear here.",
        "step_done": "The shop delivers the order",
        "step_done_sub": "Only a paid invoice with the shop's own price and order id is accepted.",
        "delivered": "Done: the order is delivered.",
        "request": "Request",
        "response": "Response",
        "body": "Webhook body",
        "not_found": "No such order.",
        "limit": "Too many orders from your network. Try again in an hour.",
        "failed": "The invoice could not be created. Try again in a minute.",
    },
    "ru": {
        "code": "ru",
        "lang_other": "English",
        "title": "Демо-магазин",
        "brand_tag": "демо",
        "nav": "Главное меню",
        "api": "Merchant API",
        "docs": "Документация API",
        "source": "Исходный код",
        "testnet": "Тестовая сеть",
        "h1": "Магазин, который принимает криптовалюту",
        "lead": "Работает на Merchant API TgPay Crypto. Оплата тестовой криптовалютой: настоящие деньги не "
                "нужны, а страница заказа показывает каждый шаг по мере оплаты.",
        "methods_title": "Как платит покупатель",
        "m_both": "Кошелёк или адрес",
        "m_both_sub": "На странице оплаты оба способа: перевод с любого криптокошелька или баланс TgPay Crypto.",
        "m_wallet": "Только кошелёк",
        "m_wallet_sub": "С баланса TgPay Crypto в Telegram.",
        "m_address": "Только адрес",
        "m_address_sub": "Перевод с любого криптокошелька на адрес счёта, без Telegram.",
        "items_title": "Выберите товар",
        "espresso": "Эспрессо",
        "espresso_sub": "Двойной, с собой",
        "croissant": "Круассан",
        "croissant_sub": "Сливочный, утренняя выпечка",
        "pizza": "Пицца «Маргарита»",
        "pizza_sub": "30 см, привезём горячей",
        "buy": "Купить за ${price}",
        "busy": "Выставляем счёт…",
        "code_caption": "Запрос, который отправит сервер магазина",
        "code_note": "Токен остаётся на сервере: в браузер он не попадает.",
        "how_title": "Как это работает",
        "how_h2": "От клика до оплаченного заказа",
        "how_aside": "Те же четыре шага страница заказа показывает вживую, с настоящими запросами и ответами.",
        "how_1_t": "Магазин выставляет счёт",
        "how_1": "Сервер магазина выставляет счёт в долларах методом `createInvoice`; `payment_methods` задаёт, "
                 "как его можно оплатить.",
        "how_2_t": "Покупатель открывает страницу оплаты",
        "how_2": "Покупатель платит из кошелька TgPay Crypto в Telegram или переводом на адрес счёта на "
                 "веб-странице.",
        "how_3_t": "Платит любой криптовалютой",
        "how_3": "Покупатель платит любой криптовалютой, которую принимает счёт.",
        "how_4_t": "Магазин получает вебхук",
        "how_4": "TgPay Crypto отправляет магазину подписанный вебхук, и заказ оплачен.",
        "cta_h": "Принимайте криптовалюту в своём магазине",
        "cta_p": "Создайте приложение в @tgpaycrypto_testnet_bot, получите токен и выставьте первый счёт в "
                 "тестовой сети.",
        "foot_about": "Пример магазина на Merchant API TgPay Crypto. Тестовая сеть: настоящие деньги не нужны.",
        "foot_dev": "Разработчикам",
        "test_bot": "Тестовый бот",
        "bot": "Бот в Telegram",
        "order": "Заказ",
        "price": "Цена",
        "method": "Способ оплаты",
        "left": "Осталось на оплату",
        "status_new": "Ждёт оплаты",
        "status_paid": "Оплачен",
        "status_expired": "Срок счёта истёк",
        "pay": "Оплатить ${price}",
        "pay_hint": "Откроется страница оплаты. В тестовой сети на ней есть кнопка «Оплатить тестовой "
                    "криптовалютой».",
        "pay_hint_wallet": "Откроется тестовый бот TgPay Crypto в Telegram. На главном экране нажмите "
                           "«Получить тестовую криптовалюту», затем оплатите.",
        "live": "Страница обновляется сама",
        "paid_note": "Получено {paid}. На баланс магазина зачислено {credited} USDT.",
        "expired_note": "Счёт не оплатили вовремя. Оформите заказ заново.",
        "back": "Вернуться в магазин",
        "again": "Купить что-нибудь ещё",
        "step_create": "Магазин выставляет счёт",
        "step_create_sub": "`POST {api}/createInvoice` с токеном приложения в заголовке `TgPayCrypto-API-Token`.",
        "step_pay": "Покупатель платит на странице TgPay Crypto",
        "step_pay_wait": "Ждём: откройте страницу оплаты и оплатите.",
        "step_pay_done": "Оплачено {when} UTC.",
        "step_hook": "TgPay Crypto отправляет вебхук",
        "step_hook_wait": "Придёт сразу после оплаты.",
        "step_hook_ok": "Подпись верна: HMAC-SHA-256 от тела запроса как есть, ключ — SHA-256 от секрета приложения.",
        "step_hook_api": "Магазин первым увидел оплату через `getInvoices`; вебхук обычно приходит в течение "
                         "полуминуты и появится здесь.",
        "step_done": "Магазин выдаёт заказ",
        "step_done_sub": "Принимается только оплаченный счёт с ценой и номером заказа этого магазина.",
        "delivered": "Готово: заказ выдан.",
        "request": "Запрос",
        "response": "Ответ",
        "body": "Тело вебхука",
        "not_found": "Такого заказа нет.",
        "limit": "Слишком много заказов из вашей сети. Попробуйте через час.",
        "failed": "Не удалось выставить счёт. Попробуйте через минуту.",
    },
}

log = logging.getLogger("store")
http: ClientSession  # created in main()


# --------------------------------------------------------------- storage

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS orders (
                id          TEXT PRIMARY KEY,
                product     TEXT NOT NULL,
                price       TEXT NOT NULL,
                lang        TEXT NOT NULL,
                ip          TEXT NOT NULL,
                status      TEXT NOT NULL,      -- new | paid | expired
                invoice_id  INTEGER,
                pay_url     TEXT,
                request     TEXT,
                response    TEXT,
                webhook     TEXT,               -- the raw body, as it came
                paid_via    TEXT,               -- webhook | api
                paid_note   TEXT,
                credited    TEXT,
                paid_at     TEXT,
                created_at  INTEGER NOT NULL,
                checked_at  INTEGER NOT NULL DEFAULT 0
            )"""
        )
        conn.execute("CREATE INDEX IF NOT EXISTS orders_ip ON orders (ip, created_at)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS updates (update_id INTEGER PRIMARY KEY, seen_at INTEGER NOT NULL)"
        )


# ---------------------------------------------------------- Merchant API

async def tgpay(method: str, read: bool = False, **params):
    """Read methods are GET, write methods are POST with a JSON body."""
    url = f"{API}/{method}"
    headers = {"TgPayCrypto-API-Token": TGPAY_TOKEN}
    if read:
        request = http.get(url, params=params, headers=headers)
    else:
        request = http.post(url, json=params, headers=headers)
    async with request as resp:
        data = await resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"{method}: {data.get('error')}")
    return data["result"]


def same_amount(a, b) -> bool:
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except (InvalidOperation, TypeError):
        return False


def credited_usdt(invoice: dict) -> str | None:
    """What the shop's balance got, in USDT (the invoice's swap_to).

    Paid in another asset: the swap's output, once it is done. Paid in
    USDT itself there is no swap — the payment less the service fee.
    """
    if invoice.get("swapped_to") == "USDT" and invoice.get("swapped_output"):
        return str(invoice["swapped_output"])
    if invoice.get("paid_asset") == "USDT" and invoice.get("paid_amount"):
        try:
            paid = Decimal(str(invoice["paid_amount"]))
            fee = Decimal(str(invoice.get("fee_amount") or "0")) if invoice.get("fee_asset") in (None, "USDT") else Decimal(0)
        except InvalidOperation:
            return None
        return format(paid - fee, "f")
    return None


def settle(invoice: dict, via: str, raw: str | None = None, update_id: int | None = None) -> bool:
    """Mark the order paid; True when THIS call paid it.

    A signed body is still not taken on trust: the invoice must be paid,
    priced as the shop priced it and name an order that waits for payment.
    The update id and the status change are written in ONE transaction.
    """
    order_id = invoice.get("payload") or ""
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if update_id is not None:
            try:
                conn.execute(
                    "INSERT INTO updates (update_id, seen_at) VALUES (?, ?)",
                    (update_id, int(time.time())),
                )
            except sqlite3.IntegrityError:
                conn.execute("ROLLBACK")  # a repeated delivery of the same event
                return False
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        valid = (
            order is not None
            and invoice.get("status") == "paid"
            and invoice.get("invoice_id") == order["invoice_id"]
            and invoice.get("currency_type") == "fiat"
            and invoice.get("fiat") == "USD"
            and same_amount(invoice.get("amount"), order["price"])
        )
        changed = 0
        if valid:
            changed = conn.execute(
                "UPDATE orders SET status = 'paid', paid_via = ?, webhook = coalesce(?, webhook), "
                "paid_note = ?, credited = ?, paid_at = ? WHERE id = ? AND status = 'new'",
                (
                    via,
                    raw,
                    f"{invoice.get('paid_amount')} {invoice.get('paid_asset')}",
                    credited_usdt(invoice),
                    invoice.get("paid_at"),
                    order_id,
                ),
            ).rowcount
            # Already paid (the API read won the race): the webhook that
            # follows is still shown, and a swap that finished since fills
            # the credited amount.
            conn.execute(
                "UPDATE orders SET webhook = coalesce(webhook, ?), credited = coalesce(credited, ?) "
                "WHERE id = ? AND status = 'paid'",
                (raw, credited_usdt(invoice), order_id),
            )
        conn.execute("COMMIT")
    if not valid:
        log.warning("invoice %s does not match an order: %s", invoice.get("invoice_id"), order_id)
    return bool(changed)


async def refresh(order: sqlite3.Row) -> None:
    """Webhook delivery is not guaranteed: an unpaid order the buyer is
    looking at asks the API itself, at most every few seconds."""
    now = int(time.time())
    pause = RECHECK_AFTER if now - order["created_at"] < FRESH_FOR else RECHECK_LATER
    if order["status"] != "new" or not order["invoice_id"] or now - order["checked_at"] < pause:
        return
    with db() as conn:
        conn.execute("UPDATE orders SET checked_at = ? WHERE id = ?", (now, order["id"]))
    try:
        found = await tgpay("getInvoices", read=True, invoice_ids=str(order["invoice_id"]))
    except Exception:
        log.exception("getInvoices failed for %s", order["id"])
        return
    for invoice in found.get("items", []):
        if invoice.get("status") == "paid":
            settle(invoice, via="api")
        elif invoice.get("status") == "expired":
            with db() as conn:
                conn.execute("UPDATE orders SET status = 'expired' WHERE id = ? AND status = 'new'", (order["id"],))


# ------------------------------------------------------------------ pages

def lang_of(request: web.Request) -> str:
    asked = request.query.get("lang")
    if asked in TEXTS:
        return asked
    accept = request.headers.get("Accept-Language", "").lower()
    return "ru" if accept.startswith(("ru", "uk", "be", "kk")) else "en"


def client_ip(request: web.Request) -> str:
    # Behind Cloudflare + nginx: the edge's header names the visitor.
    return request.headers.get("CF-Connecting-IP") or request.remote or "anon"


def e(value) -> str:
    return html.escape(str(value), quote=True)


GLYPHS = {
    # 24px outline glyphs, drawn for this page.
    "cup": '<path d="M5 8h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5V8Z"/><path d="M16 9h1.5a2.5 2.5 0 0 1 0 5H16"/><path d="M8 3v2M11 3v2"/>',
    "croissant": '<path d="M3 15.5C3 10 7 6 12 6s9 4 9 9.5l-3.2 1.7L16 11l-2.4 6.6h-3.2L8 11l-1.8 6.2L3 15.5Z"/>',
    "pizza": '<path d="M3.5 6.5c5.5-2.7 11.5-2.7 17 0L12 21 3.5 6.5Z"/><path d="M5.3 9.6c4.4-1.9 9-1.9 13.4 0"/><path d="M10 12.5h.01M14 13.5h.01M12 16.5h.01"/>',
    # The TgPay Crypto kit's own glyphs.
    "check": '<path d="m4.5 12.75 6 6 9-13.5"/>',
    "chevron": '<path d="m8.25 4.5 7.5 7.5-7.5 7.5"/>',
}


def glyph(name: str, size: int = 28, width: float = 1.7) -> str:
    return (
        f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="currentColor" '
        f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{GLYPHS[name]}</svg>'
    )


ARROW = '<span class="arr" aria-hidden="true">→</span>'


def rich(text: str) -> str:
    """Escaped text; a name in `backticks` becomes a code chip."""
    parts = e(text).split("`")
    return "".join(f"<code>{part}</code>" if i % 2 else part for i, part in enumerate(parts))


def json_html(value, depth: int = 0, live: tuple = ()) -> str:
    """JSON for a code window: indented, keys dimmed, strings tinted. The
    top-level keys named in `live` get a hook the catalog's script rewrites."""
    pad = "  " * depth
    if isinstance(value, dict) and value:
        rows = []
        for key, item in value.items():
            shown = json_html(item, depth + 1)
            if key in live:
                shown = f'<span class="c-live" data-live="{e(key)}">{shown}</span>'
            rows.append(f'{pad}  <span class="c-key">{e(json.dumps(key, ensure_ascii=False))}</span>: {shown}')
        return "{\n" + ",\n".join(rows) + f"\n{pad}}}"
    if isinstance(value, list) and value:
        if len(value) <= 4 and not any(isinstance(item, (dict, list)) for item in value):
            return "[" + ", ".join(json_html(item) for item in value) + "]"
        return "[\n" + ",\n".join(f"{pad}  {json_html(item, depth + 1)}" for item in value) + f"\n{pad}]"
    text = e(json.dumps(value, ensure_ascii=False))
    return f'<span class="c-str">{text}</span>' if isinstance(value, str) else text


def code_win(title: str, code: str, foot: str = "") -> str:
    """A dark code window; `title` and `code` are HTML already."""
    return (
        f'<div class="code-win"><div class="code-bar"><i></i><i></i><i></i><span>{title}</span></div>'
        f'<pre dir="ltr" tabindex="0">{code}</pre>{foot}</div>'
    )


def site(lang: str, path: str = "") -> str:
    """A page of tgpaycrypto.com in the visitor's language (the English home is the root)."""
    return f"{SITE_URL}/" if lang == "en" and not path else f"{SITE_URL}/{lang}/{path}"


def out(href: str, label: str, cls: str = "") -> str:
    """A link that leaves the shop; `label` is HTML already."""
    attr = f' class="{cls}"' if cls else ""
    return f'<a{attr} href="{e(href)}" target="_blank" rel="noopener">{label}</a>'


def brand(t: dict, lang: str, size: int = 36) -> str:
    return (
        f'<a class="brand" href="/?lang={lang}" aria-label="{e(t["title"])}">'
        f'<img src="/static/logo-mark.svg" alt="" width="{size}" height="{size}">'
        f'<span class="brand-word">tgpay crypto</span><span class="brand-tag">{e(t["brand_tag"])}</span></a>'
    )


def page(t: dict, lang: str, body: str, path: str = "/", title: str = "") -> web.Response:
    other = "ru" if lang == "en" else "en"
    source = out(SOURCE_URL, e(t["source"])) if SOURCE_URL else ""
    doc = f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<meta name="theme-color" content="#f1f1f3">
<title>{e(f"{title} · {t['title']}" if title else t["title"])}</title>
<link rel="icon" href="/static/logo-mark.svg" type="image/svg+xml">
<link rel="preload" href="/static/fonts/geologica-{"cyrillic" if lang == "ru" else "latin"}.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/static/store.css?v={ASSETS}">
<script src="/static/store.js?v={ASSETS}" defer></script></head>
<body>
<header class="site-header"><nav class="wrap bar" aria-label="{e(t["nav"])}">
{brand(t, lang)}
<div class="nav-links"><a href="/?lang={lang}#how">{e(t["how_title"])}</a>{out(DOCS_URL, e(t["docs"]))}{source}</div>
<div class="bar-end"><a class="lang-btn" href="{e(path)}?lang={other}" lang="{other}" hreflang="{other}">{e(t["lang_other"])}</a>
{out(site(lang, "api/"), e(t["api"]), "btn btn-accent header-cta")}</div>
</nav></header>
<main>{body}</main>
<footer class="site-footer"><div class="wrap">
<div class="foot">
<div>{brand(t, lang, 40)}<p class="foot-about">{e(t["foot_about"])}</p></div>
<div class="foot-col"><span class="mini-label">{e(t["foot_dev"])}</span>
{out(site(lang, "api/"), e(t["api"]))}{out(DOCS_URL, e(t["docs"]))}{source}{out(TEST_BOT_URL, e(t["test_bot"]))}</div>
<div class="foot-col"><span class="mini-label">TgPay Crypto</span>
{out(site(lang), "tgpaycrypto.com")}{out(BOT_URL, e(t["bot"]))}</div>
</div>
<p class="foot-legal">© {time.gmtime().tm_year} TgPay Crypto</p>
</div></footer>
</body></html>"""
    return web.Response(text=doc, content_type="text/html")


def notice(t: dict, lang: str, text: str) -> web.Response:
    """A whole page for one sentence: no such order, the limit, a failed call."""
    body = (
        f'<div class="wrap"><div class="panel notice"><h1 class="display">{e(text)}</h1>'
        f'<a class="btn btn-accent" href="/?lang={lang}">{e(t["back"])}</a></div></div>'
    )
    return page(t, lang, body)


def invoice_params(order_id: str, product: str, method: str) -> dict:
    """What createInvoice is called with — and what the catalog shows before the click."""
    return {
        "currency_type": "fiat",
        "fiat": "USD",
        "amount": PRODUCTS[product]["price"],
        "swap_to": "USDT",                  # whatever is paid, the shop gets USDT
        "description": f"{TEXTS['en'][product]} · {TEXTS['en']['title']}",
        "payload": order_id,                # comes back in the webhook as is
        "client_invoice_id": order_id,      # a retry returns the same invoice
        "expires_in": INVOICE_TTL,
        "paid_btn_name": "callback",        # the pay page's button back to the shop
        "paid_btn_url": f"{PUBLIC_URL}/order/{order_id}",
        "allow_comments": False,
        "allow_anonymous": False,
        "payment_methods": METHODS[method],  # how the buyer may pay
    }


async def index(request: web.Request) -> web.Response:
    lang = lang_of(request)
    t = TEXTS[lang]
    first = next(iter(PRODUCTS))
    # The radios and the Buy buttons carry their piece of the request as the
    # HTML the preview is drawn with; the script only moves it into place.
    switch = "".join(
        f'<label><input type="radio" name="methods" value="{key}"{" checked" if key == "both" else ""}'
        f' data-code="{e(json_html(names))}"><span>{e(t["m_" + key])}</span></label>'
        for key, names in METHODS.items()
    )
    notes = "".join(f'<p data-for="{key}">{e(t["m_" + key + "_sub"])}</p>' for key in METHODS)
    menu = ""
    for key, product in PRODUCTS.items():
        params = invoice_params("<order id>", key, "both")
        menu += (
            f'<li><span class="item-icon">{glyph(product["glyph"])}</span>'
            f'<div><h3>{e(t[key])}</h3><p class="muted">{e(t[key + "_sub"])}</p></div>'
            f'<button class="btn btn-accent btn-buy" name="product" value="{key}"'
            f' data-code-amount="{e(json_html(params["amount"]))}"'
            f' data-code-description="{e(json_html(params["description"]))}">'
            f'{e(t["buy"].format(price=product["price"]))}</button></li>'
        )
    preview = code_win(
        f'<b>POST</b> {e(API.split("://", 1)[-1])}/createInvoice',
        json_html(invoice_params("<order id>", first, "both"), live=("amount", "description", "payment_methods")),
        '<div class="code-foot"><div><span class="dot-ok">●</span> invoice_paid '
        '<span class="c-mute">→ POST /tgpay/store-webhook</span></div>'
        '<div class="c-mute">TgPayCrypto-API-Signature: HMAC-SHA-256 of the raw body</div></div>',
    )
    steps = "".join(
        f'<li class="card"><span class="step-n">0{i}</span><h3>{e(t[f"how_{i}_t"])}</h3>'
        f'<p class="muted">{rich(t[f"how_{i}"])}</p></li>'
        for i in range(1, 5)
    )
    source = out(SOURCE_URL, e(t["source"]), "btn btn-ghost-light") if SOURCE_URL else ""
    body = f"""
<section class="hero"><div class="wrap">
<p class="eyebrow rise"><span class="dot-live"></span>{e(t["testnet"])}</p>
<h1 class="display rise rise-2">{e(t["h1"])}</h1>
<p class="hero-lead rise rise-3">{e(t["lead"])}</p>
</div></section>
<section class="shop"><div class="wrap">
<form class="split" method="post" action="/order" data-shop data-busy-label="{e(t["busy"])}">
<input type="hidden" name="lang" value="{lang}">
<div class="shop-main">
<fieldset class="panel methods">
<legend class="sr-only">{e(t["methods_title"])}</legend>
<div class="panel-head" aria-hidden="true"><span class="step-n">01</span><h2>{e(t["methods_title"])}</h2></div>
<div class="seg">{switch}</div>
<div class="method-notes">{notes}</div>
</fieldset>
<div class="panel">
<div class="panel-head"><span class="step-n">02</span><h2>{e(t["items_title"])}</h2></div>
<ul class="menu">{menu}</ul>
</div>
</div>
<aside class="code-side sticky" aria-label="{e(t["code_caption"])}">
<span class="mini-label">{e(t["code_caption"])}</span>
{preview}
<p class="code-note">{e(t["code_note"])}</p>
</aside>
</form>
</div></section>
<section class="sec" id="how"><div class="wrap">
<div class="sec-head">
<div class="sec-title"><span class="eyebrow">{e(t["how_title"])}</span><h2 class="display h2">{e(t["how_h2"])}</h2></div>
<p class="muted sec-aside">{e(t["how_aside"])}</p>
</div>
<ol class="grid-4">{steps}</ol>
<div class="cta-band">
<div><h2 class="display">{e(t["cta_h"])}</h2><p>{e(t["cta_p"])}</p></div>
<div class="cta-actions">{out(DOCS_URL, e(t["docs"]) + ARROW, "btn btn-white")}{source}</div>
</div>
</div></section>"""
    return page(t, lang, body)


async def create_order(request: web.Request) -> web.Response:
    form = await request.post()
    asked = str(form.get("lang") or "")
    lang = asked if asked in TEXTS else lang_of(request)
    t = TEXTS[lang]
    product = str(form.get("product") or "")
    if product not in PRODUCTS:
        raise web.HTTPFound(f"/?lang={lang}")
    method = str(form.get("methods") or "both")
    if method not in METHODS:
        method = "both"
    ip = client_ip(request)
    now = int(time.time())
    with db() as conn:
        recent = conn.execute(
            "SELECT count(*) FROM orders WHERE ip = ? AND created_at > ?", (ip, now - 3600)
        ).fetchone()[0]
    if recent >= ORDERS_PER_HOUR:
        return notice(t, lang, t["limit"])

    order_id = uuid.uuid4().hex
    price = PRODUCTS[product]["price"]
    params = invoice_params(order_id, product, method)
    with db() as conn:
        conn.execute(
            "INSERT INTO orders (id, product, price, lang, ip, status, request, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'new', ?, ?)",
            (order_id, product, price, lang, ip, json.dumps(params), now),
        )
    try:
        invoice = await tgpay("createInvoice", **params)
    except Exception:
        log.exception("createInvoice failed for %s", order_id)
        with db() as conn:
            conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        return notice(t, lang, t["failed"])
    # The web pay page (no Telegram needed) when the invoice can be paid
    # to an address; the Telegram link for a wallet-only invoice.
    pay_url = invoice.get("web_app_invoice_url") or invoice["pay_url"]
    with db() as conn:
        conn.execute(
            "UPDATE orders SET invoice_id = ?, pay_url = ?, response = ? WHERE id = ?",
            (invoice["invoice_id"], pay_url, json.dumps(invoice), order_id),
        )
    raise web.HTTPFound(f"/order/{order_id}?lang={lang}")


def method_of(order: sqlite3.Row) -> str:
    """The METHODS key the order's invoice was created with ('' for orders
    from before the choice existed)."""
    try:
        asked = json.loads(order["request"] or "{}").get("payment_methods")
    except ValueError:
        return ""
    return next((k for k, v in METHODS.items() if v == asked), "")


def expires_at(order: sqlite3.Row) -> int:
    """When the invoice stops taking a payment, Unix seconds."""
    try:
        stamp = datetime.fromisoformat(json.loads(order["response"])["expiration_date"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return int(stamp.timestamp())
    except (KeyError, TypeError, ValueError, AttributeError):
        return order["created_at"] + INVOICE_TTL


def raw_block(key: str, label: str, title: str, raw: str | None, opened: bool = False) -> str:
    """A request, an answer or a webhook body, folded under its name."""
    if not raw:
        return ""
    try:
        code = json_html(json.loads(raw))
    except ValueError:
        code = e(raw)
    return (
        f'<details class="raw" data-key="{key}"{" open" if opened else ""}>'
        f'<summary>{glyph("chevron", 14, 2.2)}{e(label)}</summary>{code_win(title, code)}</details>'
    )


def order_html(order: sqlite3.Row, t: dict) -> str:
    status = order["status"]
    price = order["price"]
    lang = t["code"]
    paid = status == "paid"
    method = method_of(order)
    product = PRODUCTS.get(order["product"], {})

    # ---- the order itself: what, how much, what to do next
    facts = f'<div><dt>{e(t["price"])}</dt><dd>${e(price)}</dd></div>'
    if method:
        facts += f'<div><dt>{e(t["method"])}</dt><dd>{e(t["m_" + method])}</dd></div>'
    act = ""
    if status == "new" and order["pay_url"]:
        until = expires_at(order)
        left = max(0, until - int(time.time()))
        facts += (
            f'<div><dt>{e(t["left"])}</dt>'
            f'<dd class="tnum" data-expires="{until}">{left // 60}:{left % 60:02d}</dd></div>'
        )
        act = (
            f'<a class="btn btn-accent btn-block" href="{e(order["pay_url"])}">'
            f'{e(t["pay"].format(price=price))}{ARROW}</a>'
            f'<p class="hint muted">{e(t["pay_hint_wallet"] if method == "wallet" else t["pay_hint"])}</p>'
            f'<p class="live-note"><i class="pulse"></i>{e(t["live"])}</p>'
        )
    elif paid:
        act = (
            f'<p class="done-note">{glyph("check", 20, 2.2)}{e(t["delivered"])}</p>'
            f'<a class="btn btn-ghost btn-block" href="/?lang={lang}">{e(t["again"])}</a>'
        )
    elif status == "expired":
        act = (
            f'<p class="muted">{e(t["expired_note"])}</p>'
            f'<a class="btn btn-accent btn-block" href="/?lang={lang}">{e(t["back"])}</a>'
        )
    mark = {"new": '<i class="pulse"></i>', "paid": glyph("check", 14, 2.6)}.get(status, "")
    icon = f'<span class="item-icon">{glyph(product["glyph"])}</span>' if product else ""
    sub = t.get(order["product"] + "_sub")
    card = f"""<div class="panel order-card sticky">
<div class="order-top"><span class="mini-label">{e(t["order"])} {e(order["id"][:8].upper())}</span>
<span class="status-line st-{e(status)}">{mark}{e(t["status_" + status])}</span></div>
<div class="order-item">{icon}<div><h1 class="display">{e(t.get(order["product"], order["product"]))}</h1>
{f'<p class="muted">{e(sub)}</p>' if sub else ''}</div></div>
<dl class="facts">{facts}</dl>
<div class="order-act">{act}</div>
</div>"""

    # ---- the four steps, each as it happened
    step_pay = t["step_pay_wait"]
    if paid:
        when = (order["paid_at"] or "").replace("T", " ")[:19]
        step_pay = t["step_pay_done"].format(when=when)
        if order["paid_note"]:
            step_pay += " " + t["paid_note"].format(paid=order["paid_note"], credited=order["credited"] or "—")
    elif status == "expired":
        step_pay = t["status_expired"] + "."
    if order["webhook"]:
        hook = f'<p class="ok">{glyph("check", 16, 2.4)}<span>{e(t["step_hook_ok"])}</span></p>' + raw_block(
            "hook", t["body"], "<b>POST</b> /tgpay/store-webhook", order["webhook"], opened=True
        )
    elif order["paid_via"] == "api":
        hook = f'<p class="muted">{rich(t["step_hook_api"])}</p>'
    else:
        hook = f'<p class="muted">{e(t["step_hook_wait"])}</p>'
    create = (
        f'<p class="muted">{rich(t["step_create_sub"].format(api=API))}</p>'
        + raw_block("request", t["request"], "<b>POST</b> /createInvoice", order["request"])
        + raw_block("response", t["response"], "<b>200</b> /createInvoice", order["response"])
    )
    done = f'<p class="muted">{e(t["step_done_sub"])}</p>'
    steps = [
        ("done", t["step_create"], create),
        ("done" if paid else "failed" if status == "expired" else "now", t["step_pay"],
         f'<p class="muted">{e(step_pay)}</p>'),
        ("done" if order["webhook"] else "now" if order["paid_via"] == "api" else "todo", t["step_hook"], hook),
        ("done" if paid else "todo", t["step_done"], done),
    ]
    flow = "".join(
        f'<li class="{state}"><span class="flow-mark">{glyph("check", 16, 2.6) if state == "done" else f"0{n}"}</span>'
        f'<div><h3>{e(title)}</h3>{inner}</div></li>'
        for n, (state, title, inner) in enumerate(steps, 1)
    )
    return f'<div class="split order-split">{card}<ol class="flow">{flow}</ol></div>'


async def order_page(request: web.Request) -> web.Response:
    lang = lang_of(request)
    t = TEXTS[lang]
    order_id = request.match_info["order_id"]
    with db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if order is None:
        return notice(t, lang, t["not_found"])
    await refresh(order)
    with db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    body = (
        f'<section class="order-sec"><div class="wrap">'
        f'<a class="link-arrow back" href="/?lang={lang}"><span class="arr" aria-hidden="true">←</span>{e(t["back"])}</a>'
        f'<div id="order" data-status="{e(order["status"])}" data-hook="{1 if order["webhook"] else 0}">'
        f'{order_html(order, t)}</div></div></section>'
    )
    return page(t, lang, body, request.path, f'{t["order"]} {order["id"][:8].upper()}')


async def order_state(request: web.Request) -> web.Response:
    lang = lang_of(request)
    order_id = request.match_info["order_id"]
    with db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if order is None:
        raise web.HTTPNotFound()
    await refresh(order)
    with db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return web.json_response({"status": order["status"], "hook": bool(order["webhook"]), "html": order_html(order, TEXTS[lang])})


async def webhook(request: web.Request) -> web.Response:
    raw = await request.read()  # the RAW bytes: the signature covers them, not re-serialized JSON
    expected = hmac.new(SIGNING_KEY, raw, hashlib.sha256).hexdigest()
    got = request.headers.get("TgPayCrypto-API-Signature", "").strip().lower()
    if not hmac.compare_digest(expected.encode(), got.encode()):
        return web.Response(status=401)
    update = json.loads(raw)
    if update.get("update_type") == "invoice_paid":
        settle(update["payload"], via="webhook", raw=raw.decode(), update_id=update["update_id"])
    return web.Response(text="ok")


async def health(_: web.Request) -> web.Response:
    return web.Response(text="ok")


async def cache_static(request: web.Request, response: web.StreamResponse) -> None:
    """A link with ?v= names one version for good; the rest (fonts, the logo) keeps for a day."""
    if request.path.startswith("/static/") and response.status == 200:
        if request.path.endswith(".woff2"):
            response.content_type = "font/woff2"  # Python before 3.14 does not know the type
        versioned = "v" in request.query
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if versioned else "public, max-age=86400"
        )


async def prune() -> None:
    """Orders are a demo's: a week is enough."""
    while True:
        await asyncio.sleep(3600)
        try:
            cutoff = int(time.time()) - 7 * 86400
            with db() as conn:
                conn.execute("DELETE FROM orders WHERE created_at < ?", (cutoff,))
                conn.execute("DELETE FROM updates WHERE seen_at < ?", (cutoff,))
        except Exception:
            log.exception("prune failed")


async def main() -> None:
    global http
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    init_db()
    http = ClientSession(timeout=ClientTimeout(total=20))
    app = web.Application(client_max_size=64 * 1024)
    app.router.add_get("/", index)
    app.router.add_post("/order", create_order)
    app.router.add_get("/order/{order_id:[0-9a-f]{32}}", order_page)
    app.router.add_get("/order/{order_id:[0-9a-f]{32}}/state", order_state)
    app.router.add_post("/tgpay/store-webhook", webhook)
    app.router.add_get("/healthz", health)
    app.router.add_static("/static", STATIC)
    app.on_response_prepare.append(cache_static)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    log.info("demo store on :%s, API %s", PORT, API)
    try:
        await prune()
    finally:
        await runner.cleanup()
        await http.close()


if __name__ == "__main__":
    asyncio.run(main())
