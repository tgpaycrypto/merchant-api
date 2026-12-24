<?php

declare(strict_types=1);

namespace TgPayCrypto\Exception;

/**
 * No answer came: no connection, a timeout. The request may or may not have
 * reached the API — repeat a money-moving call only with the same `spend_id`.
 */
class TransportException extends TgPayCryptoException
{
}
