# Project: Policy Drift — How Big-Company Privacy Policies and Terms of Service Change Over Time

> **For Claude Code:** this file is the full spec. Read it top to bottom before writing any code. Work through the **checkpoints in §8**. At each checkpoint, stop, show the user what §8 lists, and wait for an explicit "go" before continuing. Never start the full LLM run (Phase 4 at full scale) without approval.

## 1. Why this exists

Users get "We've updated our Privacy Policy" emails all the time, and almost nobody reads them. This project measures what actually changes. It uses archived versions from the Internet Archive's Wayback Machine to track the privacy policies and terms of service of 60 widely used companies over time. For each company and document it reports:

1. **How often** the document changes
2. **How much** changes per revision (based on diffs)
3. **How the length changes** (words, reading time, reading level)
4. **Who benefits:** an LLM labels each substantive change as **worse for users / neutral / better for users**, citing the changed text as evidence

The outputs are (a) a reproducible dataset and charts, (b) a short blog write-up with methodology, and (c) a LinkedIn post that **raises the concern**. Its framing should leave room for a follow-up post when the related paper (Legal Lens: automated privacy policy/ToS analysis) is published.

## 2. Deliverables

| # | Deliverable | Path |
|---|---|---|
| 1 | Python pipeline (resumable CLI) | `policydrift/` package plus `run.py` |
| 2 | Raw + cleaned snapshot corpus | `data/raw/`, `data/text/` (gitignored if large) |
| 3 | Tidy results tables | `results/*.parquet` and `results/*.csv` |
| 4 | Charts (PNG + SVG) | `results/figures/` |
| 5 | Shareable Colab notebook (loads results only, **needs no API key**) | `notebooks/policy_drift_explorer.ipynb` |
| 5b | Public website with crowd voting (Vercel, static + one function) | `site/` |
| 6 | Blog post draft (Markdown) | `outputs/blog_post.md` |
| 7 | LinkedIn post draft (3 variants) | `outputs/linkedin_post.md` |
| 8 | Methodology + limitations note | `outputs/methodology.md` |

**Architecture decision:** the heavy pipeline runs locally as scripts, because it involves long rate-limited runs, caching and secrets. The Colab notebook only reads the published `results/` files (from a GitHub repo or raw URL), so anyone can open it and explore the findings without credentials.

## 3. Environment and configuration

- Python 3.11+. Suggested dependencies: `httpx` (or `requests`), `tenacity`, `trafilatura` and/or `beautifulsoup4` + `readability-lxml`, `pandas`, `pyarrow`, `matplotlib`, `textstat`, `rapidfuzz`, `python-dotenv`, `tqdm`, `pydantic`.
- Secrets live in `.env` (gitignored; also add `.env.example`):

```dotenv
APIM_BASE_URL=https://apim-n1ai-use-gmun1.azure-api.net/
APIM_API_KEYS=key1,key2,key3   # comma-separated; one or more; never commit
LLM_MODEL=claude-sonnet-5-5
LLM_TOKENS_PER_MIN_PER_KEY=50000
```

- **Multiple keys (key pool):** support N keys, each with **its own token bucket** at 45k TPM. Dispatch every request to the key with the most available budget. On a 429, cool down that key only and reroute the request. Cache keys must **not** include the API key, so results are shared across keys. Log tokens per key.
- **Use a pool only if the endpoint admins allow it.** Use multiple keys only after the user confirms that the gateway's rate limit is meant per key, not per user or subscription. **At Checkpoint 3, measure** whether a second key actually adds throughput: run 2 keys at full rate for 3 minutes and check for 429s. If APIM enforces a shared quota, fall back to a single bucket and report it.

- **LLM endpoint:** this is an Azure API Management gateway. **Before building the LLM layer, confirm the request format** by sending a tiny test call. Determine whether it expects the Anthropic Messages API shape (`/v1/messages`, `x-api-key` or `api-key` header, `anthropic-version`) or an OpenAI-compatible chat-completions shape, and which header carries the subscription key (APIM often uses `Ocp-Apim-Subscription-Key`). Wrap everything behind a single `llm_client.complete(system, user, schema) -> dict` function so the shape is swappable.
- **Rate limiting:** implement a token-bucket limiter at **~45k tokens/min** (10% headroom under 50k). Count input + output tokens: use the usage field from responses, and estimate before sending with ~4 chars/token. Retry 429/5xx with exponential backoff + jitter. Respect `Retry-After`.
- Use temperature 0 for every analysis call.

