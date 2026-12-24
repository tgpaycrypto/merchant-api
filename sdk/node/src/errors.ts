/** Base class for every error of this package. */
export class TgPayCryptoError extends Error {
  constructor(message: string) {
    super(message);
    this.name = new.target.name;
  }
}

/**
 * The API answered `{"ok": false, "error": {"code", "name"}}`.
 *
 * Branch on `errorName` (for example `insufficient_funds`, `rate_limited`,
 * `idempotency_conflict`); `code` repeats the HTTP status.
 */
export class ApiError extends TgPayCryptoError {
  constructor(
    /** The API method that was called. */
    readonly method: string,
    /** `error.code` of the answer — the HTTP status. */
    readonly code: number,
    /** `error.name` of the answer. */
    readonly errorName: string,
  ) {
    super(`${method}: ${code} ${errorName}`);
  }
}

/** The answer had no API envelope: a proxy page, a framework rejection, bad JSON. */
export class UnexpectedResponse extends TgPayCryptoError {
  constructor(
    readonly method: string,
    readonly status: number,
    /** The first 500 characters of the answer. */
    readonly body: string,
  ) {
    super(`${method}: HTTP ${status} without an API envelope`);
  }
}

/** A webhook delivery whose signature does not match its body. */
export class InvalidSignature extends TgPayCryptoError {}
