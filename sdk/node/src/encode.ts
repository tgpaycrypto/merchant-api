// Turn JavaScript arguments into what the API accepts.
//
// Amounts travel as decimal strings. A JavaScript number is a float: 0.1 + 0.2
// is not 0.3, and the API hashes the amount string for idempotent replays. So
// an amount is never taken as a number, and no number with a fraction is sent.

const AMOUNT_NAME = /(^|_)amount(_|$)/;

function lastKey(name: string): string {
  const dot = name.lastIndexOf(".");
  return (dot < 0 ? name : name.slice(dot + 1)).replace(/\[\d+\]$/, "");
}

function checkNumber(name: string, value: number): void {
  if (AMOUNT_NAME.test(lastKey(name))) {
    throw new TypeError(
      `${name}: pass the amount as a string, for example "5" or "0.1"`,
    );
  }
  if (!Number.isInteger(value)) {
    throw new TypeError(
      `${name}: ${value} is not a whole number — pass a decimal as a string`,
    );
  }
  if (!Number.isSafeInteger(value)) {
    throw new TypeError(
      `${name}: ${value} is past the safe integer range — pass it as a string`,
    );
  }
}

function plainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function json(name: string, value: unknown): unknown {
  if (typeof value === "number") {
    checkNumber(name, value);
    return value;
  }
  if (typeof value === "bigint") return value.toString();
  if (Array.isArray(value))
    return value.map((item, i) => json(`${name}[${i}]`, item));
  if (plainObject(value)) {
    const out: Record<string, unknown> = {};
    for (const [key, item] of Object.entries(value)) {
      if (item !== undefined) out[key] = json(`${name}.${key}`, item);
    }
    return out;
  }
  return value;
}

function text(name: string, value: unknown): string {
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "number") checkNumber(name, value);
  if (Array.isArray(value) || plainObject(value)) {
    throw new TypeError(
      `${name}: a nested value cannot go into a query string`,
    );
  }
  return String(value);
}

/** A POST body: arguments left undefined or null are omitted. */
export function jsonBody(params: object): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null) out[key] = json(key, value);
  }
  return out;
}

/** A GET query: undefined and null omitted, an array becomes comma-separated values. */
export function query(params: object): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue;
    out[key] = Array.isArray(value)
      ? value.map((item) => text(key, item)).join(",")
      : text(key, value);
  }
  return out;
}
