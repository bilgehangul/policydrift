/* Small hand-rolled SVG/HTML charts. Specs: 2px lines, >=8px markers with 2px surface ring,
   <=24px columns with 4px rounded data-end, hairline grid, dashed reference lines with name,
   hover tooltip on every mark, a data table for every chart. */
import type { ImpactCounts, VersionEntry } from "../types";
import { IMPACT_LABEL, esc, fmtDate, fmtInt, fmtMonth } from "../util";

// ---------- tooltip ----------
let tipEl: HTMLDivElement | null = null;
export function tip(html: string | null, ev?: { clientX: number; clientY: number }) {
  if (!tipEl) { tipEl = document.createElement("div"); tipEl.className = "tooltip"; tipEl.setAttribute("role", "tooltip"); document.body.appendChild(tipEl); }
  if (!html || !ev) { tipEl.classList.remove("show"); return; }
  tipEl.innerHTML = html;
  tipEl.classList.add("show");
  const r = tipEl.getBoundingClientRect();
  let x = ev.clientX + 14, y = ev.clientY + 14;
  if (x + r.width > window.innerWidth - 8) x = ev.clientX - r.width - 14;
  if (y + r.height > window.innerHeight - 8) y = ev.clientY - r.height - 14;
  tipEl.style.left = `${Math.max(8, x)}px`;
  tipEl.style.top = `${Math.max(8, y)}px`;
}

const IMPACT_VAR: Record<string, string> = { worse: "var(--worse)", neutral: "var(--neutral)", better: "var(--better)", mixed: "var(--ink-2)" };

// ---------- segmented bar ----------
export function segmentedBar(c: ImpactCounts, opts: { tall: boolean; label: string }): string {
  const total = c.worse + c.neutral + c.better;
  if (!total) return `<div class="segbar-empty" role="img" aria-label="${esc(opts.label)}: no rated changes"></div>`;
  const parts = (["worse", "neutral", "better"] as const).filter((k) => c[k] > 0);
  const aria = parts.map((k) => `${IMPACT_LABEL[k]} ${c[k]} (${Math.round((c[k] / total) * 100)}%)`).join(", ");
  return `<div class="segbar ${opts.tall ? "tall" : "thin"}" role="img" aria-label="${esc(opts.label)}: ${esc(aria)}">${parts
    .map((k) => {
      const pct = (c[k] / total) * 100;
      const text = opts.tall && pct >= 9 ? `${Math.round(pct)}%` : "";
      return `<div class="seg-${k}" style="flex:${c[k]} 1 0" data-tip="${esc(`<b>${IMPACT_LABEL[k]}</b><br>${c[k]} changes · ${Math.round(pct)}%`)}">${text}</div>`;
    })
    .join("")}</div>`;
}

/** Wire [data-tip] hover tooltips inside a container (for HTML-based marks). */
export function wireTips(root: HTMLElement) {
  root.querySelectorAll<HTMLElement>("[data-tip]").forEach((n) => {
    n.addEventListener("mousemove", (e) => tip(n.dataset.tip!, e));
    n.addEventListener("mouseleave", () => tip(null));
  });
}

// ---------- scales ----------
function niceMax(v: number): { max: number; step: number } {
  if (v <= 0) return { max: 1, step: 1 };
  const raw = v / 4, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw)!;
  return { max: Math.ceil(v / step) * step, step };
}
const tickFmt = (v: number) => (v >= 10000 ? `${Math.round(v / 1000)}K` : fmtInt(v));
const t = (iso: string) => new Date(iso + "T00:00:00Z").getTime();

function dataTable(head: string[], rows: (string | number)[][]): string {
  return `<details class="data-table-toggle"><summary>Show data table</summary><table class="data"><thead><tr>${head
    .map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows
    .map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></details>`;
}

export const REFERENCE_EVENTS = [
  { date: "2018-05-25", label: "GDPR" },
  { date: "2020-01-01", label: "CCPA" },
  { date: "2022-11-30", label: "ChatGPT" },
];

