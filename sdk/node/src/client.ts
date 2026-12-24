import { jsonBody, query } from "./encode.js";
import { ApiError, UnexpectedResponse } from "./errors.js";
import { Methods } from "./methods.js";
import { VERSION } from "./version.js";

export const PRODUCTION_URL = "https://app.tgpaycrypto.com/pay/api";
export const TESTNET_URL = "https://testnet.tgpaycrypto.com/pay/api";
export const TOKEN_HEADER = "TgPayCrypto-API-Token";

export interface ClientOptions {
  /** Use the testnet (coins without value, tokens from @tgpaycrypto_testnet_bot). */
  testnet?: boolean;
  /** Another base address; wins over `testnet`. */
  baseUrl?: string;
  /** How long one request may take, in milliseconds. Default 30 000. */
  timeoutMs?: number;
  /** A `fetch` to use instead of the global one — for a proxy, or in tests. */
  fetch?: typeof fetch;
}

/**
 * Client of the TgPay Crypto Merchant API.
 *
 *     const api = new TgPayCrypto(token, { testnet: true });
 *     const invoice = await api.createInvoice({ asset: "USDT", amount: "5", client_invoice_id: "order-1001" });
 *
 * Every method resolves to the `result` of the API envelope and rejects with
 * {@link ApiError} for `{"ok": false}`. Nothing is retried for you: a
 * money-moving call is safe to repeat only with the same `spend_id` (or
 * `client_invoice_id` for invoices).
 */
export class TgPayCrypto extends Methods {
  readonly baseUrl: string;
  readonly #headers: Record<string, string>;
  readonly #timeoutMs: number;
  readonly #fetch: typeof fetch;

  constructor(token: string, options: ClientOptions = {}) {
    super();
    if (typeof token !== "string" || !token.trim()) {
      throw new TypeError("token: the app's API token is required");
    }
    const base =
      options.baseUrl ?? (options.testnet ? TESTNET_URL : PRODUCTION_URL);
    this.baseUrl = base.replace(/\/+$/, "");
    this.#headers = {
      [TOKEN_HEADER]: token.trim(),
      "User-Agent": `tgpaycrypto-node/${VERSION}`,
    };
    this.#timeoutMs = options.timeoutMs ?? 30_000;
    const impl = options.fetch ?? globalThis.fetch;
    if (typeof impl !== "function") {
      throw new TypeError(
        "fetch is not available here: use Node.js 18 or newer, or pass options.fetch",
      );
    }
    this.#fetch = impl;
  }

  /** Call a method by its API name — for one this version has no wrapper for. */
  request<T = unknown>(
    httpMethod: "GET" | "POST",
    method: string,
    params: object = {},
  ): Promise<T> {
    if (httpMethod !== "GET" && httpMethod !== "POST") {
      throw new TypeError("httpMethod: GET or POST");
    }
    return this.call<T>(httpMethod, method, params);
  }

  protected async call<T>(
    httpMethod: "GET" | "POST",
    method: string,
    params: object,
  ): Promise<T> {
    let url = `${this.baseUrl}/${method}`;
    const init: RequestInit = {
      method: httpMethod,
      headers: { ...this.#headers },
      signal: AbortSignal.timeout(this.#timeoutMs),
    };
    if (httpMethod === "GET") {
      const search = new URLSearchParams(query(params)).toString();
      if (search) url += `?${search}`;
    } else {
      (init.headers as Record<string, string>)["Content-Type"] =
        "application/json";
      init.body = JSON.stringify(jsonBody(params));
    }
    const response = await this.#fetch(url, init);
    const body = await response.text();
    let data: unknown;
    try {
      data = JSON.parse(body);
    } catch {
      data = undefined;
    }
    if (typeof data === "object" && data !== null) {
      const envelope = data as {
        ok?: unknown;
        result?: unknown;
        error?: unknown;
      };
      if (envelope.ok === true) return envelope.result as T;
      if (
        envelope.ok === false &&
        typeof envelope.error === "object" &&
        envelope.error !== null
      ) {
        const error = envelope.error as { code?: unknown; name?: unknown };
        const code = Number(error.code ?? response.status);
        throw new ApiError(
          method,
          Number.isFinite(code) ? code : response.status,
          String(error.name ?? ""),
        );
      }
    }
    throw new UnexpectedResponse(method, response.status, body.slice(0, 500));
  }
}
