"""Quality report for newly added companies, after discover/fetch/versions ran for them.

  python scripts/scout_check.py spotify hulu

For each document: versions found, years covered, words per version, excluded snapshots, and flags.
Exit code 0 always; read the verdicts. A company is publishable ("ok") when at least one of its documents
has 2+ versions and none of its documents is marked "fail".
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from policydrift.companies import load_docs  # noqa: E402
from policydrift.config import settings  # noqa: E402


def check(company_ids: list[str]) -> list[dict]:
    res = settings.results_dir
    vers = pd.read_csv(res / "versions_basic.csv") if (res / "versions_basic.csv").exists() else pd.DataFrame(columns=["doc_id"])
    excl = pd.read_csv(res / "excluded_snapshots.csv") if (res / "excluded_snapshots.csv").exists() else pd.DataFrame(columns=["doc_id"])
    disc = pd.read_csv(res / "discovery.csv") if (res / "discovery.csv").exists() else pd.DataFrame(columns=["doc_id"])
    out = []
    for cid in company_ids:
        docs = [d for d in load_docs() if d.company_id == cid]
        if not docs:
            out.append({"company": cid, "verdict": "fail", "docs": [], "why": "not in companies.yaml"})
            continue
        drows = []
        for d in docs:
            if d.same_as:
                drows.append({"doc_id": d.doc_id, "verdict": "ok", "note": f"same as {d.same_as}"})
                continue
            v = vers[vers.doc_id == d.doc_id].sort_values("version_idx")
            x = excl[excl.doc_id == d.doc_id]
            di = disc[disc.doc_id == d.doc_id]
            words = [int(w) for w in v.n_words] if len(v) else []
            flags, verdict = [], "ok"
            if len(v) == 0:
                flags.append("no usable snapshots"); verdict = "fail"
            elif len(v) == 1:
                flags.append("only one version: no history to compare"); verdict = "warn"
            jumps = [(a, b) for a, b in zip(words, words[1:]) if max(a, b) > 2.5 * max(1, min(a, b))]
            if jumps:  # a one-step jump this big is rarely a real edit: bundled regional versions, cookie walls, another page
                flags.append(f"word count jumps more than 2.5x between versions {jumps}: check for bundled regional versions, cookie walls or a different page")
                verdict = "fail"
            if words and words[-1] < 400:
                flags.append("latest version under 400 words: may be a summary page or a stub")
                verdict = "fail" if words[-1] < 200 or verdict == "fail" else "warn"
            if len(x):
                reasons = x.reason.value_counts().to_dict()
                flags.append(f"excluded snapshots: {reasons}")
                if len(x) > len(v) + 2 and verdict != "fail":
                    verdict = "warn"
            drows.append({
                "doc_id": d.doc_id, "verdict": verdict, "versions": int(len(v)),
                "planned_snapshots": int(di.n_snapshots.iloc[0]) if len(di) else 0,
                "first": str(v.first_seen.iloc[0])[:8] if len(v) else "", "last": str(v.last_seen.iloc[-1])[:8] if len(v) else "",
                "words_per_version": words, "flags": flags,
            })
        fails = [r for r in drows if r["verdict"] == "fail"]
        has_history = any(r.get("versions", 0) >= 2 or r.get("note") for r in drows)
        out.append({"company": cid, "verdict": "fail" if fails or not has_history else "ok", "docs": drows})
    return out


if __name__ == "__main__":
    report = check(sys.argv[1:])
    for c in report:
        print(f"\n== {c['company']}: {c['verdict'].upper()}" + (f" ({c.get('why')})" if c.get("why") else ""))
        for d in c["docs"]:
            print(f"  {d['doc_id']}: {d['verdict']}  versions={d.get('versions', '-')}  {d.get('first', '')}..{d.get('last', '')}  words={d.get('words_per_version', '')}")
            for f in d.get("flags", []):
                print(f"     - {f}")
    Path(ROOT / "scout").mkdir(exist_ok=True)
    (ROOT / "scout" / "check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
