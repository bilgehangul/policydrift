"""Load companies.yaml into simple records."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .config import settings


def norm_url(u: str) -> str:
    u = u.strip()
    return u if u.startswith(("http://", "https://")) else "https://" + u


@dataclass
class Doc:
    company_id: str
    company: str
    sector: str
    doc_type: str
    urls: list[str] = field(default_factory=list)
    same_as: str | None = None
    pilot: bool = False
    stop_at: list[str] = field(default_factory=list)  # regexes: cut the text at the first matching line

    @property
    def doc_id(self) -> str:
        return f"{self.company_id}__{self.doc_type}"

    @property
    def source_doc_id(self) -> str:
        """doc_id whose snapshots this doc uses (differs when same_as is set)."""
        return self.same_as.replace("/", "__") if self.same_as else self.doc_id


def load_docs(path: Path | None = None) -> list[Doc]:
    data = yaml.safe_load(Path(path or settings.companies_file).read_text(encoding="utf-8"))
    docs: list[Doc] = []
    for c in data["companies"]:
        for doc_type, d in c["docs"].items():
            docs.append(Doc(
                company_id=c["id"], company=c["name"], sector=c["sector"], doc_type=doc_type,
                urls=[norm_url(u) for u in d.get("urls", [])], same_as=d.get("same_as"),
                pilot=bool(c.get("pilot", False)), stop_at=list(d.get("stop_at", []) or []),
            ))
    return docs


def select(docs: list[Doc], companies: list[str] | None = None, pilot: bool = False) -> list[Doc]:
    if pilot:
        docs = [d for d in docs if d.pilot]
    if companies:
        wanted = {c.lower() for c in companies}
        docs = [d for d in docs if d.company_id.lower() in wanted]
    return docs
