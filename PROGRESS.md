# Progress log

| Checkpoint | Status |
|---|---|
| Stage A: scaffold + data-collection code | ✅ built, 31 offline tests passing |
| 🛑 Checkpoint 1: data-side code review | ✅ approved (11,118 monthly snapshots across 118 docs) |
| Stage B: pilot fetch/extract/version (Google, Meta, Zoom, Xfinity, Anthropic) | ✅ 1,055/1,056 snapshots fetched, extracted, versioned |
| 🛑 Checkpoint 2 | ✅ approved (yearly sampling) |
| Stage C: LLM layer (pilot) | ✅ 73 pairs / 778 hunks; `results/checkpoint3_report.md` |
| 🛑 Checkpoint 3 | ⏳ waiting for user review |
| Stage D: site | 🟡 built early on sample data (Redline design, see below) |
| Stage E: full run | not started |
| Stage F: publish | not started |

## Decisions made (Stage A)

- **Python 3.14** in `.venv` (spec says 3.11+). Install: `python -m venv .venv && .venv/Scripts/pip install -r requirements.txt`.
- **Docs that reuse another doc:** `youtube/privacy` → `google/privacy`, `primevideo/privacy` → `amazon/privacy` (`same_as` in YAML; fetched once).
- **URL merging:** all URLs of a doc are queried; per month the first-listed URL wins (current URL beats historical).
- **Monthly thinning:** earliest snapshot in each month from the winning URL.
- **Noise rule:** a new hash counts as noise (merged into the current version) only if `<0.5%` of words changed **and** no whole sentence was added or removed. Configurable via `NOISE_TOKEN_THRESHOLD`; `results/noise_sensitivity.csv` reports version counts at 0 / 0.1 / 0.25 / 0.5 / 1 / 2%.
- **Reverts** (A→B→A, often A/B tests or extraction flips) are kept as versions but flagged with `reverts_to`.
- **Language gate:** English-stopword share < 0.15 → `not_english` (no extra dependency).
- **Verizon terms:** spec URL (`terms-conditions/overview`) is likely a hub page; added the Wireless Customer Agreement first.
- **Redirect-following:** added current URLs found via archived 3xx Location headers (`results/redirect_targets.csv`) for Snapchat, Midjourney, Roblox, Epic, Uber, DoorDash, Walmart, Tinder.
- **Life360 → Waze:** Life360 is excluded from the Wayback Machine (CDX 403); replaced by Waze per user (waze.com/legal + support.google.com/waze since late 2023).
- **Coverage flags:** `discovery.csv:coverage_flag` = ok / starts_YYYY / ends_YYYY-MM / thin / no_archive_data. No-data docs (T-Mobile terms, Robinhood terms, Starlink privacy) are kept and flagged, not dropped.
- **WhatsApp pre-2018:** privacy and terms shared one page; not tracked, to avoid mixing documents.

## Decisions made (Stage B)

- **trafilatura `deduplicate=False`:** with it on, trafilatura's cross-document cache dropped text seen in earlier snapshots, creating fake versions (google/privacy 72 → 44 versions; pilot exclusions 179 → 81).
- **Date lines:** "Effective <date>" lines are stripped before hashing, like "Last updated".
- **Compare text** keeps only lines ≥5 words plus headings (`core_text`), so nav crumbs don't create versions.
- **Flicker collapse:** A→B→A where B lasted ≤2 monthly snapshots is folded into A (archive variant flips); longer reverts stay flagged.
- **Concurrency:** 4 fetch workers share one global ≤1 req/s limiter; 429/503 pauses all workers.

