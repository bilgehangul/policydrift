/**
 * Company requests (Vercel Function). Readers suggest services to add to the analysis.
 * - GET  /api/requests                         -> top 10 { items: [{ name, count }], total }
 * - GET  /api/requests?full=1                  -> the whole public backlog
 * Names from the catalog (_catalog.json) are accepted as is; any other name needs a link.
 * - POST /api/requests { name, url?, note? }   -> { name, count }
 * Each requester counts once per company (IP kept only as a salted hash). Names are shown publicly only
 * after REQUEST_MIN_PUBLIC distinct requesters, so a single spammer cannot put text on the page.
 * The optional note and URL are stored for the maintainer only and never returned.
 * GET /api/requests?all=1 with 'Authorization: Bearer $REQUESTS_ADMIN_TOKEN' lists every request (for the scout job).
 * To hide an entry: SADD req:hidden <slug> in Redis.
 */
import CATALOG from "./_catalog.json";
const KNOWN = CATALOG as Record<string, string>;

const REDIS_URL = process.env.UPSTASH_REDIS_REST_URL || process.env.KV_REST_API_URL || "";
const REDIS_TOKEN = process.env.UPSTASH_REDIS_REST_TOKEN || process.env.KV_REST_API_TOKEN || "";
const SALT = process.env.VOTE_SALT || "policy-drift";
const MIN_PUBLIC = Number(process.env.REQUEST_MIN_PUBLIC || 1);
const MAX_PER_HOUR = 10;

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

async function ipHash(req: Request): Promise<string> {
  const ip = (req.headers.get("x-forwarded-for") || "").split(",")[0].trim() || req.headers.get("x-real-ip") || "unknown";
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${SALT}:${ip}`));
  return [...new Uint8Array(buf)].slice(0, 12).map((b) => b.toString(16).padStart(2, "0")).join("");
}

const NAME_RE = /^[\p{L}\p{N}][\p{L}\p{N} .&'+\-]{0,48}$/u;
const slugOf = (name: string) => name.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "");

const ADMIN_TOKEN = process.env.REQUESTS_ADMIN_TOKEN || "";

/** Maintainer view for the automated scout: every request with its count and the URLs readers suggested. */
async function adminList() {
  const [top, names, hidden] = await redis([["ZREVRANGE", "req:rank", 0, 499, "WITHSCORES"], ["HGETALL", "req:names"], ["SMEMBERS", "req:hidden"]]);
  const nf = (names.result as string[]) || [];
  const nameMap = new Map<string, string>();
  for (let i = 0; i < nf.length; i += 2) nameMap.set(nf[i], nf[i + 1]);
  const hid = new Set((hidden.result as string[]) || []);
  const flat = (top.result as string[]) || [];
  const slugs: string[] = [];
  for (let i = 0; i < flat.length; i += 2) if (!hid.has(flat[i])) slugs.push(flat[i]);
  const notes = slugs.length ? await redis(slugs.map((s) => ["LRANGE", `req:notes:${s}`, 0, -1])) : [];
  const items = slugs.map((slug, k) => {
    const urls = new Set<string>();
    for (const raw of (notes[k]?.result as string[]) || []) { try { const u = JSON.parse(raw).url; if (u) urls.add(u); } catch { /* skip */ } }
    return { slug, name: nameMap.get(slug) || slug, count: Number(flat[flat.indexOf(slug) + 1]) || 0, urls: [...urls] };
  });
  return json({ items });
}

export async function GET(req: Request) {
  if (!REDIS_URL) return json({ error: "requests not configured" }, 503);
  const auth = req.headers.get("authorization") || "";
  if (new URL(req.url).searchParams.has("all")) {
    if (!ADMIN_TOKEN || auth !== `Bearer ${ADMIN_TOKEN}`) return json({ error: "forbidden" }, 403);
    return adminList();
  }
  const full = new URL(req.url).searchParams.has("full");
  const [top, names, hidden, total] = await redis([
    ["ZREVRANGE", "req:rank", 0, full ? 999 : 59, "WITHSCORES"], ["HGETALL", "req:names"], ["SMEMBERS", "req:hidden"], ["ZCARD", "req:rank"],
  ]);
  const nameMap = new Map<string, string>();
  const nf = (names.result as string[]) || [];
  for (let i = 0; i < nf.length; i += 2) nameMap.set(nf[i], nf[i + 1]);
  const hid = new Set((hidden.result as string[]) || []);
  const flat = (top.result as string[]) || [];
  const items: { name: string; count: number }[] = [];
  for (let i = 0; i < flat.length; i += 2) {
    const slug = flat[i], count = Number(flat[i + 1]);
    if (count >= MIN_PUBLIC && !hid.has(slug) && nameMap.has(slug)) items.push({ name: nameMap.get(slug)!, count });
  }
  return json({ items: full ? items : items.slice(0, 10), total: Number(total.result) || 0, min_public: MIN_PUBLIC });
}

export async function POST(req: Request) {
  if (!REDIS_URL) return json({ error: "requests not configured" }, 503);
  let body: { name?: unknown; url?: unknown; note?: unknown };
  try { body = await req.json(); } catch { return json({ error: "bad json" }, 400); }
  const name = typeof body.name === "string" ? body.name.trim().replace(/\s+/g, " ") : "";
  if (!NAME_RE.test(name)) return json({ error: "Use 1–49 letters, numbers, spaces or . & ' + -" }, 400);
  const slug = slugOf(name);
  if (slug.length < 2) return json({ error: "Name too short" }, 400);
  const url = typeof body.url === "string" && /^https?:\/\/[^\s/]+\.[^\s]{2,300}$/.test(body.url.trim()) ? body.url.trim() : "";
  const known = Object.prototype.hasOwnProperty.call(KNOWN, slug);
  if (!known && !url) return json({ error: "That service isn’t in our list yet. Add a link to its website or privacy policy so we can find it." }, 400);
  const display = known ? KNOWN[slug] : name;
  const note = typeof body.note === "string" ? body.note.trim().slice(0, 500) : "";

  const who = await ipHash(req);
  const rl = `rl:req:${who}:${Math.floor(Date.now() / 3.6e6)}`;
  const [count] = await redis([["INCR", rl], ["EXPIRE", rl, 3600]]);
  if (Number(count.result) > MAX_PER_HOUR) return json({ error: "Too many requests this hour; try later." }, 429);

  const [added] = await redis([["SADD", `req:who:${slug}`, who]]);
  const cmds: (string | number)[][] = [["HSETNX", "req:names", slug, display]];
  if (Number(added.result) === 1) cmds.push(["ZINCRBY", "req:rank", 1, slug]);
  if (url || note) cmds.push(["RPUSH", `req:notes:${slug}`, JSON.stringify({ url, note, t: Date.now() })], ["LTRIM", `req:notes:${slug}`, -50, -1]);
  cmds.push(["ZSCORE", "req:rank", slug], ["HGET", "req:names", slug]);
  const res = await redis(cmds);
  return json({ name: String(res[res.length - 1].result ?? display), count: Number(res[res.length - 2].result) || 1, counted: Number(added.result) === 1, min_public: MIN_PUBLIC });
}