## 4. Phases

### Phase 1: Discover snapshots (Wayback CDX API)

For each `(company, doc_type, url)` in `companies.yaml` (see §6):

- Query the CDX API:
  `https://web.archive.org/cdx/search/cdx?url=<URL>&output=json&fl=timestamp,original,statuscode,digest,mimetype&filter=statuscode:200&filter=mimetype:text/html&collapse=digest&from=2016`
- **Study window:** Jan 2016 to today. This covers GDPR (2018), CCPA (2020) and the generative-AI era (2023+).
- Many companies moved their policy URLs over the years. Each document can list **multiple historical URLs** in `companies.yaml`. Query all of them and merge the snapshots by date. If a URL returns nothing, try the `http://` / `www.` variants and the `matchType=prefix` option carefully (prefix can explode in volume, so cap it).
- **Thin the snapshots** to at most one per calendar month per document before fetching. `collapse=digest` alone is not enough, because page digests change with ads, scripts and CSRF tokens even when the policy text is the same.
- Be polite to archive.org: **≤1 request/second**, a descriptive User-Agent with contact info, and caching of every response on disk so nothing is fetched twice. Expect occasional 429/503 errors and back off.

### Phase 2: Fetch and extract text

- Fetch the **raw archived HTML** using the `id_` modifier, which strips the Wayback toolbar: `https://web.archive.org/web/<timestamp>id_/<original_url>`
- Extract the main policy text with trafilatura, falling back to readability + BeautifulSoup. Drop nav, footer, cookie banners, language pickers and "related links".
- Normalize: Unicode NFKC, collapse whitespace, unify bullets and quotes, strip "Last updated: …" lines for the change comparison (but **parse and store** the "effective/last updated" date separately as metadata).
- **Quality gates:** flag and exclude snapshots that are (a) shorter than 30% of the document's median length, (b) login walls, consent pages, region redirects or 404 pages that returned 200, or (c) a different language. Log each exclusion with its reason in `results/excluded_snapshots.csv`.
- Hash the normalized text. **A "version" is a run of snapshots with the same normalized-text hash.** Keep the first-seen timestamp of each version as its observed change date.
- Treat tiny diffs (<0.5% of tokens changed and no sentence-level change) as noise rather than real versions. Make this threshold a config value and report how sensitive the results are to it.

### Phase 3: Quantitative change metrics (no LLM)

For each consecutive version pair `(v_i, v_{i+1})` of each document:

- Sentence-level and word-level diffs (`difflib.SequenceMatcher` on sentence lists, then words within changed sentences)
- Counts: sentences added, removed, modified; words added and removed; % of document changed
- Length: word count, characters, estimated reading time (238 wpm), Flesch-Kincaid grade, Flesch Reading Ease
- Time since the previous version (days)

Per document, compute: number of versions in the window, changes per year, median days between changes, total length growth (first → last, % and absolute), and reading-time growth.

Write the results to `results/versions.parquet` (one row per version) and `results/diffs.parquet` (one row per version pair).

### Phase 4: LLM change analysis (diff-based, to fit the token budget)

**Do not send full documents for every pair.** Send only the **changed hunks with ±2 sentences of context**, plus the section heading each hunk sits under. This cuts token use by roughly 5–10x.

**Step 4a: per-hunk classification.** Group the hunks of one version pair into batches of about 6–8k input tokens. Ask for strict JSON:

```json
{
  "changes": [
    {
      "hunk_id": "…",
      "category": "one of the CATEGORIES list",
      "summary": "plain-English, ≤25 words",
      "impact": "worse_for_users | neutral | better_for_users",
      "severity": 1,
      "evidence_old": "exact quote from old text (≤40 words) or null",
      "evidence_new": "exact quote from new text (≤40 words) or null",
      "rationale": "≤40 words",
      "is_substantive": true
    }
  ]
}
```

