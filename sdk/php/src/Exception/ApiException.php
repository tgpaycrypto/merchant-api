<?php

declare(strict_types=1);

namespace TgPayCrypto\Exception;

/**
 * The API answered `{"ok": false, "error": {"code", "name"}}`.
 *
 * Branch on `$errorName` (for example `insufficient_funds`, `rate_limited`,
 * `idempotency_conflict`); `getCode()` repeats the HTTP status.
 */
class ApiException extends TgPayCryptoException
{
    /**
     * @param string $method the API method that was called
     * @param int $code `error.code` of the answer — the HTTP status
     * @param string $errorName `error.name` of the answer
     */
    public function __construct(
        public readonly string $method,
        int $code,
        public readonly string $errorName,
    ) {
        parent::__construct("$method: $code $errorName", $code);
    }
}
