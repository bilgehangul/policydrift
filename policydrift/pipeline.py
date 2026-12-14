"""Stage orchestration: discover -> fetch -> extract -> versions. Every stage is resumable."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from tqdm import tqdm

from .companies import Doc
from .config import settings
from .extract import extract
from .textutils import text_hash
from .versions import SnapText, build_versions, threshold_sensitivity
from .wayback import Snapshot, WaybackClient, WaybackError, discover_url, merge_and_thin, thin_yearly

log = logging.getLogger(__name__)


def plan_path(doc_id: str) -> Path:
    return settings.data_dir / "plan" / f"{doc_id}.json"


# ---------------- discover ----------------
def discover(docs: list[Doc], client: WaybackClient) -> pd.DataFrame:
    url_rows, doc_rows = [], []
    recent_cutoff = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y%m%d")
    for doc in tqdm([d for d in docs if not d.same_as], desc="discover", unit="doc"):
        per_url: list[tuple[str, list[dict]]] = []
        for url in doc.urls:
            try:
                rows, method = discover_url(client, url)
            except WaybackError as e:
                log.error("CDX failed for %s: %s", url, e)
                rows, method = [], f"error:{e}"
            status, latest_any = "problem", ""
            if rows:
                last200 = max(r["timestamp"] for r in rows)
                status = "verified" if last200[:8] >= recent_cutoff else "historical"
            if status != "verified":
                # Look at the most recent captures of any status to spot redirects (old URLs).
                try:
                    tail = client.cdx(url, status_filter=False, collapse=None, limit=-5)
                    if tail:
                        latest_any = tail[-1]["statuscode"]
                        if latest_any.startswith("3"):
                            status = "redirected" if not rows else "historical+redirected"
                except WaybackError as e:
                    log.warning("tail CDX failed for %s: %s", url, e)
            per_url.append((url, rows))
            url_rows.append({
                "doc_id": doc.doc_id, "url": url, "method": method, "n_unique_digests": len(rows),
                "first": rows[0]["timestamp"][:8] if rows else "", "last": rows[-1]["timestamp"][:8] if rows else "",
                "latest_status_any": latest_any, "status": status,
            })
        if settings.granularity == "year":
            cands = thin_yearly(per_url)
            snaps = [c[0] for c in cands]
            fallback_path(doc.doc_id).parent.mkdir(parents=True, exist_ok=True)
            fallback_path(doc.doc_id).write_text(
                json.dumps({c[0].slot: [asdict(x) for x in c[1:]] for c in cands}, indent=0), encoding="utf-8")
        else:
            snaps = merge_and_thin(per_url)
        save_plan(doc.doc_id, snaps)
        contributing = sorted({s.source_url for s in snaps}, key=doc.urls.index)
        doc_rows.append({
            "doc_id": doc.doc_id, "company": doc.company, "doc_type": doc.doc_type, "pilot": doc.pilot,
            "n_snapshots": len(snaps),
            "first": snaps[0].timestamp[:8] if snaps else "", "last": snaps[-1].timestamp[:8] if snaps else "",
            "n_urls_configured": len(doc.urls), "n_urls_contributing": len(contributing),
            "current_url_status": url_rows[-len(doc.urls)]["status"] if doc.urls else "",
            "contributing_urls": " | ".join(contributing),
            "coverage_flag": coverage_flag(len(snaps), snaps[0].timestamp[:8] if snaps else "",
                                           snaps[-1].timestamp[:8] if snaps else ""),
        })
    settings.results_dir.mkdir(parents=True, exist_ok=True)
    done = {d.doc_id for d in docs}
    df = pd.DataFrame(doc_rows)
    for new, name in ((pd.DataFrame(url_rows), "url_verification.csv"), (df, "discovery.csv")):
        _merge_write(new, settings.results_dir / name, done)
    return df


def _merge_write(new: pd.DataFrame, path: Path, done: set[str]) -> None:
    """Write a per-doc table; a subset run replaces only its own docs' rows."""
    if path.exists() and path.stat().st_size > 0:
        old = pd.read_csv(path)
        if "doc_id" in old.columns:
            new = pd.concat([old[~old.doc_id.isin(done)], new], ignore_index=True)
    new.to_csv(path, index=False)


