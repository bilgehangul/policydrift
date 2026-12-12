"""Fabricated design-preview data for the website, using FICTIONAL companies only.

Written to site/public/data/ with `sample: true`, which makes the site show a banner.
Never use this for anything published: `run.py export-site` (real data) overwrites it.
"""
from __future__ import annotations

import json
import random
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

CATS = ["data_collection", "data_sharing_third_parties", "data_sale_or_advertising", "ai_model_training",
        "data_retention", "user_rights_access_deletion_optout", "content_license_ip",
        "dispute_resolution_arbitration_class_action", "unilateral_changes_notice", "children_minors",
        "location_biometric_sensitive_data", "security_breach", "account_termination"]

EXAMPLES = {
    "ai_model_training": ("We use your content only to provide the service to you.",
                          "We may use your content, including messages and uploads, to develop and train our artificial intelligence models.",
                          "worse", "Adds permission to train AI models on user content, which the old text did not allow."),
    "content_license_ip": ("You grant us a license to host and display your content in order to operate the service.",
                           "You grant us a worldwide, royalty-free, sublicensable license to use, modify, and create derivative works of your content for any purpose.",
                           "worse", "License broadened from operating the service to any purpose, including derivatives and sublicensing."),
    "dispute_resolution_arbitration_class_action": (None,
                           "You and Example agree to resolve disputes through binding individual arbitration and waive the right to participate in a class action.",
                           "worse", "Introduces mandatory arbitration and a class-action waiver."),
    "data_retention": ("We delete your data within 30 days after you close your account.",
                       "We retain your data for as long as necessary for our legitimate business purposes.",
                       "worse", "Fixed 30-day deletion replaced by open-ended retention."),
    "user_rights_access_deletion_optout": ("You can request a copy of your data by contacting support.",
                       "You can download, correct, or delete your data at any time from your account settings, and opt out of targeted ads.",
                       "better", "Adds self-service access, deletion and an ad opt-out."),
    "data_sharing_third_parties": ("We share information with service providers who work on our behalf.",
                       "We share information with service providers, advertising partners, and affiliated companies.",
                       "worse", "Expands sharing to advertising partners and affiliates."),
    "unilateral_changes_notice": ("We will notify you 30 days before material changes take effect.",
                       "We may modify these terms at any time; continued use means you accept the changes.",
                       "worse", "Removes the 30-day advance notice for material changes."),
    "children_minors": ("Our service is not directed to children.",
                        "Our service is not directed to children under 13, and we delete accounts we learn belong to children under 13 without parental consent.",
                        "better", "Adds an explicit deletion commitment for underage accounts."),
    "security_breach": ("We take reasonable measures to protect your data.",
                        "We take reasonable measures to protect your data and will notify affected users of a breach without undue delay.",
                        "better", "Adds a breach-notification commitment."),
    "data_collection": ("We collect information you provide when you create an account.",
                        "We collect information you provide, information about your device, and how you interact with our service, including precise location when enabled.",
                        "worse", "Collection expanded to device data, interaction data and precise location."),
}

COMPANIES = [
    ("chirp", "Chirp", "Social", 1.9),
    ("vidmeet", "Vidmeet", "Productivity", 1.6),
    ("sageai", "Sage AI", "AI", 1.4),
    ("parcel", "Parcel", "Retail", 1.2),
    ("streamly", "Streamly", "Streaming", 1.3),
    ("ridego", "RideGo", "Gig / mobility", 1.5),
]


def _versions(rng: random.Random, start: date, n: int, w0: int, growth: float) -> list[date]:
    days = sorted(rng.sample(range(60, (date(2026, 11, 30) - start).days), n - 1))
    return [start] + [start + timedelta(d) for d in days]


