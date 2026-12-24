<?php

declare(strict_types=1);

namespace TgPayCrypto;

use TgPayCrypto\Exception\TransportException;

/**
 * Sends requests with the cURL extension. One handle is kept, so calls of one
 * client reuse the connection.
 */
final class CurlTransport implements Transport
{
    private ?\CurlHandle $handle = null;

    /**
     * @param array<int, mixed> $options extra cURL options, for example `[CURLOPT_PROXY => 'http://10.0.0.1:3128']`
     */
    public function __construct(private readonly array $options = [])
    {
    }

    public function send(string $method, string $url, array $headers, ?string $body, float $timeout): array
    {
        if ($this->handle === null) {
            $handle = curl_init();
            if ($handle === false) {
                throw new TransportException('cURL could not start');
            }
            $this->handle = $handle;
        } else {
            curl_reset($this->handle);
        }

        $lines = [];
        foreach ($headers as $name => $value) {
            $lines[] = "$name: $value";
        }
        $milliseconds = max(1, (int) round($timeout * 1000));
        $options = [
            CURLOPT_URL => $url,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_HTTPHEADER => $lines,
            CURLOPT_TIMEOUT_MS => $milliseconds,
            CURLOPT_CONNECTTIMEOUT_MS => min($milliseconds, 10_000),
            CURLOPT_FOLLOWLOCATION => false,
        ];
        if ($method === 'POST') {
            $options[CURLOPT_POST] = true;
            $options[CURLOPT_POSTFIELDS] = $body ?? '';
        }
        curl_setopt_array($this->handle, $this->options + $options);

        $text = curl_exec($this->handle);
        if (!is_string($text)) {
            throw new TransportException(
                'no answer from the API: ' . curl_error($this->handle),
                curl_errno($this->handle),
            );
        }
        return [(int) curl_getinfo($this->handle, CURLINFO_RESPONSE_CODE), $text];
    }
}
