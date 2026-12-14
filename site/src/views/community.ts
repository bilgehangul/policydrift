import { loadIndex } from "../data";
import { GISCUS, REPO_URL } from "../site-config";
import { esc } from "../util";

type Req = { name: string; count: number };
type Board = { items: Req[]; total: number; min_public?: number };
type Service = { name: string; slug: string; domain: string; sector: string; tracked: string | null };
const slugOf = (s: string) => s.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "");

async function fetchRequests(full = false): Promise<Board | null> {
  try {
    const r = await fetch(`/api/requests${full ? "?full=1" : ""}`);
    if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) return null;
    return await r.json();
  } catch { return null; }
}

let catalogP: Promise<Service[]> | null = null;
const loadCatalog = (): Promise<Service[]> => (catalogP ??= fetch("/data/catalog.json").then((r) => (r.ok ? (r.json() as Promise<Service[]>) : [])).catch(() => []));

/** Who is tracked, by slug: company ids and names from the index plus catalog entries matched by domain. */
async function trackedLookup(): Promise<Map<string, string>> {
  const [idx, cat] = await Promise.all([loadIndex().catch(() => []), loadCatalog()]);
  const m = new Map<string, string>();
  for (const c of idx) { m.set(slugOf(c.name), c.id); m.set(slugOf(c.id), c.id); }
  for (const c of cat) if (c.tracked) m.set(c.slug, c.tracked);
  return m;
}

function rowsHTML(items: Req[], tracked: Map<string, string>, start = 0): string {
  const max = Math.max(1, ...items.map((i) => i.count));
  return items.map((i, k) => {
    const id = tracked.get(slugOf(i.name));
    return `<li data-slug="${slugOf(i.name)}"><span class="req-name"><span class="req-rank tnum">${start + k + 1}.</span> ${id ? `<a href="#/s/${esc(id)}">${esc(i.name)}</a> <span class="req-tag">tracked</span>` : esc(i.name)}</span>
      <span class="req-bar"><i style="width:${Math.max(4, (i.count / max) * 100)}%"></i></span>
      <span class="req-n tnum">${i.count}</span>
      ${id ? "<span></span>" : `<button class="chip req-plus" data-name="${esc(i.name)}" aria-label="Me too: ${esc(i.name)}">+1</button>`}</li>`;
  }).join("");
}

async function sendRequest(payload: Record<string, string>, tracked: Map<string, string>): Promise<string> {
  const id = tracked.get(slugOf(payload.name));
  if (id) return `${esc(payload.name)} is already tracked. <a href="#/s/${esc(id)}">See its changes</a>.`;
  try {
    const r = await fetch("/api/requests", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) return esc(j.error || "Couldn’t send that. Try again later.");
    return j.counted ? `Thanks! ${esc(j.name)} now has ${j.count} request${j.count === 1 ? "" : "s"}.` : `You already asked for ${esc(j.name)}; it has ${j.count} request${j.count === 1 ? "" : "s"}.`;
  } catch { return "Couldn’t send that. Try again later."; }
}

/** Search-as-you-type over the catalog. Picking a listed service fills the name; anything else needs a link. */
function wireCombobox(form: HTMLFormElement, cat: Service[], tracked: Map<string, string>) {
  const input = form.querySelector<HTMLInputElement>("input[name=name]")!;
  const list = form.querySelector<HTMLUListElement>(".combo-list")!;
  const urlLabel = form.querySelector<HTMLElement>(".url-label")!;
  const urlInput = form.querySelector<HTMLInputElement>("input[name=url]")!;
  let opts: Service[] = [], active = -1;
  const known = () => cat.find((c) => c.slug === slugOf(input.value));
  const syncUrl = () => {
    const custom = !!input.value.trim() && !known();
    urlLabel.textContent = custom ? "Link to its website or privacy policy (needed: it isn’t in our list)" : "Link to its policy (optional)";
    urlInput.required = custom;
  };
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); active = -1; };
  const render = () => {
    const q = slugOf(input.value);
    if (!q) { close(); return; }
    const score = (c: Service) => (c.slug.startsWith(q) ? 0 : slugOf(c.domain).startsWith(q) ? 1 : 2);
    opts = cat.filter((c) => c.slug.includes(q) || slugOf(c.domain).includes(q)).sort((a, b) => score(a) - score(b) || a.name.localeCompare(b.name)).slice(0, 8);
    list.innerHTML = opts.map((c, k) => `<li role="option" id="opt-${k}" data-k="${k}" aria-selected="${k === active}">
        <span>${esc(c.name)}</span><small>${esc(c.sector)}${tracked.get(c.slug) ? " · already tracked" : ""}</small></li>`).join("")
      + (known() ? "" : `<li class="combo-new" role="option" data-k="-2">Not listed? Suggest “${esc(input.value.trim())}” with a link below</li>`);
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };
  const pick = (k: number) => {
    if (k >= 0 && opts[k]) input.value = opts[k].name;
    close(); syncUrl();
    (k === -2 ? urlInput : input).focus();
  };
  input.addEventListener("input", () => { active = -1; render(); syncUrl(); });
  input.addEventListener("keydown", (e) => {
    if (list.hidden) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      active = Math.max(0, Math.min(opts.length - 1, active + (e.key === "ArrowDown" ? 1 : -1)));
      list.querySelectorAll("li").forEach((li) => li.setAttribute("aria-selected", String(li.dataset.k === String(active))));
      input.setAttribute("aria-activedescendant", `opt-${active}`);
    } else if (e.key === "Enter" && active >= 0) { e.preventDefault(); pick(active); }
    else if (e.key === "Escape") close();
  });
  list.addEventListener("mousedown", (e) => {
    const li = (e.target as HTMLElement).closest<HTMLLIElement>("li");
    if (li) { e.preventDefault(); pick(Number(li.dataset.k)); }
  });
  input.addEventListener("blur", () => setTimeout(close, 100));
}