def build(out_dir: Path, seed: int = 7) -> None:
    rng = random.Random(seed)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "companies").mkdir(parents=True)
    index, all_changes, heat = [], [], []
    for cid, name, sector, growth in COMPANIES:
        docs = []
        for doc_type in ("privacy", "terms"):
            start = date(2016, 1, 15) if cid != "sageai" else date(2022, 11, 1)
            n = rng.randint(7, 16) if cid != "sageai" else rng.randint(5, 8)
            dates = _versions(rng, start, n, 0, growth)
            w = rng.randint(2200, 4200) if doc_type == "privacy" else rng.randint(3500, 6000)
            versions, changes = [], []
            for i, d in enumerate(dates):
                if i:
                    w = int(w * rng.uniform(1.0, 1.0 + (growth - 1) / 4))
                n_sub = rng.randint(1, 4) if i else 0
                cards = []
                for k in range(n_sub):
                    cat = rng.choice(list(EXAMPLES)) if d.year >= 2023 or rng.random() < .8 else "ai_model_training"
                    if cat == "ai_model_training" and d.year < 2022:
                        cat = "data_collection"
                    old, new, impact, why = EXAMPLES[cat]
                    if rng.random() < 0.25:
                        impact = "neutral"
                        why = "Clarifies wording without changing what the company may do."
                    cards.append({
                        "id": f"{cid}-{doc_type}-{i}-{k}", "version_idx": i, "date": d.isoformat(),
                        "category": cat, "impact": impact, "severity": rng.choice([1, 2, 2, 3]),
                        "summary": why.split(",")[0].rstrip(".") + ".", "rationale": why,
                        "evidence_old": old, "evidence_new": new,
                        "archive_old": "https://web.archive.org/", "archive_new": "https://web.archive.org/",
                    })
                imps = {c["impact"] for c in cards}
                verdict = None if not i else ("mixed" if {"worse", "better"} <= imps else
                                              ("worse" if "worse" in imps else ("better" if "better" in imps else "neutral")))
                versions.append({
                    "idx": i, "date": d.isoformat(), "archive_url": "https://web.archive.org/",
                    "words": w, "reading_minutes": round(w / 238, 1), "fk_grade": round(rng.uniform(10, 15), 1),
                    "last_updated": d.isoformat() if rng.random() < .7 else None,
                    "diff": None if not i else {"pct_changed": round(rng.uniform(.01, .25), 3),
                                                "sentences_added": rng.randint(1, 30), "sentences_removed": rng.randint(0, 15),
                                                "sentences_modified": rng.randint(1, 25)},
                    "verdict": verdict,
                    "headline": None if not i else f"[Sample] {cards[0]['summary']}",
                    "top_changes": [c["summary"] for c in cards[:3]],
                    "n_substantive": len(cards),
                })
                changes += cards
                if i:
                    heat.append((cid, d.year))
            docs.append({"doc_type": doc_type, "doc_id": f"{cid}__{doc_type}", "shared_with": None,
                         "source_urls": [f"https://{cid}.example/{doc_type}"], "coverage_flag": "ok" if cid != "sageai" else "starts_2022",
                         "versions": versions, "changes": changes})
            all_changes += [(c, sector) for c in changes]
        (out_dir / "companies" / f"{cid}.json").write_text(json.dumps({"id": cid, "name": name, "sector": sector, "docs": docs}, indent=1))
        imp = {k: sum(c["impact"] == k for d in docs for c in d["changes"]) for k in ("worse", "neutral", "better")}
        index.append({"id": cid, "name": name, "sector": sector,
                      "docs": [{"doc_type": d["doc_type"], "coverage_flag": d["coverage_flag"], "n_versions": len(d["versions"]),
                                "words_first": d["versions"][0]["words"], "words_last": d["versions"][-1]["words"]} for d in docs],
                      "n_changes": sum(imp.values()), "impact": imp,
                      "last_change": max(d["versions"][-1]["date"] for d in docs)})
    (out_dir / "companies.json").write_text(json.dumps(index, indent=1))

    ch = [c for c, _ in all_changes]
    years = range(2016, 2027)
    sectors = sorted({s for _, s in all_changes})
    worse_cats: dict[str, int] = {}
    for c in ch:
        if c["impact"] == "worse":
            worse_cats[c["category"]] = worse_cats.get(c["category"], 0) + 1
    quarters: dict[str, int] = {}
    for c in ch:
        if c["category"] == "ai_model_training":
            d = date.fromisoformat(c["date"])
            q = f"{d.year}Q{(d.month - 1) // 3 + 1}"
            quarters[q] = quarters.get(q, 0) + 1
    hm: dict[tuple, int] = {}
    for k in heat:
        hm[k] = hm.get(k, 0) + 1
    summary = {
        "contract_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sample": True, "scope": "pilot", "model": "sample", "prompt_version": "sample",
        "study_window": {"from": "2016-01-01", "to": "2026-12-12"},
        "totals": {"companies": len(COMPANIES), "documents": len(COMPANIES) * 2,
                   "versions": sum(e["docs"][0]["n_versions"] + e["docs"][1]["n_versions"] for e in index),
                   "substantive_changes": len(ch)},
        "impact": {k: sum(c["impact"] == k for c in ch) for k in ("worse", "neutral", "better")},
        "by_year": [{"year": y, "changes": sum(date.fromisoformat(c["date"]).year == y for c in ch),
                     "ai_training_changes": sum(date.fromisoformat(c["date"]).year == y and c["category"] == "ai_model_training" for c in ch)}
                    for y in years],
        "by_sector": [{"sector": s, **{k: sum(c["impact"] == k for c, sec in all_changes if sec == s) for k in ("worse", "neutral", "better")}}
                      for s in sectors],
        "worse_by_category": sorted([{"category": k, "n": v} for k, v in worse_cats.items()], key=lambda x: -x["n"]),
        "ai_by_quarter": [{"quarter": q, "n": quarters.get(q, 0)} for q in
                          [f"{y}Q{i}" for y in range(2021, 2027) for i in range(1, 5)]],
        "heatmap": [{"company_id": c, "year": y, "n": n} for (c, y), n in sorted(hm.items())],
        "reading_time": {"minutes_start": 118.0, "minutes_now": 241.0, "start_year": 2016, "docs_compared": 10},
        "validation": {"kappa": None, "n_labeled": 0, "grounding_pass_rate": None},
        "headline_examples": [c["id"] for c in ch if c["impact"] == "worse" and c["category"] in
                              ("ai_model_training", "content_license_ip", "dispute_resolution_arbitration_class_action")][:3],
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1))
    names = {c[0]: c[1] for c in COMPANIES}
    hl = []
    for f in sorted((out_dir / "companies").glob("*.json")):
        co = json.loads(f.read_text())
        for d in co["docs"]:
            for c in d["changes"]:
                if c["severity"] >= 2 and c["evidence_old"] and c["evidence_new"]:
                    hl.append({"company_id": co["id"], "company": names[co["id"]], "doc_type": d["doc_type"], "change": c})
    rng.shuffle(hl)
    (out_dir / "highlights.json").write_text(json.dumps(hl[:60], indent=1))


if __name__ == "__main__":
    build(Path(__file__).resolve().parent.parent / "site" / "public" / "data")
    print("sample data written (FICTIONAL companies, sample=true)")
