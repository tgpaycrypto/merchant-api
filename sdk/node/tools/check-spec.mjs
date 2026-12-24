// Compare the live Merchant API spec with the repository's copy and with the SDK.
//
//   node tools/check-spec.mjs             report; exit 1 when the SDK methods would change
//   node tools/check-spec.mjs --strict    exit 1 on any difference, wording included
//   node tools/check-spec.mjs --update    write the live spec to openapi.json and regenerate
//
// Three outcomes:
//   in sync            the copy equals the live spec
//   wording only       descriptions or defaults moved; methods and argument lists are the same
//   methods changed    a method or an argument was added, removed or became required —
//                      run with --update, bump the version (package.json and src/version.ts), release
//
// `--spec-file <path>` reads the "live" spec from a file instead of the network.
import { readFileSync, writeFileSync } from "node:fs";
import { basename } from "node:path";
import { fileURLToPath } from "node:url";

import { METHODS, SPEC, TYPES, load, operations, renderMethods, renderTypes } from "./gen.mjs";

export const LIVE_URL = "https://docs.tgpaycrypto.com/crypto-pay-openapi.json";

// method -> [HTTP method, {argument: required}]
export function surface(spec) {
  const out = {};
  for (const [verb, method, , params] of operations(spec)) {
    out[method] = [verb, Object.fromEntries(Object.entries(params).map(([name, [required]]) => [name, required]))];
  }
  return out;
}

// What a caller of the SDK would notice between two specs, one line each.
export function changes(oldSpec, newSpec) {
  const before = surface(oldSpec);
  const after = surface(newSpec);
  const out = [];
  const names = (a, b, pick) => Object.keys(a).filter((n) => pick(n in b)).sort();
  for (const method of names(after, before, (inOther) => !inOther)) out.push(`+ ${method}: new method`);
  for (const method of names(before, after, (inOther) => !inOther)) out.push(`- ${method}: method removed (BREAKING)`);
  for (const method of names(before, after, (inOther) => inOther)) {
    const [verbA, argsA] = before[method];
    const [verbB, argsB] = after[method];
    if (verbA !== verbB) out.push(`! ${method}: ${verbA} became ${verbB}`);
    for (const name of names(argsB, argsA, (inOther) => !inOther)) {
      out.push(
        argsB[name]
          ? `! ${method}: new REQUIRED argument ${name} (BREAKING)`
          : `+ ${method}: new optional argument ${name}`,
      );
    }
    for (const name of names(argsA, argsB, (inOther) => !inOther)) {
      out.push(`- ${method}: argument ${name} removed (BREAKING)`);
    }
    for (const name of names(argsA, argsB, (inOther) => inOther)) {
      if (argsA[name] !== argsB[name]) {
        out.push(
          argsB[name]
            ? `! ${method}: argument ${name} became required (BREAKING)`
            : `+ ${method}: argument ${name} became optional`,
        );
      }
    }
  }
  return out;
}

function withoutComments(text) {
  return text.replace(/\/\*\*.*?\*\/\n?/gs, "").replace(/^\/\/.*\n/gm, "");
}

// ['in sync' | 'wording only' | 'methods changed', lines]
export function verdict(oldSpec, newSpec) {
  if (JSON.stringify(oldSpec) === JSON.stringify(newSpec)) return ["in sync", []];
  const code = (spec) => withoutComments(renderMethods(spec)) + withoutComments(renderTypes(spec));
  if (code(oldSpec) === code(newSpec)) return ["wording only", []];
  const lines = changes(oldSpec, newSpec);
  return ["methods changed", lines.length ? lines : ["~ types changed (see the regenerated src/types.ts and src/methods.ts)"]];
}

async function main(argv) {
  const flag = (name) => argv.includes(name);
  const value = (name) => (argv.includes(name) ? argv[argv.indexOf(name) + 1] : undefined);
  let raw;
  if (value("--spec-file")) {
    raw = readFileSync(value("--spec-file"), "utf8");
  } else {
    const response = await fetch(value("--url") ?? LIVE_URL, {
      headers: { "User-Agent": "tgpaycrypto-sdk-spec-check" },
      signal: AbortSignal.timeout(30_000),
    });
    raw = await response.text();
  }
  let live;
  try {
    live = JSON.parse(raw);
  } catch {
    live = null;
  }
  if (!live || typeof live !== "object" || !live.paths) {
    console.error("the downloaded document is not an OpenAPI spec");
    return 2;
  }
  const repo = load();
  const [state, lines] = verdict(repo, live);
  console.log(`live ${live.info.version} vs copy ${repo.info.version}: ${state}`);
  for (const line of lines) console.log("  " + line);

  if (flag("--update") && state !== "in sync") {
    writeFileSync(SPEC, raw);
    writeFileSync(TYPES, renderTypes(live));
    writeFileSync(METHODS, renderMethods(live));
    console.log(`updated ${basename(SPEC)}, ${basename(TYPES)} and ${basename(METHODS)}`);
    if (state === "methods changed") {
      console.log("next: bump the version in package.json and src/version.ts, run npm test, release");
    }
    return 0;
  }
  if (state === "methods changed") return 1;
  if (state === "wording only" && flag("--strict")) return 1;
  return 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  process.exit(await main(process.argv.slice(2)));
}
