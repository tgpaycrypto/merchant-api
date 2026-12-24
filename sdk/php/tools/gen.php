<?php

// Generate src/Methods.php from the repository's openapi.json.
//
//   php sdk/php/tools/gen.php            rewrite the file
//   php sdk/php/tools/gen.php --check    exit 1 when the file is stale

declare(strict_types=1);

require __DIR__ . '/Generator.php';

use TgPayCrypto\Tools\Generator;

$text = Generator::render(Generator::load());
if (in_array('--check', $_SERVER['argv'] ?? [], true)) {
    if (@file_get_contents(Generator::TARGET) !== $text) {
        fwrite(STDERR, "stale: src/Methods.php — run php sdk/php/tools/gen.php\n");
        exit(1);
    }
    exit(0);
}
file_put_contents(Generator::TARGET, $text);
echo "wrote src/Methods.php\n";
