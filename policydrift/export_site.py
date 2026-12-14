"""Export pipeline results to the site's static JSON (site/public/data) and the vote allow-list (site/api/_change_ids.ts).

Contract: site/src/types.ts. Only short evidence quotes (<= 40 words) leave the pipeline; never full policy text.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from .analysis import PROMPT_VERSION, version_texts
from .companies import load_docs
from .config import settings
from .textutils import split_sentences, words

READ_WPM = 238
# Version pairs that look like archive artifacts (e.g. a different country's page): never featured.
SUSPECT_PAIRS = {("google__terms", 6)}
IMPACT = {"worse_for_users": "worse", "better_for_users": "better", "neutral": "neutral"}
ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


def _iso(ts) -> str:
    s = str(int(ts)) if not isinstance(ts, str) else ts
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"


def _archive(ts, url: str) -> str:
    return f"https://web.archive.org/web/{ts}/{url}"


def _clean(t):
    return re.sub(r"\*\*|__|(?<!\w)#+\s", "", t).strip() if isinstance(t, str) else t


def _short(q, n: int = 40) -> str | None:
    if not isinstance(q, str) or not _clean(q):
        return None
    w = _clean(q).split()
    return " ".join(w[:n]) + ("…" if len(w) > n else "")


_SYL = re.compile(r"[aeiouy]+", re.I)


def fk_grade(text: str) -> float | None:
    sents = [s for s in split_sentences(text) if not s.startswith("#") and len(s.split()) >= 3]
    ws = words(" ".join(sents))
    if len(sents) < 5 or len(ws) < 100:
        return None
    syl = sum(max(1, len(_SYL.findall(w)) - (1 if w.lower().endswith("e") and len(w) > 3 else 0)) for w in ws)
    return round(0.39 * len(ws) / len(sents) + 11.8 * syl / len(ws) - 15.59, 1)


def diff_stats(a: str, b: str) -> dict:
    sa, sb = split_sentences(a), split_sentences(b)
    sm = SequenceMatcher(None, sa, sb, autojunk=False)
    add = rem = mod = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "insert":
            add += j2 - j1
        elif op == "delete":
            rem += i2 - i1
        elif op == "replace":
            k = min(i2 - i1, j2 - j1)
            mod += k
            add += (j2 - j1) - k
            rem += (i2 - i1) - k
    return {"pct_changed": round(1 - sm.ratio(), 4), "sentences_added": add,
            "sentences_removed": rem, "sentences_modified": mod}


def _counts(s: pd.Series) -> dict:
    vc = s.value_counts()
    return {k: int(vc.get(k, 0)) for k in ("worse", "neutral", "better")}


def build(out_dir: Path | None = None) -> dict:
    out = out_dir or SITE / "public" / "data"
    (out / "companies").mkdir(parents=True, exist_ok=True)
    for old in (out / "companies").glob("*.json"):
        old.unlink()

    docs = load_docs()
    disc = pd.read_csv(settings.results_dir / "discovery.csv").set_index("doc_id")
    vers = pd.read_csv(settings.results_dir / "versions_basic.csv")
    ch = pd.read_csv(settings.results_dir / "llm_changes.csv")
    pairs = pd.read_csv(settings.results_dir / "llm_pairs.csv")
    ch = ch[(ch.is_substantive == True) & (ch.grounded != False)].copy()  # noqa: E712
    ch["impact_s"] = ch.impact.map(IMPACT)
    ch = ch[ch.impact_s.notna()]
    ch["date"] = ch.to_ts.map(_iso)
    ch["id"] = ch.doc_id.str.replace("__", "-") + "-v" + ch.to_v.astype(str) + "-" + ch.hunk_id.astype(str)

    by_doc: dict[str, dict] = {}
    all_ids: list[str] = []
    for d in docs:
        src = d.source_doc_id
        v = vers[vers.doc_id == src].sort_values("version_idx")
        texts = {i: t for i, _, t in version_texts(src)} if (settings.text_dir / src / "versions").exists() else {}
        dpairs = pairs[pairs.doc_id == src].set_index("to_v")
        entries = []
        prev_txt = None
        for _, r in v.iterrows():
            i = int(r.version_idx)
            txt = texts.get(i, "")
            pr = dpairs.loc[i] if i in dpairs.index else None
            entries.append({
                "idx": i, "date": _iso(r.first_seen), "archive_url": _archive(r.first_seen, r.url),
                "words": int(r.n_words), "reading_minutes": round(int(r.n_words) / READ_WPM, 1),
                "fk_grade": fk_grade(txt) if txt else None,
                "last_updated": r.last_updated if isinstance(r.last_updated, str) else None,
                "diff": diff_stats(prev_txt, txt) if prev_txt is not None and txt else None,
                "verdict": pr.verdict if pr is not None else None,
                "headline": pr.what_it_means if pr is not None and isinstance(pr.what_it_means, str) else None,
                "top_changes": json.loads(pr.top_changes) if pr is not None and isinstance(pr.top_changes, str) else [],
                "n_substantive": int(pr.n_substantive) if pr is not None else 0,
            })
            prev_txt = txt
        arch = {int(r.version_idx): _archive(r.first_seen, r.url) for _, r in v.iterrows()}
        cards = []
        for _, c in ch[ch.doc_id == src].sort_values(["to_v", "severity"], ascending=[False, False]).iterrows():
            cid = c.id if not d.same_as else f"{d.doc_id.replace('__', '-')}-v{c.to_v}-{c.hunk_id}"
            cards.append({
                "id": cid, "version_idx": int(c.to_v), "date": c.date, "category": c.category,
                "impact": c.impact_s, "severity": int(c.severity), "summary": _clean(c.summary), "rationale": _clean(c.rationale),
                "evidence_old": _short(c.evidence_old), "evidence_new": _short(c.evidence_new),
                "archive_old": arch.get(int(c.from_v)), "archive_new": arch.get(int(c.to_v)),
            })
            all_ids.append(cid)
        flag = disc.loc[src, "coverage_flag"] if src in disc.index else "no_archive_data"
        if len(entries) < 2 and flag == "ok":
            flag = "thin"
        by_doc[d.doc_id] = {
            "doc_type": d.doc_type, "doc_id": d.doc_id,
            "shared_with": d.same_as.split("/")[0] if d.same_as else None,
            "source_urls": d.urls, "coverage_flag": str(flag), "versions": entries, "changes": cards,
        }

    # ---- per company files + index
    companies: dict[str, dict] = {}
    for d in docs:
        c = companies.setdefault(d.company_id, {"id": d.company_id, "name": d.company, "sector": d.sector, "docs": []})
        c["docs"].append(by_doc[d.doc_id])
    index = []
    for cid, c in companies.items():
        (out / "companies" / f"{cid}.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        own = [x for x in c["docs"] if not x["shared_with"]]
        imp = Counter(card["impact"] for x in own for card in x["changes"])
        dates = [v["date"] for x in own for v in x["versions"][1:]]
        index.append({
            "id": cid, "name": c["name"], "sector": c["sector"],
            "docs": [{"doc_type": x["doc_type"], "coverage_flag": x["coverage_flag"], "n_versions": len(x["versions"]),
                      "words_first": x["versions"][0]["words"] if x["versions"] else None,
                      "words_last": x["versions"][-1]["words"] if x["versions"] else None} for x in c["docs"]],
            "n_changes": sum(len(x["changes"]) for x in own),
            "impact": {k: imp.get(k, 0) for k in ("worse", "neutral", "better")},
            "last_change": max(dates) if dates else None,
        })
    (out / "companies.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

    # ---- summary (own documents only, so shared docs are not double counted)
    own_ids = {d.doc_id for d in docs if not d.same_as}
    sch = ch[ch.doc_id.isin(own_ids)].copy()
    sch["year"] = sch.date.str[:4].astype(int)
    sch["company_id"] = sch.doc_id.str.split("__").str[0]
    sector_of = {d.company_id: d.sector for d in docs}
    sch["sector"] = sch.company_id.map(sector_of)
    ai = sch[sch.category == "ai_model_training"]
    years = sorted(sch.year.unique())
    by_year = [{"year": int(y), "changes": int((sch.year == y).sum()), "ai_training_changes": int((ai.year == y).sum())} for y in years]
    by_sector = [{"sector": s, **_counts(g.impact_s)} for s, g in sch.groupby("sector")]
    worse_cat = sch[sch.impact_s == "worse"].category.value_counts()
    worse_by_category = [{"category": k, "n": int(n)} for k, n in worse_cat.items() if k != "other"]
    ai_q = ai.assign(q=ai.year.astype(str)).groupby("q").size()
    v_own = vers[vers.doc_id.isin(own_ids) & (vers.version_idx > 0)].copy()
    v_own["year"] = v_own.first_seen.astype(str).str[:4].astype(int)
    v_own["company_id"] = v_own.doc_id.str.split("__").str[0]
    heat = v_own.groupby(["company_id", "year"]).size()

    # reading time: docs with a version in the first study year and today
    first_year = int(vers.first_seen.astype(str).str[:4].astype(int).min())
    start_w = now_w = n_cmp = 0
    for doc_id, g in vers[vers.doc_id.isin(own_ids)].groupby("doc_id"):
        g = g.sort_values("version_idx")
        if int(str(g.first_seen.iloc[0])[:4]) == first_year and len(g) >= 2:
            start_w += int(g.n_words.iloc[0]); now_w += int(g.n_words.iloc[-1]); n_cmp += 1

    # featured examples: severe, quoted, one per company, AI-training first
    sch["suspect"] = [(d, int(v)) in SUSPECT_PAIRS for d, v in zip(sch.doc_id, sch.to_v)]
    feat = sch[(sch.severity >= 3) & sch.evidence_new.notna() & ~sch.suspect].copy()
    feat["ai"] = feat.category == "ai_model_training"
    feat = feat.sort_values(["ai", "year"], ascending=[False, False]).drop_duplicates("company_id")
    headline = feat.id.head(6).tolist()

    all_docs_vers = vers[vers.doc_id.isin(own_ids)]
    summary = {
        "contract_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sample": False, "scope": "full",
        "model": os.getenv("LLM_MODEL", "claude-sonnet-5-5"), "prompt_version": PROMPT_VERSION,
        "study_window": {"from": _iso(all_docs_vers.first_seen.min()), "to": _iso(all_docs_vers.first_seen.max())},
        "totals": {"companies": len(companies), "documents": len(own_ids), "versions": int(len(all_docs_vers)),
                   "substantive_changes": int(len(sch))},
        "impact": _counts(sch.impact_s),
        "by_year": by_year, "by_sector": by_sector, "worse_by_category": worse_by_category,
        "ai_by_quarter": [{"quarter": q, "n": int(n)} for q, n in ai_q.items()],
        "heatmap": [{"company_id": c, "year": int(y), "n": int(n)} for (c, y), n in heat.items()],
        "reading_time": {"minutes_start": round(start_w / READ_WPM), "minutes_now": round(now_w / READ_WPM),
                         "start_year": first_year, "docs_compared": n_cmp} if n_cmp else None,
        "validation": {"kappa": None, "n_labeled": 0,
                       "grounding_pass_rate": round(float(pd.read_csv(settings.results_dir / "llm_changes.csv").grounded.astype(bool).mean()), 3)},
        "headline_examples": headline,
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")

    # highlights for the "spot the catch" game: clear, quoted, worse or better, sev >= 2, spread over companies
    hl = sch[(sch.severity >= 2) & sch.evidence_old.notna() & sch.evidence_new.notna() & (sch.impact_s != "neutral") & ~sch.suspect]
    hl = hl.sample(frac=1, random_state=3).groupby("company_id").head(2).head(60)
    name_of = {d.company_id: d.company for d in docs}
    highlights = []
    for _, c in hl.iterrows():
        card = next(x for x in by_doc[c.doc_id]["changes"] if x["id"] == c.id)
        highlights.append({"company_id": c.company_id, "company": name_of[c.company_id],
                           "doc_type": c.doc_id.split("__")[1], "change": card})
    (out / "highlights.json").write_text(json.dumps(highlights, ensure_ascii=False), encoding="utf-8")

    # A TS module, not JSON: Node's ESM loader rejects plain JSON imports in the Vercel function.
    (SITE / "api" / "_change_ids.ts").write_text(
        "// Generated by `python run.py export-site`. Do not edit.\nexport const CHANGE_IDS: string[] = "
        + json.dumps(sorted(set(all_ids))) + ";\n", encoding="utf-8")
    return {"companies": len(companies), "documents": len(own_ids), "versions": int(len(all_docs_vers)),
            "cards": len(set(all_ids)), "highlights": len(highlights), "featured": headline}
