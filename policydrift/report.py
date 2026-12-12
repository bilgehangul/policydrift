"""Checkpoint 2 report: per-document version timelines, exclusions, extraction samples, readable diffs."""
from __future__ import annotations

import json
import random
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from .config import settings
from .diffing import compare_sentences
from .textutils import split_sentences, words


def _words_diff_md(a: str, b: str) -> tuple[str, str]:
    wa, wb = a.split(), b.split()
    sm = SequenceMatcher(None, wa, wb, autojunk=False)
    o, n = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            o += wa[i1:i2]; n += wb[j1:j2]
        else:
            if i2 > i1: o.append("~~" + " ".join(wa[i1:i2]) + "~~")
            if j2 > j1: n.append("**" + " ".join(wb[j1:j2]) + "**")
    return " ".join(o), " ".join(n)


def diff_markdown(old: str, new: str, max_ops: int = 12) -> str:
    so, sn = split_sentences(old), split_sentences(new)
    st = compare_sentences(so, sn)
    out = [f"_{st.sentences_added} added · {st.sentences_removed} removed · {st.sentences_modified} modified · "
           f"{st.pct_changed:.1%} of words changed_\n"]
    for tag, oi, ni in st.ops[:max_ops]:
        if tag == "added":
            out += [f"- ➕ **{sn[j]}**" for j in ni]
        elif tag == "removed":
            out += [f"- ➖ ~~{so[i]}~~" for i in oi]
        else:
            a, b = _words_diff_md(so[oi[0]], sn[ni[0]])
            out += [f"- ✏️ {a}", f"  → {b}"]
    if len(st.ops) > max_ops:
        out.append(f"- … {len(st.ops) - max_ops} more change groups")
    return "\n".join(out)


def _ts(ts: str) -> str:
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"


def build(doc_ids: list[str], out: Path, seed: int = 1) -> None:
    rng = random.Random(seed)
    vdf = pd.read_csv(settings.results_dir / "versions_basic.csv", dtype={"first_seen": str, "last_seen": str})
    xdf = pd.read_csv(settings.results_dir / "excluded_snapshots.csv", dtype={"timestamp": str})
    sdf = pd.read_csv(settings.results_dir / "noise_sensitivity.csv")
    lines = ["# Checkpoint 2: pilot extraction & versioning report\n"]

    lines.append("## Summary\n")
    lines.append("| Document | Snapshots | Excluded | Versions | Reverts | Noise-merged | Words first → last |")
    lines.append("|---|---|---|---|---|---|---|")
    for d in doc_ids:
        meta = json.loads((settings.text_dir / d / "meta.json").read_text(encoding="utf-8"))
        v = vdf[vdf.doc_id == d]
        x = xdf[xdf.doc_id == d] if len(xdf) else xdf
        wf = f"{v.n_words.iloc[0]:,} → {v.n_words.iloc[-1]:,}" if len(v) else "—"
        lines.append(f"| {d} | {len(meta)} | {len(x)} | {len(v)} | {int(v.reverts_to.notna().sum())} | "
                     f"{int(v.n_noise_merged.sum())} | {wf} |")

    lines.append("\n## Noise-threshold sensitivity (number of versions)\n")
    piv = sdf[sdf.doc_id.isin(doc_ids)].pivot(index="doc_id", columns="noise_threshold", values="n_versions")
    lines.append("| Document | " + " | ".join(f"{c:.2%}" for c in piv.columns) + " |")
    lines.append("|---|" + "---|" * len(piv.columns))
    for d, row in piv.iterrows():
        lines.append(f"| {d} | " + " | ".join(str(int(x)) for x in row) + " |")

    lines.append("\n## Exclusions by reason\n")
    if len(xdf):
        xr = xdf[xdf.doc_id.isin(doc_ids)].copy()
        xr["reason"] = xr.reason.str.replace(r"\(.*", "", regex=True)
        tab = xr.groupby(["doc_id", "reason"]).size().unstack(fill_value=0)
        lines.append("| Document | " + " | ".join(tab.columns) + " |")
        lines.append("|---|" + "---|" * len(tab.columns))
        for d, row in tab.iterrows():
            lines.append(f"| {d} | " + " | ".join(str(int(x)) for x in row) + " |")

    lines.append("\n## Version timelines\n")
    for d in doc_ids:
        v = vdf[vdf.doc_id == d]
        lines.append(f"### {d}\n")
        lines.append("| # | First seen | Last seen | Words | Snapshots | Doc says updated | Note |")
        lines.append("|---|---|---|---|---|---|---|")
        for _, r in v.iterrows():
            note = f"reverts to v{int(r.reverts_to)}" if pd.notna(r.reverts_to) else ""
            if str(r.get("same_stated_date", "")) == "True":
                note = (note + "; " if note else "") + "same stated date as previous: silent edit or page-format change"
            lines.append(f"| {r.version_idx} | {_ts(r.first_seen)} | {_ts(r.last_seen)} | {r.n_words:,} | {r.n_snapshots} | "
                         f"{r.last_updated if isinstance(r.last_updated, str) else ''} | {note} |")
        lines.append("")

    lines.append("## Extraction spot-checks (archived page → extracted text)\n")
    picks = rng.sample(doc_ids, k=min(3, len(doc_ids)))
    for d in picks:
        v = vdf[vdf.doc_id == d]
        if not len(v):
            continue
        r = v.iloc[rng.randrange(len(v))]
        txt = (settings.text_dir / d / f"{r.first_seen}.txt").read_text(encoding="utf-8")
        orig = json.loads((settings.text_dir / d / "meta.json").read_text(encoding="utf-8"))
        url = next(m["url"] for m in orig if m["timestamp"] == r.first_seen)
        lines.append(f"### {d} — {_ts(r.first_seen)}\n")
        lines.append(f"Archived page: https://web.archive.org/web/{r.first_seen}/{url}\n")
        lines.append("**First 900 characters:**\n\n```text\n" + txt[:900] + "\n```\n")
        lines.append("**Last 500 characters:**\n\n```text\n" + txt[-500:] + "\n```\n")

    lines.append("## Sample diffs\n")
    cands = []
    for d in doc_ids:
        v = vdf[vdf.doc_id == d].reset_index(drop=True)
        for i in range(1, len(v)):
            cands.append((d, v.iloc[i - 1], v.iloc[i]))
    for d, a, b in rng.sample(cands, k=min(2, len(cands))):
        vd = settings.text_dir / d / "versions"
        ta = (vd / f"v{a.version_idx:03d}_{a.first_seen}.txt").read_text(encoding="utf-8")
        tb = (vd / f"v{b.version_idx:03d}_{b.first_seen}.txt").read_text(encoding="utf-8")
        lines.append(f"### {d}: v{a.version_idx} ({_ts(a.first_seen)}) → v{b.version_idx} ({_ts(b.first_seen)})\n")
        lines.append(diff_markdown(ta, tb) + "\n")

    out.write_text("\n".join(lines), encoding="utf-8")