def coverage_flag(n: int, first: str, last: str) -> str:
    """'ok' or a comma-separated list of coverage problems (reported, never silently dropped)."""
    if n == 0:
        return "no_archive_data"
    flags = []
    if last < "20260601":
        flags.append(f"ends_{last[:4]}-{last[4:6]}")
    if first > "20171231":
        flags.append(f"starts_{first[:4]}")
    if n < (24 if settings.granularity == "month" else 6):
        flags.append("thin")
    return ",".join(flags) or "ok"


def fallback_path(doc_id: str) -> Path:
    return settings.data_dir / "plan" / f"{doc_id}.fallback.json"


def save_plan(doc_id: str, snaps: list[Snapshot]) -> None:
    p = plan_path(doc_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps([asdict(s) for s in snaps], indent=0), encoding="utf-8")


def load_plan(doc_id: str) -> list[Snapshot]:
    p = plan_path(doc_id)
    if not p.exists():
        raise FileNotFoundError(f"no plan for {doc_id}; run `run.py discover` first")
    return [Snapshot(**d) for d in json.loads(p.read_text(encoding="utf-8"))]


# ---------------- fetch ----------------
def fetch(docs: list[Doc], client: WaybackClient, workers: int = 4) -> dict[str, int]:
    """Download planned snapshots. Several requests in flight to hide archive latency,
    but the shared RateLimiter still caps the global rate (default 1 req/s)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    todo = [(d.doc_id, s) for d in docs if not d.same_as for s in load_plan(d.doc_id)]
    stats = {"cached": 0, "fetched": 0, "failed": 0}
    pending = []
    for doc_id, s in todo:
        if client.raw_path(doc_id, s.timestamp).exists():
            stats["cached"] += 1
        else:
            pending.append((doc_id, s))

    def job(item):
        doc_id, s = item
        client.fetch(doc_id, s)
        return item

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(job, it): it for it in pending}
        for f in tqdm(as_completed(futs), total=len(futs), desc="fetch", unit="snap"):
            doc_id, s = futs[f]
            try:
                f.result()
                stats["fetched"] += 1
            except Exception as e:  # keep going; failures are logged and retried on the next run
                log.error("fetch failed %s %s: %s", doc_id, s.timestamp, e)
                stats["failed"] += 1
    if settings.granularity == "year":
        stats["substituted"] = substitute_bad_snapshots(docs, client)
    return stats


def _content_problem(client: WaybackClient, doc_id: str, s: Snapshot) -> str | None:
    p = client.raw_path(doc_id, s.timestamp)
    if not p.exists():
        return "fetch_failed"
    return extract(client.fetch(doc_id, s), s.original).problem


def substitute_bad_snapshots(docs: list[Doc], client: WaybackClient) -> int:
    """Yearly mode: if a year's planned snapshot fails a content gate (error page, not English, too short...),
    try that year's fallbacks (next-latest captures) and swap in the first good one.
    Every swap is logged to results/snapshot_substitutions.csv; a year with no good capture keeps its
    original snapshot, which the quality gates then exclude and report."""
    out_path = settings.results_dir / "snapshot_substitutions.csv"
    old = pd.read_csv(out_path, dtype=str) if out_path.exists() else pd.DataFrame()
    done_docs = {d.doc_id for d in docs}
    rows = [r for r in old.to_dict("records") if r.get("doc_id") not in done_docs] if len(old) else []
    n = 0
    for doc in tqdm([d for d in docs if not d.same_as], desc="check", unit="doc"):
        fb = json.loads(fallback_path(doc.doc_id).read_text(encoding="utf-8")) if fallback_path(doc.doc_id).exists() else {}
        plan, changed = load_plan(doc.doc_id), False
        for i, s in enumerate(plan):
            problem = _content_problem(client, doc.doc_id, s)
            if not problem:
                continue
            for cand in (Snapshot(**d) for d in fb.get(s.slot, fb.get(s.year, []))):
                try:
                    if not client.raw_path(doc.doc_id, cand.timestamp).exists():
                        client.fetch(doc.doc_id, cand)
                    p2 = _content_problem(client, doc.doc_id, cand)
                except Exception as e:
                    p2 = f"fetch_failed:{e}"
                rows.append({"doc_id": doc.doc_id, "year": s.year, "rejected": s.timestamp, "reason": problem,
                             "tried": cand.timestamp, "tried_result": p2 or "ok"})
                if not p2:
                    plan[i], changed = cand, True
                    n += 1
                    break
        if changed:
            save_plan(doc.doc_id, plan)
    pd.DataFrame(rows).to_csv(out_path, index=False)
    return n


# ---------------- extract ----------------
def text_dir(doc_id: str) -> Path:
    return settings.text_dir / doc_id


def extract_doc(doc: Doc, client: WaybackClient) -> list[SnapText]:
    out: list[SnapText] = []
    tdir = text_dir(doc.doc_id)
    tdir.mkdir(parents=True, exist_ok=True)
    for s in load_plan(doc.doc_id):
        raw_p = client.raw_path(doc.doc_id, s.timestamp)
        if not raw_p.exists():
            continue
        ex = extract(client.fetch(doc.doc_id, s), url=s.original, stop_at=doc.stop_at)
        (tdir / f"{s.timestamp}.txt").write_text(ex.text, encoding="utf-8")
        out.append(SnapText(
            doc_id=doc.doc_id, timestamp=s.timestamp, url=s.original, compare_text=ex.compare_text,
            n_words=ex.n_words, hash=text_hash(ex.compare_text), last_updated=ex.last_updated,
            problem=ex.problem, method=ex.method,
        ))
    meta = [{k: v for k, v in asdict(t).items() if k != "compare_text"} for t in out]
    (tdir / "meta.json").write_text(json.dumps(meta, indent=0), encoding="utf-8")
    return out


# ---------------- versions ----------------
def versions(docs: list[Doc], client: WaybackClient, sensitivity: bool = True) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    v_rows, x_rows, sens_rows = [], [], []
    for doc in tqdm([d for d in docs if not d.same_as], desc="extract+version", unit="doc"):
        snaps = extract_doc(doc, client)
        vs, xs = build_versions(snaps)
        vdir = text_dir(doc.doc_id) / "versions"
        vdir.mkdir(parents=True, exist_ok=True)
        for old in vdir.glob("v*.txt"):
            old.unlink()
        for v in vs:
            (vdir / f"v{v.version_idx:03d}_{v.first_seen}.txt").write_text(v.text, encoding="utf-8")
            v_rows.append(v.row())
        x_rows += [asdict(x) for x in xs]
        for thr, n in (threshold_sensitivity(snaps).items() if sensitivity else ()):
            sens_rows.append({"doc_id": doc.doc_id, "noise_threshold": thr, "n_versions": n})
    vdf, xdf, sdf = pd.DataFrame(v_rows), pd.DataFrame(x_rows, columns=["doc_id", "timestamp", "url", "reason", "n_words"]), pd.DataFrame(sens_rows)
    # A subset run updates only its own docs' rows and keeps everyone else's.
    done = {d.doc_id for d in docs}
    for df_new, name in ((vdf, "versions_basic.csv"), (xdf, "excluded_snapshots.csv")):
        path = settings.results_dir / name
        if path.exists() and path.stat().st_size > 0:
            old = pd.read_csv(path)
            if "doc_id" in old.columns:
                df_new = pd.concat([old[~old.doc_id.isin(done)], df_new], ignore_index=True)
        df_new.to_csv(path, index=False)
    if sensitivity:  # keep the previous table when skipped
        sdf.to_csv(settings.results_dir / "noise_sensitivity.csv", index=False)
    return vdf, xdf, sdf
