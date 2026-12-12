import type { ChangeCard, Impact } from "../types";
import { CATEGORY_LABELS } from "../types";
import { DOC_LABEL, IMPACT_LABEL, esc, fmtDate } from "../util";
import { diffQuotes } from "./diff";
import { hasVoted, voteControl } from "./vote";

const SEV = ["", "Minor", "Moderate", "Major"];
const STAMP: Record<string, string> = { worse: "Worse", neutral: "Neutral", better: "Better", mixed: "Mixed" };
export const stampHTML = (i: string, extra = "") => `<span class="stamp ${i} ${extra}" role="img" aria-label="AI verdict: ${IMPACT_LABEL[i as Impact] ?? i}">${STAMP[i] ?? i}</span>`;

export function changeCard(c: ChangeCard, ctx: { companyId: string; companyName?: string; docType?: keyof typeof DOC_LABEL; reveal?: boolean }): HTMLElement {
  const q = diffQuotes(c.evidence_old, c.evidence_new);
  const card = document.createElement("article");
  card.className = "card";
  card.id = `change-${c.id}`;
  const link = `#/s/${encodeURIComponent(ctx.companyId)}/change/${encodeURIComponent(c.id)}`;
  card.innerHTML = `
    <div class="card-meta">
      ${ctx.companyName ? `<a href="#/s/${esc(ctx.companyId)}">${esc(ctx.companyName)}</a>` : ""}
      ${ctx.docType ? `<span>${DOC_LABEL[ctx.docType]}</span>` : ""}
      <span>${fmtDate(c.date)}</span>
      <span>${esc(CATEGORY_LABELS[c.category] ?? c.category)}</span>
      <span class="sev" title="Severity: ${SEV[c.severity]}">${[1, 2, 3].map((i) => `<i class="${i <= c.severity ? "on" : ""}"></i>`).join("")}<span class="visually-hidden">Severity ${SEV[c.severity]}</span></span>
    </div>
    <div class="card-stamp"></div>
    <h3 class="card-title"><a href="${link}">${esc(c.summary)}</a></h3>
    <div class="quotes">
      <div class="quote"><span class="quote-label">Before</span>${q.old}</div>
      <div class="quote"><span class="quote-label">After</span>${q.new}</div>
    </div>
    <div class="verdict"></div>`;
  const stampHost = card.querySelector<HTMLElement>(".card-stamp")!;
  const verdict = card.querySelector<HTMLElement>(".verdict")!;
  const reveal = (animate: boolean) => {
    stampHost.innerHTML = stampHTML(c.impact, animate ? "big slam" : "big");
    verdict.innerHTML = `<span class="label">Why the AI says ${STAMP[c.impact].toLowerCase()}</span>${esc(c.rationale)}`;
  };
  if (ctx.reveal || hasVoted(c.id)) reveal(false);
  else {
    verdict.innerHTML = `<span class="verdict-hidden">The AI’s verdict is hidden until you make your call. <a href="#" class="peek">Just show me</a></span>`;
    verdict.querySelector(".peek")!.addEventListener("click", (e) => { e.preventDefault(); reveal(true); });
  }
  card.appendChild(voteControl(c.id, c.impact, () => reveal(true)));
  const foot = document.createElement("div");
  foot.className = "card-foot";
  foot.innerHTML = `${c.archive_old ? `<a href="${esc(c.archive_old)}" target="_blank" rel="noopener">Archived before ↗</a>` : ""}
    ${c.archive_new ? `<a href="${esc(c.archive_new)}" target="_blank" rel="noopener">Archived after ↗</a>` : ""}
    <a href="${link}">Permalink</a>`;
  card.appendChild(foot);
  return card;
}
