import { loadCompany, loadSummary } from "../data";
import type { CompanyDetail, DocType, DocumentDetail, Impact } from "../types";
import { CATEGORY_LABELS } from "../types";
import { timelineChart, segmentedBar, wireTips } from "../components/charts";
import { changeCard, stampHTML } from "../components/card";
import { DOC_LABEL, IMPACT_LABEL, coverageText, esc, fmtDate, fmtInt, fmtMinutes, fmtMonth, fmtPct, monogram, signedPct } from "../util";

type Tab = "timeline" | "changes";
interface State { doc: DocType; tab: Tab; v: number | null; impact: Impact | "all"; cat: string; focus?: string }

export async function companyView(root: HTMLElement, id: string, params: URLSearchParams, focusChange?: string) {
  const [co, summary] = await Promise.all([loadCompany(id), loadSummary()]);
  const docs = co.docs;
  let focusDoc: DocType | undefined;
  if (focusChange) focusDoc = docs.find((d) => d.changes.some((c) => c.id === focusChange))?.doc_type;
  const st: State = {
    doc: (focusDoc ?? (params.get("doc") as DocType)) || docs[0].doc_type,
    tab: focusChange ? "changes" : ((params.get("tab") as Tab) || "timeline"),
    v: params.has("v") ? +params.get("v")! : null,
    impact: "all", cat: "all", focus: focusChange,
  };
  if (!docs.some((d) => d.doc_type === st.doc)) st.doc = docs[0].doc_type;

  const syncURL = () => {
    const p = new URLSearchParams();
    if (st.doc !== docs[0].doc_type) p.set("doc", st.doc);
    if (st.tab !== "timeline") p.set("tab", st.tab);
    if (st.v !== null && st.tab === "timeline") p.set("v", String(st.v));
    const h = `#/s/${co.id}${p.toString() ? "?" + p : ""}`;
    if (location.hash !== h) history.replaceState(null, "", h);
  };

  const allImpact = docs.reduce((a, d) => { d.changes.forEach((c) => a[c.impact]++); return a; }, { worse: 0, neutral: 0, better: 0 });

  root.innerHTML = `<div class="wrap">
    <header class="co-head">
      <div class="crumbs"><a href="#/services">All services</a> / ${esc(co.sector)}</div>
      <div style="display:flex;gap:16px;align-items:center">
        <div class="monogram" style="width:56px;height:56px;font-size:22px" aria-hidden="true">${esc(monogram(co.name))}</div>
        <div><p class="kicker" style="margin-bottom:6px">${esc(co.sector)}</p><h1 style="font-size:clamp(32px,4.6vw,48px)">${esc(co.name)}</h1></div>
      </div>
      <div style="max-width:520px;margin-top:22px">${segmentedBar(allImpact, { tall: true, label: `${co.name}: all substantive changes` })}
        <div class="legend" style="margin-top:10px"><span><i class="seg-worse"></i>Worse ${allImpact.worse}</span><span><i class="seg-neutral"></i>Neutral ${allImpact.neutral}</span><span><i class="seg-better"></i>Better ${allImpact.better}</span></div></div>
    </header>
    <div class="seg-control" role="tablist" aria-label="Document">${docs.map((d) => `<button role="tab" data-doc="${d.doc_type}">${DOC_LABEL[d.doc_type]}</button>`).join("")}</div>
    <div id="doc"></div>
  </div>`;
  wireTips(root.querySelector(".co-head")!);

  const docHost = root.querySelector<HTMLDivElement>("#doc")!;
  const docBtns = root.querySelectorAll<HTMLButtonElement>(".seg-control button");
  docBtns.forEach((b) => b.addEventListener("click", () => { st.doc = b.dataset.doc as DocType; st.v = null; drawDoc(); }));

  function drawDoc() {
    docBtns.forEach((b) => b.setAttribute("aria-selected", String(b.dataset.doc === st.doc)));
    const d = docs.find((x) => x.doc_type === st.doc)!;
    const vs = d.versions;
    const first = vs[0], last = vs[vs.length - 1];
    const years = first && last ? Math.max(0.5, (Date.parse(last.date) - Date.parse(first.date)) / 3.156e10) : 0;
    const growth = first && last ? (last.words - first.words) / first.words : 0;
    const cov = coverageText(d.coverage_flag);
    docHost.innerHTML = `
      ${d.shared_with ? `<div class="coverage-note">${esc(co.name)} uses the same ${DOC_LABEL[d.doc_type].toLowerCase()} as <a href="#/s/${esc(d.shared_with)}">${esc(d.shared_with)}</a>.</div>` : ""}
      ${cov ? `<div class="coverage-note">${esc(cov)}</div>` : ""}
      ${vs.length ? `<div class="stats" style="margin-top:28px">
        <div class="stat"><div class="stat-label">Versions found</div><div class="stat-value">${vs.length}</div><div class="stat-note">${fmtMonth(first.date)} – ${fmtMonth(last.date)}</div></div>
        <div class="stat"><div class="stat-label">Changes per year</div><div class="stat-value">${((vs.length - 1) / years).toFixed(1)}</div><div class="stat-note">${d.changes.length} substantive edits rated</div></div>
        <div class="stat"><div class="stat-label">Length now</div><div class="stat-value">${fmtInt(last.words)}</div><div class="stat-note">words · ${signedPct(growth)} since ${first.date.slice(0, 4)}</div></div>
        <div class="stat"><div class="stat-label">Time to read</div><div class="stat-value">${fmtMinutes(last.reading_minutes)}</div><div class="stat-note">${last.fk_grade ? `reading grade ${last.fk_grade}` : ""}</div></div>
      </div>` : ""}
      <div class="tabs" role="tablist" aria-label="View">
        <button role="tab" data-tab="timeline">Timeline</button>
        <button role="tab" data-tab="changes">All changes <span class="muted">(${d.changes.length})</span></button>
      </div>
      <div id="tab"></div>`;
    docHost.querySelectorAll<HTMLButtonElement>(".tabs button").forEach((b) => {
      b.setAttribute("aria-selected", String(b.dataset.tab === st.tab));
      b.addEventListener("click", () => { st.tab = b.dataset.tab as Tab; drawDoc(); });
    });
    const tabHost = docHost.querySelector<HTMLDivElement>("#tab")!;
    if (!vs.length) tabHost.innerHTML = `<div class="empty">No archived versions available.</div>`;
    else if (st.tab === "timeline") drawTimeline(tabHost, d);
    else drawChanges(tabHost, d);
    syncURL();
  }

  function drawTimeline(host: HTMLElement, d: DocumentDetail) {
    const vs = d.versions;
    if (st.v === null || !vs[st.v]) {
      // default: the most recent version with a verdict, else the latest
      st.v = [...vs].reverse().find((v) => v.verdict)?.idx ?? vs[vs.length - 1].idx;
    }
    host.innerHTML = `<div class="legend" style="margin-bottom:8px">
        <span><i style="background:var(--worse);border-radius:50%"></i>Update rated worse</span>
        <span><i style="background:var(--neutral);border-radius:50%"></i>Neutral</span>
        <span><i style="background:var(--better);border-radius:50%"></i>Better</span>
        <span><i style="background:linear-gradient(90deg,var(--worse) 50%,var(--better) 50%);border-radius:50%"></i>Mixed</span>
        <span><i style="background:var(--card);border:1.5px solid var(--ink-2);border-radius:50%"></i>First version</span>
        <span class="muted">Line = length in words. Click a dot to see what changed.</span></div>
      <div class="machine">
        <div><div class="label">Time machine</div><div class="machine-date">${fmtMonth(vs[st.v].date)}</div></div>
        <div><input type="range" min="0" max="${vs.length - 1}" value="${st.v}" step="1" aria-label="Scrub through versions">
          <div class="stack" aria-hidden="true">${(() => { const mx = Math.max(...vs.map((x) => x.words)); return vs.map((x) => `<i data-i="${x.idx}" class="${x.idx === st.v ? "on" : x.idx < st.v! ? "past" : ""}" style="height:${Math.max(8, (x.words / mx) * 100)}%"></i>`).join(""); })()}</div></div>
        <div class="machine-words">${fmtInt(vs[st.v].words)} words<br>${fmtMinutes(vs[st.v].reading_minutes)} to read</div>
      </div>
      <div id="tl"></div><div id="tl-table"></div><div id="vp"></div>`;
    const go = (i: number) => { st.v = i; drawTimeline(host, d); syncURL(); };
    host.querySelector<HTMLInputElement>(".machine input")!.addEventListener("change", (e) => go(+(e.target as HTMLInputElement).value));
    host.querySelector<HTMLInputElement>(".machine input")!.addEventListener("input", (e) => {
      const i = +(e.target as HTMLInputElement).value;
      host.querySelector(".machine-date")!.textContent = fmtMonth(vs[i].date);
      host.querySelector(".machine-words")!.innerHTML = `${fmtInt(vs[i].words)} words<br>${fmtMinutes(vs[i].reading_minutes)} to read`;
      host.querySelectorAll<HTMLElement>(".stack i").forEach((b) => b.className = +b.dataset.i! === i ? "on" : +b.dataset.i! < i ? "past" : "");
    });
    host.querySelectorAll<HTMLElement>(".stack i").forEach((b) => b.addEventListener("click", () => go(+b.dataset.i!)));
    const tl = timelineChart(host.querySelector("#tl")!, vs, {
      from: summary.study_window.from, to: summary.study_window.to, selected: st.v,
      onSelect: (i) => { st.v = i; drawTimeline(host, d); syncURL(); host.querySelector("#vp")?.scrollIntoView({ behavior: "smooth", block: "nearest" }); },
    });
    host.querySelector("#tl-table")!.innerHTML = tl.table;
    drawVersion(host.querySelector("#vp")!, d);
  }

  function drawVersion(host: HTMLElement, d: DocumentDetail) {
    const v = d.versions[st.v!];
    const prev = d.versions[v.idx - 1];
    const cards = d.changes.filter((c) => c.version_idx === v.idx);
    host.innerHTML = `<div class="version-panel">
      <div class="version-head">
        <div class="version-date">${fmtDate(v.date)}</div>
        ${v.verdict ? stampHTML(v.verdict) : ""}
        <div class="version-nav">
          <button class="icon-btn" data-step="-1" ${v.idx === 0 ? "disabled" : ""} aria-label="Previous version">← Prev</button>
          <button class="icon-btn" data-step="1" ${v.idx === d.versions.length - 1 ? "disabled" : ""} aria-label="Next version">Next →</button>
        </div>
      </div>
      <div class="small muted" style="margin-top:6px">Version ${v.idx + 1} of ${d.versions.length} · first seen in the archive${v.last_updated ? ` · document says “last updated ${fmtDate(v.last_updated)}”` : ""} · <a href="${esc(v.archive_url)}" target="_blank" rel="noopener">view archived copy ↗</a></div>
      ${v.idx === 0 ? `<p class="version-headline">The earliest version we found in the study window. Later versions are compared against it.</p>` :
        `${v.headline ? `<p class="version-headline">${esc(v.headline)}</p>` : ""}
         ${v.diff ? `<div class="diffstats">
            <span><b>${fmtPct(v.diff.pct_changed, v.diff.pct_changed < 0.1 ? 1 : 0)}</b> of text changed</span>
            <span><b>+${v.diff.sentences_added}</b> sentences added</span>
            <span><b>−${v.diff.sentences_removed}</b> removed</span>
            <span><b>${v.diff.sentences_modified}</b> reworded</span>
            ${prev ? `<span>${fmtInt(prev.words)} → <b>${fmtInt(v.words)}</b> words</span>` : ""}
            <span>${Math.round((Date.parse(v.date) - Date.parse(prev.date)) / 864e5)} days after the previous version</span>
          </div>` : ""}`}
      <div class="feed" id="vcards"></div>
      ${v.idx > 0 && !cards.length ? `<div class="empty">No substantive changes in this version (only formatting or minor wording).</div>` : ""}
    </div>`;
    host.querySelectorAll<HTMLButtonElement>("[data-step]").forEach((b) => b.addEventListener("click", () => {
      st.v = Math.min(d.versions.length - 1, Math.max(0, v.idx + +b.dataset.step!));
      drawTimeline(host.parentElement!, d); syncURL();
    }));
    const feed = host.querySelector("#vcards")!;
    cards.forEach((c) => feed.appendChild(changeCard(c, { companyId: co.id })));
  }

  function drawChanges(host: HTMLElement, d: DocumentDetail) {
    const cats = [...new Set(d.changes.map((c) => c.category))].sort();
    host.innerHTML = `<div class="filters">
        <div class="chips" role="group" aria-label="Filter by verdict">${(["all", "worse", "neutral", "better"] as const)
          .map((k) => `<button class="chip" data-imp="${k}" aria-pressed="${st.impact === k}">${k === "all" ? "All verdicts" : IMPACT_LABEL[k]}</button>`).join("")}</div>
        <select class="select" aria-label="Filter by topic"><option value="all">All topics</option>${cats
          .map((c) => `<option value="${c}" ${st.cat === c ? "selected" : ""}>${esc(CATEGORY_LABELS[c] ?? c)}</option>`).join("")}</select>
      </div><div class="feed" id="feed"></div>`;
    host.querySelectorAll<HTMLButtonElement>("[data-imp]").forEach((b) => b.addEventListener("click", () => { st.impact = b.dataset.imp as State["impact"]; drawChanges(host, d); }));
    host.querySelector("select")!.addEventListener("change", (e) => { st.cat = (e.target as HTMLSelectElement).value; drawChanges(host, d); });
    const list = d.changes
      .filter((c) => (st.impact === "all" || c.impact === st.impact) && (st.cat === "all" || c.category === st.cat))
      .sort((a, b) => b.date.localeCompare(a.date) || b.severity - a.severity);
    const feed = host.querySelector("#feed")!;
    if (!list.length) feed.innerHTML = `<div class="empty">No changes match these filters.</div>`;
    list.forEach((c) => feed.appendChild(changeCard(c, { companyId: co.id })));
    if (st.focus) {
      const elx = document.getElementById(`change-${st.focus}`);
      if (elx) { elx.style.outline = "2px solid var(--ink)"; elx.style.outlineOffset = "4px"; setTimeout(() => elx.scrollIntoView({ block: "center" }), 50); }
      st.focus = undefined;
    }
  }

  drawDoc();
}

export type { CompanyDetail };
