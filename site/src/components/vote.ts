import type { Impact, VoteCounts } from "../types";
import { IMPACT_LABEL, esc } from "../util";
import { segmentedBar } from "./charts";

const KEY = "pd-votes-v1";
const stored = (): Record<string, Impact> => { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; } };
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

function resultHTML(c: VoteCounts | null, mine: Impact, llm: Impact): string {
  if (!c) return `<div class="vote-result">Thanks — your vote (${esc(IMPACT_LABEL[mine].toLowerCase())}) is saved in this browser. Live tallies appear on the published site.</div>`;
  const total = c.worse + c.neutral + c.better;
  const agree = total ? Math.round((c[llm] / total) * 100) : 0;
  return `<div class="vote-result">
    ${segmentedBar(c, { tall: false, label: "Reader votes" })}
    <span class="tnum">${total.toLocaleString()} reader vote${total === 1 ? "" : "s"}</span> ·
    ${c.worse} worse · ${c.neutral} neutral · ${c.better} better ·
    <b>${agree}%</b> agree with the AI.</div>`;
}

export function voteControl(changeId: string, llm: Impact): HTMLElement {
  const box = document.createElement("div");
  box.className = "vote";
  const mine = stored()[changeId];
  const btn = (v: Impact) =>
    `<button class="vote-btn ${v}" data-v="${v}" aria-pressed="${mine === v}" ${mine ? "disabled" : ""}>${IMPACT_LABEL[v].replace(" for users", "")}</button>`;
  box.innerHTML = `<div class="vote-q">How would you rate this change for users?</div>
    <div class="vote-btns" role="group" aria-label="Your rating">${btn("worse")}${btn("neutral")}${btn("better")}</div>
    <div class="vote-out" aria-live="polite"></div>`;
  const out = box.querySelector(".vote-out")!;
  if (mine) getCounts(changeId).then((c) => (out.innerHTML = resultHTML(c, mine, llm)));
  box.querySelectorAll<HTMLButtonElement>(".vote-btn").forEach((b) =>
    b.addEventListener("click", async () => {
      const v = b.dataset.v as Impact;
      remember(changeId, v);
      box.querySelectorAll<HTMLButtonElement>(".vote-btn").forEach((x) => { x.disabled = true; x.setAttribute("aria-pressed", String(x === b)); });
      const counts = apiAvailable === false ? null : await postVote(changeId, v);
      out.innerHTML = resultHTML(counts, v, llm);
    }),
  );
  return box;
}
