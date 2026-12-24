<?php

declare(strict_types=1);

namespace TgPayCrypto\Tools;

/**
 * Compares the live Merchant API spec with the repository's copy and with the SDK.
 */
final class SpecCheck
{
    public const LIVE_URL = 'https://docs.tgpaycrypto.com/crypto-pay-openapi.json';

    /**
     * method -> [HTTP method, {argument: required}]
     *
     * @param array<string, mixed> $spec
     * @return array<string, array{0: string, 1: array<string, bool>}>
     */
    public static function surface(array $spec): array
    {
        $out = [];
        foreach (Generator::operations($spec) as $row) {
            $out[$row['method']] = [
                $row['verb'],
                array_map(static fn (array $p): bool => $p['required'], $row['params']),
            ];
        }
        return $out;
    }

    /**
     * What a caller of the SDK would notice between two specs, one line each.
     *
     * @param array<string, mixed> $old
     * @param array<string, mixed> $new
     * @return list<string>
     */
    public static function changes(array $old, array $new): array
    {
        $before = self::surface($old);
        $after = self::surface($new);
        $out = [];
        foreach (self::names(array_diff_key($after, $before)) as $method) {
            $out[] = "+ $method: new method";
        }
        foreach (self::names(array_diff_key($before, $after)) as $method) {
            $out[] = "- $method: method removed (BREAKING)";
        }
        foreach (self::names(array_intersect_key($before, $after)) as $method) {
            [$verbA, $argsA] = $before[$method];
            [$verbB, $argsB] = $after[$method];
            if ($verbA !== $verbB) {
                $out[] = "! $method: $verbA became $verbB";
            }
            foreach (self::names(array_diff_key($argsB, $argsA)) as $name) {
                $out[] = $argsB[$name]
                    ? "! $method: new REQUIRED argument $name (BREAKING)"
                    : "+ $method: new optional argument $name";
            }
            foreach (self::names(array_diff_key($argsA, $argsB)) as $name) {
                $out[] = "- $method: argument $name removed (BREAKING)";
            }
            foreach (self::names(array_intersect_key($argsA, $argsB)) as $name) {
                if ($argsA[$name] !== $argsB[$name]) {
                    $out[] = $argsB[$name]
                        ? "! $method: argument $name became required (BREAKING)"
                        : "+ $method: argument $name became optional";
                }
            }
        }
        return $out;
    }

    /**
     * ['in sync' | 'wording only' | 'methods changed', lines]
     *
     * @param array<string, mixed> $old
     * @param array<string, mixed> $new
     * @return array{0: string, 1: list<string>}
     */
    public static function verdict(array $old, array $new): array
    {
        if ($old === $new) {
            return ['in sync', []];
        }
        if (Generator::render($old, false) === Generator::render($new, false)) {
            return ['wording only', []];
        }
        $lines = self::changes($old, $new);
        return [
            'methods changed',
            $lines !== [] ? $lines : ['~ argument or answer types changed (see the regenerated src/Methods.php)'],
        ];
    }

    /** @param list<string> $argv the arguments after the script name */
    public static function main(array $argv): int
    {
        $value = static function (string $name) use ($argv): ?string {
            $at = array_search($name, $argv, true);
            return $at === false ? null : ($argv[$at + 1] ?? null);
        };
        $file = $value('--spec-file');
        $raw = $file !== null ? file_get_contents($file) : self::fetch($value('--url') ?? self::LIVE_URL);
        try {
            $live = Generator::parse((string) $raw);
        } catch (\RuntimeException) {
            fwrite(STDERR, "the downloaded document is not an OpenAPI spec\n");
            return 2;
        }
        $repo = Generator::load();
        [$state, $lines] = self::verdict($repo, $live);
        echo "live {$live['info']['version']} vs copy {$repo['info']['version']}: $state\n";
        foreach ($lines as $line) {
            echo "  $line\n";
        }

        if (in_array('--update', $argv, true) && $state !== 'in sync') {
            file_put_contents(Generator::SPEC, $raw);
            file_put_contents(Generator::TARGET, Generator::render($live));
            echo "updated openapi.json and src/Methods.php\n";
            if ($state === 'methods changed') {
                echo "next: bump Client::VERSION, run composer test, tag the release\n";
            }
            return 0;
        }
        if ($state === 'methods changed') {
            return 1;
        }
        return $state === 'wording only' && in_array('--strict', $argv, true) ? 1 : 0;
    }

    private static function fetch(string $url): string
    {
        $handle = curl_init($url);
        curl_setopt_array($handle, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 30,
            CURLOPT_USERAGENT => 'tgpaycrypto-sdk-spec-check',
        ]);
        $body = curl_exec($handle);
        return is_string($body) ? $body : '';
    }

    /**
     * @param array<string, mixed> $map
     * @return list<string>
     */
    private static function names(array $map): array
    {
        $names = array_map('strval', array_keys($map));
        sort($names, SORT_STRING);
        return $names;
    }
}
