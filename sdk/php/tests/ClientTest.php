<?php

declare(strict_types=1);

namespace TgPayCrypto\Tests;

use PHPUnit\Framework\TestCase;
use TgPayCrypto\Client;
use TgPayCrypto\Exception\ApiException;
use TgPayCrypto\Exception\TgPayCryptoException;
use TgPayCrypto\Exception\TransportException;
use TgPayCrypto\Exception\UnexpectedResponseException;

final class ClientTest extends TestCase
{
    /**
     * @param array<string, mixed>|string $body
     * @return array{0: Client, 1: FakeTransport}
     */
    private function client(int $status, array|string $body): array
    {
        $transport = new FakeTransport($status, $body);
        return [new Client('token-1', transport: $transport), $transport];
    }

    public function testTheBaseAddressProductionTestnetAndACustomOneWithoutItsTrailingSlash(): void
    {
        self::assertSame(Client::PRODUCTION_URL, (new Client('t'))->baseUrl);
        self::assertSame(Client::TESTNET_URL, (new Client('t', testnet: true))->baseUrl);
        self::assertSame(
            'https://x.test/api',
            (new Client('t', testnet: true, baseUrl: 'https://x.test/api/'))->baseUrl,
        );
    }

    public function testAMissingTokenIsRefusedBeforeAnyRequest(): void
    {
        foreach (['', '   '] as $token) {
            try {
                new Client($token);
                self::fail('an empty token was accepted');
            } catch (\InvalidArgumentException $e) {
                self::assertStringContainsString('token', $e->getMessage());
            }
        }
    }

    public function testPostSendsJsonWithTheTokenHeaderAndReturnsTheResult(): void
    {
        [$api, $sent] = $this->client(200, ['ok' => true, 'result' => ['invoice_id' => 7]]);
        $invoice = $api->createInvoice(asset: 'USDT', amount: '5', description: null);

        self::assertSame(['invoice_id' => 7], $invoice);
        $call = $sent->calls[0];
        self::assertSame(Client::PRODUCTION_URL . '/createInvoice', $call['url']);
        self::assertSame('POST', $call['method']);
        self::assertSame('token-1', $call['headers']['TgPayCrypto-API-Token']);
        self::assertSame('application/json', $call['headers']['Content-Type']);
        self::assertSame('tgpaycrypto-php/' . Client::VERSION, $call['headers']['User-Agent']);
        self::assertSame('{"asset":"USDT","amount":"5"}', $call['body']);
        self::assertSame(30.0, $call['timeout']);
    }

    public function testAPostWithoutArgumentsSendsAnEmptyJsonObject(): void
    {
        [$api, $sent] = $this->client(200, ['ok' => true, 'result' => []]);
        $api->updateApp();
        self::assertSame('{}', $sent->calls[0]['body']);
    }

    public function testAnObjectArgumentStaysAJsonObjectWhenItIsEmpty(): void
    {
        [$api, $sent] = $this->client(200, ['ok' => true, 'result' => []]);
        $api->createInvoice(asset: 'USDT', amount: '5', customer: []);
        $api->createInvoice(asset: 'USDT', amount: '5', customer: ['id' => 'c-1']);
        self::assertSame('{"asset":"USDT","amount":"5","customer":{}}', $sent->calls[0]['body']);
        self::assertSame('{"asset":"USDT","amount":"5","customer":{"id":"c-1"}}', $sent->calls[1]['body']);
    }

    public function testGetPutsTheArgumentsIntoTheQueryBooleansAsWordsListsCommaSeparated(): void
    {
        [$api, $sent] = $this->client(200, ['ok' => true, 'result' => ['items' => []]]);
        $api->request('GET', 'getInvoices', [
            'status' => 'paid',
            'invoice_ids' => [1, 2],
            'flag' => true,
            'count' => 10,
            'skip' => null,
        ]);

        self::assertSame('/pay/api/getInvoices', parse_url($sent->calls[0]['url'], PHP_URL_PATH));
        self::assertSame(
            ['status' => 'paid', 'invoice_ids' => '1,2', 'flag' => 'true', 'count' => '10'],
            $sent->query(),
        );
        self::assertNull($sent->calls[0]['body']);
        self::assertSame('GET', $sent->calls[0]['method']);
    }

    public function testAMethodWithoutArgumentsSendsNoQuery(): void
    {
        [$api, $sent] = $this->client(200, ['ok' => true, 'result' => ['app_id' => 1]]);
        self::assertSame(['app_id' => 1], $api->getMe());
        self::assertSame(Client::PRODUCTION_URL . '/getMe', $sent->calls[0]['url']);
    }

