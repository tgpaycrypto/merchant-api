<?php

declare(strict_types=1);

namespace TgPayCrypto;

use TgPayCrypto\Exception\InvalidSignatureException;

/**
 * Webhook signature verification.
 *
 * A delivery carries `TgPayCrypto-API-Signature`: the lowercase hex HMAC-SHA256
 * of the RAW request body, keyed with the SHA-256 digest of the app's signing
 * secret (`whsec_…`) — or of the app's primary API token when no signing secret
 * was created. Verify the bytes you received, before parsing them.
 */
final class Webhook
{
    public const SIGNATURE_HEADER = 'TgPayCrypto-API-Signature';

    /** True when `$signature` is the delivery's signature for `$rawBody`. */
    public static function verifySignature(
        #[\SensitiveParameter]
        string $secret,
        string $rawBody,
        ?string $signature,
    ): bool {
        $got = strtolower(trim($signature ?? ''));
        if (preg_match('/\A[0-9a-f]{64}\z/', $got) !== 1) {
            return false;
        }
        $expected = hash_hmac('sha256', $rawBody, hash('sha256', $secret, true));
        return hash_equals($expected, $got);
    }

    /**
     * Verify a delivery and return the update.
     *
     * Deduplicate on `$update['update_id']`: a retried delivery keeps it.
     *
     * @return array<string, mixed>
     * @throws InvalidSignatureException for a wrong signature and for a body that is not an update
     */
    public static function parseUpdate(
        #[\SensitiveParameter]
        string $secret,
        string $rawBody,
        ?string $signature,
    ): array {
        if (!self::verifySignature($secret, $rawBody, $signature)) {
            throw new InvalidSignatureException('the signature does not match the body');
        }
        $update = json_decode($rawBody, true, 512, JSON_BIGINT_AS_STRING);
        if (json_last_error() !== JSON_ERROR_NONE) {
            throw new InvalidSignatureException('the body is not JSON');
        }
        if (!is_array($update) || !array_key_exists('update_id', $update)) {
            throw new InvalidSignatureException('the body is not a webhook update');
        }
        /** @var array<string, mixed> $update */
        return $update;
    }
}