- **Yearly sampling (user, 2026-12-12):** one snapshot per year = the latest capture of the year (`GRANULARITY=year`; `month` still supported). 11,118 → 1,059 snapshots. If the latest capture fails a content gate, the next-latest in that year is used; every swap is logged in `results/snapshot_substitutions.csv`. Flicker collapse is off in yearly mode (a revert across years is real). Change dates are therefore known to within a year; the doc's own "effective" date gives finer dating.
- **Meta privacy** uses `m.facebook.com/privacy/policy/` first (server-rendered; desktop page is JS-only since 2022).
- **Effective date** falls back to the full page text when main-text extraction drops the header.
- **Hard-wrapped HTML** (Xfinity) is unwrapped in `normalize`, so reflowed text doesn't look like a rewrite (Xfinity terms 2018→19: 66% → 13% changed).
- **`same_stated_date` flag:** consecutive versions with the same stated effective date but different text: either a silent edit or a page-format change (e.g. Meta 2025 mobile page with expanded sections). Kept and flagged; the LLM step classifies.

## Decisions made (Stage C)

- **Gateway shape:** Anthropic Messages API at `<APIM_BASE_URL>/anthropic/v1/messages`, key in `x-api-key` (the SDK must be given the header explicitly). `scripts/probe_apim.py`.
- **Sonnet 5.5 constraints:** `temperature` is rejected and thinking can't be disabled → `thinking: between_tools`, effort medium, JSON-schema structured output. Deviation from spec's "temperature 0".
- **Throughput:** 10 keys reached ~215k tokens/min, then the Azure backend's circuit breaker returned 503s; the gateway header reports a 250k TPM limit keyed on the model. Capacity looks shared across keys; on 503 the whole pool pauses.
- **Grounding:** rapidfuzz partial_ratio ≥ 90 against the hunk's own old/new sentences.

## Site decisions (user-driven)

- Editorial "Redline" newspaper design; service page tabs Timeline + diff / Change cards; built directly (no prototype).
- No NYT-like blackletter; deletions = red highlight (no strike-through); insertions = blue highlight; no sliding ticker.
- Logos from Simple Icons (CC0), self-hosted; 17 services without an icon use a monogram. Trademark disclaimer in footer.
- Deviation from spec: card verdict is hidden until the reader votes (with a "Just show me" link) — makes voting less anchored.
- Fonts self-hosted (@fontsource); no third-party requests.

## Open questions for the user

- Checkpoint 2 approval → then full 60-company yearly fetch (~20–45 min) + Stage C.

## User feedback log

- 2026-12-12: Pilot set approved (Google, Meta, Zoom, Xfinity, Anthropic).
- 2026-12-12: APIM rate limit is **per key** → key pool enabled (still measure at Checkpoint 3).
- 2026-12-12: Repo = https://github.com/bilgehangul/policydrift (git initialized, remote set, nothing committed yet).
- 2026-12-12: archive.org contact = repo URL (no email).
- 2026-12-12: Checkpoint 1 feedback: Verizon customer agreement OK; flag no-data docs; replace Life360 with a popular app (→ Waze).
- 2026-12-12: 10 APIM keys added to `.env`; commits/pushes authorized.
- 2026-12-12: UI is a priority: editorial tone, tabbed service page, real site. Then: less "AI-generated" look → newspaper fonts, interactive; then: no NYT-like font, red highlight not strike-through, no sliding banner, add logos.
- 2026-12-12: Use only the latest snapshot of each year (monthly was too much).
- 2026-12-12: Checkpoint 2 approved (go): full yearly fetch + pilot LLM run.

## 2026-12-13 · Full LLM run (Stage E, Phase 4) done
- Checkpoint 3 approved (prompts v1 unchanged). Ran all docs except airbnb__terms (archive captures look like mixed pages; to be fixed and added).
- 646 pairs, 8,482 hunks, 4,162 substantive: worse 53%, neutral 28%, better 19%. Pair verdicts: worse 296, mixed 186, neutral 113, better 51.
- Grounding failures 0.1%. No failed pairs. ~5.2M tokens this session (+ cached pilot/earlier partial run).
- 14 docs have <2 usable versions (Duolingo, Character.ai, Spectrum, Starlink, several terms pages): shown as "no reliable archive history".
- Client: 5xx now benches only the failing key; run survived memory-guard kill via cache resume.
- Next: fix airbnb__terms, Phase 3 metrics, Phase 5 validation sample, export real data to site.