    public function testAnApiErrorCarriesTheMethodTheCodeAndTheErrorName(): void
    {
        [$api] = $this->client(400, ['ok' => false, 'error' => ['code' => 400, 'name' => 'insufficient_funds']]);
        try {
            $api->transfer(asset: 'USDT', amount: '500', spend_id: 'p-1', user_id: 1);
            self::fail('no exception');
        } catch (ApiException $e) {
            self::assertInstanceOf(TgPayCryptoException::class, $e);
            self::assertSame('transfer', $e->method);
            self::assertSame(400, $e->getCode());
            self::assertSame('insufficient_funds', $e->errorName);
            self::assertSame('transfer: 400 insufficient_funds', $e->getMessage());
        }
    }

    public function testAnApiErrorWithoutACodeTakesTheHttpStatus(): void
    {
        [$api] = $this->client(429, ['ok' => false, 'error' => ['name' => 'rate_limited']]);
        try {
            $api->getMe();
            self::fail('no exception');
        } catch (ApiException $e) {
            self::assertSame(429, $e->getCode());
            self::assertSame('rate_limited', $e->errorName);
        }
    }

    public function testAnAnswerWithoutTheEnvelopeIsAnUnexpectedResponseWithTheStartOfTheBody(): void
    {
        $answers = [
            [502, '<html>bad gateway</html>'],
            [200, '[1, 2]'],
            [200, '{}'],
            [422, (string) json_encode(['detail' => 'validation'])],
        ];
        foreach ($answers as [$status, $body]) {
            [$api] = $this->client($status, $body);
            try {
                $api->getMe();
                self::fail('no exception');
            } catch (UnexpectedResponseException $e) {
                self::assertSame('getMe', $e->method);
                self::assertSame($status, $e->status);
                self::assertSame($body, $e->body);
            }
        }
        [$api] = $this->client(500, str_repeat('x', 900));
        try {
            $api->getMe();
            self::fail('no exception');
        } catch (UnexpectedResponseException $e) {
            self::assertSame(500, strlen($e->body));
        }
    }

    public function testNumbersAnAmountIsNeverANumberAndAFloatIsNeverSent(): void
    {
        [$api, $sent] = $this->client(200, ['ok' => true, 'result' => []]);
        $refused = [
            ['POST', 'transfer', ['user_id' => 1, 'amount' => 5], 'amount: pass the amount as a string'],
            ['POST', 'transferBatch', ['items' => [['user_id' => 1, 'amount' => 0.5]]], 'items[0].amount'],
            ['POST', 'createInvoice', ['expires_in' => 1.5], 'expires_in: floats are not accepted'],
            ['POST', 'createInvoice', ['customer' => ['id' => 1.0]], 'customer.id: floats are not accepted'],
            ['GET', 'getInvoices', ['min_amount' => 3], 'min_amount'],
            ['GET', 'getInvoices', ['count' => 2.0], 'count: floats are not accepted'],
            ['GET', 'getInvoices', ['filter' => ['a' => 1]], 'nested value'],
            ['GET', 'getInvoices', ['invoice_ids' => [[1]]], 'nested value'],
        ];
        foreach ($refused as [$verb, $method, $params, $message]) {
            try {
                $api->request($verb, $method, $params);
                self::fail("$method was sent");
            } catch (\InvalidArgumentException $e) {
                self::assertStringContainsString($message, $e->getMessage());
            }
        }
        self::assertSame([], $sent->calls);

        $api->request('POST', 'transfer', ['user_id' => PHP_INT_MAX, 'amount' => '0.1', 'open_amount' => true]);
        self::assertSame('{"user_id":9223372036854775807,"amount":"0.1","open_amount":true}', $sent->calls[0]['body']);
    }

    public function testAnIdPastTheIntegerRangeComesBackAsAString(): void
    {
        [$api] = $this->client(200, '{"ok":true,"result":{"user_id":92233720368547758070,"amount":"0.10"}}');
        self::assertSame(['user_id' => '92233720368547758070', 'amount' => '0.10'], $api->getMe());
    }

    public function testRequestTakesGetOrPostOnly(): void
    {
        [$api, $sent] = $this->client(200, ['ok' => true, 'result' => null]);
        self::assertNull($api->request('get', 'getMe'));
        self::assertSame('GET', $sent->calls[0]['method']);
        $this->expectException(\InvalidArgumentException::class);
        $api->request('PUT', 'getMe');
    }

    public function testTheVersionIsASemanticVersion(): void
    {
        self::assertMatchesRegularExpression('/\A\d+\.\d+\.\d+\z/', Client::VERSION);
    }

    public function testCurlReportsARefusedConnectionAsATransportException(): void
    {
        $api = new Client('t', baseUrl: 'http://127.0.0.1:9', timeout: 2.0);
        $this->expectException(TransportException::class);
        $api->getMe();
    }
}
