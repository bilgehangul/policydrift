"""Phase 4: LLM change analysis on diff hunks (4a per-hunk labels, 4b per-pair summary) + grounding check."""
from __future__ import annotations

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

from .config import settings
from .llm_client import LLMClient, LLMError, estimate_tokens
from .textutils import split_sentences

log = logging.getLogger(__name__)

PROMPT_VERSION = "v1"
CONTEXT = 2           # sentences of context on each side
BATCH_TOKENS = 7000   # target input tokens per 4a call
GROUNDING_MIN = 90

CATEGORIES = [
    "data_collection", "data_sharing_third_parties", "data_sale_or_advertising", "ai_model_training",
    "data_retention", "user_rights_access_deletion_optout", "content_license_ip",
    "dispute_resolution_arbitration_class_action", "unilateral_changes_notice", "children_minors",
    "location_biometric_sensitive_data", "security_breach", "jurisdiction_law_enforcement",
    "account_termination", "pricing_payment_auto_renewal", "other",
]

SYSTEM_4A = f"""You analyze changes between two versions of a company's privacy policy or terms of service, for a public research project that explains to ordinary users how these documents changed.

You receive numbered change hunks. Each hunk shows the section heading, a little unchanged context, the OLD sentences (removed or replaced) and the NEW sentences (added or replacements). Classify every hunk; return exactly one entry per hunk_id.

Fields:
- category: one of {", ".join(CATEGORIES)}.
- summary: plain English, at most 25 words, saying what changed (not what the document says overall).
- impact, judged from the user's point of view:
  - worse_for_users: more data collection or sharing; broader content licenses; weaker or harder-to-use rights; longer retention; new use of user data for AI training; new arbitration clauses or class-action waivers; vaguer language that widens the company's discretion; shorter notice before changes; new fees or harder cancellation.
  - better_for_users: the reverse of the above (less collection, new rights or opt-outs, shorter retention, clearer limits on the company, longer notice).
  - neutral: clarification, rewording or reorganization with no change in what the company may do or what the user must accept.
- severity: 1 minor, 2 moderate, 3 major (how much it matters to a typical user).
- evidence_old / evidence_new: an EXACT quote (copied character for character, at most 40 words) from the OLD / NEW sentences of that hunk that shows the change; null if that side is empty.
- rationale: at most 40 words explaining the impact judgment.
- is_substantive: false for formatting, renumbering, typo fixes, link or contact-detail updates, pure reordering, or text that only moved; true otherwise. Non-substantive hunks should be neutral.

Judge only what the text says. Do not assume intent. If a hunk mixes several changes, describe the most consequential one."""

SYSTEM_4B = """You write short, plain-English summaries of how a company's privacy policy or terms of service changed between two versions, for ordinary readers. You receive the classified changes (JSON) for one version pair. Base everything only on those changes; ignore entries with is_substantive=false.

Return:
- verdict: worse (net worse for users), better, neutral (no substantive change in obligations), or mixed (significant changes in both directions).
- top_changes: up to three of the most consequential changes, each one sentence in plain English.
- what_it_means: one line, at most 30 words, "what this update really means for you"."""

SCHEMA_4A = {
    "type": "object",
    "properties": {"changes": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "hunk_id": {"type": "string"},
            "category": {"type": "string", "enum": CATEGORIES},
            "summary": {"type": "string"},
            "impact": {"type": "string", "enum": ["worse_for_users", "neutral", "better_for_users"]},
            "severity": {"type": "integer", "enum": [1, 2, 3]},
            "evidence_old": {"type": ["string", "null"]},
            "evidence_new": {"type": ["string", "null"]},
            "rationale": {"type": "string"},
            "is_substantive": {"type": "boolean"},
        },
        "required": ["hunk_id", "category", "summary", "impact", "severity", "evidence_old",
                     "evidence_new", "rationale", "is_substantive"],
        "additionalProperties": False,
    }}},
    "required": ["changes"], "additionalProperties": False,
}

SCHEMA_4B = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["worse", "neutral", "better", "mixed"]},
        "top_changes": {"type": "array", "items": {"type": "string"}},
        "what_it_means": {"type": "string"},
    },
    "required": ["verdict", "top_changes", "what_it_means"], "additionalProperties": False,
}


@dataclass
class Hunk:
    hunk_id: str
    heading: str
    before: list[str]
    old: list[str]
    new: list[str]
    after: list[str]

    def render(self) -> str:
        ctx_b = " ".join(self.before)
        ctx_a = " ".join(self.after)
        old = "\n".join(f"  - {s}" for s in self.old) or "  (none)"
        new = "\n".join(f"  + {s}" for s in self.new) or "  (none)"
        return (f"### {self.hunk_id}\nSection: {self.heading or '(top of document)'}\n"
                f"Context before: {ctx_b or '(none)'}\nOLD:\n{old}\nNEW:\n{new}\nContext after: {ctx_a or '(none)'}\n")


