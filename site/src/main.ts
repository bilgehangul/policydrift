import "./styles.css";
import { loadSummary } from "./data";
import { homeView } from "./views/home";
import { servicesView } from "./views/services";
import { companyView } from "./views/company";
import { methodologyView } from "./views/methodology";
import { aboutView } from "./views/about";
import { communityView, requestsView } from "./views/community";
import { tip } from "./components/charts";

const app = document.getElementById("app")!;

function setTheme(t: "light" | "dark" | null) {
  if (t) { document.documentElement.dataset.theme = t; localStorage.setItem("pd-theme", t); }
}
setTheme((localStorage.getItem("pd-theme") as "light" | "dark") || null);
document.getElementById("theme-toggle")!.addEventListener("click", () => {
  const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  setTheme(cur === "dark" ? "light" : "dark");
});

document.getElementById("dl-date")!.textContent = new Date().toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
loadSummary().then((s) => {
  document.getElementById("dl-left")!.textContent = `Vol. I · ${s.scope === "pilot" ? "Pilot edition" : "Full edition"} · ${s.totals.companies} companies tracked`;
  if (s.sample) document.getElementById("sample-banner")!.hidden = false;
  const note = document.getElementById("scope-note");
  if (note) note.textContent = s.scope === "pilot" ? "Pilot study · results are preliminary." : "";
}).catch(() => {});

async function route() {
  tip(null);
  const raw = location.hash.replace(/^#/, "") || "/";
  const [path, query] = raw.split("?");
  const params = new URLSearchParams(query);
  const parts = path.split("/").filter(Boolean).map(decodeURIComponent);
  document.querySelectorAll(".nav a").forEach((a) => {
    const target = a.getAttribute("href")!.replace("#", "");
    const active = target === "/" ? parts.length === 0 : path.startsWith(target) || (target === "/services" && parts[0] === "s") || (target === "/about" && parts[0] === "methodology");
    if (active) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  app.innerHTML = `<div class="wrap empty">Loading…</div>`;
  try {
    if (!parts.length) { document.title = "Policy Drift: how privacy policies change"; await homeView(app); }
    else if (parts[0] === "services") { document.title = "Services · Policy Drift"; await servicesView(app); }
    else if (parts[0] === "s" && parts[1]) {
      await companyView(app, parts[1], params, parts[2] === "change" ? parts[3] : undefined);
      document.title = `${app.querySelector("h1")?.textContent ?? parts[1]} · Policy Drift`;
    }
    else if (parts[0] === "methodology" || (parts[0] === "about" && parts[1] === "how-it-works")) { document.title = "How it works · Policy Drift"; await methodologyView(app); }
    else if (parts[0] === "about") { document.title = "About · Policy Drift"; await aboutView(app); }
    else if (parts[0] === "community" && parts[1] === "requests") { document.title = "Request backlog · Policy Drift"; await requestsView(app); }
    else if (parts[0] === "community") { document.title = "Community · Policy Drift"; await communityView(app); }
    else app.innerHTML = `<div class="wrap empty">Page not found. <a href="#/">Go home</a></div>`;
  } catch (e) {
    console.error(e);
    app.innerHTML = `<div class="wrap empty">Couldn’t load this page. <a href="#/">Go home</a></div>`;
  }
  if (!(parts[0] === "s" && parts[2] === "change")) window.scrollTo(0, 0);
}

let lastPath = "";
window.addEventListener("hashchange", () => {
  // Re-render only when the path changes; query-only changes are handled in-view via replaceState.
  const p = location.hash.split("?")[0];
  if (p !== lastPath) { lastPath = p; route(); }
});
lastPath = location.hash.split("?")[0];
route();
