import { loadHighlights, loadIndex, loadSummary, loadCompany } from "../data";
import { spotTheCatch } from "../components/game";
import type { ChangeCard, CompanyDetail, DocType } from "../types";
import { CATEGORY_LABELS } from "../types";
import { barList, columnChart, heatmap, segmentedBar, wireTips } from "../components/charts";
import { changeCard } from "../components/card";
import { esc, fmtInt, fmtMinutes } from "../util";

export async function homeView(root: HTMLElement) {
  const [s, idx, hl] = await Promise.all([loadSummary(), loadIndex(), loadHighlights()]);
  const total = s.impact.worse + s.impact.neutral + s.impact.better;
  const worsePct = total ? Math.round((s.impact.worse / total) * 100) : 0;
  const betterPct = total ? Math.round((s.impact.better / total) * 100) : 0;
  const rt = s.reading_time;
  const years = s.by_year.map((y) => y.year);
  const cells = new Map(s.heatmap.map((h) => [`${h.company_id}|${h.year}`, h.n]));
  const heatRows = [...idx].sort((a, b) => b.n_changes - a.n_changes).map((c) => ({ id: c.id, name: c.name }));

  root.innerHTML = `
  <section class="hero"><div class="wrap">
    <p class="kicker">Policy Drift · ${s.scope === "pilot" ? "Pilot study" : "Investigation"}</p>
    <h1>Your privacy isn’t taken all at once. <span class="h1-accent">It’s taken one update at a time.</span></h1>
    <p class="dek">“We’ve updated our Privacy Policy.” You’ve seen that email a hundred times and clicked past it every time.
      We went back and read them all: ${s.totals.documents} privacy policies and terms of service from ${s.totals.companies} companies,
      rebuilt year by year from the Internet Archive, ${s.study_window.from.slice(0, 4)}–${s.study_window.to.slice(0, 4)}.</p>
    <div class="stats">
      <div class="stat"><div class="stat-label">Policy versions found</div><div class="stat-value">${fmtInt(s.totals.versions)}</div><div class="stat-note">across ${s.totals.companies} companies</div></div>
      <div class="stat"><div class="stat-label">Substantive changes rated</div><div class="stat-value">${fmtInt(s.totals.substantive_changes)}</div><div class="stat-note">formatting & typo edits excluded</div></div>
      <div class="stat"><div class="stat-label">Rated worse for users</div><div class="stat-value">${worsePct}%</div><div class="stat-note">vs ${betterPct}% better</div></div>
      <div class="stat"><div class="stat-label">Time to read them all today</div><div class="stat-value">${rt ? fmtMinutes(rt.minutes_now) : "—"}</div><div class="stat-note">${rt ? `${fmtMinutes(rt.minutes_start)} in ${rt.start_year}` : ""}</div></div>
    </div>
  </div></section>

  <section class="section why"><div class="wrap">
    <div class="why-grid">
      <div class="why-item"><span class="why-n">01</span><h3>No one reads them</h3>
        <p>Reading every policy you agree to in a year would take weeks. Companies know it, and the changes pile up unread.</p></div>
      <div class="why-item"><span class="why-n">02</span><h3>Each change looks small</h3>
        <p>A softened word, a new “partner”, a line about training AI. None makes headlines. Together they rewrite the deal.</p></div>
      <div class="why-item"><span class="why-n">03</span><h3>So we kept the receipts</h3>
        <p>Every change, in the company’s own words, old next to new, with a verdict you can check and argue with.</p></div>
    </div>
    <div class="cta-row">
      <a class="btn primary" href="#/services">Look up a service</a>
      <button class="btn" type="button" id="to-game">Play: spot the catch</button>
      <a class="btn" href="#/community">Request a company</a>
      <a class="small" href="#/about">Why we built this →</a>
    </div>
  </div></section>

  <section class="section"><div class="wrap"><div id="game"></div></div></section>

  <section class="section"><div class="wrap">
    <div class="section-head"><h2>Who benefits from the changes?</h2></div>
    <p class="section-sub">Each substantive change was rated by an AI model against a fixed rubric, citing the exact old and new wording. Readers can check every verdict and vote. Sectors are sorted by share rated worse; the number is how many changes each has (sectors with fewer than 15 are left out).</p>
    ${segmentedBar(s.impact, { tall: true, label: "All substantive changes" })}
    <div class="legend" style="margin-top:12px"><span><i class="seg-worse"></i>Worse for users · ${fmtInt(s.impact.worse)}</span><span><i class="seg-neutral"></i>Neutral · ${fmtInt(s.impact.neutral)}</span><span><i class="seg-better"></i>Better for users · ${fmtInt(s.impact.better)}</span></div>
    <div style="margin-top:32px; display:grid; gap:14px">
      ${s.by_sector.filter((r) => r.worse + r.neutral + r.better >= 15).sort((a, b) => b.worse / (b.worse + b.neutral + b.better || 1) - a.worse / (a.worse + a.neutral + a.better || 1))
        .map((r) => `<div class="barlist-row"><div class="barlist-label">${esc(r.sector)} <span class="muted small tnum">${r.worse + r.neutral + r.better}</span></div>${segmentedBar(r, { tall: false, label: r.sector })}</div>`).join("")}
    </div>
  </div></section>

  <section class="section"><div class="wrap grid-2">
    <div>
      <p class="kicker">The AI era</p><h2>The AI-training clause arrives</h2>
      <p class="section-sub">New or changed clauses about using your data to train AI models, by year.</p>
      <div id="ai-chart"></div><div id="ai-table"></div>
    </div>
    <div>
      <p class="kicker">By topic</p><h2>What gets worse</h2>
      <p class="section-sub">Changes rated worse for users, by topic.</p>
      ${barList(s.worse_by_category.slice(0, 8).map((c) => ({ label: CATEGORY_LABELS[c.category] ?? c.category, value: c.n })), "changes rated worse")}
    </div>
  </div></section>

  <section class="section"><div class="wrap">
    <div class="section-head"><h2>Notable changes</h2></div>
    <p class="section-sub">A few of the clearest examples. Do you agree with the AI’s verdict? <b>Vote on any card.</b> Where readers and the model disagree, we re-check first.</p>
    <div class="feed" id="featured"></div>
  </div></section>

  <section class="section"><div class="wrap">
    <div class="section-head"><h2>When policies change</h2><a href="#/services" class="small">Explore every service →</a></div>
    <p class="section-sub">New policy versions per company and year. Darker means more rewrites.</p>
    ${heatmap(heatRows, years, cells)}
  </div></section>`;

  spotTheCatch(root.querySelector("#game")!, hl);
  root.querySelector("#to-game")?.addEventListener("click", () => root.querySelector("#game")!.scrollIntoView({ behavior: "smooth", block: "start" }));
  const aiChart = columnChart(root.querySelector("#ai-chart")!, s.by_year.map((y) => ({
    label: String(y.year), value: y.ai_training_changes, highlight: true, tipLabel: String(y.year),
  })), { unit: "AI-training changes", labelEvery: 1 });
  root.querySelector("#ai-table")!.innerHTML = aiChart.table;
  wireTips(root);

  // featured change cards
  const featured = root.querySelector("#featured")!;
  const byCompany = new Map<string, Promise<CompanyDetail>>();
  for (const id of s.headline_examples) {
    const cid = idx.find((c) => id.startsWith(c.id))?.id;
    if (!cid) continue;
    if (!byCompany.has(cid)) byCompany.set(cid, loadCompany(cid));
    const co = await byCompany.get(cid)!;
    for (const d of co.docs) {
      const ch = d.changes.find((c: ChangeCard) => c.id === id);
      if (ch) featured.appendChild(changeCard(ch, { companyId: co.id, companyName: co.name, docType: d.doc_type as DocType }));
    }
  }
}
