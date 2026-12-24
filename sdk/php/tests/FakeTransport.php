<?php

declare(strict_types=1);

namespace TgPayCrypto\Tests;

use TgPayCrypto\Transport;

/** Answers every request with one prepared answer and keeps what was sent. */
final class FakeTransport implements Transport
{
    /** @var list<array{method: string, url: string, headers: array<string, string>, body: ?string, timeout: float}> */
    public array $calls = [];

    /** @param array<string, mixed>|string $body */
    public function __construct(private readonly int $status, private readonly array|string $body)
    {
    }

    public function send(string $method, string $url, array $headers, ?string $body, float $timeout): array
    {
        $this->calls[] = compact('method', 'url', 'headers', 'body', 'timeout');
        return [$this->status, is_string($this->body) ? $this->body : (string) json_encode($this->body)];
    }

    /** @return array<string, string> */
    public function query(int $call = 0): array
    {
        parse_str((string) parse_url($this->calls[$call]['url'], PHP_URL_QUERY), $query);
        /** @var array<string, string> $query */
        return $query;
    }

    /** @return array<string, mixed> */
    public function json(int $call = 0): array
    {
        /** @var array<string, mixed> $data */
        $data = json_decode((string) $this->calls[$call]['body'], true, 512, JSON_THROW_ON_ERROR);
        return $data;
    }
}
