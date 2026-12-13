import type { CompanyDetail, CompanyIndexEntry, Highlight, Summary } from "./types";

const cache = new Map<string, Promise<unknown>>();
function getJSON<T>(path: string): Promise<T> {
  if (!cache.has(path)) {
    cache.set(path, fetch(`${import.meta.env.BASE_URL}data/${path}`).then((r) => {
      if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
      return r.json();
    }));
  }
  return cache.get(path) as Promise<T>;
}

export const loadSummary = () => getJSON<Summary>("summary.json");
export const loadIndex = () => getJSON<CompanyIndexEntry[]>("companies.json");
export const loadCompany = (id: string) => getJSON<CompanyDetail>(`companies/${encodeURIComponent(id)}.json`);
export const loadMethodology = () =>
  fetch(`${import.meta.env.BASE_URL}data/methodology.md`)
    .then((r) => (r.ok && !(r.headers.get("content-type") || "").includes("html") ? r.text() : ""))
    .then((t) => (/^\s*<!doctype/i.test(t) ? "" : t)).catch(() => "");
export const loadHighlights = () => getJSON<Highlight[]>("highlights.json").catch(() => [] as Highlight[]);
