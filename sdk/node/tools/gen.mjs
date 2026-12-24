// Generate src/types.ts and src/methods.ts from the repository's openapi.json.
//
//   node tools/gen.mjs            rewrite both files
//   node tools/gen.mjs --check    exit 1 when either file is stale
//
// One method per API operation, named as in the API (createInvoice), taking one
// object of arguments named as in the API (client_invoice_id). Types come from
// the spec's schemas; an answer may carry fields a schema does not name yet, so
// every object type of an answer also accepts unknown keys.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
export const SPEC = join(HERE, "..", "..", "..", "openapi.json");
export const TYPES = join(HERE, "..", "src", "types.ts");
export const METHODS = join(HERE, "..", "src", "methods.ts");

const IDENT = /^[A-Za-z_$][A-Za-z0-9_$]*$/;

export function load(path = SPEC) {
  return JSON.parse(readFileSync(path, "utf8"));
}

function deref(spec, schema) {
  while (schema && typeof schema === "object" && "$ref" in schema) {
    let node = spec;
    for (const part of schema.$ref.replace(/^#\//, "").split("/")) node = node[part];
    schema = node;
  }
  return schema;
}

function refName(ref) {
  return ref.split("/").pop();
}

function union(parts) {
  const seen = [...new Set(parts)];
  if (seen.includes("unknown")) return "unknown";
  return seen.length ? seen.join(" | ") : "unknown";
}

function comment(text, indent) {
  if (!text) return "";
  const clean = String(text).replace(/\*\//g, "*\\/").replace(/\s+/g, " ").trim();
  return `${indent}/** ${clean} */\n`;
}

function key(name) {
  return IDENT.test(name) ? name : JSON.stringify(name);
}

// A TypeScript type for a schema. `open` adds an index signature to object
// types: answers stay readable when the API grows a field.
function tsType(schema, open, indent = "") {
  if (!schema || typeof schema !== "object") return "unknown";
  if ("$ref" in schema) return refName(schema.$ref);
  if ("const" in schema) return JSON.stringify(schema.const);
  if (Array.isArray(schema.enum)) return union(schema.enum.map((v) => JSON.stringify(v)));
  for (const word of ["oneOf", "anyOf"]) {
    if (Array.isArray(schema[word])) {
      return union(schema[word].map((sub) => tsType(sub, open, indent)));
    }
  }
  if (Array.isArray(schema.allOf)) {
    const parts = schema.allOf
      .map((sub) => tsType(sub, open, indent))
      .filter((part) => part !== "unknown");
    if (schema.properties) parts.push(objectType(schema, open, indent));
    return parts.length ? [...new Set(parts)].map((p) => (p.includes(" | ") ? `(${p})` : p)).join(" & ") : "unknown";
  }
  const kinds = Array.isArray(schema.type) ? schema.type : schema.type ? [schema.type] : [];
  if (!kinds.length) return schema.properties ? objectType(schema, open, indent) : "unknown";
  return union(
    kinds.map((kind) => {
      if (kind === "null") return "null";
      if (kind === "string") return "string";
      if (kind === "integer" || kind === "number") return "number";
      if (kind === "boolean") return "boolean";
      if (kind === "array") {
        const item = tsType(schema.items, open, indent);
        return item.includes(" ") ? `Array<${item}>` : `${item}[]`;
      }
      if (kind === "object") return objectType(schema, open, indent);
      return "unknown";
    }),
  );
}

function objectType(schema, open, indent) {
  const props = schema.properties || {};
  const required = new Set(schema.required || []);
  const inner = indent + "  ";
  const lines = [];
  for (const [name, sub] of Object.entries(props)) {
    lines.push(
      comment(sub && sub.description, inner) +
        `${inner}${key(name)}${required.has(name) ? "" : "?"}: ${tsType(sub, open, inner)};`,
    );
  }
  if (open) lines.push(`${inner}[key: string]: unknown;`);
  else if (!lines.length) return "Record<string, unknown>";
  return `{\n${lines.join("\n")}\n${indent}}`;
}

// Every operation: [HTTP method, API method, the operation, {argument: [required, schema]}].
export function operations(spec) {
  const out = [];
  for (const [path, item] of Object.entries(spec.paths)) {
    for (const verb of ["get", "post"]) {
      const op = item[verb];
      if (!op) continue;
      let params = {};
      for (const p of op.parameters || []) {
        if (p.in === "query") params[p.name] = [Boolean(p.required), p.schema || {}];
      }
      let bodyRef = null;
      if (op.requestBody) {
        const raw = op.requestBody.content["application/json"].schema;
        bodyRef = raw.$ref ? refName(raw.$ref) : null;
        const schema = deref(spec, raw);
        const required = new Set(schema.required || []);
        params = {};
        for (const [name, sub] of Object.entries(schema.properties || {})) {
          params[name] = [required.has(name), sub];
        }
      }
      out.push([verb.toUpperCase(), path.replace(/^\//, ""), op, params, bodyRef]);
    }
  }
  return out;
}

function requestNames(spec) {
  return new Set(operations(spec).map((row) => row[4]).filter(Boolean));
}

export function renderTypes(spec) {
  const requests = requestNames(spec);
  const out = [
    "// Types of the Merchant API — GENERATED by tools/gen.mjs from openapi.json, do not edit.",
    "//",
    `// Spec version: ${spec.info.version}. Reference: https://docs.tgpaycrypto.com/crypto-pay-api-reference/`,
    "",
  ];
  for (const [name, schema] of Object.entries(spec.components.schemas)) {
    const open = !requests.has(name) && !/Request$|Input$/.test(name);
    out.push(comment(schema.description, "") + `export type ${name} = ${tsType(schema, open)};`, "");
  }
  return out.join("\n");
}

function capital(name) {
  return name[0].toUpperCase() + name.slice(1);
}

function resultType(op) {
  const ok = op.responses && op.responses["200"];
  const schema = ok && ok.content && ok.content["application/json"] && ok.content["application/json"].schema;
  const result = schema && schema.properties && schema.properties.result;
  return result ? tsType(result, true, "  ") : "unknown";
}

function used(text, spec) {
  const code = text.replace(/\/\*\*.*?\*\//gs, "");
  return Object.keys(spec.components.schemas).filter((name) => new RegExp(`\\b${name}\\b`).test(code));
}

export function renderMethods(spec) {
  const interfaces = [];
  const methods = [];
  for (const [verb, method, op, params] of operations(spec)) {
    const names = Object.keys(params);
    const ordered = [...names.filter((n) => params[n][0]), ...names.filter((n) => !params[n][0])];
    const summary = (op.summary || method).trim().replace(/\.$/, "");
    const result = resultType(op);
    if (!ordered.length) {
      methods.push(
        `  /** ${summary}. */\n  ${method}(): Promise<${result}> {\n    return this.call(${JSON.stringify(verb)}, ${JSON.stringify(method)}, {});\n  }`,
      );
      continue;
    }
    const iface = `${capital(method)}Params`;
    const fields = ordered.map((name) => {
      const [required, schema] = params[name];
      return (
        comment(schema && schema.description, "  ") +
        `  ${key(name)}${required ? "" : "?"}: ${tsType(schema, false, "  ")};`
      );
    });
    interfaces.push(`/** Arguments of ${method}. */\nexport interface ${iface} {\n${fields.join("\n")}\n}`);
    const optional = ordered.every((name) => !params[name][0]);
    methods.push(
      `  /** ${summary}. */\n  ${method}(params: ${iface}${optional ? " = {}" : ""}): Promise<${result}> {\n    return this.call(${JSON.stringify(verb)}, ${JSON.stringify(method)}, params);\n  }`,
    );
  }
  const body = interfaces.join("\n\n") + "\n\n" + methods.join("\n\n");
  const imports = used(body, spec);
  return [
    "// API methods — GENERATED by tools/gen.mjs from openapi.json, do not edit.",
    "//",
    `// Spec version: ${spec.info.version}. Reference: https://docs.tgpaycrypto.com/crypto-pay-api-reference/`,
    imports.length ? `import type {\n${imports.map((n) => `  ${n},`).join("\n")}\n} from "./types.js";\n` : "",
    interfaces.join("\n\n"),
    "",
    "export abstract class Methods {",
    "  protected abstract call<T>(httpMethod: \"GET\" | \"POST\", method: string, params: object): Promise<T>;",
    "",
    methods.join("\n\n"),
    "}",
    "",
  ].join("\n");
}

function main() {
  const spec = load();
  const files = [
    [TYPES, renderTypes(spec)],
    [METHODS, renderMethods(spec)],
  ];
  if (process.argv.includes("--check")) {
    let stale = false;
    for (const [path, text] of files) {
      let current = "";
      try {
        current = readFileSync(path, "utf8");
      } catch {}
      if (current !== text) {
        console.error(`stale: ${relative(join(HERE, ".."), path)} — run node tools/gen.mjs`);
        stale = true;
      }
    }
    process.exit(stale ? 1 : 0);
  }
  for (const [path, text] of files) {
    writeFileSync(path, text);
    console.log(`wrote ${relative(join(HERE, ".."), path)}`);
  }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
