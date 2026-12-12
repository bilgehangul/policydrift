import { esc } from "../util";

/** Word-level LCS diff of two short quotes -> HTML with <del>/<ins>. Quotes are <= ~40 words. */
export function diffQuotes(oldText: string | null, newText: string | null): { old: string; new: string } {
  if (!oldText || !newText) {
    return {
      old: oldText ? `<del>${esc(oldText)}</del>` : `<span class="none">Not in the previous version</span>`,
      new: newText ? `<ins>${esc(newText)}</ins>` : `<span class="none">Removed in this version</span>`,
    };
  }
  const tok = (s: string) => s.split(/(\s+|[.,;:!?)(])/).filter(Boolean);
  const a = tok(oldText), b = tok(newText);
  const n = a.length, m = b.length;
  const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
    L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  let i = 0, j = 0, o = "", nw = "";
  const push = (arr: "o" | "n", tag: string | null, s: string) => {
    const t = tag && s.trim() ? `<${tag}>${esc(s)}</${tag}>` : esc(s);
    if (arr === "o") o += t; else nw += t;
  };
  while (i < n && j < m) {
    if (a[i] === b[j]) { push("o", null, a[i]); push("n", null, b[j]); i++; j++; }
    else if (L[i + 1][j] >= L[i][j + 1]) push("o", "del", a[i++]);
    else push("n", "ins", b[j++]);
  }
  while (i < n) push("o", "del", a[i++]);
  while (j < m) push("n", "ins", b[j++]);
  // merge adjacent tags for cleaner highlighting
  const merge = (s: string, t: string) => s.replace(new RegExp(`</${t}>(\\s*)<${t}>`, "g"), "$1");
  return { old: merge(o, "del"), new: merge(nw, "ins") };
}
