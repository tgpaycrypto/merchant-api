<?php

declare(strict_types=1);

namespace TgPayCrypto;

use TgPayCrypto\Exception\TransportException;

/**
 * What carries a request to the API. {@see CurlTransport} is the default;
 * pass your own to {@see Client} for a proxy or in tests.
 */
interface Transport
{
    /**
     * @param 'GET'|'POST' $method
     * @param array<string, string> $headers
     * @param string|null $body the JSON body of a POST
     * @param float $timeout seconds
     * @return array{0: int, 1: string} the HTTP status and the body of the answer
     * @throws TransportException when no answer came: no connection, a timeout
     */
    public function send(string $method, string $url, array $headers, ?string $body, float $timeout): array;
}