def _heading_at(sents: list[str], idx: int) -> str:
    for s in reversed(sents[:idx + 1]):
        if s.startswith("#"):
            return s.lstrip("# ").strip()
    return ""


def build_hunks(old_text: str, new_text: str, merge_gap: int = 2) -> list[Hunk]:
    """Changed sentence runs with ±CONTEXT sentences of context; runs separated by <= merge_gap equal
    sentences are merged so one edit is not split across hunks."""
    a, b = split_sentences(old_text), split_sentences(new_text)
    ops = [op for op in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal"]
    groups: list[list[tuple]] = []
    for op in ops:
        if groups and op[1] - groups[-1][-1][2] <= merge_gap and op[3] - groups[-1][-1][4] <= merge_gap:
            groups[-1].append(op)
        else:
            groups.append([op])
    hunks = []
    for n, g in enumerate(groups, 1):
        i1, i2, j1, j2 = g[0][1], g[-1][2], g[0][3], g[-1][4]
        hunks.append(Hunk(
            hunk_id=f"h{n}", heading=_heading_at(b, max(j1 - 1, 0)) or _heading_at(a, max(i1 - 1, 0)),
            before=b[max(0, j1 - CONTEXT):j1], old=a[i1:i2], new=b[j1:j2], after=b[j2:j2 + CONTEXT]))
    return hunks


def batch_hunks(hunks: list[Hunk], budget: int = BATCH_TOKENS) -> list[list[Hunk]]:
    batches, cur, size = [], [], 0
    for h in hunks:
        t = estimate_tokens(h.render())
        if cur and size + t > budget:
            batches.append(cur)
            cur, size = [], 0
        cur.append(h)
        size += t
    if cur:
        batches.append(cur)
    return batches


def grounded(quote: str | None, text: str) -> bool | None:
    if not quote:
        return None
    return fuzz.partial_ratio(quote.lower(), text.lower()) >= GROUNDING_MIN


# ---------------- versions on disk ----------------
def version_texts(doc_id: str) -> list[tuple[int, str, str]]:
    vdir = settings.text_dir / doc_id / "versions"
    out = []
    for p in sorted(vdir.glob("v*.txt")):
        idx, ts = p.stem[1:].split("_", 1)
        out.append((int(idx), ts, p.read_text(encoding="utf-8")))
    return out


def pairs_for(doc_id: str):
    vs = version_texts(doc_id)
    for (i, ts_a, a), (j, ts_b, b) in zip(vs, vs[1:]):
        yield i, ts_a, a, j, ts_b, b


def estimate(doc_ids: list[str], keys: int, tpm_per_key: float = 45000) -> pd.DataFrame:
    rows = []
    for d in doc_ids:
        tok, n_pairs, n_hunks = 0, 0, 0
        for _, _, a, _, _, b in pairs_for(d):
            hs = build_hunks(a, b)
            n_pairs += 1
            n_hunks += len(hs)
            for batch in batch_hunks(hs):
                inp = estimate_tokens(SYSTEM_4A, *(h.render() for h in batch))
                tok += inp + 150 * len(batch)  # ~150 output tokens per hunk
            tok += 1500 * (n_pairs > 0)  # 4b calls are small
        tok += 1500 * max(n_pairs - 1, 0)
        rows.append({"doc_id": d, "pairs": n_pairs, "hunks": n_hunks, "est_tokens": tok,
                     "minutes_1key": round(tok / tpm_per_key, 1)})
    df = pd.DataFrame(rows)
    df["minutes_pool"] = (df["minutes_1key"] / max(keys, 1)).round(1)
    return df


# ---------------- run ----------------
def analyze_pair(llm: LLMClient, doc_id: str, i: int, ts_a: str, a: str, j: int, ts_b: str, b: str) -> tuple[list[dict], dict]:
    hunks = build_hunks(a, b)
    by_id = {h.hunk_id: h for h in hunks}
    changes: list[dict] = []
    for bi, batch in enumerate(batch_hunks(hunks)):
        user = (f"Document: {doc_id.replace('__', ' ')}\nOLD version captured {ts_a[:8]}, NEW version captured {ts_b[:8]}.\n\n"
                + "\n".join(h.render() for h in batch))
        bh = hashlib.sha1(user.encode()).hexdigest()[:10]
        res = llm.complete(SYSTEM_4A, user, SCHEMA_4A, tag=f"4a_{PROMPT_VERSION}_{doc_id}_v{i}-v{j}_b{bi}_{bh}")
        want = {h.hunk_id for h in batch}
        for c in res["changes"]:
            if c["hunk_id"] not in want:
                continue
            h = by_id[c["hunk_id"]]
            go, gn = grounded(c["evidence_old"], " ".join(h.old) or a), grounded(c["evidence_new"], " ".join(h.new) or b)
            c.update(doc_id=doc_id, from_v=i, to_v=j, from_ts=ts_a, to_ts=ts_b, heading=h.heading,
                     grounded_old=go, grounded_new=gn, grounded=(go is not False and gn is not False),
                     prompt_version=PROMPT_VERSION)
            changes.append(c)
        missing = want - {c["hunk_id"] for c in res["changes"]}
        if missing:
            log.warning("%s v%d-v%d: model skipped hunks %s", doc_id, i, j, sorted(missing))
    keep = [{k: c[k] for k in ("category", "summary", "impact", "severity", "is_substantive")}
            for c in changes if c["grounded"]]
    summary = {"verdict": "neutral", "top_changes": [], "what_it_means": "No substantive changes."}
    if any(c["is_substantive"] for c in keep):
        summary = llm.complete(SYSTEM_4B, f"Document: {doc_id.replace('__', ' ')} ({ts_a[:8]} → {ts_b[:8]})\n"
                               + json.dumps(keep, ensure_ascii=False), SCHEMA_4B,
                               tag=f"4b_{PROMPT_VERSION}_{doc_id}_v{i}-v{j}", max_tokens=2000)
    pair = {"doc_id": doc_id, "from_v": i, "to_v": j, "from_ts": ts_a, "to_ts": ts_b, "n_hunks": len(hunks),
            "n_substantive": sum(c["is_substantive"] for c in changes), "verdict": summary["verdict"],
            "top_changes": json.dumps(summary["top_changes"], ensure_ascii=False),
            "what_it_means": summary["what_it_means"], "prompt_version": PROMPT_VERSION}
    return changes, pair


def run(doc_ids: list[str], llm: LLMClient, workers: int = 4) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rate every version pair (cached pairs cost nothing). Failed pairs are retried once, one at a time;
    a pair that still fails keeps its previous rating if the versions are unchanged. `run.failed` lists the rest."""
    jobs = [(d, *p) for d in doc_ids for p in pairs_for(d)]
    all_changes, all_pairs, failed = [], [], []

    def collect(job, fut):
        try:
            ch, pr = fut.result()
            all_changes.extend(ch)
            all_pairs.append(pr)
        except Exception as e:  # noqa: BLE001  one bad pair must not stop the run
            failed.append((job, f"{type(e).__name__}: {e}"))

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [(job, ex.submit(analyze_pair, llm, *job)) for job in jobs]
        for job, fut in futs:
            collect(job, fut)
    retry, failed = failed, []
    for job, err in retry:
        log.warning("retrying %s v%s-v%s after: %s", job[0], job[1], job[4], err)
        with ThreadPoolExecutor(max_workers=1) as ex:
            collect(job, ex.submit(analyze_pair, llm, *job))

    old_c = pd.read_csv(settings.results_dir / "llm_changes.csv") if (settings.results_dir / "llm_changes.csv").exists() else None
    old_p = pd.read_csv(settings.results_dir / "llm_pairs.csv") if (settings.results_dir / "llm_pairs.csv").exists() else None
    kept_c, kept_p, still = [], [], []
    for job, err in failed:
        d, i, ts_a, _, j, ts_b, _ = job
        def same(df):
            return (df.doc_id == d) & (df.from_v == i) & (df.to_v == j) & (df.from_ts.astype(str) == str(ts_a)) & (df.to_ts.astype(str) == str(ts_b))
        if old_p is not None and same(old_p).any():
            kept_p.append(old_p[same(old_p)])
            if old_c is not None:
                kept_c.append(old_c[same(old_c)])
            log.error("pair failed, kept previous rating: %s v%d-v%d: %s", d, i, j, err)
        else:
            still.append(f"{d} v{i}-v{j}: {err}")
            log.error("pair failed, no previous rating: %s v%d-v%d: %s", d, i, j, err)
    run.failed = still

    cdf = pd.concat([pd.DataFrame([{k: v for k, v in c.items() if k != "_usage"} for c in all_changes]), *kept_c], ignore_index=True)
    pdf = pd.concat([pd.DataFrame(all_pairs), *kept_p], ignore_index=True)
    from .pipeline import _merge_write
    done = set(doc_ids)
    _merge_write(cdf, settings.results_dir / "llm_changes.csv", done)
    _merge_write(pdf, settings.results_dir / "llm_pairs.csv", done)
    return cdf, pdf


run.failed = []
