/**
 * Vote endpoint (Vercel Function). The ONLY server code of the site.
 * - Holds no LLM/APIM credentials; reads only the Upstash Redis REST credentials from env.
 * - GET  /api/vote?id=<change_id>            -> { counts }
 * - POST /api/vote { id, label }             -> { counts }   label in worse|neutral|better
 * Abuse limits: known change ids only, one vote per person per change, per-IP rate limit (IP stored only as a salted hash, never raw).
 */
import { CHANGE_IDS as KNOWN_IDS } from "./_change_ids.js";

const LABELS = ["worse", "neutral", "better"] as const;
type Label = (typeof LABELS)[number];
const MAX_PER_HOUR = 30;
const known = new Set<string>(KNOWN_IDS);

const REDIS_URL = process.env.UPSTASH_REDIS_REST_URL || process.env.KV_REST_API_URL || "";
const REDIS_TOKEN = process.env.UPSTASH_REDIS_REST_TOKEN || process.env.KV_REST_API_TOKEN || "";
const SALT = process.env.VOTE_SALT || "policy-drift";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });

async function redis(commands: (string | number)[][]): Promise<{ result: unknown }[]> {
  const r = await fetch(`${REDIS_URL}/pipeline`, {
    method: "POST",
    headers: { Authorization: `Bearer ${REDIS_TOKEN}`, "content-type": "application/json" },
    body: JSON.stringify(commands),
  });
  if (!r.ok) throw new Error(`redis ${r.status}`);
  return r.json();
}

function toCounts(flat: unknown): Record<Label, number> {
  const c = { worse: 0, neutral: 0, better: 0 };
  if (Array.isArray(flat)) for (let i = 0; i < flat.length; i += 2) if ((LABELS as readonly string[]).includes(flat[i])) c[flat[i] as Label] = Number(flat[i + 1]) || 0;
  return c;
}

async function ipHash(req: Request): Promise<string> {
  const ip = (req.headers.get("x-forwarded-for") || "").split(",")[0].trim() || req.headers.get("x-real-ip") || "unknown";
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${SALT}:${ip}`));
  return [...new Uint8Array(buf)].slice(0, 12).map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function GET(req: Request) {
  if (!REDIS_URL) return json({ error: "voting not configured" }, 503);
  const id = new URL(req.url).searchParams.get("id") || "";
  if (!known.has(id)) return json({ error: "unknown change" }, 404);
  const [res] = await redis([["HGETALL", `votes:${id}`]]);
  return json({ counts: toCounts(res.result) });
}

export async function POST(req: Request) {
  if (!REDIS_URL) return json({ error: "voting not configured" }, 503);
  let body: { id?: unknown; label?: unknown };
  try { body = await req.json(); } catch { return json({ error: "bad json" }, 400); }
  const id = typeof body.id === "string" ? body.id : "";
  const label = typeof body.label === "string" ? body.label : "";
  if (!known.has(id)) return json({ error: "unknown change" }, 404);
  if (!(LABELS as readonly string[]).includes(label)) return json({ error: "bad label" }, 400);

  const who = await ipHash(req);
  const hour = Math.floor(Date.now() / 3.6e6);
  const rl = `rl:${who}:${hour}`;
  const [count] = await redis([["INCR", rl], ["EXPIRE", rl, 3600]]);
  if (Number(count.result) > MAX_PER_HOUR) return json({ error: "rate limited" }, 429);

  // One vote per person per change: a repeat vote just returns the current tally.
  const [first] = await redis([["SADD", `voters:${id}`, who]]);
  if (Number(first.result) === 0) {
    const [cur] = await redis([["HGETALL", `votes:${id}`]]);
    return json({ counts: toCounts(cur.result), repeat: true });
  }
  const res = await redis([["HINCRBY", `votes:${id}`, label, 1], ["SADD", "voted_ids", id], ["HGETALL", `votes:${id}`]]);
  return json({ counts: toCounts(res[2].result) });
}