// ---------- timeline (length over time + version dots) ----------
export function timelineChart(
  host: HTMLElement,
  versions: VersionEntry[],
  opts: { from: string; to: string; selected: number | null; onSelect: (idx: number) => void },
) {
  const render = () => {
    const W = Math.max(320, host.clientWidth || 800);
    const compact = W < 560;
    const H = compact ? 230 : 300;
    const m = { l: compact ? 40 : 52, r: 16, t: 26, b: 30 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const x0 = t(opts.from), x1 = t(opts.to);
    const X = (iso: string) => m.l + ((t(iso) - x0) / (x1 - x0)) * iw;
    const { max, step } = niceMax(Math.max(...versions.map((v) => v.words)) * 1.08);
    const Y = (w: number) => m.t + ih - (w / max) * ih;

    let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Document length in words over time, with one dot per version">
      <defs><pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="7" stroke="var(--ink)" stroke-width="1.2" opacity=".16"/></pattern></defs>`;
    // grid + y ticks
    for (let v = 0; v <= max; v += step) {
      s += `<g class="tick"><line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end" class="tnum">${tickFmt(v)}</text></g>`;
    }
    s += `<text x="${m.l - 8}" y="${m.t - 12}" text-anchor="end" style="font-size:11px">words</text>`;
    // x ticks (years)
    const y0 = +opts.from.slice(0, 4), y1 = +opts.to.slice(0, 4);
    const every = compact ? 2 : 1;
    for (let y = y0; y <= y1; y++) {
      const xx = X(`${y}-01-01`);
      if (xx < m.l - 1 || xx > W - m.r + 1) continue;
      if ((y - y0) % every === 0) s += `<text x="${xx}" y="${H - 8}" text-anchor="middle" class="tnum">${compact ? "’" + String(y).slice(2) : y}</text>`;
    }
    s += `<line class="axis-line" x1="${m.l}" x2="${W - m.r}" y1="${Y(0)}" y2="${Y(0)}"/>`;
    // reference events
    for (const ev of REFERENCE_EVENTS) {
      if (t(ev.date) < x0 || t(ev.date) > x1) continue;
      const xx = X(ev.date);
      s += `<line class="ref-line" x1="${xx}" x2="${xx}" y1="${m.t - 6}" y2="${Y(0)}"/><text class="ref-label" x="${xx + 4}" y="${m.t - 10}">${ev.label}</text>`;
    }
    // step line + area
    const pts: [number, number][] = [];
    versions.forEach((v, i) => {
      const xx = X(v.date);
      if (i) pts.push([xx, Y(versions[i - 1].words)]);
      pts.push([xx, Y(v.words)]);
    });
    const lastX = X(opts.to);
    pts.push([lastX, Y(versions[versions.length - 1].words)]);
    const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
    s += `<path class="series-area" d="${d}L${lastX},${Y(0)}L${pts[0][0]},${Y(0)}Z"/>`;
    s += `<path class="series-line" d="${d}"/>`;
    // dots
    versions.forEach((v) => {
      const fill = v.idx === 0 || !v.verdict ? "var(--card)" : IMPACT_VAR[v.verdict];
      const stroke = v.idx === 0 || !v.verdict ? `stroke:var(--ink-2)` : "";
      const sel = opts.selected === v.idx;
      const cx = X(v.date), cy = Y(v.words), r = sel ? 7 : 5;
      if (v.verdict === "mixed" && v.idx) {
        // half worse / half better, so "mixed" never reads as neutral gray
        s += `<g class="dot${sel ? " selected" : ""}"><circle cx="${cx}" cy="${cy}" r="${r + 1}" fill="var(--card)"/>
          <path d="M${cx},${cy - r}A${r},${r} 0 0 0 ${cx},${cy + r}Z" fill="var(--worse)"/>
          <path d="M${cx},${cy - r}A${r},${r} 0 0 1 ${cx},${cy + r}Z" fill="var(--better)"/>
          ${sel ? `<circle cx="${cx}" cy="${cy}" r="${r + 1.5}" fill="none" stroke="var(--ink)" stroke-width="2"/>` : ""}</g>`;
      } else {
        s += `<circle class="dot${sel ? " selected" : ""}" cx="${cx}" cy="${cy}" r="${r}" fill="${fill}" style="${stroke}"/>`;
      }
      s += `<circle class="hit" data-idx="${v.idx}" cx="${X(v.date)}" cy="${Y(v.words)}" r="13" tabindex="0" role="button" aria-label="Version of ${fmtDate(v.date)}${v.verdict ? ", " + IMPACT_LABEL[v.verdict] : ""}"/>`;
    });
    s += `</svg>`;
    host.innerHTML = `<div class="chart">${s}</div>`;
    host.querySelectorAll<SVGCircleElement>(".hit").forEach((c) => {
      const v = versions[+c.dataset.idx!];
      const html = `<b>${fmtDate(v.date)}</b>${v.idx === 0 ? " · first version seen" : ""}<br>${fmtInt(v.words)} words · ${v.reading_minutes} min read${
        v.verdict ? `<br>${IMPACT_LABEL[v.verdict]}` : ""}${v.headline ? `<br><span style="opacity:.8">${esc(v.headline)}</span>` : ""}`;
      c.addEventListener("mousemove", (e) => tip(html, e));
      c.addEventListener("mouseleave", () => tip(null));
      c.addEventListener("click", () => opts.onSelect(v.idx));
      c.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); opts.onSelect(v.idx); } });
    });
  };
  render();
  const ro = new ResizeObserver(() => render());
  ro.observe(host);
  return {
    table: dataTable(["Version date", "Words", "Reading time (min)", "Verdict"],
      versions.map((v) => [v.date, v.words, v.reading_minutes, v.verdict ? IMPACT_LABEL[v.verdict] : "—"])),
  };
}

