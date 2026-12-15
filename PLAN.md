# Plan: faster automation and a change map (start Wed 2026-12-16, morning)

Status on 2026-12-15: the daily GitHub workflow is built but its schedule is **paused** (manual runs still work).
Its last manual run (0 new services) re-checked all 118 documents, made 152 AI calls (about $4, now saved in
GitHub's cache), committed, then failed at `git pull --rebase` because two tracked files it rewrote
(`results/discovery.csv`, `results/url_verification.csv`) were not part of the commit. Nothing was published.

## Why runs are slow today

Every run does the full pipeline for **all** documents, even when the goal is only to add new services:
1. Asks the Wayback Machine for every capture list again (about 130 documents × several queries at 1 request/second).
2. Re-extracts text from every saved snapshot (about 1,300 pages; 13 minutes on GitHub's servers).
3. Re-reads every cached rating for 666 version pairs.

New services need none of that. Checking existing documents also doesn't need to happen daily.

## The new design

### A. Two separate jobs
| Job | When | Does | Expected time |
|---|---|---|---|
| **Add services** | Daily, 09:00 UTC | Claude picks and checks 8 new services; the pipeline runs **only for those**; rate, export, commit | 15–40 min |
| **Refresh** | Monthly, 1st of the month (and on demand) | Look for **new captures since the last known one** for every tracked document; add versions only where the text changed; rate only new pairs | 10–30 min |

### B. Append-only versions from now on (replaces the planned "quarterly slots")
- History up to 2026 stays as it is: the latest capture of each year.
- From now on every refresh that finds changed text **adds** a new version; nothing already published is
  replaced. Several versions within one year can coexist.
- A per-document ledger (`state/versions/<doc_id>.json`, committed, small) records each version's number,
  capture timestamp and text hash. Version numbers never change, so the site's change ids and reader votes
  stay attached to the right change.
- Revert the quarterly-slot logic (`Snapshot.slot`, `QUARTERLY_FROM`) or leave it unused.

### C. Make each step incremental
- **Wayback listings:** ask only for captures after the ledger's last timestamp (`from=` in the CDX query).
- **Text extraction:** store the extracted text keyed by the raw page's hash; re-extract only new pages. This
  also fixes the Windows-vs-Linux mismatch that caused the 152 extra calls.
- **Rating:** pass only the new pairs to `analysis.run`; merge with the existing results.
- **Export:** keep the full export (it is fast), but only after the steps above succeed.

### D. Fix the commit step
- Add every file the run is allowed to change in one place (`companies.yaml`, `scout/`, `state/`,
  `site/public/data`, `site/api/_change_ids.ts`, `site/api/_catalog.ts`, `data/llm_cache`, tracked `results/*.csv`).
- Commit first, then `git pull --rebase --autostash`, then push. Fail loudly if anything is left unstaged.
- Stop tracking result files that are only intermediate, or commit them deliberately.

### E. "What changed" map for each service (new visual)
Goal: see at a glance *what* changed for a service over time, not just how long it got.
- **Service page, top: a change map.** Rows are versions by date; columns are the categories people care
  about (data collection, sharing/sale, ads, AI training, retention, your rights, content license,
  arbitration, children, location/biometrics, notice of changes, account termination). Each cell is a small
  square: red when that version made the category worse, blue when better, gray when neutral, blank when no
  change; darker = more or more severe changes. Hover shows the one-line summaries; click filters the cards below.
- **A one-line "story" column** next to the map: the version's plain-English summary (we already have
  `what_it_means` and `top_changes` from the pair ratings), e.g. "2023: allowed AI training on content".
- **Services page: an overview matrix** of services × categories (net direction over the whole period), so
  people can compare companies, e.g. who expanded AI training or added arbitration clauses.
- Follow the site's existing look (Redline editorial style, red/gray/blue already used for votes), keep
  colors accessible, and include a table view for screen readers.

### F. Smaller items still open
- Add the live link (https://policydrift.vercel.app) to the README.
- License for code and data: proposed MIT (code) + CC BY 4.0 (data); waiting for the owner's decision.
- Re-enable the schedule only after one manual "add services" run and one manual "refresh" run pass.

## Order of work on Wednesday
1. D (commit fix): small, unblocks everything.
2. B + C (ledger, incremental listings/extraction/rating), with tests on the 5 pilot companies locally.
3. A (split into two workflows); manual run of "Add services" with 2 services, then 8.
4. Manual "Refresh" run; then re-enable both schedules.
5. E (change map + overview matrix), checked in the browser in light and dark mode.
6. F.

## Budget notes
- New service: about $0.75 of ratings (10 years of history). 8 a day ≈ $40–45 a week on the Azure keys.
- Refresh: a few dollars a month (only changed documents).
- Spending cap stays (`LLM_MAX_CALLS`), and nothing is published unless every pair is rated or keeps an earlier rating.
- The Claude scout uses the owner's Claude subscription; lower the daily number if limits become a problem.
