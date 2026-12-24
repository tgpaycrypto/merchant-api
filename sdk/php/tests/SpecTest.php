<?php

declare(strict_types=1);

namespace TgPayCrypto\Tests;

use PHPUnit\Framework\TestCase;
use TgPayCrypto\Client;
use TgPayCrypto\Tools\Generator;
use TgPayCrypto\Tools\SpecCheck;

final class SpecTest extends TestCase
{
    /** @return array<string, mixed> */
    private static function spec(): array
    {
        return Generator::load();
    }

    /**
     * @param array<string, mixed> $spec
     * @return array<string, mixed>
     */
    private static function &body(array &$spec, string $method): array
    {
        $raw = &$spec['paths']["/$method"]['post']['requestBody']['content']['application/json']['schema'];
        if (isset($raw['$ref'])) {
            $parts = explode('/', $raw['$ref']);
            return $spec['components']['schemas'][end($parts)];
        }
        return $raw;
    }

    public function testTheGeneratedFileIsWhatTheGeneratorMakesOfTheSpec(): void
    {
        self::assertSame(Generator::render(self::spec()), file_get_contents(Generator::TARGET));
    }

    public function testEveryOperationOfTheSpecIsAMethodOfTheClientSentAsTheSpecSays(): void
    {
        $rows = Generator::operations(self::spec());
        self::assertGreaterThanOrEqual(35, count($rows));
        foreach ($rows as $row) {
            $method = $row['method'];
            $transport = new FakeTransport(200, ['ok' => true, 'result' => null]);
            $api = new Client('t', transport: $transport);
            self::assertTrue(method_exists($api, $method), $method);

            $reflection = new \ReflectionMethod($api, $method);
            $args = [];
            foreach ($reflection->getParameters() as $parameter) {
                $type = (string) $parameter->getType();
                $args[$parameter->getName()] = match (true) {
                    str_contains($type, 'bool') => true,
                    str_contains($type, 'string') => 'x',
                    default => ['key' => 'x'],
                };
                self::assertSame(
                    !$row['params'][$parameter->getName()]['required'],
                    $parameter->isOptional(),
                    "$method: {$parameter->getName()}",
                );
                self::assertStringNotContainsString('float', $type, "$method: {$parameter->getName()}");
            }
            $api->{$method}(...$args);

            $call = $transport->calls[0];
            self::assertSame($row['verb'], $call['method'], $method);
            self::assertSame("/pay/api/$method", parse_url($call['url'], PHP_URL_PATH));
            $sent = array_keys($row['verb'] === 'GET' ? $transport->query() : $transport->json());
            $expected = array_keys($row['params']);
            sort($sent);
            sort($expected);
            self::assertSame($expected, $sent, $method);
        }
    }

    public function testCheckSpecTheSameSpecIsInSync(): void
    {
        self::assertSame(['in sync', []], SpecCheck::verdict(self::spec(), self::spec()));
    }

    public function testCheckSpecARewordedDescriptionIsWordingOnly(): void
    {
        $next = self::spec();
        $next['info']['version'] = '2099-01-01';
        $next['paths']['/getMe']['get']['summary'] = 'Another summary';
        $next['paths']['/getStats']['get']['parameters'][0]['description'] = 'Reworded.';
        $next['components']['schemas']['Invoice']['description'] = 'Reworded.';
        $next['components']['schemas']['Invoice']['properties']['brand_new_field'] = ['type' => 'string'];
        self::assertSame(['wording only', []], SpecCheck::verdict(self::spec(), $next));
    }

    public function testCheckSpecANewMethodAndANewOptionalArgumentAreReportedNotBreaking(): void
    {
        $next = self::spec();
        $next['paths']['/getNews'] = ['get' => ['operationId' => 'getNews', 'summary' => 'News', 'responses' => []]];
        $transfer = &self::body($next, 'transfer');
        $transfer['properties']['memo'] = ['type' => 'string'];
        unset($transfer);

        [$state, $lines] = SpecCheck::verdict(self::spec(), $next);
        self::assertSame('methods changed', $state);
        self::assertSame(['+ getNews: new method', '+ transfer: new optional argument memo'], $lines);
    }

    public function testCheckSpecRemovalsAndNewRequiredArgumentsAreBreaking(): void
    {
        $next = self::spec();
        unset($next['paths']['/getStats']);
        $transfer = &self::body($next, 'transfer');
        unset($transfer['properties']['comment']);
        $transfer['properties']['reason'] = ['type' => 'string'];
        $transfer['required'][] = 'reason';
        unset($transfer);

        $lines = SpecCheck::changes(self::spec(), $next);
        self::assertContains('- getStats: method removed (BREAKING)', $lines);
        self::assertContains('! transfer: new REQUIRED argument reason (BREAKING)', $lines);
        self::assertContains('- transfer: argument comment removed (BREAKING)', $lines);
    }

    public function testCheckSpecAChangedArgumentTypeCountsAsAChangeOfTheSdk(): void
    {
        $next = self::spec();
        $next['paths']['/getStats']['get']['parameters'][0]['schema'] = ['type' => 'boolean'];

        [$state, $lines] = SpecCheck::verdict(self::spec(), $next);
        self::assertSame('methods changed', $state);
        self::assertCount(1, $lines);
        self::assertStringContainsString('types changed', $lines[0]);
    }
}
