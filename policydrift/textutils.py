"""Text normalization, sentence splitting and hashing shared across modules."""
from __future__ import annotations

import hashlib
import re
import unicodedata

_QUOTES = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "«": '"', "»": '"',
    "–": "-", "—": " - ", "−": "-",
    " ": " ", "​": "", "‎": "", "‏": "", "﻿": "",
}
_BULLET_RE = re.compile(r"^[ \t]*(?:[•·▪●◦‣⁃■□➢∙*+]|-(?=\s))[ \t]*", re.M)
_WS_RE = re.compile(r"[ \t\f\v]+")

MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|november|december|"
    "jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
)
_DATE_PAT = (
    rf"(?:(?:{MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"   # March 3, 2024
    rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})\.?,?\s+\d{{4}}"      # 3 March 2024
    r"|\d{4}-\d{1,2}-\d{1,2}"                                          # 2024-03-03
    r"|\d{1,2}/\d{1,2}/\d{2,4}"                                        # 3/3/2024
    rf"|(?:{MONTHS})\.?\s+\d{{4}})"                                    # March 2024
)
DATE_LINE_RE = re.compile(
    r"^.{0,40}?(?:last\s+(?:updated|modified|revised|changed)|effective(?:\s+date|\s+as\s+of|\s+on|:|\s+(?=\S*\d|(?:" + MONTHS + r")\b))"
    r"|date\s+of\s+last\s+revision|updated(?:\s+on|:)|revised(?:\s+on|:)|version\s+date)"
    rf"[^\n]{{0,40}}?{_DATE_PAT}[^\n]{{0,60}}$",
    re.I | re.M,
)


def normalize(text: str) -> str:
    """NFKC, unify quotes/dashes/bullets, collapse whitespace, keep line structure."""
    text = unicodedata.normalize("NFKC", text)
    for a, b in _QUOTES.items():
        text = text.replace(a, b)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _BULLET_RE.sub("- ", text)
    lines = [_WS_RE.sub(" ", ln).strip() for ln in text.split("\n")]
    out: list[str] = []
    for ln in lines:
        if ln and out and _is_wrapped(out[-1], ln):
            out[-1] = f"{out[-1]} {ln}"  # undo hard wrapping inside a paragraph
        elif ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


_BLOCK_START_RE = re.compile(r"^(#|- |\||\d+[.)]\s|[A-Z]\.\s|\(?[a-z0-9]{1,3}\)\s)")


def _is_wrapped(prev: str, cur: str) -> bool:
    """True when `cur` continues the sentence `prev` was cut off in (hard-wrapped source HTML)."""
    if not prev or prev.startswith(("#", "|")) or _BLOCK_START_RE.match(cur):
        return False
    if prev[-1] in ".!?:;":
        return False
    if cur[0].islower() or cur[0] in "\"'(":
        return True
    return len(prev) > 40 and (prev[-1].islower() or prev[-1] == ",")


def strip_date_lines(text: str) -> str:
    """Remove 'Last updated: ...' style lines so they do not count as changes."""
    return re.sub(r"\n{3,}", "\n\n", DATE_LINE_RE.sub("", text)).strip()


_ABBREV = r"(?:e\.g|i\.e|etc|inc|ltd|llc|co|corp|u\.s|u\.k|e\.u|no|vs|mr|mrs|ms|dr|st|sec|art|para|approx|incl)"
_SPLIT_RE = re.compile(r"(?<=[.!?;])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")
_ABBREV_END_RE = re.compile(rf"(?:\b{_ABBREV}\.|\b[A-Z]\.)$", re.I)


def split_sentences(text: str) -> list[str]:
    """Split into sentences. Each line (heading / list item / paragraph) is split separately."""
    out: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            out.append(line)
            continue
        buf = ""
        for piece in _SPLIT_RE.split(line):
            buf = f"{buf} {piece}".strip() if buf else piece
            if not _ABBREV_END_RE.search(buf):
                out.append(buf)
                buf = ""
        if buf:
            out.append(buf)
    return out


_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-]*")


def words(text: str) -> list[str]:
    return _WORD_RE.findall(text)


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


_EN_STOP = set(
    "the of and to a in that is for it as with be by on this are or not we you your our from at "
    "an have may will can if any which such us use information other these their when more about "
    "all has been do also its they how who what".split()
)


def english_ratio(text: str) -> float:
    toks = [w.lower() for w in words(text)]
    if not toks:
        return 0.0
    return sum(t in _EN_STOP for t in toks) / len(toks)


def core_text(text: str, min_words: int = 5) -> str:
    """Text used for hashing/diffing: drop short non-heading lines (menus, buttons, labels) that
    flicker between archive captures and would otherwise create fake versions."""
    keep = [ln for ln in text.split("\n") if ln.startswith("#") or len(words(ln)) >= min_words]
    return "\n".join(keep)
