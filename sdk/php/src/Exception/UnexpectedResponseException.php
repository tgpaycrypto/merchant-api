<?php

declare(strict_types=1);

namespace TgPayCrypto\Exception;

/** The answer had no API envelope: a proxy page, a framework rejection, bad JSON. */
class UnexpectedResponseException extends TgPayCryptoException
{
    /**
     * @param string $method the API method that was called
     * @param int $status the HTTP status of the answer
     * @param string $body the first 500 bytes of the answer
     */
    public function __construct(
        public readonly string $method,
        public readonly int $status,
        public readonly string $body,
    ) {
        parent::__construct("$method: HTTP $status without an API envelope", $status);
    }
}
