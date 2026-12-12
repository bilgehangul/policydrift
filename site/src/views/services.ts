import { loadIndex } from "../data";
import { segmentedBar } from "../components/charts";
import { esc, monogram, signedPct } from "../util";

export async function servicesView(root: HTMLElement) {
  const idx = await loadIndex();
  const sectors = [...new Set(idx.map((c) => c.sector.split(" / ")[0]))].sort();
  let sector = "All", q = "";
  root.innerHTML = `<section class="hero" style="padding-bottom:8px"><div class="wrap">
      <p class="kicker">Explore</p><h1>Every service we tracked</h1>
      <p class="dek">Pick a company to see how its privacy policy and terms changed, version by version, with the reasoning behind each verdict.</p>
      <div class="toolbar">
        <input class="search" type="search" placeholder="Search services…" aria-label="Search services">
        <div class="chips" role="group" aria-label="Filter by sector">${["All", ...sectors].map((s) => `<button class="chip" aria-pressed="${s === "All"}" data-s="${esc(s)}">${esc(s)}</button>`).join("")}</div>
      </div>
      <div class="legend" style="margin-bottom:16px"><span><i class="seg-worse"></i>Worse</span><span><i class="seg-neutral"></i>Neutral</span><span><i class="seg-better"></i>Better</span></div>
    </div></section>
    <div class="wrap"><div class="cards" id="grid"></div></div>`;
  const grid = root.querySelector<HTMLDivElement>("#grid")!;
  const draw = () => {
    const list = idx.filter((c) => (sector === "All" || c.sector.startsWith(sector)) && c.name.toLowerCase().includes(q));
    grid.innerHTML = list.length ? list.map((c) => {
      const p = c.docs.find((d) => d.doc_type === "privacy");
      const growth = p && p.words_first && p.words_last ? (p.words_last - p.words_first) / p.words_first : null;
      const versions = c.docs.reduce((a, d) => a + d.n_versions, 0);
      const flagged = c.docs.some((d) => d.coverage_flag !== "ok");
      return `<a class="svc" href="#/s/${esc(c.id)}">
        <div class="svc-top"><div class="monogram" aria-hidden="true">${esc(monogram(c.name))}</div>
          <div><div class="svc-name">${esc(c.name)}</div><div class="svc-sector">${esc(c.sector)}</div></div></div>
        <div class="svc-meta"><span>${versions} versions · ${c.n_changes} changes</span>${growth !== null ? `<span title="Privacy policy length, first to latest version">${signedPct(growth)} length</span>` : ""}</div>
        ${segmentedBar(c.impact, { tall: false, label: `${c.name} changes` })}
        ${flagged ? `<div class="svc-flag">Partial archive coverage</div>` : ""}
      </a>`;
    }).join("") : `<div class="empty">No services match.</div>`;
  };
  root.querySelector<HTMLInputElement>(".search")!.addEventListener("input", (e) => { q = (e.target as HTMLInputElement).value.toLowerCase().trim(); draw(); });
  root.querySelectorAll<HTMLButtonElement>(".chip").forEach((b) => b.addEventListener("click", () => {
    sector = b.dataset.s!;
    root.querySelectorAll(".chip").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    draw();
  }));
  draw();
}
