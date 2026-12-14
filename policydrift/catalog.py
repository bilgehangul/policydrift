"""Request catalog: the list of known services readers pick from (catalog.yaml).

Writes site/public/data/catalog.json (for the search box) and site/api/_catalog.ts (slug -> name,
so the request API can tell a known service from free text). A catalog entry counts as tracked when
one of a tracked document's URLs is on its domain.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from .companies import load_docs
from .config import settings

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


def slug_of(name: str) -> str:
    """Same rule as the site and API: lowercase ASCII letters and digits only."""
    s = unicodedata.normalize("NFKD", name.lower())
    return re.sub(r"[^a-z0-9]+", "", s)


def _host(u: str) -> str:
    u = u if "://" in u else "https://" + u
    return (urlsplit(u).hostname or "").removeprefix("www.")


def load_catalog(path: Path | None = None) -> list[dict]:
    data = yaml.safe_load(Path(path or ROOT / "catalog.yaml").read_text(encoding="utf-8"))
    out, seen = [], set()
    for row in data["services"]:
        name, domain, sector = (str(x).strip() for x in row[:3])
        slug = slug_of(name)
        if slug in seen:
            continue
        seen.add(slug)
        out.append({"name": name, "slug": slug, "domain": domain, "sector": sector})
    return out


def tracked_map(docs=None) -> dict[str, str]:
    """host -> company_id for every tracked document URL."""
    m: dict[str, str] = {}
    for d in docs or load_docs():
        for u in d.urls:
            m.setdefault(_host(u), d.company_id)
    return m


def match_tracked(domain: str, hosts: dict[str, str]) -> str | None:
    if "/" in domain:  # a section of a bigger site (e.g. apple.com/news): never auto-matched
        return None
    for h, cid in hosts.items():
        if h == domain or h.endswith("." + domain):
            return cid
    return None


def build(site_dir: Path | None = None) -> dict:
    site = site_dir or SITE
    cat = load_catalog()
    hosts = tracked_map()
    for c in cat:
        c["tracked"] = match_tracked(c["domain"], hosts)
    (site / "public" / "data").mkdir(parents=True, exist_ok=True)
    (site / "public" / "data" / "catalog.json").write_text(
        json.dumps(sorted(cat, key=lambda c: c["name"].lower()), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (site / "api" / "_catalog.ts").write_text(
        "// Generated from catalog.yaml by `python run.py export-site`. Do not edit.\nexport const CATALOG: Record<string, string> = "
        + json.dumps({c["slug"]: c["name"] for c in cat}, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    return {"services": len(cat), "tracked": sum(1 for c in cat if c["tracked"])}
