"""HTML -> clean policy text, 'last updated' metadata, and per-snapshot quality gates."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date, datetime

import trafilatura
from bs4 import BeautifulSoup, UnicodeDammit

from .config import settings
from .textutils import DATE_LINE_RE, MONTHS, core_text, english_ratio, normalize, strip_date_lines, words

log = logging.getLogger(__name__)
logging.getLogger("trafilatura").setLevel(logging.ERROR)
logging.getLogger("readability").setLevel(logging.ERROR)

# Lines that are page chrome rather than policy text.
_CHROME_LINE_RE = re.compile(
    r"^(?:skip to (?:main )?content|cookie (?:settings|preferences)|accept(?: all)?(?: cookies)?|"
    r"reject all|manage (?:cookies|preferences)|select (?:your )?(?:language|region|country)|"
    r"back to top|print(?: this page)?|share|related (?:links|articles)|was this (?:article|page) helpful\??|"
    r"yes|no|english|español|deutsch|français|日本語|한국어|中文.*)$",
    re.I,
)

_PROBLEM_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("not_found", re.compile(r"\b(?:404|page not found|page (?:isn't|is not|cannot be) (?:available|found)|"
                             r"this page (?:doesn't|does not) exist|sorry, (?:this|that) page|content (?:isn't|is not) available)\b", re.I)),
    ("login_wall", re.compile(r"\b(?:log ?in|sign ?in) to (?:continue|see|view)|you must (?:log|sign) in|please (?:log|sign) in\b", re.I)),
    ("consent_page", re.compile(r"before you continue to|we value your privacy\.? *(?:we|click)|consent\.google|"
                                r"your choices regarding cookies on this site", re.I)),
    ("region_page", re.compile(r"\b(?:choose|select) (?:your )?(?:country|region|location)\b|"
                               r"not available in your (?:country|region)", re.I)),
    ("js_required", re.compile(r"(?:enable|turn on) javascript|javascript is (?:disabled|required)|"
                               r"this (?:site|app) requires javascript", re.I)),
    ("bot_block", re.compile(r"access denied|are you a robot|verify you are (?:a )?human|captcha|request unsuccessful", re.I)),
]


@dataclass
class Extracted:
    text: str                 # normalized text (with date lines, for display/metadata)
    compare_text: str         # normalized text with 'last updated' lines stripped (for hashing/diffs)
    last_updated: str | None  # ISO date parsed from the document, if any
    method: str               # trafilatura | readability | none
    n_words: int
    problem: str | None       # quality-gate reason, or None if OK (length-vs-median applied later)


def decode_html(raw: bytes) -> str:
    dammit = UnicodeDammit(raw, is_html=True)
    return dammit.unicode_markup or raw.decode("utf-8", errors="replace")


def _readability_text(html: str) -> str:
    from readability import Document
    try:
        summary = Document(html).summary(html_partial=True)
    except Exception:  # readability raises on odd markup
        return ""
    soup = BeautifulSoup(summary, "lxml")
    for tag in soup(["nav", "footer", "header", "script", "style", "aside", "form"]):
        tag.decompose()
    blocks = []
    for el in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "td"]):
        t = el.get_text(" ", strip=True)
        if not t:
            continue
        if el.name.startswith("h"):
            t = "#" * int(el.name[1]) + " " + t
        elif el.name == "li":
            t = "- " + t
        blocks.append(t)
    return "\n".join(blocks)


def _drop_chrome(text: str) -> str:
    return "\n".join(ln for ln in text.split("\n") if not _CHROME_LINE_RE.match(ln.strip().lstrip("#- ").strip()))


def extract_main_text(html: str, url: str | None = None) -> tuple[str, str]:
    """Return (raw_text, method). Trafilatura first (markdown keeps headings), readability fallback."""
    txt = trafilatura.extract(
        html, url=url, output_format="markdown", include_comments=False, include_tables=True,
        include_links=False, include_images=False, favor_recall=True, deduplicate=False,
    ) or ""
    method = "trafilatura"
    rb = ""
    if len(words(txt)) < settings.min_words:
        rb = _readability_text(html)
        if len(words(rb)) > len(words(txt)):
            txt, method = rb, "readability"
    if not txt.strip():
        method = "none"
    return txt, method


_DATE_FORMATS = ["%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y", "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%B %Y", "%b %Y"]
_DATE_IN_LINE_RE = re.compile(
    rf"((?:{MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})\.?,?\s+\d{{4}}"
    rf"|\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}/\d{{1,2}}/\d{{2,4}}|(?:{MONTHS})\.?\s+\d{{4}})",
    re.I,
)


def _parse_date(s: str) -> date | None:
    s = re.sub(r"(\d)(st|nd|rd|th)", r"\1", s, flags=re.I).replace(",", " ").replace(".", " ")
    s = re.sub(r"\bsept\b", "sep", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_last_updated(text: str) -> str | None:
    """Find the first 'Last updated / Effective date' line and parse its date (ISO)."""
    for m in DATE_LINE_RE.finditer(text):
        dm = _DATE_IN_LINE_RE.search(m.group(0))
        if dm and (d := _parse_date(dm.group(1))) and 1995 <= d.year <= date.today().year + 1:
            return d.isoformat()
    return None


def _date_from_page(html: str) -> str | None:
    """Fallback: the 'Effective/Last updated' line often sits in a header that main-text extraction drops."""
    try:
        soup = BeautifulSoup(html, "lxml")
        for bad in soup(["script", "style", "noscript"]):
            bad.decompose()
        lines = [ln.strip() for ln in soup.get_text("\n").splitlines() if ln.strip()]
        # Join a bare label ("Effective", "Last updated:") with the following line holding the date.
        joined = [f"{a} {b}" if _BARE_LABEL_RE.fullmatch(a) else a for a, b in zip(lines, lines[1:] + [""])]
        return parse_last_updated(normalize("\n".join(joined)))
    except Exception:
        return None


_BARE_LABEL_RE = re.compile(r"(?i)(last\s+(updated|modified|revised)|effective(\s+date)?|updated|revised)\s*:?")


def detect_problem(text: str, n_words: int) -> str | None:
    """Content-level quality gates (length-vs-median is applied later, per document)."""
    if n_words < settings.min_words:
        head = text[:3000]
        for reason, pat in _PROBLEM_PATTERNS:
            if pat.search(head):
                return reason
        return "too_short"
    if english_ratio(text) < settings.min_english_ratio:
        return "not_english"
    # Long pages can still be error/consent interstitials: check only the opening.
    head = text[:600]
    for reason, pat in _PROBLEM_PATTERNS:
        if reason in ("not_found", "login_wall", "consent_page") and pat.search(head) and n_words < 600:
            return reason
    return None


def cut_at(text: str, stop_patterns: list[str], skip_lines: int = 15) -> str:
    """Keep text up to the first line (after the first `skip_lines`) matching any stop pattern.
    Used for pages that stack several documents, e.g. one terms page holding US, EU and Australian versions."""
    if not stop_patterns:
        return text
    rx = re.compile("|".join(f"(?:{p})" for p in stop_patterns), re.I)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if i >= skip_lines and rx.search(line):
            return "\n".join(lines[:i]).rstrip()
    return text


def extract(raw: bytes | str, url: str | None = None, stop_at: list[str] | None = None) -> Extracted:
    html = raw if isinstance(raw, str) else decode_html(raw)
    txt, method = extract_main_text(html, url)
    text = cut_at(normalize(_drop_chrome(normalize(txt))), stop_at or [])
    compare = core_text(strip_date_lines(text))
    n = len(words(compare))
    return Extracted(
        text=text, compare_text=compare, last_updated=parse_last_updated(text) or _date_from_page(html),
        method=method, n_words=n, problem=detect_problem(compare, n),
    )