- `severity` is 1–3 (minor / moderate / major). Use `is_substantive=false` for formatting, renumbering, typos or pure reorganization. These are excluded from the impact stats.
- **CATEGORIES:** `data_collection`, `data_sharing_third_parties`, `data_sale_or_advertising`, `ai_model_training`, `data_retention`, `user_rights_access_deletion_optout`, `content_license_ip`, `dispute_resolution_arbitration_class_action`, `unilateral_changes_notice`, `children_minors`, `location_biometric_sensitive_data`, `security_breach`, `jurisdiction_law_enforcement`, `account_termination`, `pricing_payment_auto_renewal`, `other`.
- The system prompt must define "worse for users" concretely: more collection or sharing, broader licenses, weaker rights, longer retention, new AI training on user data, new arbitration or class-action waivers, vaguer language that widens discretion, shorter notice. "Better" is the reverse. "Neutral" covers clarification with no change in obligations.
- **Grounding check (code, not LLM):** verify that `evidence_old` and `evidence_new` actually appear (fuzzy match ≥90 with rapidfuzz) in the respective texts. Drop or flag any change whose evidence fails verification. Report the rate.

**Step 4b: per-version-pair summary.** Make one short call per version pair that takes the 4a JSON (not raw text) and returns: a net verdict (worse / neutral / better / mixed), the top three changes in plain English, and a one-line "what this update really means for you".

**Token budget estimate (compute and print before the full run):** for each document, print the total hunk tokens and the estimated minutes at 45k TPM. Rough expectation: 60 companies × 2 docs × ~12 versions × ~8k tokens ≈ 11–12M tokens ≈ **4–5 hours**. **Run a pilot on 5 companies first, show the user the estimate and sample outputs, and wait for approval** before the full run. The pipeline must be resumable: cache every LLM response keyed by `(doc_id, version_pair, hunk_batch_hash, prompt_version, model)`.

### Phase 5: Validation (important; this is the credibility of the post and the paper)

- **Known-event sanity checks.** The pipeline should detect a change around each of these publicly reported updates, and the LLM should label most of them `worse_for_users` or at least flag `ai_model_training` / `content_license_ip`. **Dates are approximate; confirm them from the data rather than hard-coding them.**
  - Zoom ToS AI-training clause controversy (~Aug 2023)
  - Google privacy policy adding public data for AI training (~Jul 2023)
  - WhatsApp privacy policy / Facebook data-sharing update (~Jan 2021)
  - Adobe ToS content-access controversy (~Jun 2024)
  - X/Twitter ToS on AI training using posts (~late 2024)
  - Meta privacy policy updates related to AI training (~2024)
  - Slack privacy principles / AI training controversy (~May 2024)
  - Anthropic consumer terms change on training with user chats (opt-out) (~Aug–Sep 2025)
  - 23andMe policy changes around its bankruptcy/sale (~2025)
- **Expert agreement (small, keep it):** export a stratified random sample of 60 classified hunks to `results/validation_sample.csv` with blank columns for the user's label. Labeling takes the user about an hour. Then compute accuracy and Cohen's kappa for `impact`, and accuracy for `category`, and report both in the methodology. This is the number the paper and the post can cite. Crowd votes from the website (Phase 6b) are self-selected and can be brigaded, so they **complement this check but do not replace it**.
- **Crowd agreement (from the website):** once votes come in, report the agreement rate between the crowd's majority label and the LLM label, using only changes with at least 5 votes. Present it as "public feedback", not as validation.
- **Self-consistency:** re-run 4a on 10% of batches and report the label agreement rate.
- **Optional cross-check:** where ToS;DR or Open Terms Archive has data for a service, compare the direction of the findings. (Open Terms Archive tracks ToS versions publicly and could also serve as a secondary source of version history.)

### Phase 6: Aggregate results and charts

Tables (`results/summary_by_company.csv`, `summary_by_category.csv`, `summary_by_year.csv`):

- Per company and doc: versions, changes/year, length growth %, reading-time growth, % substantive changes rated worse / neutral / better, and the most frequent harmful category.
- Overall: total documents, versions and substantive changes, plus the share of each impact label.
- By year: change frequency and the share of `ai_model_training` changes, to show the 2023+ AI-era spike if it exists.

Figures (follow good dataviz practice: one message per chart, labeled axes, no rainbow palettes, readable on mobile for LinkedIn):

1. **Hero chart for LinkedIn:** stacked bar of substantive changes by impact (worse / neutral / better), overall or by sector
2. Policy length over time for ~6 headline companies (small multiples), with GDPR / CCPA / ChatGPT-launch reference lines
3. Heatmap: company × year, number of changes
4. Category breakdown of "worse for users" changes
5. Rise of AI-training clauses: count by quarter
6. "Reading time to read all 120 documents today vs. 2016" stat

