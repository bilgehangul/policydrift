import { loadIndex } from "../data";
import { segmentedBar } from "../components/charts";
import { esc, logoTile, signedPct } from "../util";

export async function servicesView(root: HTMLElement) {
  const idx = await loadIndex();
  const sectors = [...new Set(idx.map((c) => c.sector.split(" / ")[0]))].sort();
  let sector = "All", q = "", sort = "worse";
  root.innerHTML = `<section class="hero" style="padding-bottom:8px"><div class="wrap">
      <p class="kicker">Explore</p><h1>Every service we tracked</h1>
      <p class="dek">Pick a company to see how its privacy policy and terms changed, version by version, with the reasoning behind each verdict.</p>
      <div class="toolbar">
        <input class="search" type="search" placeholder="Search services…" aria-label="Search services">
        <div class="chips" role="group" aria-label="Filter by sector">${["All", ...sectors].map((s) => `<button class="chip" aria-pressed="${s === "All"}" data-s="${esc(s)}">${esc(s)}</button>`).join("")}</div>
      </div>
      <div class="toolbar" style="margin-top:0"><span class="label">Sort by</span><div class="chips" role="group" aria-label="Sort">
        <button class="chip sort" data-k="worse" aria-pressed="true">Most worse</button><button class="chip sort" data-k="growth" aria-pressed="false">Fastest growing</button><button class="chip sort" data-k="changes" aria-pressed="false">Most changes</button><button class="chip sort" data-k="name" aria-pressed="false">A–Z</button></div></div>
      <div class="legend" style="margin-bottom:16px"><span><i class="seg-worse"></i>Worse</span><span><i class="seg-neutral"></i>Neutral</span><span><i class="seg-better"></i>Better</span></div>
    </div></section>
    <div class="wrap"><div class="cards" id="grid"></div></div>`;
  const grid = root.querySelector<HTMLDivElement>("#grid")!;
  const draw = () => {
    const g = (c: typeof idx[number]) => { const p = c.docs.find((d) => d.doc_type === "privacy"); return p && p.words_first && p.words_last ? (p.words_last - p.words_first) / p.words_first : -1; };
    // Companies with fewer than 10 rated changes sort after the rest: a share from 1–2 changes says little.
    const share = (c: typeof idx[number]) => c.n_changes ? c.impact.worse / c.n_changes - (c.n_changes < 10 ? 1 : 0) : -2;
    const list = idx.filter((c) => (sector === "All" || c.sector.startsWith(sector)) && c.name.toLowerCase().includes(q))
      .sort((a, b) => sort === "name" ? a.name.localeCompare(b.name) : sort === "growth" ? g(b) - g(a) : sort === "changes" ? b.n_changes - a.n_changes : share(b) - share(a));
    grid.innerHTML = list.length ? list.map((c) => {
      const p = c.docs.find((d) => d.doc_type === "privacy");
      const growth = p && p.words_first && p.words_last ? (p.words_last - p.words_first) / p.words_first : null;
      const versions = c.docs.reduce((a, d) => a + d.n_versions, 0);
      const flagged = c.docs.some((d) => d.coverage_flag !== "ok");
      return `<a class="svc" href="#/s/${esc(c.id)}">
        <div class="svc-top">${logoTile(c.id, c.name)}
          <div><div class="svc-name">${esc(c.name)}</div><div class="svc-sector">${esc(c.sector)}</div></div></div>
        <div class="svc-meta"><span>${versions} versions<br>${c.n_changes} changes rated</span>${growth !== null ? `<span style="text-align:right"><span class="svc-growth">${signedPct(growth)}</span><br>privacy policy length</span>` : ""}</div>
        ${segmentedBar(c.impact, { tall: false, label: `${c.name} changes` })}
        ${flagged ? `<div class="svc-flag">Partial archive coverage</div>` : ""}
      </a>`;
    }).join("") : `<div class="empty">No services match.</div>`;
  };
  root.querySelector<HTMLInputElement>(".search")!.addEventListener("input", (e) => { q = (e.target as HTMLInputElement).value.toLowerCase().trim(); draw(); });
  root.querySelectorAll<HTMLButtonElement>(".chip.sort").forEach((b) => b.addEventListener("click", () => {
    sort = b.dataset.k!;
    root.querySelectorAll(".chip.sort").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    draw();
  }));
  root.querySelectorAll<HTMLButtonElement>(".chip[data-s]").forEach((b) => b.addEventListener("click", () => {
    sector = b.dataset.s!;
    root.querySelectorAll(".chip[data-s]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    draw();
  }));
  draw();
}
