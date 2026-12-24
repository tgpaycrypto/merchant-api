<?php

declare(strict_types=1);

namespace TgPayCrypto\Tests;

use PHPUnit\Framework\TestCase;
use TgPayCrypto\Exception\InvalidSignatureException;
use TgPayCrypto\Webhook;

final class WebhookTest extends TestCase
{
    private const SECRET = 'whsec_test_secret';
    private const BODY = '{"update_id":11,"update_type":"invoice_paid","payload":{"invoice_id":7}}';

    private static function sign(string $secret, string $body): string
    {
        return hash_hmac('sha256', $body, hash('sha256', $secret, true));
    }

    public function testTheHeaderName(): void
    {
        self::assertSame('TgPayCrypto-API-Signature', Webhook::SIGNATURE_HEADER);
    }

    public function testAFixedVectorTheSameOneThePythonAndNodePackagesCheck(): void
    {
        $signature = 'de989fd0d306d190c4bf94fe7dcc47413a2af444e443ee199713438bfa423081';
        self::assertTrue(Webhook::verifySignature('whsec_abc', '{"update_id":1}', $signature));
        self::assertFalse(Webhook::verifySignature('whsec_abc', '{"update_id":2}', $signature));
    }

    public function testAValidSignaturePassesInAnyCaseAndWithWhitespaceAroundIt(): void
    {
        $signature = self::sign(self::SECRET, self::BODY);
        self::assertTrue(Webhook::verifySignature(self::SECRET, self::BODY, $signature));
        self::assertTrue(Webhook::verifySignature(self::SECRET, self::BODY, '  ' . strtoupper($signature) . "\n"));
    }

    public function testAWrongOrMalformedSignatureFails(): void
    {
        $signatures = [null, '', 'abc', str_repeat('z', 64), str_repeat('0', 64), str_repeat('0', 63)];
        foreach ($signatures as $signature) {
            self::assertFalse(Webhook::verifySignature(self::SECRET, self::BODY, $signature));
        }
    }

    public function testAChangedBodyOrAnotherSecretFails(): void
    {
        $signature = self::sign(self::SECRET, self::BODY);
        self::assertFalse(Webhook::verifySignature(self::SECRET, self::BODY . ' ', $signature));
        self::assertFalse(Webhook::verifySignature('whsec_other', self::BODY, $signature));
    }

    public function testParseUpdateReturnsTheUpdate(): void
    {
        $update = Webhook::parseUpdate(self::SECRET, self::BODY, self::sign(self::SECRET, self::BODY));
        self::assertSame(11, $update['update_id']);
        self::assertSame(['invoice_id' => 7], $update['payload']);
    }

    public function testParseUpdateRefusesASignedBodyThatIsNotAnUpdate(): void
    {
        foreach (['not json', '[1, 2]', '{"no_id": 1}', 'null', '"text"'] as $body) {
            try {
                Webhook::parseUpdate(self::SECRET, $body, self::sign(self::SECRET, $body));
                self::fail("$body was accepted");
            } catch (InvalidSignatureException $e) {
                self::assertStringContainsString('the body is not', $e->getMessage());
            }
        }
    }

    public function testParseUpdateRefusesAWrongSignatureBeforeParsing(): void
    {
        $this->expectException(InvalidSignatureException::class);
        $this->expectExceptionMessage('the signature does not match the body');
        Webhook::parseUpdate(self::SECRET, self::BODY, str_repeat('0', 64));
    }
}
