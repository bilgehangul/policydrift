"""Paths and tunable settings. Values can be overridden in .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, default))


@dataclass(frozen=True)
class Settings:
    root: Path = ROOT
    data_dir: Path = ROOT / "data"
    results_dir: Path = ROOT / "results"
    companies_file: Path = ROOT / "companies.yaml"

    # Wayback
    study_from: str = os.getenv("STUDY_FROM", "2016")
    wayback_min_interval: float = _f("WAYBACK_MIN_INTERVAL", 1.0)  # seconds between requests (global)
    granularity: str = os.getenv("GRANULARITY", "year")  # "year" (latest snapshot per year) or "month"
    quarterly_from: int = int(os.getenv("QUARTERLY_FROM", 2027))  # from this year on, one snapshot per quarter
    prefix_cap: int = int(os.getenv("PREFIX_CAP", 3000))
    contact: str = os.getenv("CONTACT", "").strip()

    # Extraction / quality gates
    min_length_ratio: float = _f("MIN_LENGTH_RATIO", 0.30)      # vs. document median
    min_english_ratio: float = _f("MIN_ENGLISH_RATIO", 0.15)    # stopword share
    min_words: int = int(os.getenv("MIN_WORDS", 150))           # absolute floor

    # Versioning
    noise_token_threshold: float = _f("NOISE_TOKEN_THRESHOLD", 0.005)

    @property
    def user_agent(self) -> str:
        contact = f"; contact: {self.contact}" if self.contact else ""
        return f"PolicyDriftResearch/0.1 (academic research on policy changes; <=1 req/s{contact})"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def text_dir(self) -> Path:
        return self.data_dir / "text"


settings = Settings()
