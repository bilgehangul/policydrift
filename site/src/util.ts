export const esc = (s: unknown): string =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

export const fmtInt = (n: number): string => Math.round(n).toLocaleString("en-US");
export const fmtPct = (x: number, digits = 0): string => `${(x * 100).toFixed(digits)}%`;
export const signedPct = (x: number): string => `${x >= 0 ? "+" : "−"}${Math.abs(Math.round(x * 100))}%`;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const fmtMonth = (iso: string): string => { const [y, m] = iso.split("-"); return `${MONTHS[+m - 1]} ${y}`; };
export const fmtDate = (iso: string): string => { const [y, m, d] = iso.split("-"); return `${MONTHS[+m - 1]} ${+d}, ${y}`; };
export const fmtMinutes = (m: number): string => (m >= 600 ? `${Math.round(m / 60)} hrs` : m >= 60 ? `${(m / 60).toFixed(1)} hrs` : `${Math.round(m)} min`);

export const DOC_LABEL = { privacy: "Privacy Policy", terms: "Terms of Service" } as const;
export const IMPACT_LABEL = { worse: "Worse for users", neutral: "Neutral", better: "Better for users", mixed: "Mixed" } as const;

export function el<K extends keyof HTMLElementTagNameMap>(tag: K, attrs: Record<string, string> = {}, html = ""): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (html) e.innerHTML = html;
  return e;
}

export function coverageText(flag: string): string | null {
  if (!flag || flag === "ok") return null;
  if (flag === "no_archive_data") return "The Internet Archive has no usable copies of this document, so its history can't be reconstructed.";
  const parts = flag.split(",").map((f) => {
    if (f.startsWith("starts_")) return `archive coverage begins in ${f.slice(7)}`;
    if (f.startsWith("ends_")) return `archive coverage stops in ${fmtMonth(f.slice(5) + "-01")} (the site likely blocks the archive)`;
    if (f === "thin") return "few archived copies exist";
    return f;
  });
  return `Partial history: ${parts.join("; ")}. Changes outside that window are not visible here.`;
}

import LOGOS from "./logos.json";
/** Logo tile (self-hosted Simple Icons SVG) or a monogram fallback. */
export function logoTile(id: string, name: string, size = 46): string {
  const has = (LOGOS as Record<string, unknown>)[id];
  const inner = has ? `<img src="${import.meta.env.BASE_URL}logos/${id}.svg" alt="" loading="lazy" width="${size}" height="${size}">` : esc(monogram(name));
  return `<div class="monogram" style="width:${size}px;height:${size}px;font-size:${Math.round(size * 0.46)}px" aria-hidden="true">${inner}</div>`;
}

export function monogram(name: string): string {
  const w = name.replace(/\(.*?\)/g, "").trim().split(/[\s/]+/);
  return (w[0][0] + (w[1]?.[0] ?? "")).toUpperCase();
}
