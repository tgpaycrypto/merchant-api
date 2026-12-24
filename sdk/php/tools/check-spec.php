<?php

// Compare the live Merchant API spec with the repository's copy and with the SDK.
//
//   php sdk/php/tools/check-spec.php             report; exit 1 when the SDK methods would change
//   php sdk/php/tools/check-spec.php --strict    exit 1 on any difference, wording included
//   php sdk/php/tools/check-spec.php --update    write the live spec to openapi.json and regenerate
//
// Three outcomes:
//   in sync            the copy equals the live spec
//   wording only       descriptions or defaults moved; the generated methods are the same
//   methods changed    a method or an argument was added, removed or became required —
//                      run with --update, bump Client::VERSION, tag the release
//
// `--spec-file <path>` reads the "live" spec from a file instead of the network.

declare(strict_types=1);

require __DIR__ . '/Generator.php';
require __DIR__ . '/SpecCheck.php';

exit(TgPayCrypto\Tools\SpecCheck::main(array_slice($_SERVER['argv'] ?? [], 1)));
