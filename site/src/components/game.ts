import type { Highlight, Impact } from "../types";
import { CATEGORY_LABELS } from "../types";
import { DOC_LABEL, esc, fmtMonth } from "../util";
import { diffQuotes } from "./diff";
import { stampHTML } from "./card";

/** "Spot the catch": read a before/after clause, make your call, the AI's stamp slams down. */
export function spotTheCatch(host: HTMLElement, pool: Highlight[]) {
  if (!pool.length) { host.innerHTML = ""; return; }
  const deck = [...pool].sort(() => Math.random() - 0.5);
  let i = 0, played = 0, agreed = 0;
  const draw = () => {
    const h = deck[i % deck.length];
    const c = h.change;
    const q = diffQuotes(c.evidence_old, c.evidence_new);
    host.innerHTML = `<div class="game">
      <div class="game-top"><p class="kicker" style="margin:0">Spot the catch</p>
        <span class="game-score" aria-live="polite">${played ? `You agree with the AI on ${agreed} of ${played}` : "Round 1"}</span></div>
      <h2 style="margin-top:12px">${esc(h.company)} changed its ${DOC_LABEL[h.doc_type].toLowerCase()}. Better or worse for you?</h2>
      <p class="game-who">${fmtMonth(c.date)} · ${esc(CATEGORY_LABELS[c.category] ?? c.category)}</p>
      <div class="quotes"><div class="quote"><span class="quote-label">Before</span>${q.old}</div><div class="quote"><span class="quote-label">After</span>${q.new}</div></div>
      <div class="game-actions" role="group" aria-label="Your call">
        ${(["worse", "neutral", "better"] as Impact[]).map((v) => `<button class="vote-btn ${v}" data-v="${v}"><span>${v === "worse" ? "Worse" : v === "better" ? "Better" : "No real change"}</span></button>`).join("")}
      </div>
      <div class="game-out"></div></div>`;
    host.querySelectorAll<HTMLButtonElement>(".vote-btn").forEach((b) => b.addEventListener("click", () => {
      const mine = b.dataset.v as Impact;
      played++; if (mine === c.impact) agreed++;
      host.querySelectorAll<HTMLButtonElement>(".vote-btn").forEach((x) => { x.disabled = true; x.setAttribute("aria-pressed", String(x === b)); });
      host.querySelector(".game-score")!.textContent = `You agree with the AI on ${agreed} of ${played}`;
      host.querySelector(".game-out")!.innerHTML = `<div class="game-reveal">${stampHTML(c.impact, "big slam")}
        <div><p><b>${mine === c.impact ? "Same call as the AI." : "The AI saw it differently."}</b> ${esc(c.rationale)}</p>
        <p style="margin-top:12px;display:flex;gap:10px;flex-wrap:wrap"><button class="btn primary next">Next clause →</button>
        <a class="btn" style="text-decoration:none" href="#/s/${esc(h.company_id)}/change/${encodeURIComponent(c.id)}">Vote on it</a></p></div></div>`;
      host.querySelector<HTMLButtonElement>(".next")!.addEventListener("click", () => { i++; draw(); host.scrollIntoView({ block: "nearest" }); });
    }));
  };
  draw();
}

export function ticker(pool: Highlight[]): string {
  if (!pool.length) return "";
  const items = [...pool].sort((a, b) => b.change.date.localeCompare(a.change.date)).slice(0, 18)
    .map((h) => `<a href="#/s/${esc(h.company_id)}/change/${encodeURIComponent(h.change.id)}"><b class="tag-${h.change.impact}">${h.change.impact}</b>${esc(h.company)}: ${esc(h.change.summary)}</a>`).join("");
  return `<div class="ticker" aria-label="Latest changes"><div class="ticker-inner">${items}${items}</div></div>`;
}
