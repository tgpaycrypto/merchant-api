<?php

declare(strict_types=1);

namespace TgPayCrypto;

/**
 * Turns PHP arguments into what the API accepts.
 *
 * Amounts travel as decimal strings. A float is refused everywhere: 0.1 + 0.2
 * is not 0.3, and the API hashes the amount string for idempotent replays.
 *
 * @internal
 */
final class Encode
{
    private const AMOUNT_NAME = '/(^|_)amount(_|$)/';

    /**
     * A POST body: arguments left at null are omitted.
     *
     * @param array<string, mixed> $params
     * @return array<string, mixed>
     */
    public static function jsonBody(array $params): array
    {
        $out = [];
        foreach ($params as $key => $value) {
            if ($value !== null) {
                $out[$key] = self::json((string) $key, $value);
            }
        }
        return $out;
    }

    /**
     * A GET query: null omitted, a list becomes comma-separated values.
     *
     * @param array<string, mixed> $params
     * @return array<string, string>
     */
    public static function query(array $params): array
    {
        $out = [];
        foreach ($params as $key => $value) {
            if ($value === null) {
                continue;
            }
            $name = (string) $key;
            if (is_array($value)) {
                if (!array_is_list($value)) {
                    throw new \InvalidArgumentException("$name: a nested value cannot go into a query string");
                }
                $out[$name] = implode(',', array_map(
                    static fn (mixed $item): string => self::text($name, $item),
                    $value,
                ));
            } else {
                $out[$name] = self::text($name, $value);
            }
        }
        return $out;
    }

    private static function json(string $name, mixed $value): mixed
    {
        if ($value === null || is_bool($value) || is_string($value)) {
            return $value;
        }
        if (is_int($value) || is_float($value)) {
            self::checkNumber($name, $value);
            return $value;
        }
        if (is_array($value)) {
            $out = [];
            $list = array_is_list($value);
            foreach ($value as $key => $item) {
                $out[$key] = self::json($list ? "{$name}[$key]" : "$name.$key", $item);
            }
            return $out;
        }
        if ($value instanceof \stdClass) {
            $out = new \stdClass();
            foreach (get_object_vars($value) as $key => $item) {
                $out->{$key} = self::json("$name.$key", $item);
            }
            return $out;
        }
        if ($value instanceof \JsonSerializable) {
            return self::json($name, $value->jsonSerialize());
        }
        if ($value instanceof \Stringable) {
            return (string) $value;
        }
        throw new \InvalidArgumentException("$name: a value of type " . get_debug_type($value) . ' cannot be sent');
    }

    private static function text(string $name, mixed $value): string
    {
        if (is_bool($value)) {
            return $value ? 'true' : 'false';
        }
        if (is_int($value) || is_float($value)) {
            self::checkNumber($name, $value);
            return (string) $value;
        }
        if (is_string($value) || $value instanceof \Stringable) {
            return (string) $value;
        }
        throw new \InvalidArgumentException("$name: a nested value cannot go into a query string");
    }

    private static function checkNumber(string $name, int|float $value): void
    {
        $dot = strrpos($name, '.');
        $last = (string) preg_replace('/\[\d+\]$/', '', $dot === false ? $name : substr($name, $dot + 1));
        if (preg_match(self::AMOUNT_NAME, $last) === 1) {
            throw new \InvalidArgumentException("$name: pass the amount as a string, for example \"5\" or \"0.1\"");
        }
        if (is_float($value)) {
            throw new \InvalidArgumentException("$name: floats are not accepted — pass a decimal as a string");
        }
    }
}
