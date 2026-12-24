// Webhook signature verification.
//
// A delivery carries `TgPayCrypto-API-Signature`: the lowercase hex HMAC-SHA256
// of the RAW request body, keyed with the SHA-256 digest of the app's signing
// secret (`whsec_…`) — or of the app's primary API token when no signing secret
// was created. Verify the bytes you received, before parsing them.
import { createHash, createHmac, timingSafeEqual } from "node:crypto";

import { InvalidSignature } from "./errors.js";
import type { WebhookUpdate } from "./types.js";

export const SIGNATURE_HEADER = "TgPayCrypto-API-Signature";
const HEX64 = /^[0-9a-f]{64}$/;

/** The body as it arrived: a Buffer / Uint8Array, or the exact string. */
export type RawBody = string | Uint8Array;

/** True when `signature` is the delivery's signature for `rawBody`. */
export function verifySignature(
  secret: string,
  rawBody: RawBody,
  signature: string | null | undefined,
): boolean {
  const got = (signature ?? "").trim().toLowerCase();
  if (!HEX64.test(got)) return false;
  const key = createHash("sha256").update(secret, "utf8").digest();
  const expected = createHmac("sha256", key).update(rawBody).digest();
  return timingSafeEqual(expected, Buffer.from(got, "hex"));
}

/**
 * Verify a delivery and return the update.
 *
 * Throws {@link InvalidSignature} for a wrong signature and for a body that is
 * not an update. Deduplicate on `update.update_id`: a retried delivery keeps it.
 */
export function parseUpdate(
  secret: string,
  rawBody: RawBody,
  signature: string | null | undefined,
): WebhookUpdate {
  if (!verifySignature(secret, rawBody, signature)) {
    throw new InvalidSignature("the signature does not match the body");
  }
  let update: unknown;
  try {
    update = JSON.parse(
      typeof rawBody === "string"
        ? rawBody
        : Buffer.from(rawBody).toString("utf8"),
    );
  } catch {
    throw new InvalidSignature("the body is not JSON");
  }
  if (
    typeof update !== "object" ||
    update === null ||
    Array.isArray(update) ||
    !("update_id" in update)
  ) {
    throw new InvalidSignature("the body is not a webhook update");
  }
  return update as WebhookUpdate;
}
