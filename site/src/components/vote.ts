import type { Impact, VoteCounts } from "../types";
import { IMPACT_LABEL, esc } from "../util";

const KEY = "pd-votes-v1";
const stored = (): Record<string, Impact> => { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; } };
export const hasVoted = (id: string) => !!stored()[id];
const remember = (id: string, v: Impact) => { const s = stored(); s[id] = v; localStorage.setItem(KEY, JSON.stringify(s)); };

let apiAvailable: boolean | null = null;

async function getCounts(id: string): Promise<VoteCounts | null> {
  if (apiAvailable === false) return null;
  try {
    const r = await fetch(`/api/vote?id=${encodeURIComponent(id)}`);
    if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) throw new Error();
    apiAvailable = true;
    return (await r.json()).counts as VoteCounts;
  } catch { apiAvailable = false; return null; }
}

async function postVote(id: string, label: Impact): Promise<VoteCounts | null> {
  try {
    const r = await fetch("/api/vote", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ id, label }) });
    if (!r.ok) return null;
    return (await r.json()).counts as VoteCounts;
  } catch { return null; }
}

const SHORT: Record<Impact, string> = { worse: "Worse", neutral: "Neutral", better: "Better" };
const WORD: Record<Impact, string> = { worse: "worse for users", neutral: "neutral", better: "better for users" };
const ORDER = ["worse", "neutral", "better"] as const;

function resultHTML(c: VoteCounts | null, mine: Impact, llm: Impact): string {
  const match = mine === llm ? "You and the AI agree." : "You and the AI disagree.";
  if (!c) return `<div class="vote-result"><b>${match}</b> Your vote (${esc(WORD[mine])}) is saved in this browser; reader tallies appear on the published site.</div>`;
  const total = c.worse + c.neutral + c.better || 1;
  const pct = (k: Impact) => Math.round((c[k] / total) * 100);
  const top = Math.max(c.worse, c.neutral, c.better);
  const leaders = ORDER.filter((k) => c[k] === top);
  const verdict = leaders.length > 1
    ? `Readers are split between ${leaders.map((k) => WORD[k]).join(" and ")}.`
    : `Most readers say <b class="t-${leaders[0]}">${WORD[leaders[0]]}</b>.`;
  const aria = ORDER.map((k) => `${SHORT[k]} ${pct(k)}%`).join(", ");
  const bar = ORDER.filter((k) => c[k] > 0)
    .map((k) => `<div class="seg-${k}" style="flex:${c[k]} 1 0" title="${SHORT[k]}: ${c[k]} vote${c[k] === 1 ? "" : "s"}">${pct(k) >= 12 ? `${pct(k)}%` : ""}</div>`)
    .join("");
  const legend = ORDER.map((k) =>
    `<span class="vt-key${leaders.includes(k) && leaders.length === 1 ? " lead" : ""}"><i class="sw-${k}"></i>${SHORT[k]} <span class="tnum">${pct(k)}%</span>${k === mine ? ' <em class="vt-tag">you</em>' : ""}${k === llm ? ' <em class="vt-tag ai">AI</em>' : ""}</span>`).join("");
  const n = c.worse + c.neutral + c.better;
  return `<div class="vote-result">
    <div class="vt-head"><span class="vt-title">What readers think</span><span class="tnum">${n.toLocaleString()} vote${n === 1 ? "" : "s"}</span></div>
    <div class="vt-bar" role="img" aria-label="Reader votes: ${aria}">${bar}</div>
    <div class="vt-legend">${legend}</div>
    <p class="vt-verdict">${verdict} The AI rated it <b class="t-${llm}">${WORD[llm]}</b>. <b>${match}</b>${n < 5 ? ' <span class="vt-early">Early tally: only a few votes so far.</span>' : ""}</p>
  </div>`;
}

export function voteControl(changeId: string, llm: Impact, onVoted?: (v: Impact) => void): HTMLElement {
  const box = document.createElement("div");
  box.className = "vote";
  const mine = stored()[changeId];
  const btn = (v: Impact) =>
    `<button class="vote-btn ${v}" data-v="${v}" aria-pressed="${mine === v}" ${mine ? "disabled" : ""}><span>${IMPACT_LABEL[v].replace(" for users", "")}</span></button>`;
  box.innerHTML = `<div class="vote-q">${mine ? "Your call" : "Your call: is this change good or bad for users?"}</div>
    <div class="vote-btns" role="group" aria-label="Your rating">${btn("worse")}${btn("neutral")}${btn("better")}</div>
    <div class="vote-out" aria-live="polite"></div>`;
  const out = box.querySelector(".vote-out")!;
  if (mine) getCounts(changeId).then((c) => (out.innerHTML = resultHTML(c, mine, llm)));
  box.querySelectorAll<HTMLButtonElement>(".vote-btn").forEach((b) =>
    b.addEventListener("click", async () => {
      const v = b.dataset.v as Impact;
      remember(changeId, v);
      box.querySelectorAll<HTMLButtonElement>(".vote-btn").forEach((x) => { x.disabled = true; x.setAttribute("aria-pressed", String(x === b)); });
      onVoted?.(v);
      const counts = apiAvailable === false ? null : await postVote(changeId, v);
      out.innerHTML = resultHTML(counts, v, llm);
    }),
  );
  return box;
}
