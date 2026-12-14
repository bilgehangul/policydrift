"""Pick the next services for the daily scout.

Order: reader requests (most requested first), then the catalog (catalog.yaml order).
Skips services already tracked, and ones the scout gave up on before (scout/skipped.yaml).

  python scripts/scout_candidates.py --n 7 --out scout/candidates.json

Reads the private request list from $SITE_URL/api/requests?all=1 with $REQUESTS_ADMIN_TOKEN.
Without the token it falls back to the public list.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from policydrift.catalog import load_catalog, match_tracked, slug_of, tracked_map  # noqa: E402
from policydrift.companies import load_docs  # noqa: E402


def requests_list(site: str) -> list[dict]:
    token = os.getenv("REQUESTS_ADMIN_TOKEN", "")
    try:
        if token:
            r = httpx.get(f"{site}/api/requests", params={"all": "1"}, headers={"Authorization": f"Bearer {token}"}, timeout=30)
        else:
            r = httpx.get(f"{site}/api/requests", params={"full": "1"}, timeout=30)
        r.raise_for_status()
        return r.json().get("items", [])
    except Exception as e:  # the scout still works from the catalog
        print(f"warning: could not read requests: {e}", file=sys.stderr)
        return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=7)
    ap.add_argument("--out", default=str(ROOT / "scout" / "candidates.json"))
    ap.add_argument("--site", default=os.getenv("SITE_URL", "https://policydrift.vercel.app"))
    args = ap.parse_args()

    docs = load_docs()
    hosts = tracked_map(docs)
    tracked_ids = {d.company_id for d in docs}
    tracked_slugs = {slug_of(d.company) for d in docs} | {slug_of(i) for i in tracked_ids}
    skipped_file = ROOT / "scout" / "skipped.yaml"
    skipped = {slug_of(s["name"]) for s in (yaml.safe_load(skipped_file.read_text(encoding="utf-8")) or {}).get("skipped", [])} if skipped_file.exists() else set()
    catalog = load_catalog()
    by_slug = {c["slug"]: c for c in catalog}

    def is_tracked(slug: str) -> bool:
        c = by_slug.get(slug)
        return slug in tracked_slugs or bool(c and match_tracked(c["domain"], hosts))

    picks: list[dict] = []
    seen: set[str] = set()
    for r in requests_list(args.site):
        slug = r.get("slug") or slug_of(r["name"])
        if slug in seen or slug in skipped or is_tracked(slug):
            continue
        c = by_slug.get(slug, {})
        picks.append({"name": c.get("name", r["name"]), "domain": c.get("domain", ""), "sector": c.get("sector", ""),
                      "source": "reader request", "requests": r.get("count", 0), "suggested_urls": r.get("urls", [])})
        seen.add(slug)
    for c in catalog:
        if c["slug"] in seen or c["slug"] in skipped or is_tracked(c["slug"]):
            continue
        picks.append({"name": c["name"], "domain": c["domain"], "sector": c["sector"], "source": "catalog",
                      "requests": 0, "suggested_urls": []})
        seen.add(c["slug"])

    out = {"tracked": len(tracked_ids), "remaining": len(picks), "candidates": picks[: args.n]}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