function wirePlusOne(box: HTMLElement, msg: HTMLElement, tracked: Map<string, string>, refresh: () => void) {
  box.addEventListener("click", async (e) => {
    const b = (e.target as HTMLElement).closest<HTMLButtonElement>(".req-plus");
    if (!b) return;
    b.disabled = true;
    msg.innerHTML = await sendRequest({ name: b.dataset.name! }, tracked);
    refresh();
  });
}

function mountGiscus(box: HTMLElement) {
  const theme = document.documentElement.dataset.theme === "dark" || (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches) ? "dark" : "light";
  const s = document.createElement("script");
  s.src = "https://giscus.app/client.js";
  s.async = true;
  s.crossOrigin = "anonymous";
  const attrs: Record<string, string> = {
    "data-repo": GISCUS.repo, "data-repo-id": GISCUS.repoId, "data-category": GISCUS.category, "data-category-id": GISCUS.categoryId,
    "data-mapping": "specific", "data-term": "Policy Drift community", "data-strict": "1", "data-reactions-enabled": "1",
    "data-emit-metadata": "0", "data-input-position": "top", "data-theme": theme, "data-lang": "en", "data-loading": "lazy",
  };
  for (const [k, v] of Object.entries(attrs)) s.setAttribute(k, v);
  box.innerHTML = "";
  box.appendChild(s);
}

export async function communityView(root: HTMLElement) {
  const [tracked, cat] = await Promise.all([trackedLookup(), loadCatalog()]);
  const forumReady = !!GISCUS.categoryId;

  root.innerHTML = `
  <section class="hero"><div class="wrap">
    <p class="kicker">Community</p>
    <h1>Your turn to read the fine print.</h1>
    <p class="dek">Tell us which companies to put under the microscope next, argue with a verdict, or start a conversation.
      New services are added every day, most-requested first.</p>
  </div></section>

  <section class="section"><div class="wrap grid-2">
    <div>
      <p class="kicker">Request a company</p><h2>Who should we track next?</h2>
      <p class="section-sub">Start typing to pick from ${cat.length || "hundreds of"} known services. Not listed? Add a link and we’ll find it. Requests are anonymous.</p>
      <form class="req-form" novalidate autocomplete="off">
        <label><span class="label">Company or app</span>
          <div class="combo">
            <input class="search" name="name" required maxlength="49" placeholder="e.g. Spotify" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="combo-list">
            <ul class="combo-list" id="combo-list" role="listbox" hidden></ul>
          </div></label>
        <label><span class="label url-label">Link to its policy (optional)</span>
          <input class="search" name="url" type="url" maxlength="300" placeholder="https://"></label>
        <label><span class="label">Why? (optional, only the maintainer sees this)</span>
          <textarea class="search" name="note" rows="3" maxlength="500"></textarea></label>
        <div><button class="btn primary" type="submit">Send request</button></div>
        <p class="req-msg" aria-live="polite"></p>
      </form>
    </div>
    <div>
      <p class="kicker">The board</p><h2>Top 10 requests</h2>
      <p class="section-sub">Agree with someone? Press +1.</p>
      <div id="req-board"><p class="empty" style="text-align:left">Loading…</p></div>
    </div>
  </div></section>

  <section class="section"><div class="wrap">
    <div class="cta-strip">
      <div><p class="kicker">Be the second opinion</p><h2>Do you agree with the AI?</h2>
        <p class="section-sub" style="margin-bottom:0">Every rated change has three buttons: worse, neutral, better. Your vote shows where readers and the model disagree, and those are the changes we re-check first.</p></div>
      <a class="btn primary" href="#/services">Start voting</a>
    </div>
  </div></section>

  <section class="section"><div class="wrap">
    <div class="section-head"><h2>Discussion</h2><a class="small" href="${REPO_URL}${forumReady ? "/discussions" : "/issues"}" target="_blank" rel="noopener">Open on GitHub →</a></div>
    <p class="section-sub">Questions, corrections, research ideas, collaboration. The forum runs on GitHub Discussions; posting needs a free GitHub account.</p>
    <div id="forum">${forumReady
      ? `<div class="forum-gate"><p>The discussion is hosted by GitHub and loads from giscus.app. Nothing loads until you choose to.</p><button class="btn" id="load-forum">Load the discussion</button></div>`
      : `<div class="forum-gate"><p>The forum is opening soon. Meanwhile, questions and suggestions are welcome on GitHub.</p><a class="btn" href="${REPO_URL}/issues" target="_blank" rel="noopener">Post on GitHub</a></div>`}</div>
  </div></section>`;

  const boardBox = root.querySelector<HTMLElement>("#req-board")!;
  const msg = root.querySelector<HTMLElement>(".req-msg")!;
  const form = root.querySelector<HTMLFormElement>(".req-form")!;
  let apiOk = true;
  const refresh = async () => {
    const data = await fetchRequests();
    apiOk = !!data;
    if (!data) { boardBox.innerHTML = `<p class="empty" style="text-align:left">The request board is live on the published site.</p>`; return; }
    boardBox.innerHTML = data.items.length
      ? `<ol class="req-board">${rowsHTML(data.items, tracked)}</ol>
         <p class="req-more"><a href="#/community/requests">See the full backlog${data.total > data.items.length ? ` (${data.total.toLocaleString()} services)` : ""} →</a></p>`
      : `<p class="empty" style="padding:18px 0;text-align:left">No requests yet. Be the first.</p>`;
  };
  wireCombobox(form, cat, tracked);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    const name = String(fd.get("name") || "").trim();
    const url = String(fd.get("url") || "").trim();
    if (!name) { msg.textContent = "Type a company or app name."; return; }
    if (!cat.some((c) => c.slug === slugOf(name)) && !/^https?:\/\/\S+\.\S+/.test(url)) {
      msg.textContent = "That one isn’t in our list yet. Add a link to its website or privacy policy (starting with https://).";
      form.querySelector<HTMLInputElement>("input[name=url]")!.focus();
      return;
    }
    if (!apiOk) { msg.textContent = "Requests open on the published site."; return; }
    msg.innerHTML = await sendRequest({ name, url, note: String(fd.get("note") || "") }, tracked);
    form.reset();
    refresh();
  });
  wirePlusOne(boardBox, msg, tracked, refresh);
  root.querySelector("#load-forum")?.addEventListener("click", () => mountGiscus(root.querySelector("#forum")!));
  refresh();
}

