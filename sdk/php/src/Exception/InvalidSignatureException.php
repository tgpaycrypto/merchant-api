<?php

declare(strict_types=1);

namespace TgPayCrypto\Exception;

/** A webhook delivery whose signature does not match its body. */
class InvalidSignatureException extends TgPayCryptoException
{
}
