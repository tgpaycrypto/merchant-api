import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { TgPayCrypto } from "../dist/esm/index.js";
import { changes, verdict } from "../tools/check-spec.mjs";
import { METHODS, TYPES, load, operations, renderMethods, renderTypes } from "../tools/gen.mjs";

const spec = load();

test("the generated files are what the generator makes of openapi.json", () => {
  assert.equal(readFileSync(TYPES, "utf8"), renderTypes(spec));
  assert.equal(readFileSync(METHODS, "utf8"), renderMethods(spec));
  execFileSync(process.execPath, [fileURLToPath(new URL("../tools/gen.mjs", import.meta.url)), "--check"]);
});

test("every operation of the spec is a method of the client, sent as the spec says", async () => {
  const rows = operations(spec);
  assert.ok(rows.length >= 35);
  for (const [verb, method, , params] of rows) {
    const calls = [];
    const api = new TgPayCrypto("t", {
      fetch: async (url, init) => {
        calls.push({ url, init });
        return new Response(JSON.stringify({ ok: true, result: null }));
      },
    });
    assert.equal(typeof api[method], "function", method);
    const args = Object.fromEntries(Object.keys(params).map((name) => [name, "x"]));
    await api[method](args);
    assert.equal(calls[0].init.method, verb, method);
    assert.equal(new URL(calls[0].url).pathname, `/pay/api/${method}`);
    const sent = verb === "GET" ? Object.fromEntries(new URL(calls[0].url).searchParams) : JSON.parse(calls[0].init.body);
    assert.deepEqual(Object.keys(sent).sort(), Object.keys(params).sort(), method);
  }
});

function variant(edit) {
  const copy = structuredClone(spec);
  edit(copy);
  return copy;
}

const body = (s, method) => {
  const raw = s.paths[`/${method}`].post.requestBody.content["application/json"].schema;
  return raw.$ref ? s.components.schemas[raw.$ref.split("/").pop()] : raw;
};

test("check-spec: the same spec is in sync", () => {
  assert.deepEqual(verdict(spec, structuredClone(spec)), ["in sync", []]);
});

test("check-spec: a reworded description is wording only", () => {
  const next = variant((s) => {
    s.paths["/getMe"].get.summary = "Another summary";
    s.components.schemas.Invoice.description = "Reworded.";
  });
  assert.deepEqual(verdict(spec, next), ["wording only", []]);
});

test("check-spec: a new method and a new optional argument are reported, not breaking", () => {
  const next = variant((s) => {
    s.paths["/getNews"] = { get: { operationId: "getNews", summary: "News", responses: {} } };
    body(s, "transfer").properties.memo = { type: "string" };
  });
  const [state, lines] = verdict(spec, next);
  assert.equal(state, "methods changed");
  assert.deepEqual(lines, ["+ getNews: new method", "+ transfer: new optional argument memo"]);
});

test("check-spec: removals and new required arguments are BREAKING", () => {
  const next = variant((s) => {
    delete s.paths["/getStats"];
    const transfer = body(s, "transfer");
    delete transfer.properties.comment;
    transfer.properties.reason = { type: "string" };
    transfer.required = [...(transfer.required || []), "reason"];
  });
  const lines = changes(spec, next);
  assert.ok(lines.includes("- getStats: method removed (BREAKING)"));
  assert.ok(lines.includes("! transfer: new REQUIRED argument reason (BREAKING)"));
  assert.ok(lines.includes("- transfer: argument comment removed (BREAKING)"));
});

test("check-spec: a changed answer type counts as a change of the SDK", () => {
  const next = variant((s) => {
    s.components.schemas.Invoice.properties.brand_new_field = { type: "string" };
  });
  const [state, lines] = verdict(spec, next);
  assert.equal(state, "methods changed");
  assert.equal(lines.length, 1);
  assert.match(lines[0], /types changed/);
});