/** The whole backlog: every requested service, searchable, with +1. */
export async function requestsView(root: HTMLElement) {
  const tracked = await trackedLookup();
  root.innerHTML = `
  <section class="hero"><div class="wrap">
    <p class="kicker"><a href="#/community">Community</a> / Backlog</p>
    <h1>Everything readers asked for.</h1>
    <p class="dek">Every requested service, most-wanted first. A few new ones are analyzed each day; +1 the ones you want sooner.</p>
  </div></section>
  <section class="section"><div class="wrap">
    <div class="toolbar"><input class="search" id="bl-q" type="search" placeholder="Search the backlog" aria-label="Search the backlog">
      <a class="btn" href="#/community">Request a service</a></div>
    <p class="req-msg" aria-live="polite"></p>
    <div id="bl"><p class="empty" style="text-align:left">Loading…</p></div>
  </div></section>`;
  const box = root.querySelector<HTMLElement>("#bl")!;
  const q = root.querySelector<HTMLInputElement>("#bl-q")!;
  const msg = root.querySelector<HTMLElement>(".req-msg")!;
  let items: Req[] = [];
  const draw = () => {
    const f = slugOf(q.value);
    const shown = items.map((it, k) => ({ it, k })).filter(({ it }) => !f || slugOf(it.name).includes(f));
    const waiting = items.filter((i) => !tracked.get(slugOf(i.name))).length;
    box.innerHTML = !items.length ? `<p class="empty" style="text-align:left">No requests yet. <a href="#/community">Be the first.</a></p>`
      : `<p class="small" style="color:var(--ink-3)">${items.length.toLocaleString()} services requested · ${waiting.toLocaleString()} waiting for analysis</p>
         <ol class="req-board backlog">${shown.map(({ it, k }) => rowsHTML([it], tracked, k).replace(/<span class="req-bar"><i style="width:[^"]*"><\/i><\/span>/, `<span class="req-bar"><i style="width:${Math.max(4, (it.count / Math.max(1, items[0].count)) * 100)}%"></i></span>`)).join("")}</ol>
         ${shown.length ? "" : `<p class="empty" style="text-align:left">No match. <a href="#/community">Request it.</a></p>`}`;
  };
  const refresh = async () => {
    const data = await fetchRequests(true);
    if (!data) { box.innerHTML = `<p class="empty" style="text-align:left">The backlog is live on the published site.</p>`; return; }
    items = data.items;
    draw();
  };
  q.addEventListener("input", draw);
  wirePlusOne(box, msg, tracked, refresh);
  refresh();
}
