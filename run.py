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
    ap.add_argument("command", choices=["discover", "fetch", "versions", "report", "estimate-fetch", "llm-estimate", "analyze", "export-site"])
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


if __name__ == "__main__":
    raise SystemExit(main())