Export each figure at 1200×1200 (square, for LinkedIn) and 1600×900 (for the blog).

### Phase 6b: Public website with voting (Vercel)

**Goal:** a simple, low-maintenance site where anyone can browse the findings and vote on the LLM's judgments. The user does not want to spend time on web work, so keep it minimal and boring.

**Security model (non-negotiable):** the site **never calls the LLM** and **never holds the APIM key**. The LLM analysis runs locally, and the site only serves precomputed JSON. The only secret on the hosting side is the database credential for votes. It is stored as a Vercel environment variable and read only inside the serverless function, never shipped to the browser. Add a CI/grep check that no `APIM` string and no `.env` contents end up in the site bundle.

**Stack:**
- Static frontend: Vite + plain TypeScript (or Astro). No framework is needed beyond that. Lives in `site/`.
- `python run.py export-site` writes `site/public/data/*.json` from `results/`: companies, documents, version timeline, per-change cards and summary stats. Only short evidence quotes go in, never full policy text.
- One serverless function `site/api/vote.ts` (Vercel Functions) backed by **Upstash Redis** from the Vercel Marketplace (free tier). It stores counts per `change_id × label`.
- Deploy: the user connects the GitHub repo to Vercel once. After that, every push redeploys.

**Pages:**
1. **Home:** the headline stats and hero chart, a one-paragraph explanation, and links to the methodology and the notebook.
2. **Company page:** document timeline (versions over time, length line), and change cards sorted by date.
3. **Change card:** company, document, date first seen, category, old-text and new-text quotes (diff-highlighted), the LLM verdict with its rationale, and the vote control.
4. **Methodology:** rendered `outputs/methodology.md`.

