import type { Impact, VoteCounts } from "../types";
import { IMPACT_LABEL, esc } from "../util";
import { segmentedBar } from "./charts";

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

function resultHTML(c: VoteCounts | null, mine: Impact, llm: Impact): string {
  const match = mine === llm ? "You and the AI agree." : "You and the AI disagree.";
  if (!c) return `<div class="vote-result"><b>${match}</b> Your vote (${esc(IMPACT_LABEL[mine].toLowerCase())}) is saved in this browser; live reader tallies appear on the published site.</div>`;
  const total = c.worse + c.neutral + c.better;
  const agree = total ? Math.round((c[llm] / total) * 100) : 0;
  return `<div class="vote-result">
    ${segmentedBar(c, { tall: false, label: "Reader votes" })}
    <span class="tnum">${total.toLocaleString()} reader vote${total === 1 ? "" : "s"}</span> ·
    ${c.worse} worse · ${c.neutral} neutral · ${c.better} better ·
    <b>${agree}%</b> of readers agree with the AI. <b>${match}</b></div>`;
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
