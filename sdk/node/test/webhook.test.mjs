import assert from "node:assert/strict";
import { createHash, createHmac } from "node:crypto";
import { test } from "node:test";

import { InvalidSignature, SIGNATURE_HEADER, parseUpdate, verifySignature } from "../dist/esm/index.js";

const SECRET = "whsec_test_secret";
const BODY = Buffer.from(JSON.stringify({ update_id: 11, update_type: "invoice_paid", payload: { invoice_id: 7 } }));

function sign(secret, body) {
  return createHmac("sha256", createHash("sha256").update(secret).digest()).update(body).digest("hex");
}

test("the header name", () => {
  assert.equal(SIGNATURE_HEADER, "TgPayCrypto-API-Signature");
});

test("a fixed vector — the same one the Python package checks", () => {
  const signature = "de989fd0d306d190c4bf94fe7dcc47413a2af444e443ee199713438bfa423081";
  assert.equal(verifySignature("whsec_abc", Buffer.from('{"update_id":1}'), signature), true);
  assert.equal(verifySignature("whsec_abc", '{"update_id":1}', signature), true);
  assert.equal(verifySignature("whsec_abc", '{"update_id":2}', signature), false);
});

test("a valid signature passes in any case and with whitespace around it", () => {
  const signature = sign(SECRET, BODY);
  assert.equal(verifySignature(SECRET, BODY, signature), true);
  assert.equal(verifySignature(SECRET, new Uint8Array(BODY), `  ${signature.toUpperCase()}\n`), true);
});

test("a wrong or malformed signature fails", () => {
  for (const signature of [null, undefined, "", "abc", "z".repeat(64), "0".repeat(64), "0".repeat(63)]) {
    assert.equal(verifySignature(SECRET, BODY, signature), false);
  }
});

test("a changed body or another secret fails", () => {
  const signature = sign(SECRET, BODY);
  assert.equal(verifySignature(SECRET, Buffer.concat([BODY, Buffer.from(" ")]), signature), false);
  assert.equal(verifySignature("whsec_other", BODY, signature), false);
});

test("parseUpdate returns the update", () => {
  const update = parseUpdate(SECRET, BODY, sign(SECRET, BODY));
  assert.equal(update.update_id, 11);
  assert.deepEqual(update.payload, { invoice_id: 7 });
});

test("parseUpdate refuses a signed body that is not an update", () => {
  for (const body of ["not json", "[1, 2]", '{"no_id": 1}', "null"]) {
    assert.throws(() => parseUpdate(SECRET, body, sign(SECRET, body)), InvalidSignature);
  }
});

test("parseUpdate refuses a wrong signature before parsing", () => {
  assert.throws(
    () => parseUpdate(SECRET, BODY, "0".repeat(64)),
    (err) => err instanceof InvalidSignature && err.name === "InvalidSignature",
  );
});