**Voting design:**
- Don't use bare up/down votes. Ask **"How would you rate this change for users?"** with the buttons Worse / Neutral / Better, and show the LLM's label next to them. The result is directly comparable to the LLM label, unlike an up/down vote.
- After a person votes, show the crowd distribution.
- Abuse limits (keep them light): one vote per change per browser (localStorage), a per-IP rate limit in the function (e.g. 30 votes/hour, with the IP stored only as a salted hash and never raw), and request validation (known `change_id`, known label). Optionally add Cloudflare Turnstile if spam shows up. Don't build it up front.
- **Privacy:** no accounts, no cookies besides localStorage, no third-party analytics (or Vercel's privacy-friendly analytics at most). Add a one-line notice on the site: "Votes are anonymous and stored as aggregate counts." A privacy-research project must not track its own visitors.
- `python run.py pull-votes` fetches the vote counts (with a read-only token stored in local `.env`) into `results/crowd_votes.csv` for the crowd-agreement analysis.

**Phase 6b is done when** the site deploys from a fresh clone with only `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` set in Vercel, Lighthouse scores ≥90 on mobile, and the bundle grep finds no secrets.

### Phase 7: Write-ups

Generate the following **from the computed results only**. Never invent a number. Every statistic in the drafts must trace back to a row in `results/`. Put a `<!-- source: results/xyz.csv -->` comment next to each number in the Markdown drafts.

**`outputs/linkedin_post.md`:** three variants (≈150, ≈250 and ≈350 words). Guidelines:
- Open with a relatable hook ("You've probably gotten five 'We've updated our Privacy Policy' emails this month. I measured what actually changed.")
- Give 3–4 striking, verified findings with concrete numbers
- Include one concrete example change, quoting a short excerpt of the actual clause from the evidence field
- Frame the concern: unilateral changes, consent fatigue, and the AI-training shift
- Mention the method in one line ("LLM-assisted analysis of N archived versions from the Wayback Machine, validated against human labels")
- Invite readers to the website to judge the changes themselves ("Do you agree with the AI's verdict? Vote on each change"). This turns the post into a call to action.
- Close with an open question to drive comments, plus a soft forward hook: "I'm working on research to automate this kind of analysis — more soon."
- Professional, non-sensational tone. Use "according to our LLM-assisted analysis" for impact labels. No claims of illegality or bad intent. Use at most 3 hashtags.
- Suggest which figure to attach (hero chart, or a 3–5 slide carousel of figures).

**`outputs/blog_post.md`:** about 1,200–1,800 words. Sections: motivation, data, method, findings (with figures), notable examples, limitations, what users can do, and links to the repo and notebook.

**`outputs/methodology.md`:** data source, study window, URL lists, extraction and noise thresholds, prompts (verbatim, versioned), model and date, validation numbers, and limitations.

## 5. Limitations to state honestly

- Wayback coverage is uneven. Missing snapshots can hide or merge changes, so the observed change date is when the change was **first seen in the archive**, not necessarily the effective date.
- Region-specific versions (EU, US, etc.) and geo-redirects. The study uses US/English versions where possible.
- Some policies are split across many pages (e.g., Meta, Google product-specific notices). Only the main document is tracked.
- LLM labels are judgments, not legal analysis, and they are validated on a sample only.
- The source text is copyrighted. Publish metrics, short evidence quotes and links rather than full policy text. Keep the full corpus local, or publish it only under fair-use/research norms. Check before uploading the corpus to a public repo.

## 6. Companies and documents (`companies.yaml`)

Generate `companies.yaml` from the table below. **The URLs are starting points: verify each one, follow redirects, and add historical URLs** by checking what the Wayback Machine has at earlier dates (old URLs often appear as redirects in CDX `statuscode:301` rows). Track two documents per company: `privacy` and `terms`. Where a company has a separate AI- or product-specific policy that drives the story (e.g., OpenAI usage policies), it can be added as a third doc, but keep the core comparison to privacy + terms.

| # | Company | Sector | Privacy policy (start URL) | Terms (start URL) |
|---|---|---|---|---|
| 1 | Google | Big Tech | policies.google.com/privacy | policies.google.com/terms |
| 2 | YouTube | Big Tech / media | (Google privacy) | youtube.com/t/terms |
| 3 | Meta / Facebook | Social | facebook.com/privacy/policy (older: facebook.com/policy.php, /about/privacy) | facebook.com/terms.php |
| 4 | Instagram | Social | privacycenter.instagram.com/policy | help.instagram.com/581066165581870 |
| 5 | WhatsApp | Messaging | whatsapp.com/legal/privacy-policy | whatsapp.com/legal/terms-of-service |
| 6 | Apple | Big Tech | apple.com/legal/privacy/en-ww/ | apple.com/legal/internet-services/itunes/us/terms.html |
| 7 | Microsoft | Big Tech | privacy.microsoft.com/en-us/privacystatement | microsoft.com/en-us/servicesagreement |
| 8 | Amazon | Big Tech / retail | amazon.com/gp/help/customer/display.html?nodeId=GX7NJQ4ZB8MHFRNJ | amazon.com/gp/help/customer/display.html?nodeId=GLSBYFE9MGKKQXXM |
| 9 | LinkedIn | Social / work | linkedin.com/legal/privacy-policy | linkedin.com/legal/user-agreement |
| 10 | X (Twitter) | Social | x.com/en/privacy (older: twitter.com/privacy) | x.com/en/tos (older: twitter.com/tos) |
| 11 | TikTok | Social | tiktok.com/legal/page/us/privacy-policy/en | tiktok.com/legal/page/us/terms-of-service/en |
| 12 | Snapchat | Social | snap.com/en-US/privacy/privacy-policy | snap.com/en-US/terms |
| 13 | Reddit | Social | reddit.com/policies/privacy-policy | redditinc.com/policies/user-agreement |
| 14 | Pinterest | Social | policy.pinterest.com/en/privacy-policy | policy.pinterest.com/en/terms-of-service |
| 15 | Discord | Messaging | discord.com/privacy | discord.com/terms |
| 16 | Telegram | Messaging | telegram.org/privacy | telegram.org/tos |
| 17 | OpenAI (ChatGPT) | AI | openai.com/policies/privacy-policy | openai.com/policies/terms-of-use |
| 18 | Anthropic (Claude) | AI | anthropic.com/legal/privacy | anthropic.com/legal/consumer-terms |
| 19 | xAI (Grok) | AI | x.ai/legal/privacy-policy | x.ai/legal/terms-of-service |
| 20 | Perplexity | AI | perplexity.ai/hub/legal/privacy-policy | perplexity.ai/hub/legal/terms-of-service |
| 21 | Character.AI | AI | character.ai/privacy | character.ai/tos |
| 22 | Midjourney | AI | docs.midjourney.com/docs/privacy-policy | docs.midjourney.com/docs/terms-of-service |
| 23 | Comcast / Xfinity | Telecom / ISP | xfinity.com/privacy/policy | xfinity.com/corporate/customers/policies/subscriberagreement |
| 24 | Verizon | Telecom | verizon.com/about/privacy/full-privacy-policy | verizon.com/about/terms-conditions/overview |
| 25 | AT&T | Telecom | att.com/privacy/privacy-notice.html | att.com/legal/terms.consumerServiceAgreement.html |
| 26 | T-Mobile | Telecom | t-mobile.com/privacy-center/our-practices/privacy-policy | t-mobile.com/responsibility/consumer-info/policies/terms-and-conditions |
| 27 | Charter / Spectrum | Telecom / ISP | spectrum.com/policies/privacy-policy | spectrum.com/policies/residential-terms |
| 28 | SpaceX / Starlink | Telecom / satellite | starlink.com/legal/documents/DOC-1000-41038-64 (verify; via starlink.com/legal) | starlink.com/legal (residential terms) |
| 29 | Tesla | Auto / devices | tesla.com/legal/privacy | tesla.com/legal/terms |
| 30 | Netflix | Streaming | help.netflix.com/legal/privacy | help.netflix.com/legal/termsofuse |
| 31 | Spotify | Streaming | spotify.com/us/legal/privacy-policy/ | spotify.com/us/legal/end-user-agreement/ |
| 32 | Disney+ | Streaming | privacy.thewaltdisneycompany.com/en/ | disneyplus.com/legal/subscriber-agreement |
| 33 | Amazon Prime Video | Streaming | (Amazon privacy) | primevideo.com/help?nodeId=202095490 |
| 34 | Roblox | Gaming (minors) | en.help.roblox.com/hc/en-us/articles/115004630823 | en.help.roblox.com/hc/en-us/articles/115004647846 |
| 35 | Epic Games / Fortnite | Gaming | epicgames.com/site/en-US/privacypolicy | epicgames.com/site/en-US/tos |
| 36 | Valve / Steam | Gaming | store.steampowered.com/privacy_agreement/ | store.steampowered.com/subscriber_agreement/ |
| 37 | Uber | Gig / mobility | uber.com/legal/en/document/?name=privacy-notice | uber.com/legal/en/document/?name=general-terms-of-use |
| 38 | Lyft | Gig / mobility | lyft.com/privacy | lyft.com/terms |
| 39 | DoorDash | Gig / delivery | doordash.com/privacy/ | doordash.com/terms/ |
| 40 | Airbnb | Travel | airbnb.com/help/article/2855 | airbnb.com/help/article/2908 |
| 41 | PayPal | Fintech | paypal.com/us/legalhub/privacy-full | paypal.com/us/legalhub/useragreement-full |
| 42 | Venmo | Fintech | venmo.com/legal/us-privacy-policy/ | venmo.com/legal/us-user-agreement/ |
| 43 | Cash App (Block) | Fintech | cash.app/legal/us/en-us/privacy | cash.app/legal/us/en-us/tos |
| 44 | Robinhood | Fintech | robinhood.com/us/en/support/articles/privacy-policy/ | robinhood.com/us/en/support/articles/customer-agreement/ |
| 45 | Coinbase | Crypto | coinbase.com/legal/privacy | coinbase.com/legal/user_agreement/united_states |
| 46 | eBay | E-commerce | ebay.com/help/policies/member-behaviour-policies/user-privacy-notice-privacy-policy?id=4260 | ebay.com/help/policies/member-behaviour-policies/user-agreement?id=4259 |
| 47 | Walmart | Retail | corporate.walmart.com/privacy-security/walmart-privacy-policy | walmart.com/help/article/walmart-com-terms-of-use/3b75080af40340d6bbd596f116fae5a0 |
| 48 | Temu | E-commerce | temu.com/privacy-and-cookie-policy.html | temu.com/terms-of-use.html |
| 49 | Shein | E-commerce | us.shein.com/Privacy-Security-Policy-a-282.html | us.shein.com/Terms-and-Conditions-a-399.html |
| 50 | Zoom | Productivity | zoom.com/en/trust/privacy/privacy-statement/ (older: zoom.us/privacy) | zoom.com/en/trust/terms/ (older: zoom.us/terms) |
| 51 | Adobe | Creative software | adobe.com/privacy/policy.html | adobe.com/legal/terms.html |
| 52 | Slack | Productivity | slack.com/trust/privacy/privacy-policy | slack.com/main-services-agreement |
| 53 | Dropbox | Cloud storage | dropbox.com/privacy | dropbox.com/terms |
| 54 | Grammarly | Productivity / AI | grammarly.com/privacy-policy | grammarly.com/terms |
| 55 | Ring (Amazon) | Smart home | ring.com/privacy-notice | ring.com/terms |
| 56 | 23andMe | Genetics / health | 23andme.com/legal/privacy/ | 23andme.com/legal/terms-of-service/ |
| 57 | Strava | Fitness | strava.com/legal/privacy | strava.com/legal/terms |
| 58 | Life360 | Location | life360.com/privacy-policy | life360.com/terms-of-use |
| 59 | Tinder (Match Group) | Dating | policies.tinder.com/privacy/intl/en | policies.tinder.com/terms/us/en |
| 60 | Duolingo | Education | duolingo.com/privacy | duolingo.com/terms |

**Selection rationale:** these are household-name services across social, AI, telecom/ISP, streaming, gaming (including services used by minors), gig work, fintech, retail, productivity, smart home, genetics and location tracking. Several have widely reported policy controversies, which double as validation cases. If a company has insufficient archive coverage (<4 usable versions in the window), keep it in the dataset but flag it in the results, and don't drop it silently.

## 7. Suggested repo layout

```
policy-drift/
├── project.md
├── .env.example
├── companies.yaml
├── run.py                       # CLI: discover | fetch | extract | diff | estimate | analyze | aggregate | figures | write
├── policydrift/
│   ├── wayback.py               # CDX + fetch with caching and rate limit
│   ├── extract.py               # HTML → clean text, quality gates
│   ├── versions.py              # hashing, noise filtering, version runs
│   ├── diffing.py               # sentence/word diffs, hunks with context
│   ├── metrics.py               # length, readability, frequency
│   ├── llm_client.py            # APIM wrapper, token bucket, retries, cache
│   ├── prompts/                 # versioned prompt files (v1_classify.md, v1_summarize.md)
│   ├── analyze.py               # 4a + 4b + grounding check
│   ├── aggregate.py
│   ├── figures.py
│   └── writeups.py
├── data/                        # cache, raw, text (gitignored)
├── results/                     # tables + figures (committed)
├── site/                        # Vercel site: static frontend + api/vote.ts
│   ├── public/data/             # JSON exported by `run.py export-site`
│   └── api/vote.ts
├── notebooks/policy_drift_explorer.ipynb
└── outputs/                     # blog, LinkedIn, methodology drafts
```

## 8. Checkpoints and workflow

Work in the stages below. **Each checkpoint (🛑) is a hard stop:** summarize what was built, show the listed artifacts, list open questions, and wait for the user. Keep a running `PROGRESS.md` (checkpoint status, decisions made, the user's feedback) so work can resume across sessions.

### Stage A: Scaffold and data collection code
Build the repo layout, `companies.yaml`, `wayback.py`, `extract.py`, `versions.py` and unit tests (with small fixture HTML files so the tests run offline).

🛑 **Checkpoint 1: code review (data side).** Show the user:
- The repo tree and a short walkthrough of each module (about 5 lines each)
- The test results
- `companies.yaml` with the URL-verification status of each entry (verified / redirected / historical URLs found / problem)
- Discovery-only stats (CDX queries, no page fetching yet): snapshots found per document after monthly thinning, and the estimated fetch time at 1 req/s

### Stage B: Pilot run (5 companies, no LLM yet)
Fetch, extract, version and diff the pilot set: Google, Meta, Zoom, Xfinity, Anthropic.

🛑 **Checkpoint 2: verify extraction and diffs.** Show the user:
- For each pilot document: the version timeline, the number of excluded snapshots with their reasons, and length over time
- 3 side-by-side samples: archived page URL → extracted text excerpt, so the user can spot-check that the extraction captured the policy and not the page chrome
- 2 sample diffs rendered as readable Markdown
- Any noise-threshold judgment calls
- Fix anything the user flags before moving on

### Stage C: LLM layer, pilot only
Build `llm_client.py`: make the format-discovery test call to APIM, then the token bucket, cache, prompts v1 and grounding check. Run Phase 4 on the pilot set only.

🛑 **Checkpoint 3: verify the LLM judgments.** Show the user:
- The verbatim prompts
- 15 sample change cards (old quote / new quote / category / impact / rationale), mixed across impact labels
- The grounding-check failure rate, and the self-consistency rate on the pilot
- Whether the known events in the pilot set (Zoom 2023, Google 2023, Anthropic 2025) were detected and how they were labeled
- **The full-run token and time estimate, broken down per company**
- Iterate on the prompts here if needed. Bump the prompt version, and note that a change invalidates the cache.

### Stage D: Website UI on pilot data
Build `site/` against the pilot JSON exported from Stage C. Deploy a **preview** on Vercel (or run it locally if the user hasn't connected Vercel yet).

🛑 **Checkpoint 4: UI review.** Show the user:
- The preview URL (or local instructions) and screenshots of the home page, a company page and a change card, on mobile and desktop
- Voting working end to end (cast a vote, see the counts)
- The secrets grep result on the built bundle
- Collect UI feedback; keep the design simple

### Stage E: Full run
After approval at Checkpoint 3 (and preferably 4), run the full 60-company pipeline.

🛑 **Checkpoint 5: results review.** Show the user:
- The completion report: documents processed, low-coverage companies, exclusions, grounding failures, tokens spent
- All known-event checks: pass or fail, with an explanation for each failure
- Draft summary tables and figures
- `results/validation_sample.csv`, ready for the user to label

### Stage F: Publish
After the user labels the validation sample: compute kappa, finalize the figures, export the site data, deploy the site to production, and generate the blog, methodology and LinkedIn drafts.

🛑 **Checkpoint 6: final review.** Show the user every draft, with each number traced to its source file. Nothing gets posted; posting is the user's decision.

### Concurrency: what can run at the same time

| Work | Concurrency rule |
|---|---|
| **Wayback CDX/fetch** | Run politely, at **≤1 request/second globally** across all workers. Concurrency doesn't speed this up and risks an archive.org block. Run it as a background job with on-disk caching so it can resume. |
| **Extraction / diffing / metrics** | CPU-only and local. Parallelize freely (`concurrent.futures.ProcessPoolExecutor`) and run as documents finish fetching, without waiting for all fetches. |
| **LLM calls** | Use `asyncio` with about **4–8 concurrent requests per key**, each key with its own 45k TPM bucket (see §3, key pool). Throughput scales with the number of keys only if the measurement at Checkpoint 3 confirms the limits are per key. Process the documents in the order fetching finishes. |
| **Bottleneck awareness** | With several keys, **Wayback fetching becomes the bottleneck.** About 60 companies × 2 documents × ~100 monthly snapshots ≈ 12k requests ≈ 3–4 hours at 1 req/s. Start fetching first (right after Checkpoint 2 approval, for all 60 companies) so the snapshots download while Stages C and D proceed on the pilot data. |
| **Pipelining** | Structure the pipeline as stages over a per-document queue (fetch → extract → diff → LLM). The full run then streams: early companies reach the LLM while later ones are still fetching. |
| **Parallel tracks** | During Stage E, these can proceed alongside the full run: (1) site UI polish on pilot data, (2) figure code, (3) blog/methodology skeletons, (4) the user labeling the validation sample, once the first full-run batch has produced enough hunks. If Claude Code supports subagents or parallel sessions, Stage D (site) and Stage E (full run) are good candidates to run concurrently, because they share only the exported JSON contract. |

**Define the JSON data contract** (the schema for `site/public/data/*.json`) at the end of Stage C, so the site and the pipeline can evolve independently.

## 9. Definition of done

- [ ] Pilot on 5 companies reviewed by the user (Google, Meta, Zoom, Xfinity, Anthropic)
- [ ] Full run complete; exclusions and low-coverage companies documented
- [ ] Known-event checks pass, or failures are explained
- [ ] Validation sample labeled; kappa reported
- [ ] Figures render cleanly at LinkedIn square size
- [ ] Website deployed on Vercel; voting works; no secrets in the client bundle
- [ ] Colab notebook runs top to bottom from `results/` with no API key
- [ ] Every number in the LinkedIn and blog drafts has a source comment pointing to a results file
- [ ] No secrets in the repo (`git grep -i apim` returns only `.env.example`)