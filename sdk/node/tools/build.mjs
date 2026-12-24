// Build dist/esm (import) and dist/cjs (require) with their type declarations.
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const tsc = join(ROOT, "node_modules", "typescript", "bin", "tsc");

rmSync(join(ROOT, "dist"), { recursive: true, force: true });
for (const project of ["tsconfig.json", "tsconfig.cjs.json"]) {
  execFileSync(process.execPath, [tsc, "-p", project], { cwd: ROOT, stdio: "inherit" });
}
// The package is "type": "module"; this marks the require build as CommonJS.
mkdirSync(join(ROOT, "dist", "cjs"), { recursive: true });
writeFileSync(join(ROOT, "dist", "cjs", "package.json"), '{"type":"commonjs"}\n');
