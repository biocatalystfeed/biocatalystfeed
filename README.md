<p><img src="assets/brand/logo-icon.svg" alt="BioCatalystFeed logo" width="64" height="64"></p>

# BioCatalystFeed

<!-- mcp-name: io.github.biocatalystfeed/biocatalystfeed -->

Website: https://biocat.ai · Contact: contact@biocat.ai

**An open-source catalyst feed for biotech: see what changed across clinical trials, FDA and EMA actions, NIH grants,
papers/preprints and SEC filings for the companies and drugs you follow.** Use it as a CLI, as an MCP server for AI
agents (Claude, Cursor, …), or as an [Apify actor](https://apify.com/biocatalystfeed/biocatalystfeed-clinicaltrials-monitor).

> ⚠️ **Not investment, legal or medical advice.** Data may be incomplete, delayed or wrong; PDUFA dates are unverified
> candidates from SEC filings. Always check the linked primary source.

## What it does
| Source | Command | What you get |
|---|---|---|
| ClinicalTrials.gov API v2 (NLM) | `bcf trials` | search, sponsor pipelines, **diffs**: new trials, status/phase/enrollment/date, primary-endpoint, arm, intervention, site-count and results-posted changes, each labelled **critical / notable / minor** |
| openFDA (Drugs@FDA, SPL labels) | `bcf fda` | approvals (incl. novel NME/BLA flag), submissions, label revisions, diffs |
| NIH RePORTER | `bcf grants` | grants by org / PI (middle-initial aware) / keyword; new awards, amount changes |
| PubMed + **Europe PMC** + bioRxiv/medRxiv | `bcf papers` | papers & preprints, **deduplicated by DOI/PMID** across sources |
| SEC EDGAR | `bcf sec` | 8-K mentions of PDUFA dates (UNVERIFIED candidates, linked to the filing) |
| European Medicines Agency (EMA) | `bcf ema` | EU centrally authorised medicines: CHMP opinions, EC authorisations, refusals, withdrawals, suspensions; orphan/PRIME flags; diffs |
| EMA extensions of indication (EU) | `bcf ema-indications` | **CHMP opinions on new indications** for already authorised EU medicines (published the day after each monthly CHMP meeting) and **withdrawn extension applications** (often with EMA's provisional negative view), with holder, INN, therapeutic area, outcome, date and the EMA page carrying the new indication text or withdrawal Q&A; diffs flag newly published opinions and withdrawals |
| Federal Register (FDA notices) | `bcf adcom` | FDA advisory committee meetings: committee, meeting date, NDA/BLA numbers and sponsors from the agenda; postponements/cancellations; diffs |
| openFDA complete response letters (FDA) | `bcf crl` | FDA complete response letters (CRLs) for NDAs/BLAs: company, application, product, deficiency topics (facility, product quality, clinical, safety ...), first-deficiency excerpt, PDF link; diffs flag new letters and Unapproved → Approved |
| FDA Orange Book (patents + exclusivities) | `bcf orange-book` | patent and exclusivity expiries per NDA/ANDA (NCE, orphan, pediatric, new-indication, 180-day generic ...), soonest first; `loe` = last listed protection per application (**loss-of-exclusivity** date); diffs flag new listings, moved expiries and delistings |
| Health Canada Notices of Compliance | `bcf health-canada` | Canadian drug and biologic approvals: new drugs (NDS), new active substances, priority reviews, NOC/c (conditional), supplements (new indications), generics with their reference product; brand, DIN, ingredients; diffs flag new NOCs and suspensions |
| Health Canada Submissions Under Review | `bcf health-canada-review` | **filings accepted into review in Canada** (new drug submissions and supplements: company, ingredient, therapeutic area, month accepted, new active substance / priority / NOC/c / biosimilar flags) and **how completed ones ended** (NOC, NOC/c, **cancelled by sponsor**, NON/NOD-withdrawal) with control number and dates; diffs flag newly accepted and newly completed submissions |
| FDA Purple Book (licensed biologics) | `bcf purple-book` | licensed biologics per BLA: new 351(a) BLAs, **biosimilars** and **interchangeables** with their reference product, revocations, FDA-listed reference-product / first-interchangeable / orphan exclusivity expiries; `landscape` = per reference product, its biosimilars and exclusivity date (biologic **loss-of-exclusivity** view); diffs flag new BLAs, biosimilar → interchangeable, revocations and moved exclusivity dates |
| FDA orphan drug designations (OOPD) | `bcf orphan` | **orphan designations** within days of FDA granting them (sponsor, product, designated condition), orphan approvals with the approved indication, withdrawn/revoked designations, and **orphan exclusivity** end dates (7 years from approval); diffs flag new designations, approvals of earlier designations, withdrawals and sponsor transfers |
| FDA REMS (risk evaluation and mitigation strategies) | `bcf rems` | **new REMS programs** (serious-risk drugs, e.g. complement inhibitors, REMS for new approvals), **modifications** and **releases** (FDA removing a REMS) per product / application number; elements (ETASU, enrollment, training), goals; diffs flag new, modified and released REMS. No sponsor field; REMS is not an approval |
| FDA device PMAs (openFDA) | `bcf pma` | **Class III device and companion diagnostic (CDx)** Premarket Approvals: original PMAs and Panel-Track supplements (major new indications) by default, with applicant, trade/generic name, advisory committee, expedited-review flag, decision code and approval-order statement; watches flag new PMAs and decision/track changes |
| French HAS drug evaluations (SMR / ASMR) | `bcf has` | **French Transparency Commission opinions** from the Haute Autorité de Santé: **ASMR** added clinical value (I major … V none) and **SMR** medical benefit (Important, Modéré, Faible, Insuffisant = unfavourable to reimbursement) per HAS dossier, with request type (first listing, extension of indication, re-evaluation), products, opinion date, T0 / CEPS transmission dates and a link to the full opinion; watches flag new opinions and rating changes. HAS publishes no company field; text is French |
| FDA FAERS aggregate counts (openFDA) | `bcf faers` | **aggregate** adverse-event report counts for one drug: total reports, serious reports, and top MedDRA reaction terms. Individual patient records are not returned. FAERS reports are voluntary/spontaneous and do not establish incidence or causality |
| FDA SPL label sections (openFDA) | `bcf drug-label` | selected Structured Product Label sections (boxed warning, indications, contraindications, warnings, adverse reactions, interactions, dosage) and a DailyMed link. `bcf fda labels` remains the recent label-version list |
| FDA drug recalls (openFDA enforcement reports) | `bcf recalls` | **drug recalls** per product, weekly: Class I / II / III, status (ongoing, completed, terminated), recalling firm, brand / generic names and NDA / ANDA / BLA numbers, reason (CGMP, sterility, impurities, subpotency ...), distribution, dates; filter by firm, drug, application, class, Rx-only; diffs flag new recalls, reclassification, status changes and newly assigned recall numbers |
| Company cash runway ESTIMATE (SEC EDGAR XBRL) | `bcf runway` | **cash and equivalents** + short-term investments at the latest reported balance sheet, the last 4 quarters of **operating cash flow** (single quarters derived from year-to-date 10-Q / 10-K values, flagged), average and last-quarter burn, and an **estimated runway in months**; per company by ticker, CIK or name; diffs flag a new balance sheet or a changed estimate. Simple arithmetic on reported filings, not a forecast and not investment advice |
| Licensing deal terms (SEC EDGAR 8-K, Item 1.01) | `bcf deals` | **licensing, collaboration and co-development deals** disclosed by biotech and pharma issuers in 8-K Item 1.01 filings: counterparty, and the filing sentences stating **upfront** payments (cash or equity), **milestone** payments, **royalty** terms and profit/cost sharing where stated, with a link to the filing. UNVERIFIED regex extraction; read the linked filing |
| **FDA decision calendar** (SEC EDGAR 8-Ks + Federal Register + Drugs@FDA + openFDA CRLs) | `bcf fda-decisions` | one list of upcoming **PDUFA dates** (company-disclosed in 8-Ks), **AdCom meetings**, recent **approvals** and **CRLs**; filter by drug, company/ticker, condition, kind, date window or `--upcoming DAYS`; every event has `confidence` (company-disclosed / scheduled / confirmed), `date_precision` and `provenance`; **watches notify** on new events, moved PDUFA dates, postponed AdComs and status flips |
| **Trial readout calendar** + **Trials at Risk** (ClinicalTrials.gov) | `bcf readouts` | market-wide upcoming **primary completion dates** (ESTIMATED / ACTUAL), filter by sponsor/ticker, condition, intervention, phase, window, industry-only, ticker-only; watches report new readouts and **slipped dates**; `at-risk` flags stopped, overdue, delayed and enrollment-shortfall trials with a risk score; Markdown / HTML / RSS / JSON digests and **iCalendar (.ics)** (`--ics FILE`); static site `bcf readouts page` with per-company and per-month pages and subscribable `.ics` feeds (live at [biocat.ai/calendar](https://biocat.ai/calendar/), e.g. [biocat.ai/calendar/calendar.ics](https://biocat.ai/calendar/calendar.ics)) |
| All of the above | `bcf profile` | one merged company profile (name or ticker) |

**Optional global coverage (`--global` / `include_global`).** Off by default. When you turn it on, BCF also links to records in trial registries outside the US and EU, such as China's ChiCTR and other WHO-listed national registries, and flags papers from other jurisdictions. These records may come from research run under regulatory, ethics and data standards different from, and sometimes lighter than, those of the US or EU. They are labelled "non-FDA/EMA registry". The option is for users who want to see everything that is out there. Inclusion is not an endorsement or recommendation and is not medical, legal or investment advice.

Records are links (registry ID + URL, from ClinicalTrials.gov secondary IDs); papers get `jurisdiction_flag` from author-affiliation countries (`"unknown"` when none is found). Details: `bcf --global --help` or [docs/GLOBAL.md](docs/GLOBAL.md).

Across tools: `--exclude TERM …` to drop noise, `--rank` for relevance ordering, and `--rss` / `--json-feed` digest
files on every `watch` (local files you can serve or feed into any reader; nothing is emailed). **Webhook alerts (0.4.1):**
`--webhook URL` (repeatable) on every `watch` POSTs the changes when something changed: `--webhook-format json` (default;
signed with `x-bcf-signature: sha256=<HMAC>` when `BCF_WEBHOOK_SECRET` is set), `slack` or `discord` (incoming-webhook
text); `--webhook-always` also posts empty runs. Failures are reported on stderr and never stop the watch.

## Quickstart
```bash
python3 -m venv .venv && source .venv/bin/activate   # macOS/Homebrew Python blocks global pip installs (PEP 668)
pip install biocatalystfeed
# no venv needed:  uvx --from biocatalystfeed bcf --help    or    pipx install biocatalystfeed

bcf trials search --sponsor "Viking Therapeutics" --phase PHASE3
bcf trials search --sponsor TERN                           # known names/tickers are alias-resolved (CT.gov: "Terns, Inc."); --no-aliases to send as typed
bcf papers search --drug resmetirom --since 2026-09-01 --exclude mice rat --rank
bcf grants search --pi "Ioannou, George N" --since 2024-01-01 --no-future
bcf sec pdufa MDGL --since 2023-01-01
bcf profile Lilly MDGL "Viking Therapeutics" --md profiles.md
bcf ema search --status Opinion --since 2026-09-01          # latest CHMP opinions (EU)
bcf ema-indications search --days 60                        # EU new-indication opinions + withdrawn extension applications, last 60 days
bcf adcom upcoming --area drugs biologics                   # scheduled FDA advisory committee meetings
bcf crl search --since 2026-01-01 --status Unapproved       # FDA complete response letters, newest first
bcf orange-book loe --company "Novo Nordisk"                # last listed patent/exclusivity per NDA (LOE dates)
bcf orange-book search --upcoming-days 90 --kind exclusivity # exclusivities expiring in the next 90 days
bcf health-canada search --nas --days 90                   # new active substances approved in Canada, last 90 days
bcf health-canada-review search --stage under_review --nas  # new active substances under review in Canada (filings)
bcf orphan search --days 30                                 # FDA orphan designations granted in the last 30 days
bcf orphan exclusivity --upcoming-days 180                  # orphan exclusivities ending in the next 6 months
bcf rems search --days 90                                   # FDA REMS programs approved, modified or released in the last 90 days
bcf rems search --state released --date-by released         # REMS that FDA removed, newest first
bcf recalls search --classification 1 --days 90 --rx-only    # Class I prescription-drug recalls in the last 90 days
bcf recalls search --firm Pfizer --days 365                 # one firm's drug recalls in the past year
bcf pma search --days 90                                    # original PMAs + Panel-Track supplements, last 90 days
bcf pma search --device "companion diagnostic" --days 365   # oncology / precision-medicine CDx approvals
bcf has search --days 90 --added-value                    # French HAS opinions with ASMR I-IV in the last 90 days
bcf has search --product lenacapavir                        # one product / INN, ASMR and SMR ratings
bcf faers --drug semaglutide                               # FAERS aggregate counts (not incidence; not causality)
bcf drug-label --drug Ozempic                              # selected SPL sections + DailyMed link
bcf runway search VKTX "Sarepta" 0001607678                 # cash, quarterly burn and ESTIMATED runway months from SEC XBRL
bcf deals search --days 30                                 # licensing deal terms from biotech/pharma 8-Ks in the last 30 days
bcf fda-decisions search --upcoming 90                     # PDUFA dates (8-K) + AdComs in the next 90 days, soonest first
bcf fda-decisions search --company BBIO                     # all FDA decision events for a ticker (pdufa, adcom, approval, crl)
bcf fda-decisions search --drug semaglutide --kinds approval crl --since 2025-01-01
bcf readouts search --upcoming 60 --condition obesity          # industry Ph2/3 primary completions in the next 60 days
bcf readouts search --sponsor VKTX --upcoming 720 --md vktx.md  # one company's readouts + a Markdown digest
bcf readouts at-risk --condition NASH --html risk.html          # Trials at Risk (stopped / overdue / delayed / enrollment shortfall)
bcf readouts search --sponsor LLY --upcoming 365 --ics lly.ics  # import into Google / Apple / Outlook calendar (all-day events, stable UIDs)
bcf fda-decisions search --upcoming 180 --ics fda.ics           # PDUFA (company-disclosed) + AdCom dates as a calendar

# watches: first run = baseline, later runs report what changed (cron it daily)
bcf trials --db bcf.db watch --name obesity --condition obesity --phase PHASE3 --rss obesity.rss
bcf trials --db bcf.db changes --name obesity --min-severity critical   # terminations, endpoint rewrites
bcf readouts --db bcf.db watch --name ph3-90d --phases PHASE3 --upcoming 90 --digest-html readouts.html --json-feed readouts.feed.json   # notify: new readouts, date slips, ESTIMATED->ACTUAL
bcf fda-decisions --db bcf.db watch --name obesity-fda --condition obesity --json-feed fda.feed.json   # notify: new/moved PDUFA dates, AdComs, approvals, CRLs
bcf papers --db bcf.db watch --name mdgl --affiliation "Madrigal Pharmaceuticals" --json-feed mdgl.feed.json
bcf readouts --db bcf.db watch --name ph3-90d --webhook "$SLACK_WEBHOOK_URL" --webhook-format slack   # push alerts to Slack/Discord/any URL
```
Global flags such as `--db` go **after the tool name and before the subcommand**: `bcf trials --db bcf.db changes`, not `bcf --db bcf.db trials changes` or `bcf trials changes --db bcf.db`.
`bcf trials changes` prints a readable one-line-per-change summary; add `--json` for one JSON object per line.
PubMed `--since`/`--until` filter on the publication date shown in the output (Europe PMC uses first-publication date).

The old commands (`trialwatch`, `fdawatch`, `grantwatch`, `paperwatch`, `secwatch`, `trialwatch-mcp`) still work.

### MCP server
```json
{"mcpServers": {"biocatalystfeed": {"command": "uvx", "args": ["biocatalystfeed", "mcp"],
  "env": {"BIOCATALYSTFEED_DB": "/path/to/bcf.db"}}}}
```
(or point `command` at an installed `biocatalystfeed-mcp`). Listed in the official MCP Registry as
`io.github.biocatalystfeed/biocatalystfeed`.
Tools include `search_trials`, `sponsor_pipeline`, `fda_approvals`, `company_profile`, `search_grants`,
`search_papers`, `sec_pdufa_mentions`, `ema_medicines`, `fda_adcom_meetings`, `fda_complete_response_letters`, `fda_decisions` (FDA decision calendar), `rems_programs` (FDA REMS), `fda_drug_recalls` (FDA drug recalls), ``cash_runway`` (cash runway estimate from SEC XBRL), `licensing_deal_terms` (licensing deal terms from 8-K Item 1.01), `readout_calendar` (trial readout calendar), `trials_at_risk`, `snapshot_*` (incl. `snapshot_fda_decisions`, `snapshot_readouts`) / `*_changes_since`, `list_watches` (which watches exist in the local DB, 0.4.2), `purple_book_products` / `purple_book_exclusivity` / `purple_book_biosimilar_landscape` (FDA Purple Book), `orphan_designations` / `orphan_exclusivity` (FDA orphan designations), `ema_indication_extensions` (EU extensions of indication), `health_canada_submissions` (Health Canada submissions under review and outcomes), `get_paper` / `get_grant` (lookup by ID), `drug_program_lookup` / `programs_by_target` (canonical drug programs from Open Targets, RxNorm, NCI Thesaurus and ClinicalTrials.gov), `fda_device_pma` (FDA Class III device and companion-diagnostic PMAs), `has_smr_asmr` (French HAS SMR / ASMR), `fda_faers_counts` (FAERS aggregate counts), `fda_drug_label` (SPL label sections), and `changes_feed` (RSS / JSON Feed / Markdown / HTML). 79 stdio tools.

**Provenance on every record (0.3.6).** Every record returned by every MCP tool (stdio and hosted), and by `bcf readouts`
/ `bcf fda-decisions` / `bcf trials search`, carries `verified_as_of` (UTC), `source_url` (the official record or API URL),
`verify_hash` (`sha256:` of the record's canonical JSON, excluding the provenance and ticker fields; re-check with
`biowatch.provenance.check(record)`), and, where a company is named, `ticker`, `ticker_confidence` (1.0 source-given,
0.95 alias table, 0.9 SEC exact name, 0.6 SEC name prefix, 0 none) and `ticker_method`.

### Configuration
| Env var | Purpose |
|---|---|
| `BIOCATALYSTFEED_CONTACT` | contact email put in the SEC User-Agent (SEC fair-access policy). Default is the project contact (`contact@biocat.ai`); set it to your own contact for heavy SEC use |
| `SEC_USER_AGENT` | full SEC User-Agent override |
| `NCBI_EMAIL` | optional email sent to NCBI E-utilities |
| `OPENFDA_API_KEY` | optional openFDA API key (free at open.fda.gov/apis/authentication); raises daily/minute rate limits. Never logged |
| `NCBI_API_KEY` | optional NCBI E-utilities API key (free from your NCBI account settings); raises the PubMed limit from 3 to 10 req/s. Never logged |
| `BIOCATALYSTFEED_DB` (or `TRIALWATCH_DB`) | SQLite DB for the MCP server |
| `FDAWATCH_ALIASES` | JSON file extending the company alias table |

## How it compares
Facts about DataLookout are from datalookout.com, its /citeline-alternative and /clinical-trial-monitoring pages (checked 2026-10-21 PT). We have not tested
their product. Fuller, cited comparison: [`docs/COMPARISON.md`](docs/COMPARISON.md); three-way matrix incl. DropwatchHQ Bio Catalyst: [`samples/competitor_matrix.md`](samples/competitor_matrix.md).

| | BioCatalystFeed (open source) | DataLookout |
|---|---|---|
| Price | Free to self-host (BSL 1.1 from 0.4.0; 0.3.6 and earlier Apache-2.0); free hosted MCP endpoint (200 tool calls/day) | Free tier; Pro $49/month |
| Sources | ClinicalTrials.gov, openFDA (approvals, labels, FAERS aggregate counts, SPL sections, CRLs, drug recalls, device PMAs), NIH RePORTER, PubMed, Europe PMC, bioRxiv/medRxiv, SEC EDGAR (PDUFA dates, XBRL cash-runway estimate, 8-K Item 1.01 licensing deals), EMA (incl. extensions of indication), Federal Register (FDA AdComs), FDA Orange Book (patents, exclusivities), FDA Purple Book (biologics, biosimilars), FDA orphan designations, FDA REMS, French HAS SMR/ASMR, Health Canada NOC and submissions under review | ClinicalTrials.gov |
| Change tracking | Diffs between your own runs (trials: status, phase, enrollment, dates, sponsor, title, why stopped, primary endpoints, arms, interventions, site counts, results posting; severity critical/notable/minor; plus FDA, EMA, AdCom, grant, paper and SEC changes) | Daily scan; 13 fields incl. status, enrollment, primary endpoints, interventions, results, site counts, completion dates; changes marked Stopped/Notable/Minor |
| Delivery | CLI, MCP server for AI agents (local, or hosted read-only subset), RSS/JSON Feed files, webhooks (JSON/Slack/Discord), Apify actor, optional weekly email digest on biocat.ai | Morning email digest + dashboard inbox |
| Watch limits | None when self-hosted | Free: 1 sponsor + 1 disease watchlist + 1 saved search; Pro: 10 of each |
| Scheduling | You run it (cron, Apify schedule) | Hosted, daily |
| Setup | Python install | "2 minutes" (their claim) |

Pick DataLookout for a hosted, emailed, ClinicalTrials.gov-only digest. Pick BioCatalystFeed if you want several
sources per company or ticker, agent/MCP access, or to self-host.

### Trial change severity (v0.3.0)
Every trial change carries `severity`, and date changes carry `shift_days`:
- **critical**: status moves to TERMINATED / SUSPENDED / WITHDRAWN, a why-stopped reason appears, or the primary
  endpoint(s) are rewritten.
- **notable**: other status or phase changes, new trials, lead-sponsor changes, results posted, arm or intervention
  changes, enrollment changes of 20% or more, start / primary completion / completion dates moved 30+ days.
- **minor**: everything else (small date or enrollment tweaks, site-count changes, title edits).

Filter with `--min-severity notable|critical` on `bcf trials watch` / `changes`, or `min_severity` in the MCP tool
`trial_changes_since`. Snapshots made by older versions start tracking the new fields on their next run, so upgrading
doesn't produce a burst of false changes.

### Search filters (v0.2.1)
- `--exclude` takes words or phrases (space- or comma-separated); matching is whole-word and case-insensitive, and a
  trailing `*` is a prefix wildcard (`--exclude "murin*" rat`).
- `--rank` scores title hits 3 and other-field hits 1 (simple plurals tolerated), +1 for exact multi-word phrases in
  the title and +2 when every query term matches; ties break by newest date. The score is in `relevance`.

## Data sources, limits and etiquette
Built-in throttles follow each source's published policy (e.g. NIH RePORTER 1 req/s, NCBI ≤3 req/s without key, SEC
≤10 req/s with a declared User-Agent, openFDA 1,000 req/day per IP without key). We store **metadata and links only**
for papers/preprints, never abstracts. Change detection only covers your own runs; there's no historical backfill.
PDUFA dates are regex extractions from company 8-K text (FDA does not publish PDUFA dates); `bcf fda-decisions` labels them `confidence: company-disclosed` with the filing link, and always read the filing. Data provided by the U.S. Food and Drug Administration (https://open.fda.gov). Source: European Medicines Agency
(EMA), https://www.ema.europa.eu. Full attributions are in [`NOTICE`](NOTICE). Design notes
and per-source terms are in [`docs/DEVELOPER-NOTES.md`](docs/DEVELOPER-NOTES.md).

## Hosted MCP endpoint (free)
A free, read-only, rate-limited MCP endpoint (Streamable HTTP, no account) runs on Cloudflare Workers:

    https://mcp.biocat.ai/mcp

```json
{"mcpServers": {"biocatalystfeed-hosted": {"type": "http", "url": "https://mcp.biocat.ai/mcp"}}}
```
It offers **30 tools**, all with provenance fields (`source_url`, `verified_as_of`, `verify_hash`):
`search_trials`, `get_trial`, `sponsor_pipeline`, `company_profile`, `fda_approvals`, `search_papers`,
`fda_complete_response_letters`, `fda_decisions`, `readout_calendar`, `trials_at_risk`, `fda_adcom_meetings`,
`orange_book_protections`, `orange_book_loe`, `purple_book_products`, `purple_book_exclusivity`,
`purple_book_biosimilar_landscape`, `orphan_designations`, `orphan_exclusivity`, `ema_medicines`,
`ema_indication_extensions`, `health_canada_notices`, `health_canada_submissions`, `rems_programs`,
`fda_drug_recalls`, `licensing_deal_terms`, `drug_program_lookup`, `programs_by_target`, and the hosted-only **`paper_retraction_check`**,
**`condition_landscape`** and **`condition_momentum`**. `cash_runway`, HAS, FAERS counts and SPL label sections stay off the hosted endpoint.
`drug_program_lookup` resolves a drug name, brand, code or synonym to a canonical program record (Open Targets CC0, RxNorm, NCI Thesaurus, ClinicalTrials.gov). `programs_by_target` lists known programs for a gene symbol, target name or Ensembl ID, with optional min phase, modality and limit. Annotation and registry data only; not medical or investment advice.
A cached public `GET /calendar.json` (90-day readout calendar, refreshed every 6 h; feeds biocat.ai/calendar) is also served.
`GET` / `HEAD` `/favicon.ico` on the hosted host redirects to `https://biocat.ai/favicon.ico`. Package and hosted Worker version: **0.4.14**.
**Free tier:** 200 tool calls per IP per UTC day (resets at 00:00 UTC) and 30 requests/minute. `initialize` and `tools/list` don't count. Over the limit you get HTTP 429 with JSON-RPC error `-32002`, `Retry-After` and `x-daily-*` headers. `/calendar.json` is unmetered. API keys for higher limits are planned but not yet available. **Self-hosting is free and unlimited:** `pip install biocatalystfeed`.
Orange Book lookups on the hosted endpoint use the openFDA Orange Book JSON API and need at least one filter.
Health Canada Notices of Compliance use a published snapshot (`https://biocat.ai/data/hosted/hc-noc.json`) because the live NOC tables are about 49 MB and do not fit Worker memory. Purple Book, orphan designations, and EMA tools try a hosted snapshot first, then the live source.
**Retraction warning (hosted only, free):** `paper_retraction_check` takes up to 50 PMIDs or DOIs and reports, per paper, whether it is retracted, partially retracted, under an expression of concern or corrected, with links to each notice, the first notice date and how many sources agree (PubMed, Crossref including Retraction Watch records, OpenAlex). An OpenAlex-only signal is shown as `possible_retraction` with no warning. `none_found` means no notice was found, not that a paper is sound. One call counts as one tool call toward the free daily limit. Informational only; not medical or investment advice. Data: PubMed/MEDLINE (U.S. National Library of Medicine), Crossref metadata including the Retraction Watch Database (The Center for Scientific Integrity, openly available via Crossref), OpenAlex (CC0). This tool is not part of the source-available package.
**Landscape reports (hosted only, free):** `condition_landscape` lists every sponsor with active trials in a condition, by phase (with ticker matching), the phase distribution, new-entrant sponsors, newly posted trials, upcoming primary completions and recently stopped trials; `condition_momentum` compares up to 8 disease areas by new trials, active Phase 3 and stops (documented formula). ClinicalTrials.gov registry counts only; not a forecast and not investment advice. Not part of the source-available package.
Watches, change history, `cash_runway`, and the remaining stdio-only sources need the local install above. No request logs are kept; see
[`TERMS.md`](TERMS.md) and [`PRIVACY.md`](PRIVACY.md). Source: [`worker/`](worker/).

## Contributing / Testing
```bash
git clone https://github.com/biocatalystfeed/biocatalystfeed && cd biocatalystfeed
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
pytest                      # offline tests; live-API tests are skipped by default
TRIALWATCH_LIVE=1 pytest    # also run tests that call the real public APIs (needs network; slower)
```

## Contributing & licence
See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) and [`SECURITY.md`](SECURITY.md) (report vulnerabilities privately). **Licence:** version 0.4.0 and later is under the [Business Source License 1.1](LICENSE). You can use, modify and self-host it for any purpose, including commercial internal use, but you cannot offer it to others as a competing catalyst, trial, FDA data, alert, API or MCP service. Each version becomes Apache-2.0 twelve months after its release. **Versions 0.3.6 and earlier stay [Apache-2.0](LICENSES/Apache-2.0.txt).** See [NOTICE](NOTICE). For commercial licensing, contact contact@biocat.ai. BioCatalystFeed is
independent and not endorsed by NLM, NIH, FDA, SEC, EMA, the Office of the Federal Register, EMBL-EBI/Europe PMC, or bioRxiv/medRxiv.
