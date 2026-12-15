# Policy Drift

**Your privacy isn't taken all at once. It's taken one update at a time.**

Policy Drift tracks how the privacy policies and terms of service of 60 large companies changed from 2016 to 2026. It reads archived copies of each document, finds every sentence that was added, removed or rewritten, and rates whether each change is better or worse for the people who use the service.

**Live site: [policydrift.vercel.app](https://policydrift.vercel.app)**

| | |
|---|---|
| Companies | 60 (Google, Meta, TikTok, Amazon, OpenAI, Zoom, Uber, Roblox and more) |
| Documents | 118 privacy policies and terms of service |
| Versions compared | 773, from January 2016 to December 2026 |
| Substantive changes rated | 4,371 |
| Rated worse for users | 53% (2,317), with 28% neutral and 19% better |
| Time to read every tracked document | about 23 hours in 2016, about 35 hours now |

## Why this exists

Online privacy in the US rests mostly on *notice and consent*: a company publishes its terms, and continued use of the service counts as agreement. That model assumes people read the terms. Almost nobody does, and the terms keep changing. Each update is announced as a small edit ("we've updated our policy"), so no single change looks like much. Added together over ten years, they move a lot of ground.

Policy Drift keeps the receipts. Every rated change on the site links to the archived page before and after, and quotes the exact words that changed, so anyone can check the claim themselves.

## What's on the website

- **Findings**: the overall story. How often policies got worse, which topics moved most, the rise of AI-training clauses after 2023, and how much longer the documents got.
- **Services**: every tracked company, sortable. Each company page shows a timeline of versions and a card for each rated change.
- **Change cards**: what changed in plain English, the quoted text before and after, the AI's rating (worse, neutral or better), and links to both archived snapshots.
- **About / How it works**: the motivation, the method, and its limits.
- **Community**: request a company to be analyzed, and a discussion forum.

## How to get involved

- **Vote on the ratings.** Every change card asks "Do you agree?" The ratings come from an AI model, and reader votes show where it got things wrong. Votes are anonymous.
- **Request a company.** Go to Community on the site, add the service you want tracked, or +1 an existing request. The most-requested companies go into the next run.
- **Join the discussion.** The forum runs on GitHub Discussions in this repo. You need a GitHub account to post, and it only loads when you click to open it.
- **Report a problem.** If a quote is wrong, a snapshot is the wrong country's version, or a rating is clearly off, open an issue with the link to the change card.
- **Collaborate on research.** The data is suited to work in privacy law, consumer protection, HCI and NLP. If you want to build on it, extend it to other companies or languages, or validate the ratings with legal experts, open a discussion or reach out via [LinkedIn](https://www.linkedin.com/in/bilgehangul/).

## How it works

The pipeline is in Python (`policydrift/`), driven by `run.py`. The website is a static Vite + TypeScript site (`site/`) with two small serverless functions.

### 1. Find the snapshots
For each document URL in `companies.yaml`, the pipeline asks the Internet Archive's Wayback Machine (CDX API) for every capture since 2016. It keeps the **latest successful capture of each year**, with fallbacks when a capture is broken. Requests are limited to one per second and cached on disk, so the archive is never hammered and nothing is fetched twice.

### 2. Extract the text
Each page is reduced to the policy text with trafilatura, with readability as a fallback. Then it is normalized (whitespace, quotes, bullet styles) and passed through quality gates: too short, a cookie wall, an error page, or the wrong language means the snapshot is flagged and left out. Some pages stack several regional versions on one page (Airbnb's terms carry US, European and Australian versions). For those, a per-document `stop_at` rule keeps only the first version.

### 3. Build versions
Snapshots with identical text are merged into one *version*. Tiny differences (dates, formatting, under a noise threshold) are merged too, so only real edits count. Documents with fewer than two usable versions stay on the site with a "partial history" note instead of being dropped.

### 4. Find and rate the changes
Consecutive versions are split into sentences and compared with a sequence diff, which groups edits into *hunks* (a run of added, removed or rewritten sentences). Each hunk is sent to **Claude Sonnet 5.5** with a fixed prompt (version `v1`, in `policydrift/analysis.py`) that returns structured JSON:

- whether the change is **substantive** or just wording, formatting or reordering
- a **category** (16 of them, e.g. data sharing, AI model training, arbitration and class-action waivers, children's data, data retention, account termination)
- a plain-English **summary** of what changed
- the **impact** on users (worse, neutral or better), using written criteria such as "broader content license" or "new use of user data for AI training"
- a **severity** from 1 to 3
- **quoted evidence** from the old and new text

A second call rates each version pair as a whole (worse, mixed, neutral or better).

### 5. Check the AI's work
- **Grounding:** every quote the model returns is fuzzy-matched against the real text. Changes whose quotes can't be found are dropped. 99.9% passed.
- **Self-consistency:** a sample was rated twice to check the labels are stable.
- **Reader votes:** the site's voting collects human agreement over time.

Results are cached by input, so re-running never pays twice for the same hunk. The full run took about 2,000 model calls and 15 million tokens, roughly $46 at list price.

### 6. Publish
`python run.py export-site` writes compact JSON (`site/public/data/`) with only substantive, grounded changes and quotes of at most 40 words. The website never calls the AI model and holds no API keys.

### Website
- **Front end:** Vite + TypeScript, no framework, hash routing, static JSON.
- **Votes and requests:** Vercel functions (`site/api/vote.ts`, `site/api/requests.ts`) on Upstash Redis. IP addresses are salted and hashed for one-vote-per-person and rate limits, and never stored in raw form. A company request goes public only once at least two people ask for it.
- **Forum:** giscus (GitHub Discussions), loaded only on click so no third-party script runs by default.

## How it stays up to date

A GitHub Actions workflow (`.github/workflows/daily.yml`) runs every day:

1. **New services.** Claude Code, running in GitHub Actions, takes the most-requested services from the
   site's request board (then a catalog of about 450 well-known services, `catalog.yaml`), finds their
   privacy policy and terms URLs, collects their Wayback history and checks its quality. Services that fail
   the checks (too little history, bundled regional pages, cookie walls) are skipped and recorded in
   `scout/skipped.yaml`. Its instructions are in `.github/scout/INSTRUCTIONS.md`; each day's notes are in `scout/report.md`.
2. **Updates.** `python run.py update` re-checks every tracked document for new versions and rates only what is
   new. Earlier ratings come from a cache (`data/llm_cache`), so nothing is paid for twice. A spending cap stops
   a run that would need too many new AI calls, and nothing is published unless every version pair was rated.
3. **Publish.** The new site data is committed and Vercel redeploys.

From 2027, one snapshot per quarter is kept instead of one per year, so changes within a year show up separately.
To ask Claude for something specific, open an issue and mention `@claude` (only maintainers can trigger it).

## What a rating is, and isn't

- It is an **AI judgment** under written criteria, checked against the source text. It is **not legal advice** and not a legal reading of what a clause means in court.
- "Worse for users" means the text gives the company more room or the user less (more data use, broader licenses, weaker rights). It does not mean the company did anything unlawful.
- The Wayback Machine sometimes captured a different country's version, a logged-in variant, or a page mid-redesign. Known cases are flagged, and some surely remain. Click through to the snapshots when a change matters to you.
- One snapshot per year means several edits in one year appear as one change.

## Run it yourself

```bash
python -m venv .venv && .venv\Scripts\activate   # or: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # fill in your own model endpoint and keys

python run.py discover --pilot      # list Wayback captures (no page downloads)
python run.py fetch --pilot         # download one snapshot per year
python run.py versions --pilot      # extract text, build versions
python run.py llm-estimate --pilot  # estimate tokens and cost before spending
python run.py analyze --pilot       # rate the changes
python run.py export-site           # write the site's JSON

cd site && npm install && npm run dev
```

`--pilot` runs the five pilot companies. Leave it off for all 60, or use `--companies google zoom`. Tests: `pytest`.

To add a company, add an entry to `companies.yaml` with its policy and terms URLs and run the steps above for it.

## Citing Policy Drift

Citation isn't required to read the site or share a link. If you use the data or figures, the CC BY 4.0 license requires credit; if you build on the method, please cite it too:

> Gul, B. (2026). *Policy Drift: How privacy policies and terms of service changed, 2016–2026.* https://github.com/bilgehangul/policydrift

```bibtex
@misc{gul2026policydrift,
  author       = {Gul, Bilgehan},
  title        = {Policy Drift: How Privacy Policies and Terms of Service Changed, 2016--2026},
  year         = {2026},
  howpublished = {\url{https://github.com/bilgehangul/policydrift}},
  note         = {Model: Claude Sonnet 5.5, prompt v1. Data accessed <date>}
}
```

Please include the access date. The data is regenerated as companies update their policies.

Quotes on the site are short excerpts from the companies' own public documents, used for commentary. The documents remain their owners' property. The archived copies are served by the Internet Archive.

## License

- **Code:** [MIT](LICENSE). Use, change and redistribute it freely; keep the copyright notice.
- **Data** (ratings, summaries, version listings, statistics): [CC BY 4.0](LICENSE-DATA.md). Free for any use, including commercial, **with credit** (the citation above works).
- **Not covered:** the quoted policy text belongs to the companies, and their names and logos are their trademarks.

## About

Built by [Bilgehan Gul](https://www.linkedin.com/in/bilgehangul/), PhD in Cybersecurity Engineering at George Mason University, who researches where AI and cybersecurity meet. Questions, corrections and collaboration offers are welcome on GitHub Discussions.
