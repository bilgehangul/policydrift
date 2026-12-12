"""Group per-snapshot texts into versions: quality exclusion, hashing, noise merging."""
from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass, field

from .config import settings
from .diffing import compare


@dataclass
class SnapText:
    doc_id: str
    timestamp: str
    url: str
    compare_text: str
    n_words: int
    hash: str
    last_updated: str | None = None
    problem: str | None = None
    method: str = ""


@dataclass
class Version:
    doc_id: str
    version_idx: int
    hash: str
    first_seen: str          # Wayback timestamp of first snapshot with this text
    last_seen: str
    url: str
    n_words: int
    last_updated: str | None
    n_snapshots: int = 1
    n_noise_merged: int = 0  # snapshots with tiny diffs folded into this version
    reverts_to: int | None = None  # set when text equals an earlier (non-adjacent) version
    text: str = field(default="", repr=False)

    def row(self) -> dict:
        d = asdict(self)
        d.pop("text")
        return d


@dataclass
class Exclusion:
    doc_id: str
    timestamp: str
    url: str
    reason: str
    n_words: int


def apply_quality_gates(snaps: list[SnapText], min_length_ratio: float | None = None
                        ) -> tuple[list[SnapText], list[Exclusion]]:
    ratio = settings.min_length_ratio if min_length_ratio is None else min_length_ratio
    excluded = [Exclusion(s.doc_id, s.timestamp, s.url, s.problem, s.n_words) for s in snaps if s.problem]
    ok = [s for s in snaps if not s.problem]
    if ok:
        med = statistics.median(s.n_words for s in ok)
        short = [s for s in ok if s.n_words < ratio * med]
        excluded += [Exclusion(s.doc_id, s.timestamp, s.url, f"short_vs_median({s.n_words}<{ratio:.0%}x{med:.0f})", s.n_words)
                     for s in short]
        ok = [s for s in ok if s.n_words >= ratio * med]
    return sorted(ok, key=lambda s: s.timestamp), sorted(excluded, key=lambda e: e.timestamp)


def is_noise(old_text: str, new_text: str, threshold: float) -> bool:
    st = compare(old_text, new_text)
    return st.pct_changed < threshold and not st.has_sentence_change


def build_versions(snaps: list[SnapText], noise_threshold: float | None = None,
                   min_length_ratio: float | None = None) -> tuple[list[Version], list[Exclusion]]:
    thr = settings.noise_token_threshold if noise_threshold is None else noise_threshold
    ok, excluded = apply_quality_gates(snaps, min_length_ratio)
    versions: list[Version] = []
    noise_cache: dict[tuple[str, str], bool] = {}
    for s in ok:
        cur = versions[-1] if versions else None
        if cur and s.hash == cur.hash:
            cur.last_seen, cur.n_snapshots = s.timestamp, cur.n_snapshots + 1
            continue
        if cur and thr > 0:
            key = (cur.hash, s.hash)
            if key not in noise_cache:
                noise_cache[key] = is_noise(cur.text, s.compare_text, thr)
            if noise_cache[key]:
                cur.last_seen, cur.n_noise_merged = s.timestamp, cur.n_noise_merged + 1
                continue
        reverts = next((v.version_idx for v in versions[:-1] if v.hash == s.hash), None)
        versions.append(Version(
            doc_id=s.doc_id, version_idx=len(versions), hash=s.hash, first_seen=s.timestamp,
            last_seen=s.timestamp, url=s.url, n_words=s.n_words, last_updated=s.last_updated,
            reverts_to=reverts, text=s.compare_text,
        ))
    return versions, excluded


def threshold_sensitivity(snaps: list[SnapText], thresholds=(0.0, 0.001, 0.0025, 0.005, 0.01, 0.02)) -> dict[float, int]:
    return {t: len(build_versions(snaps, noise_threshold=t)[0]) for t in thresholds}
