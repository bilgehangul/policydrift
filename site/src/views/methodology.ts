import { marked } from "marked";
import { loadMethodology, loadSummary } from "../data";
import { esc } from "../util";

export async function methodologyView(root: HTMLElement) {
  const [md, s] = await Promise.all([loadMethodology(), loadSummary()]);
  const body = md
    ? await marked.parse(md.replace(/<!--[\s\S]*?-->/g, ""))
    : `<p>The full methodology will be published with the final results. In short: we rebuilt each document's history from monthly
       Internet Archive snapshots (${esc(s.study_window.from.slice(0, 4))}–${esc(s.study_window.to.slice(0, 4))}), extracted the policy text,
       grouped identical text into versions, measured each change, and asked an AI model to rate each substantive change as worse, neutral or better
       for users, quoting the exact wording as evidence. Quotes are checked against the source text automatically, and a sample of verdicts is
       checked by a human expert.</p>`;
  root.innerHTML = `<section class="hero"><div class="wrap"><p class="kicker">How we did it</p><h1>Methodology</h1></div></section>
    <section class="section"><div class="wrap"><div class="prose">${body}</div>
    <div class="coverage-note" style="margin-top:32px">Model: ${esc(s.model ?? "—")} · prompt version ${esc(s.prompt_version ?? "—")} ·
      data generated ${esc(s.generated_at.slice(0, 10))}${s.validation?.kappa != null ? ` · expert agreement (Cohen’s κ) ${s.validation.kappa.toFixed(2)}` : ""}</div>
    </div></section>`;
}