// ---------- column chart ----------
export function columnChart(
  host: HTMLElement,
  data: { label: string; value: number; highlight?: boolean; tipLabel?: string }[],
  opts: { unit: string; labelEvery?: number; height?: number },
) {
  const render = () => {
    const W = Math.max(300, host.clientWidth || 600);
    const H = opts.height ?? 220;
    const m = { l: 36, r: 8, t: 14, b: 28 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const { max, step } = niceMax(Math.max(1, ...data.map((d) => d.value)));
    const band = iw / data.length;
    const bw = Math.min(24, Math.max(3, band - 2));
    const Y = (v: number) => m.t + ih - (v / max) * ih;
    let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.unit)} by period">`;
    for (let v = 0; v <= max; v += step) s += `<g class="tick"><line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end" class="tnum">${tickFmt(v)}</text></g>`;
    const every = opts.labelEvery ?? Math.ceil(data.length / Math.max(4, Math.floor(iw / 56)));
    data.forEach((d, i) => {
      const cx = m.l + band * i + band / 2, h = Y(0) - Y(d.value), x = cx - bw / 2, y = Y(d.value), r = Math.min(4, h, bw / 2);
      if (d.value > 0)
        s += `<path class="col${d.highlight ? " hl" : ""}" d="M${x},${Y(0)}V${y + r}Q${x},${y} ${x + r},${y}H${x + bw - r}Q${x + bw},${y} ${x + bw},${y + r}V${Y(0)}Z"/>`;
      s += `<rect class="hit" data-i="${i}" x="${m.l + band * i}" y="${m.t}" width="${band}" height="${ih}"/>`;
      if (i % every === 0) s += `<text x="${cx}" y="${H - 8}" text-anchor="middle" class="tnum">${esc(d.label)}</text>`;
    });
    s += `<line class="axis-line" x1="${m.l}" x2="${W - m.r}" y1="${Y(0)}" y2="${Y(0)}"/></svg>`;
    host.innerHTML = `<div class="chart">${s}</div>`;
    host.querySelectorAll<SVGRectElement>(".hit").forEach((r) => {
      const d = data[+r.dataset.i!];
      r.addEventListener("mousemove", (e) => tip(`<b>${esc(d.tipLabel ?? d.label)}</b><br>${fmtInt(d.value)} ${esc(opts.unit)}`, e));
      r.addEventListener("mouseleave", () => tip(null));
    });
  };
  render();
  new ResizeObserver(render).observe(host);
  return { table: dataTable(["Period", opts.unit], data.map((d) => [d.tipLabel ?? d.label, d.value])) };
}

// ---------- heatmap (company x year), single-hue sequential ----------
export function heatmap(rows: { id: string; name: string }[], years: number[], cells: Map<string, number>): string {
  const max = Math.max(1, ...cells.values());
  let s = `<div class="heat" style="grid-template-columns:minmax(90px,150px) repeat(${years.length},1fr)" role="table" aria-label="Number of policy versions per company and year">`;
  s += `<div></div>` + years.map((y) => `<div class="collabel tnum">’${String(y).slice(2)}</div>`).join("");
  for (const r of rows) {
    s += `<div class="rowlabel"><a href="#/s/${esc(r.id)}">${esc(r.name)}</a></div>`;
    for (const y of years) {
      const n = cells.get(`${r.id}|${y}`) ?? 0;
      const pct = n ? 18 + Math.round((n / max) * 82) : 0;
      const bg = n ? `background:color-mix(in oklab, var(--better) ${pct}%, var(--paper-2))` : "";
      s += `<div class="cell" style="${bg}" data-tip="${esc(`<b>${r.name}, ${y}</b><br>${n} new version${n === 1 ? "" : "s"}`)}" role="cell" aria-label="${esc(r.name)} ${y}: ${n}"></div>`;
    }
  }
  return s + `</div>`;
}

// ---------- horizontal bar list ----------
export function barList(items: { label: string; value: number }[], unit: string): string {
  const max = Math.max(1, ...items.map((i) => i.value));
  return `<div class="barlist">${items
    .map((i) => `<div class="barlist-row"><div class="barlist-label">${esc(i.label)}</div><div class="barlist-track"><div class="barlist-bar" style="width:${(i.value / max) * 85}%" data-tip="${esc(`<b>${i.label}</b><br>${i.value} ${unit}`)}"></div><span class="barlist-val">${fmtInt(i.value)}</span></div></div>`)
    .join("")}</div>`;
}

export { fmtMonth };
