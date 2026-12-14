"""Wayback Machine access: CDX discovery + raw snapshot fetch, with disk cache and polite rate limit."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import logging
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx

from .config import settings

log = logging.getLogger(__name__)

CDX_URL = "https://web.archive.org/cdx/search/cdx"
FIELDS = "timestamp,original,statuscode,digest,mimetype"


class RateLimiter:
    """Global minimum interval between requests (thread-safe)."""

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            delay = self._last + self.min_interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()

    def penalize(self, seconds: float) -> None:
        """Pause ALL workers (used on 429/503 so concurrency never hammers the archive)."""
        with self._lock:
            self._last = max(self._last, time.monotonic() + seconds - self.min_interval)


class WaybackError(RuntimeError):
    pass


@dataclass
class Snapshot:
    timestamp: str
    original: str
    digest: str
    source_url: str  # which configured URL produced this row

    @property
    def month(self) -> str:
        return self.timestamp[:6]

    @property
    def year(self) -> str:
        return self.timestamp[:4]

    @property
    def slot(self) -> str:
        """Sampling slot: the year before settings.quarterly_from, a quarter (e.g. 2027Q2) from then on.
        Closed slots never change, so version numbers (and the site's change ids) stay stable."""
        y = int(self.year)
        if y < settings.quarterly_from:
            return self.year
        return f"{y}Q{(int(self.timestamp[4:6]) - 1) // 3 + 1}"

    @property
    def archive_url(self) -> str:
        return f"https://web.archive.org/web/{self.timestamp}id_/{self.original}"


class WaybackClient:
    def __init__(self, cache_dir: Path | None = None, min_interval: float | None = None,
                 user_agent: str | None = None, max_retries: int = 6, offline: bool = False):
        self.cache_dir = Path(cache_dir or settings.cache_dir)
        self.limiter = RateLimiter(settings.wayback_min_interval if min_interval is None else min_interval)
        self.max_retries = max_retries
        self.offline = offline
        self.requests_made = 0
        self._count_lock = threading.Lock()
        self._http = httpx.Client(
            headers={"User-Agent": user_agent or settings.user_agent},
            timeout=httpx.Timeout(90.0, connect=30.0),
            follow_redirects=True,
        )

    # ---------- low-level ----------
    def _get(self, url: str, params: dict | None = None) -> httpx.Response:
        if self.offline:
            raise WaybackError(f"offline mode: not fetching {url}")
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            self.limiter.wait()
            with self._count_lock:
                self.requests_made += 1
            try:
                r = self._http.get(url, params=params)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                last_exc = e
                self._backoff(attempt, None)
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                last_exc = WaybackError(f"HTTP {r.status_code} for {url}")
                if r.status_code in (429, 503):
                    self.limiter.penalize(10.0 * (attempt + 1))
                self._backoff(attempt, r.headers.get("Retry-After"))
                continue
            return r
        raise WaybackError(f"giving up on {url}: {last_exc}")

    @staticmethod
    def _backoff(attempt: int, retry_after: str | None) -> None:
        if retry_after and retry_after.isdigit():
            delay = float(retry_after)
        else:
            delay = min(120.0, 2.0 * 2 ** attempt) * (0.5 + random.random())
        log.warning("backing off %.1fs (attempt %d)", delay, attempt + 1)
        time.sleep(delay)

    # ---------- CDX ----------
    def _cdx_cache_path(self, params: dict) -> Path:
        key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
        return self.cache_dir / "cdx" / f"{key}.json"

    def cdx(self, url: str, *, from_: str | None = None, match_type: str | None = None,
            limit: int | None = None, status_filter: bool = True, collapse: str | None = "digest") -> list[dict]:
        params: dict = {"url": url, "output": "json", "fl": FIELDS, "from": from_ or settings.study_from}
        filters = ["mimetype:text/html"]
        if status_filter:
            filters.insert(0, "statuscode:200")
        params["filter"] = filters
        if collapse:
            params["collapse"] = collapse
        if match_type:
            params["matchType"] = match_type
        if limit:
            params["limit"] = str(limit)
        path = self._cdx_cache_path(params)
        max_age_h = float(os.getenv("CDX_MAX_AGE_HOURS", "0") or 0)  # 0 = cache forever; `update` sets ~20h
        if path.exists() and (not max_age_h or time.time() - path.stat().st_mtime < max_age_h * 3600):
            return json.loads(path.read_text(encoding="utf-8"))
        r = self._get(CDX_URL, params=params)
        if r.status_code != 200:
            raise WaybackError(f"CDX HTTP {r.status_code} for {url}")
        rows = parse_cdx(r.text)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows), encoding="utf-8")
        return rows

    # ---------- snapshot fetch ----------
    def raw_path(self, doc_id: str, ts: str) -> Path:
        return settings.raw_dir / doc_id / f"{ts}.html.gz"

    def fetch(self, doc_id: str, snap: Snapshot) -> bytes:
        path = self.raw_path(doc_id, snap.timestamp)
        if path.exists():
            return gzip.decompress(path.read_bytes())
        r = self._get(snap.archive_url)
        if r.status_code != 200:
            raise WaybackError(f"snapshot HTTP {r.status_code}: {snap.archive_url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(r.content))
        tmp.replace(path)  # atomic: an interrupted run never leaves a half-written file
        return r.content

    def close(self) -> None:
        self._http.close()


def parse_cdx(body: str) -> list[dict]:
    body = body.strip()
    if not body:
        return []
    data = json.loads(body)
    if not data:
        return []
    header, *rows = data
    return [dict(zip(header, row)) for row in rows]


# ---------- URL helpers ----------
def url_variants(url: str) -> list[str]:
    """Alternative spellings to try when a URL yields nothing (trailing slash, www, scheme)."""
    parts = urlsplit(url)
    host, path = parts.netloc, parts.path or "/"
    hosts = [host, host[4:] if host.startswith("www.") else "www." + host]
    paths = [path, path.rstrip("/") if path.endswith("/") and path != "/" else path + "/"]
    out = []
    for scheme in ("https", "http"):
        for h in hosts:
            for p in paths:
                v = urlunsplit((scheme, h, p, parts.query, ""))
                if v != url and v not in out:
                    out.append(v)
    return out


def _canon(u: str) -> tuple[str, str]:
    p = urlsplit(u if "://" in u else "https://" + u)
    host = p.netloc.lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host, (p.path.rstrip("/") or "/").lower()


def same_page(target: str, candidate: str) -> bool:
    """For prefix-query results: same host + path (query ignored, trailing slash ignored)."""
    return _canon(target) == _canon(candidate)


# ---------- discovery ----------
def discover_url(client: WaybackClient, url: str) -> tuple[list[dict], str]:
    """Return (rows, method) for one configured URL, trying variants and a capped prefix query."""
    rows = client.cdx(url)
    if rows:
        return rows, "exact"
    for v in url_variants(url)[:3]:  # https alt-slash, https alt-www, https alt-www+slash
        rows = client.cdx(v)
        if rows:
            return rows, f"variant:{v}"
    if not urlsplit(url).query:
        rows = client.cdx(url.rstrip("/"), match_type="prefix", limit=settings.prefix_cap)
        rows = [r for r in rows if same_page(url, r["original"])]
        if rows:
            return rows, "prefix"
    return [], "none"


def merge_and_thin(rows_by_url: list[tuple[str, list[dict]]]) -> list[Snapshot]:
    """Merge rows from several URLs (priority = list order) and keep one snapshot per month.

    Within a month the highest-priority URL wins; within that URL, the earliest snapshot.
    """
    best: dict[str, tuple[int, Snapshot]] = {}
    for prio, (src, rows) in enumerate(rows_by_url):
        for r in rows:
            s = Snapshot(r["timestamp"], r["original"], r.get("digest", ""), src)
            cur = best.get(s.month)
            if cur is None or prio < cur[0] or (prio == cur[0] and s.timestamp < cur[1].timestamp):
                best[s.month] = (prio, s)
    return [best[m][1] for m in sorted(best)]


def thin_yearly(rows_by_url: list[tuple[str, list[dict]]], n_candidates: int = 4) -> list[list[Snapshot]]:
    """One slot per calendar year (per quarter from settings.quarterly_from): candidates ordered by
    URL priority, then latest first.

    candidates[0] is the planned snapshot (latest capture of the year from the highest-priority URL
    that has one); the rest are fallbacks used only if it fails a content check.
    """
    by_year: dict[str, list[tuple[int, Snapshot]]] = {}
    for prio, (src, rows) in enumerate(rows_by_url):
        for r in rows:
            s = Snapshot(r["timestamp"], r["original"], r.get("digest", ""), src)
            by_year.setdefault(s.slot, []).append((prio, s))
    out = []
    for y in sorted(by_year):
        cands = sorted(by_year[y], key=lambda t: (t[0], -int(t[1].timestamp)))
        out.append([s for _, s in cands[:n_candidates]])
    return out


def redirect_target(client: WaybackClient, url: str) -> str | None:
    """Location header of the most recent archived 3xx capture of `url`, if any."""
    tail = client.cdx(url, status_filter=False, collapse=None, limit=-5)
    redirects = [r for r in tail if r["statuscode"].startswith("3")]
    if not redirects:
        return None
    r = redirects[-1]
    client.limiter.wait()
    client.requests_made += 1
    resp = client._http.get(f"https://web.archive.org/web/{r['timestamp']}id_/{r['original']}", follow_redirects=False)
    loc = resp.headers.get("location") or resp.headers.get("x-archive-orig-location")
    if loc and "/web/" in loc and ("web.archive.org" in loc or loc.startswith("/web/")):
        loc = loc.split("/web/", 1)[1].split("/", 1)[1]  # archive-rewritten -> original URL
    return loc
