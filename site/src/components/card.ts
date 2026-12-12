import type { ChangeCard } from "../types";
import { CATEGORY_LABELS } from "../types";
import { DOC_LABEL, IMPACT_LABEL, esc, fmtDate } from "../util";
import { diffQuotes } from "./diff";
import { voteControl } from "./vote";

const SEV = ["", "Minor", "Moderate", "Major"];

export function changeCard(c: ChangeCard, ctx: { companyId: string; companyName?: string; docType?: keyof typeof DOC_LABEL }): HTMLElement {
  const q = diffQuotes(c.evidence_old, c.evidence_new);
  const card = document.createElement("article");
  card.className = "card";
  card.id = `change-${c.id}`;
  const link = `#/s/${encodeURIComponent(ctx.companyId)}/change/${encodeURIComponent(c.id)}`;
  card.innerHTML = `
    <div class="card-meta">
      ${ctx.companyName ? `<span><a href="#/s/${esc(ctx.companyId)}">${esc(ctx.companyName)}</a></span><span class="sep"></span>` : ""}
      ${ctx.docType ? `<span>${DOC_LABEL[ctx.docType]}</span><span class="sep"></span>` : ""}
      <span>First seen ${fmtDate(c.date)}</span><span class="sep"></span>
      <span>${esc(CATEGORY_LABELS[c.category] ?? c.category)}</span><span class="sep"></span>
      <span class="sev" title="Severity: ${SEV[c.severity]}">${[1, 2, 3].map((i) => `<i class="${i <= c.severity ? "on" : ""}"></i>`).join("")}<span class="visually-hidden">Severity ${SEV[c.severity]}</span></span>
    </div>
    <h3 class="card-title"><a href="${link}">${esc(c.summary)}</a></h3>
    <div class="quotes">
      <div class="quote"><span class="quote-label">Before</span>${q.old}</div>
      <div class="quote"><span class="quote-label">After</span>${q.new}</div>
    </div>
    <div class="verdict">
      <span class="verdict-label">AI verdict</span>
      <div><span class="badge ${c.impact}">${IMPACT_LABEL[c.impact]}</span></div>
      <span class="verdict-label">Why</span>
      <div class="verdict-text">${esc(c.rationale)}</div>
    </div>`;
  card.appendChild(voteControl(c.id, c.impact));
  const foot = document.createElement("div");
  foot.className = "card-foot";
  foot.innerHTML = `${c.archive_old ? `<a href="${esc(c.archive_old)}" target="_blank" rel="noopener">Archived before ↗</a>` : ""}
    ${c.archive_new ? `<a href="${esc(c.archive_new)}" target="_blank" rel="noopener">Archived after ↗</a>` : ""}
    <a href="${link}">Permalink</a>`;
  card.appendChild(foot);
  return card;
}
