// Fails the build if anything secret-looking ends up in the static bundle (dist/).
import { readFileSync, readdirSync, statSync, existsSync } from "node:fs";
import { join } from "node:path";

const DIST = new URL("../dist/", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const patterns = [/APIM/i, /Ocp-Apim/i, /azure-api\.net/i, /UPSTASH_REDIS_REST_TOKEN/, /KV_REST_API_TOKEN/, /sk-ant-/];
// Also look for the literal values in the local .env (if present) without printing them.
const envPath = new URL("../../.env", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const secretValues = [];
if (existsSync(envPath)) {
  for (const line of readFileSync(envPath, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Z_]+)\s*=\s*([^#]*)/);
    if (!m || !/KEY|TOKEN|SECRET|SALT/.test(m[1])) continue;
    for (const v of m[2].split(",").map((s) => s.trim())) if (v.length >= 12) secretValues.push(v);
  }
}
const walk = (d) => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
if (!existsSync(DIST)) { console.error("check-secrets: dist/ not found; run vite build first"); process.exit(1); }
let bad = 0;
for (const f of walk(DIST)) {
  const txt = readFileSync(f, "utf8");
  for (const p of patterns) if (p.test(txt)) { console.error(`SECRET PATTERN ${p} in ${f}`); bad++; }
  if (secretValues.some((v) => txt.includes(v))) { console.error(`SECRET VALUE from .env found in ${f}`); bad++; }
}
console.log(bad ? `check-secrets: FAILED (${bad})` : `check-secrets: OK (${walk(DIST).length} files scanned, ${secretValues.length} .env values checked)`);
process.exit(bad ? 1 : 0);
