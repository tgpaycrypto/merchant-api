import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";

import {
  ApiError,
  PRODUCTION_URL,
  TESTNET_URL,
  TgPayCrypto,
  TgPayCryptoError,
  UnexpectedResponse,
  VERSION,
} from "../dist/esm/index.js";

function fake(status, body) {
  const calls = [];
  const impl = async (url, init) => {
    calls.push({ url, init });
    return new Response(typeof body === "string" ? body : JSON.stringify(body), { status });
  };
  return { calls, impl };
}

function client(status, body, options = {}) {
  const { calls, impl } = fake(status, body);
  return { api: new TgPayCrypto("token-1", { fetch: impl, ...options }), calls };
}

test("the base address: production, testnet, a custom one without its trailing slash", () => {
  assert.equal(new TgPayCrypto("t").baseUrl, PRODUCTION_URL);
  assert.equal(new TgPayCrypto("t", { testnet: true }).baseUrl, TESTNET_URL);
  assert.equal(new TgPayCrypto("t", { testnet: true, baseUrl: "https://x.test/api/" }).baseUrl, "https://x.test/api");
});

test("a missing token is refused before any request", () => {
  for (const token of ["", "   ", undefined, 5]) {
    assert.throws(() => new TgPayCrypto(token), TypeError);
  }
});

test("POST sends JSON with the token header and returns the result", async () => {
  const { api, calls } = client(200, { ok: true, result: { invoice_id: 7 } });
  const invoice = await api.createInvoice({ asset: "USDT", amount: "5", description: undefined, payload: null });
  assert.deepEqual(invoice, { invoice_id: 7 });
  const { url, init } = calls[0];
  assert.equal(url, `${PRODUCTION_URL}/createInvoice`);
  assert.equal(init.method, "POST");
  assert.equal(init.headers["TgPayCrypto-API-Token"], "token-1");
  assert.equal(init.headers["Content-Type"], "application/json");
  assert.equal(init.headers["User-Agent"], `tgpaycrypto-node/${VERSION}`);
  assert.deepEqual(JSON.parse(init.body), { asset: "USDT", amount: "5" });
  assert.ok(init.signal instanceof AbortSignal);
});

test("GET puts the arguments into the query: booleans as words, arrays comma-separated", async () => {
  const { api, calls } = client(200, { ok: true, result: { items: [] } });
  await api.request("GET", "getInvoices", { status: "paid", invoice_ids: [1, 2], flag: true, count: 10, skip: undefined });
  const url = new URL(calls[0].url);
  assert.equal(url.pathname, "/pay/api/getInvoices");
  assert.deepEqual(Object.fromEntries(url.searchParams), { status: "paid", invoice_ids: "1,2", flag: "true", count: "10" });
  assert.equal(calls[0].init.body, undefined);
});

test("a method without arguments sends no query", async () => {
  const { api, calls } = client(200, { ok: true, result: { app_id: 1 } });
  assert.deepEqual(await api.getMe(), { app_id: 1 });
  assert.equal(calls[0].url, `${PRODUCTION_URL}/getMe`);
});

test("an API error carries the method, the code and the error name", async () => {
  const { api } = client(400, { ok: false, error: { code: 400, name: "insufficient_funds" } });
  await assert.rejects(
    api.transfer({ user_id: 1, asset: "USDT", amount: "500", spend_id: "p-1" }),
    (err) =>
      err instanceof ApiError &&
      err instanceof TgPayCryptoError &&
      err.name === "ApiError" &&
      err.method === "transfer" &&
      err.code === 400 &&
      err.errorName === "insufficient_funds" &&
      err.message === "transfer: 400 insufficient_funds",
  );
});

test("an answer without the envelope is an UnexpectedResponse with the start of the body", async () => {
  for (const [status, body] of [
    [502, "<html>bad gateway</html>"],
    [200, "[1, 2]"],
    [422, JSON.stringify({ detail: "validation" })],
  ]) {
    const { api } = client(status, body);
    await assert.rejects(api.getMe(), (err) => err instanceof UnexpectedResponse && err.status === status && err.body === body);
  }
});

test("numbers: an amount is never a number, a fraction is never sent", async () => {
  const { api, calls } = client(200, { ok: true, result: {} });
  await assert.rejects(api.request("POST", "transfer", { user_id: 1, amount: 5 }), /amount: pass the amount as a string/);
  await assert.rejects(api.request("POST", "transferBatch", { items: [{ user_id: 1, amount: 0.5 }] }), /items\[0\]\.amount/);
  await assert.rejects(api.request("POST", "createInvoice", { expires_in: 1.5 }), /expires_in: 1\.5 is not a whole number/);
  await assert.rejects(api.request("POST", "transfer", { user_id: 2 ** 60 }), /safe integer range/);
  await assert.rejects(api.request("GET", "getInvoices", { min_amount: 3 }), /min_amount/);
  await assert.rejects(api.request("GET", "getInvoices", { filter: { a: 1 } }), /nested value/);
  assert.equal(calls.length, 0);
  await api.request("POST", "transfer", { user_id: 9007199254740993n, amount: "0.1", open_amount: true });
  assert.deepEqual(JSON.parse(calls[0].init.body), { user_id: "9007199254740993", amount: "0.1", open_amount: true });
});

test("request() takes GET or POST only", () => {
  const { api } = client(200, { ok: true, result: null });
  assert.throws(() => api.request("PUT", "getMe"), TypeError);
});

test("the version constant equals package.json", () => {
  const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));
  assert.equal(VERSION, pkg.version);
});

test("require() loads the CommonJS build with the same exports", async () => {
  const require = createRequire(import.meta.url);
  const cjs = require("../dist/cjs/index.js");
  const esm = await import("../dist/esm/index.js");
  assert.deepEqual(Object.keys(cjs).sort(), Object.keys(esm).sort());
  assert.equal(new cjs.TgPayCrypto("t", { testnet: true }).baseUrl, TESTNET_URL);
});
