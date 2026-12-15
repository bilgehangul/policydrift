"""Policy Drift CLI.

Usage examples:
  python run.py discover                 # CDX queries for all docs (no page fetches)
  python run.py discover --pilot         # pilot companies only
  python run.py fetch --pilot            # download thinned snapshots (<=1 req/s)
  python run.py versions --pilot         # extract text, quality gates, version runs
  python run.py estimate-fetch           # fetch-time estimate from discovery results
"""
from __future__ import annotations

import argparse
import logging
import sys

import pandas as pd

from policydrift.companies import load_docs, select
from policydrift.config import settings
from policydrift.wayback import WaybackClient


def _setup_logging(verbose: bool) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(settings.data_dir / "pipeline.log", encoding="utf-8"),
                  logging.StreamHandler(sys.stderr)],
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def estimate_fetch(df: pd.DataFrame) -> str:
    n = int(df["n_snapshots"].sum())
    return (f"{len(df)} documents, {n} snapshots to fetch ({settings.granularity}ly). "
            f"At 1 req/s: {n / 3600:.1f} h (floor). Realistic at ~2.5 s/req sequential: {n * 2.5 / 3600:.1f} h.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["discover", "fetch", "versions", "report", "estimate-fetch", "llm-estimate", "analyze", "export-site", "update"])
    ap.add_argument("--pilot", action="store_true", help="pilot companies only")
    ap.add_argument("--companies", nargs="*", help="company ids from companies.yaml")
    ap.add_argument("--workers", type=int, default=4, help="concurrent fetches (global rate cap still applies)")
    ap.add_argument("--exclude-docs", nargs="*", default=[], help="doc ids to leave out, e.g. airbnb__terms")
    ap.add_argument("--skip-sensitivity", action="store_true", help="versions: skip the noise-threshold table")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    _setup_logging(args.verbose)

    docs = select(load_docs(), args.companies, args.pilot)
    if not docs:
        print("no documents selected", file=sys.stderr)
        return 1

    if args.command == "estimate-fetch":
        df = pd.read_csv(settings.results_dir / "discovery.csv")
        df = df[df["doc_id"].isin({d.doc_id for d in docs})]
        print(estimate_fetch(df))
        return 0

    if args.command in ("llm-estimate", "analyze"):
        from policydrift import analysis
        from policydrift.llm_client import LLMClient, _keys
        ids = [d.doc_id for d in docs if not d.same_as and d.doc_id not in set(args.exclude_docs)]
        if args.command == "llm-estimate":
            df = analysis.estimate(ids, keys=len(_keys()))
            print(df.to_string(index=False))
            print(f"TOTAL ~{df.est_tokens.sum():,} tokens; {df.minutes_1key.sum():.0f} min on 1 key, "
                  f"{df.minutes_pool.sum():.0f} min on {len(_keys())} keys (if keys are independent)")
            return 0
        llm = LLMClient()
        cdf, pdf = analysis.run(ids, llm, workers=args.workers)
        print(f"changes: {len(cdf)}, pairs: {len(pdf)}; stats: {llm.stats}")
        print(pd.DataFrame(llm.pool.report()).to_string(index=False))
        return 0

    if args.command == "export-site":
        from policydrift.export_site import build as export
        from policydrift.catalog import build as build_catalog
        print(export())
        print("catalog:", build_catalog())
        return 0

    if args.command == "report":
        from policydrift.report import build
        out = settings.results_dir / "checkpoint2_report.md"
        build([d.doc_id for d in docs if not d.same_as], out)
        print(f"wrote {out}")
        return 0

    if args.command == "update":
        return update(docs, args)

    from policydrift import pipeline
    client = WaybackClient()
    try:
        if args.command == "discover":
            df = pipeline.discover(docs, client)
            print(df[["doc_id", "n_snapshots", "first", "last", "current_url_status", "n_urls_contributing"]]
                  .to_string(index=False))
            print(estimate_fetch(df))
        elif args.command == "fetch":
            print(pipeline.fetch(docs, client, workers=args.workers))
        elif args.command == "versions":
            vdf, xdf, sdf = pipeline.versions(docs, client, sensitivity=not args.skip_sensitivity)
            print(vdf.groupby("doc_id").size().rename("n_versions").to_string())
            print(f"excluded snapshots: {len(xdf)}")
    finally:
        print(f"HTTP requests made: {client.requests_made}", file=sys.stderr)
        client.close()
    return 0


def update(docs, args) -> int:
    """Daily incremental run: refresh Wayback listings, fetch only new snapshots, rebuild versions,
    rate only pairs the cache has not seen, then export the site. Safe to run repeatedly."""
    import json
    import os
    from datetime import datetime, timezone

    from policydrift import analysis, pipeline
    from policydrift.catalog import build as build_catalog
    from policydrift.export_site import build as export
    from policydrift.llm_client import LLMClient

    os.environ.setdefault("CDX_MAX_AGE_HOURS", "20")  # re-ask the Wayback Machine once a day
    pairs_csv = settings.results_dir / "llm_pairs.csv"
    before = set()
    if pairs_csv.exists():
        old = pd.read_csv(pairs_csv)
        before = set(zip(old.doc_id, old.to_v))

    client = WaybackClient()
    try:
        pipeline.discover(docs, client)
        fetched = pipeline.fetch(docs, client, workers=args.workers)
        vdf, _, _ = pipeline.versions(docs, client, sensitivity=False)
    finally:
        http = client.requests_made
        client.close()

    ids = [d.doc_id for d in docs if not d.same_as and d.doc_id not in set(args.exclude_docs)]
    llm = LLMClient()
    expected = sum(1 for d in ids for _ in analysis.pairs_for(d))
    cdf, pdf = analysis.run(ids, llm, workers=args.workers)
    for f in analysis.run.failed:
        print(f"FAILED PAIR: {f}", file=sys.stderr)
    if analysis.run.failed:  # e.g. the LLM_MAX_CALLS cap was hit: never publish a site with changes missing
        print(f"ERROR: {len(analysis.run.failed)} of {expected} version pairs could not be rated and have no earlier "
              f"rating (LLM stats {llm.stats}); not exporting the site. The ratings made so far are cached.", file=sys.stderr)
        return 2
    new_pairs = sorted({(d, int(v)) for d, v in zip(pdf.doc_id, pdf.to_v)} - before)
    new_changes = cdf[cdf.apply(lambda r: (r.doc_id, int(r.to_v)) in set(new_pairs), axis=1)] if len(cdf) else cdf
    sub = new_changes[(new_changes.is_substantive == True) & (new_changes.grounded != False)] if len(new_changes) else new_changes  # noqa: E712

    site = export()
    cat = build_catalog()
    summary = {
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "documents": len(ids), "http_requests": http, "fetch": fetched,
        "new_versions": [{"doc_id": d, "to_v": v} for d, v in new_pairs],
        "new_substantive_changes": int(len(sub)),
        "new_by_impact": sub.impact.value_counts().to_dict() if len(sub) else {},
        "llm": llm.stats, "site": site, "catalog": cat,
    }
    (settings.results_dir / "update_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("new_versions", "new_substantive_changes", "new_by_impact", "llm")}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
