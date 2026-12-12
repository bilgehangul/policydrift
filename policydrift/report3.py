"""Checkpoint 3 report: prompts, sample change cards, grounding/self-consistency, known events."""
from __future__ import annotations

import pandas as pd

from . import analysis as A
from .config import settings

KNOWN = [("zoom__terms", "2023", "Zoom ToS AI-training clause (~Aug 2023)"),
         ("google__privacy", "2023", "Google: public data for AI training (~Jul 2023)"),
         ("anthropic__terms", "2025", "Anthropic consumer terms: training on chats unless opted out (~Aug-Sep 2025)"),
         ("anthropic__privacy", "2025", "Anthropic privacy policy, same change"),
         ("meta__privacy", "2024", "Meta privacy updates related to AI (~2024)")]


def build(out, extra: dict | None = None) -> None:
    c = pd.read_csv(settings.results_dir / "llm_changes.csv", dtype={"from_ts": str, "to_ts": str})
    p = pd.read_csv(settings.results_dir / "llm_pairs.csv", dtype={"from_ts": str, "to_ts": str})
    s = c[c.is_substantive]
    L = ["# Checkpoint 3: LLM change analysis (pilot)\n"]
    L.append(f"Model `{extra.get('model', '')}` via APIM, prompt version `{A.PROMPT_VERSION}`. "
             f"{len(p)} version pairs, {len(c)} classified hunks ({len(s)} substantive).\n")
    L.append("## Quality numbers\n")
    L.append(f"- Grounding check (rapidfuzz partial ratio ≥ {A.GROUNDING_MIN}): **{(~c.grounded).mean():.1%} failed** "
             f"({int((~c.grounded).sum())} of {len(c)})")
    for k, v in (extra or {}).items():
        if k != "model":
            L.append(f"- {k}: {v}")
    L.append(f"- Impact of substantive changes: " + ", ".join(f"{k} {v}" for k, v in s.impact.value_counts().items()))
    L.append(f"- Pair verdicts: " + ", ".join(f"{k} {v}" for k, v in p.verdict.value_counts().items()) + "\n")
    L.append("## Known events in the pilot\n")
    for d, yr, label in KNOWN:
        r = p[(p.doc_id == d) & (p.to_ts.str[:4] == yr)]
        if r.empty:
            L.append(f"- **{label}**: no version pair ending in {yr}\n")
            continue
        x = r.iloc[0]
        ai = s[(s.doc_id == d) & (s.to_ts.str[:4] == yr) & (s.category == "ai_model_training")]
        L.append(f"- **{label}** → pair {x.from_ts[:8]}→{x.to_ts[:8]}: verdict **{x.verdict}**; "
                 f"{len(ai)} AI-training change(s) ({', '.join(ai.impact) or 'none'}). _{x.what_it_means}_")
    L.append("\n## 15 sample change cards (random, mixed impact)\n")
    picks = pd.concat([s[s.impact == "worse_for_users"].sample(6, random_state=1),
                       s[s.impact == "better_for_users"].sample(5, random_state=1),
                       s[s.impact == "neutral"].sample(4, random_state=1)])
    for _, x in picks.iterrows():
        L.append(f"### {x.doc_id} · {x.from_ts[:4]}→{x.to_ts[:4]} · {x.category} · **{x.impact}** (severity {x.severity})\n")
        L.append(f"**Summary:** {x.summary}\n")
        L.append(f"- Old: {('“' + str(x.evidence_old) + '”') if pd.notna(x.evidence_old) else '—'}")
        L.append(f"- New: {('“' + str(x.evidence_new) + '”') if pd.notna(x.evidence_new) else '—'}")
        L.append(f"- Why: {x.rationale}\n")
    L.append("## Prompts (verbatim)\n\n### 4a system prompt\n\n```text\n" + A.SYSTEM_4A + "\n```\n")
    L.append("### 4b system prompt\n\n```text\n" + A.SYSTEM_4B + "\n```\n")
    out.write_text("\n".join(L), encoding="utf-8")
