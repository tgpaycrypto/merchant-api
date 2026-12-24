<?php

declare(strict_types=1);

namespace TgPayCrypto;

use TgPayCrypto\Exception\ApiException;
use TgPayCrypto\Exception\UnexpectedResponseException;

/**
 * Client of the TgPay Crypto Merchant API.
 *
 *     $api = new Client($token, testnet: true);
 *     $invoice = $api->createInvoice(asset: 'USDT', amount: '5', client_invoice_id: 'order-1001');
 *
 * Every method returns the `result` of the API envelope — objects as arrays
 * keyed by field name — and throws {@see ApiException} for `{"ok": false}`.
 * Nothing is retried for you: a money-moving call is safe to repeat only with
 * the same `spend_id` (or `client_invoice_id` for invoices).
 */
class Client extends Methods
{
    public const VERSION = '0.1.0';
    public const PRODUCTION_URL = 'https://app.tgpaycrypto.com/pay/api';
    public const TESTNET_URL = 'https://testnet.tgpaycrypto.com/pay/api';
    public const TOKEN_HEADER = 'TgPayCrypto-API-Token';

    public readonly string $baseUrl;
    private readonly string $token;
    private readonly float $timeout;
    private readonly Transport $transport;

    /**
     * @param string $token the app's API token
     * @param bool $testnet use the testnet: coins without value, tokens from @tgpaycrypto_testnet_bot
     * @param string|null $baseUrl another base address; wins over `testnet`
     * @param float $timeout how long one request may take, in seconds
     * @param Transport|null $transport what sends the requests instead of cURL — a proxy, a test double
     */
    public function __construct(
        #[\SensitiveParameter]
        string $token,
        bool $testnet = false,
        ?string $baseUrl = null,
        float $timeout = 30.0,
        ?Transport $transport = null,
    ) {
        if (trim($token) === '') {
            throw new \InvalidArgumentException("token: the app's API token is required");
        }
        $this->token = trim($token);
        $this->baseUrl = rtrim($baseUrl ?? ($testnet ? self::TESTNET_URL : self::PRODUCTION_URL), '/');
        $this->timeout = $timeout;
        $this->transport = $transport ?? new CurlTransport();
    }

    /**
     * Call a method by its API name — for one this version has no wrapper for.
     *
     * @param string $httpMethod GET or POST
     * @param array<string, mixed> $params
     */
    public function request(string $httpMethod, string $method, array $params = []): mixed
    {
        $verb = strtoupper($httpMethod);
        if ($verb !== 'GET' && $verb !== 'POST') {
            throw new \InvalidArgumentException('httpMethod: GET or POST');
        }
        return $this->call($verb, $method, $params);
    }

    protected function call(string $httpMethod, string $method, array $params): mixed
    {
        $url = $this->baseUrl . '/' . $method;
        $headers = [
            self::TOKEN_HEADER => $this->token,
            'User-Agent' => 'tgpaycrypto-php/' . self::VERSION,
            'Accept' => 'application/json',
        ];
        $body = null;
        if ($httpMethod === 'GET') {
            $query = Encode::query($params);
            if ($query !== []) {
                $url .= '?' . http_build_query($query, '', '&', PHP_QUERY_RFC3986);
            }
        } else {
            $headers['Content-Type'] = 'application/json';
            $body = json_encode(
                (object) Encode::jsonBody($params),
                JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR,
            );
        }

        [$status, $text] = $this->transport->send($httpMethod, $url, $headers, $body, $this->timeout);

        $data = json_decode($text, true, 512, JSON_BIGINT_AS_STRING);
        if (is_array($data)) {
            $ok = $data['ok'] ?? null;
            if ($ok === true) {
                return $data['result'] ?? null;
            }
            if ($ok === false && is_array($data['error'] ?? null)) {
                $code = $data['error']['code'] ?? null;
                $name = $data['error']['name'] ?? '';
                throw new ApiException(
                    $method,
                    is_numeric($code) ? (int) $code : $status,
                    is_scalar($name) ? (string) $name : '',
                );
            }
        }
        throw new UnexpectedResponseException($method, $status, substr($text, 0, 500));
    }
}
