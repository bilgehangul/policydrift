import { loadIndex } from "../data";
import { GISCUS, REPO_URL } from "../site-config";
import { esc } from "../util";

type Req = { name: string; count: number };
const slugOf = (s: string) => s.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "");

type Board = { items: Req[]; total: number; min_public?: number };
async function fetchRequests(): Promise<Board | null> {
  try {
    const r = await fetch("/api/requests");
    if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) return null;
    return await r.json();
  } catch { return null; }
}

function boardHTML(b: Board, tracked: Set<string>): string {
  const items = b.items, need = b.min_public ?? 2;
  const waiting = Math.max(0, (b.total || 0) - items.length);
  const waitNote = waiting
    ? `<p class="req-wait">${waiting.toLocaleString()} more request${waiting === 1 ? " is" : "s are"} waiting for a second reader. To keep spam off this page, a name appears once ${need} different people ask for it. Every request is read and queued for analysis, shown or not.</p>`
    : "";
  if (!items.length) return `<p class="empty" style="padding:18px 0;text-align:left">No names on the board yet. A name appears here once ${need} different readers ask for it.</p>${waitNote}`;
  const max = Math.max(...items.map((i) => i.count));
  return `<ol class="req-board">${items.map((i) => {
    const on = tracked.has(slugOf(i.name));
    return `<li><span class="req-name">${esc(i.name)}${on ? ` <span class="req-tag">tracked</span>` : ""}</span>
      <span class="req-bar"><i style="width:${Math.max(4, (i.count / max) * 100)}%"></i></span>
      <span class="req-n tnum">${i.count}</span>
      ${on ? "" : `<button class="chip req-plus" data-name="${esc(i.name)}" aria-label="Me too: ${esc(i.name)}">+1</button>`}</li>`;
  }).join("")}</ol>${waitNote}`;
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
  const idx = await loadIndex().catch(() => []);
  const tracked = new Set(idx.flatMap((c) => [slugOf(c.name), slugOf(c.id)]));
  const forumReady = !!GISCUS.categoryId;

  root.innerHTML = `
  <section class="hero"><div class="wrap">
    <p class="kicker">Community</p>
    <h1>Your turn to read the fine print.</h1>
    <p class="dek">Tell us which companies to put under the microscope next, argue with a verdict, or start a conversation.
      The most-requested services go into the next round of analysis.</p>
  </div></section>

  <section class="section"><div class="wrap grid-2">
    <div>
      <p class="kicker">Request a company</p><h2>Who should we track next?</h2>
      <p class="section-sub">Name a service whose privacy policy or terms you want to see over time. Requests are anonymous.</p>
      <form class="req-form" novalidate>
        <label><span class="label">Company or app</span>
          <input class="search" name="name" required maxlength="49" autocomplete="off" placeholder="e.g. TikTok"></label>
        <label><span class="label">Link to its policy (optional)</span>
          <input class="search" name="url" type="url" maxlength="300" placeholder="https://"></label>
        <label><span class="label">Why? (optional, only the maintainer sees this)</span>
          <textarea class="search" name="note" rows="3" maxlength="500"></textarea></label>
        <div><button class="btn primary" type="submit">Send request</button></div>
        <p class="req-msg" aria-live="polite"></p>
      </form>
    </div>
    <div>
      <p class="kicker">The board</p><h2>Most requested</h2>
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
  let apiOk = true;
  const refresh = async () => {
    const data = await fetchRequests();
    apiOk = !!data;
    boardBox.innerHTML = data ? boardHTML(data, tracked)
      : `<p class="empty" style="text-align:left">The request board is live on the published site.</p>`;
  };
  const send = async (payload: Record<string, string>): Promise<string> => {
    if (!apiOk) return "Requests open on the published site.";
    if (tracked.has(slugOf(payload.name))) return `${payload.name} is already tracked. <a href="#/services">Find it here</a>.`;
    try {
      const r = await fetch("/api/requests", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) return esc(j.error || "Couldn’t send that. Try again later.");
      const shown = j.count >= (j.min_public ?? 2);
      const tail = shown ? "" : " It’s queued for analysis, and it will appear on the board once another reader asks for it too.";
      return (j.counted ? `Thanks! ${esc(j.name)} now has ${j.count} request${j.count === 1 ? "" : "s"}.` : `You already asked for ${esc(j.name)}; it has ${j.count} request${j.count === 1 ? "" : "s"}.`) + tail;
    } catch { return "Couldn’t send that. Try again later."; }
  };

  root.querySelector<HTMLFormElement>(".req-form")!.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target as HTMLFormElement;
    const fd = new FormData(f);
    const name = String(fd.get("name") || "").trim();
    if (!name) { msg.textContent = "Type a company or app name."; return; }
    msg.innerHTML = await send({ name, url: String(fd.get("url") || ""), note: String(fd.get("note") || "") });
    f.reset();
    refresh();
  });
  boardBox.addEventListener("click", async (e) => {
    const b = (e.target as HTMLElement).closest<HTMLButtonElement>(".req-plus");
    if (!b) return;
    b.disabled = true;
    msg.innerHTML = await send({ name: b.dataset.name! });
    refresh();
  });
  root.querySelector("#load-forum")?.addEventListener("click", () => mountGiscus(root.querySelector("#forum")!));
  refresh();
}
