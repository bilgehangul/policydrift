# Progress log

| Checkpoint | Status |
|---|---|
| Stage A: scaffold + data-collection code | ✅ built, 29 offline tests passing |
| 🛑 Checkpoint 1: data-side code review | ⏳ discovery done (10,933 monthly snapshots); waiting for user review |
| Stage B: pilot fetch/extract/version (Google, Meta, Zoom, Xfinity, Anthropic) | not started |
| 🛑 Checkpoint 2 | — |
| Stage C: LLM layer (pilot) | not started |
| 🛑 Checkpoint 3 | — |
| Stage D: site | not started |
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

## Open questions for the user

- APIM keys: user to paste into `.env` (`APIM_API_KEYS=`) before Stage C.
- First commit + push to GitHub: awaiting user OK.

## User feedback log

- 2026-12-12: Pilot set approved (Google, Meta, Zoom, Xfinity, Anthropic).
- 2026-12-12: APIM rate limit is **per key** → key pool enabled (still measure at Checkpoint 3).
- 2026-12-12: Repo = https://github.com/bilgehangul/policydrift (git initialized, remote set, nothing committed yet).
- 2026-12-12: archive.org contact = repo URL (no email).
- 2026-12-12: Checkpoint 1 feedback: Verizon customer agreement OK; flag no-data docs; replace Life360 with a popular app (→ Waze).
