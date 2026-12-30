"""BioCatalystFeed MCP server (stdio): trials, FDA, grants, papers, SEC, EMA, FDA AdCom, FDA CRL, FDA Orange Book, Health Canada NOC and submissions under review, FDA REMS, FDA drug recalls, FDA FAERS aggregate counts, FDA SPL label sections, SEC cash runway estimates, SEC 8-K licensing deal terms, FDA Purple Book, FDA decision calendar, trial readout calendar and Trials at Risk tools. Works with mcp SDK 1.x (FastMCP) and 2.x (MCPServer)."""
from __future__ import annotations
import os
try:
    from mcp.server import MCPServer as _Server  # mcp >= 2
except ImportError:  # pragma: no cover
    from mcp.server.fastmcp import FastMCP as _Server  # mcp 1.x
from .client import CTGovClient
from .core import search, run_watch, raw_search
from .normalize import normalize
from .report import sponsor_pipeline as _pipeline
from .store import Store

INSTRUCTIONS = (
    "BioCatalystFeed: read-only public biotech data (ClinicalTrials.gov, openFDA (approvals, labels, FAERS aggregate counts, CRLs, recalls, device PMAs), FDA Orange Book, Purple Book and orphan designations, Federal Register "
    "AdComs, EMA (incl. extensions of indication), Health Canada (approvals and submissions under review), NIH RePORTER, PubMed/Europe PMC/preprints, SEC EDGAR, Open Targets, RxNorm, NCI Thesaurus). Not investment, legal or medical advice; "
    "always cite the record's source_url. How to choose a tool: "
    "(1) one-off lookups use search_* / get_trial / get_paper / get_grant / fda_* / ema_medicines / ema_indication_extensions / orange_book_* / health_canada_notices / health_canada_submissions / rems_programs / fda_drug_recalls / fda_faers_counts / fda_drug_label / cash_runway / licensing_deal_terms / purple_book_* / orphan_* / sec_pdufa_mentions / drug_program_lookup / programs_by_target "
    "(network, change nothing); "
    "(2) 'what is coming up' uses fda_decisions (PDUFA dates, AdComs, approvals, CRLs) and readout_calendar (trial "
    "primary completions); trials_at_risk flags stopped, overdue and slipping trials; company_profile merges everything "
    "for one company or ticker; "
    "(3) monitoring is two steps (list_watches shows existing watches): a snapshot_* tool stores a named query in the local DB and returns what changed since "
    "its previous run (the first run is a baseline), and the matching *_changes_since tool or changes_feed reads stored "
    "changes later without any network call. "
    "Company names and tickers are alias-resolved; every record carries verified_as_of, verify_hash, source_url and "
    "ticker_confidence. PDUFA dates are company-disclosed (SEC 8-K) and may move; trial dates labelled ESTIMATED can slip."
)
try:
    mcp = _Server("biocatalystfeed", instructions=INSTRUCTIONS)
except TypeError:  # pragma: no cover - very old SDKs without instructions
    mcp = _Server("biocatalystfeed")
from .tooldocs import tool as _tooldoc


def _tool(kind: str):
    return _tooldoc(mcp, kind)


_client = CTGovClient()
from fdawatch.client import OpenFDAClient
_fda = OpenFDAClient()
_db = os.environ.get("BIOCATALYSTFEED_DB") or os.environ.get("TRIALWATCH_DB") or os.path.expanduser("~/.trialwatch.db")


def _clamp(n, hi: int, lo: int = 1) -> int:
    """MCP clients (LLMs) can pass any number; keep request sizes bounded so one call can't fan out unboundedly."""
    return max(lo, min(int(n), hi))


@_tool("read")
def search_trials(sponsor: str | None = None, condition: str | None = None, intervention: str | None = None,
                  phases: list[str] | None = None, statuses: list[str] | None = None,
                  changed_since: str | None = None, max_records: int = 50, exclude: list[str] | None = None,
                  rank: bool = False, include_global: bool = False, global_sources: list[str] | None = None) -> list[dict] | dict:
    """Search clinical trials (ClinicalTrials.gov by default). sponsor is alias-resolved for known companies/tickers. Set `include_global: true` to also include links to records in non-FDA/EMA registries (China's ChiCTR, other WHO-listed national registries). Global results carry `registry_class: "non-FDA/EMA registry"` and a `global_disclaimer`. Off by default.
    Links (registry ID + URL from ClinicalTrials.gov secondary IDs) are in each trial's global_links. When showing global results to a user, keep the label
    and the disclaimer. include_global: Opt-in. Adds non-FDA/EMA sources that may follow different, sometimes lighter,
    regulatory standards. Results are labelled. Not an endorsement or medical or investment advice.
    phases e.g. ["PHASE2","PHASE3"]; statuses e.g. ["RECRUITING"]; changed_since YYYY-MM-DD; global_sources subset of
    ["chictr","ictrp"]. exclude drops trials whose title/conditions/interventions contain any term; rank sorts
    by relevance to the query."""
    from biowatch import filters, globalcov as gc
    q = dict(sponsor=sponsor, condition=condition, intervention=intervention, phases=phases, statuses=statuses,
             changed_since=changed_since)
    if include_global:
        srcs = gc.parse_sources(global_sources)
        rows = []
        for st in raw_search(_client, max_records=_clamp(max_records, 500), extra_fields=["SecondaryIdInfo"], **q):
            r = normalize(st); r["global_links"] = gc.registry_links(gc.secondary_ids(st), r["nct_id"], srcs); rows.append(r)
    else:
        rows = search(_client, max_records=_clamp(max_records, 500), **q)
    rows = filters.exclude(rows, exclude)
    if rank: rows = filters.rank(rows, condition, intervention, date_field="last_update_posted")
    if not include_global: return rows
    out = {"trials": rows}
    if any(r["global_links"] for r in rows): out["global_disclaimer"] = gc.GLOBAL_DISCLAIMER
    return out


@_tool("read")
def get_trial(nct_id: str) -> dict:
    """Get one normalized trial record by NCT ID. Same fields as search_trials results; a malformed ID returns an error."""
    return normalize(_client.get(nct_id))


@_tool("snapshot")
def snapshot_watch(name: str, sponsor: str | None = None, condition: str | None = None,
                   intervention: str | None = None, phases: list[str] | None = None) -> dict:
    """Trials only (ClinicalTrials.gov trial records: status, phase, enrollment, dates). Snapshot a saved trial query ('watch') into the local DB and return what changed since its previous snapshot. Not the readout calendar (use snapshot_readouts for primary-completion / readout watches) and not FDA decisions (use snapshot_fda_decisions). For other sources use the matching snapshot_* tool (snapshot_papers, snapshot_rems ...). Writes a run to the local DB (BIOCATALYSTFEED_DB); the first call for a name is a baseline with no changes. Use search_trials for one-off lookups and trial_changes_since to read stored changes later. sponsor is alias-resolved like search_trials."""
    info = run_watch(_client, Store(_db), name, sponsor=sponsor, condition=condition, intervention=intervention, phases=phases)
    info.pop("trials")
    return info


@_tool("local")
def trial_changes_since(since: str, watch: str | None = None, min_severity: str | None = None) -> list[dict]:
    """List detected changes since an ISO date, optionally for one watch: new trials and status, phase, enrollment,
    date, primary-endpoint, arm, intervention, site-count and results-posted changes. Each change has a severity
    (critical = terminated/suspended/withdrawn, why-stopped added, primary endpoint rewritten; notable; minor) and date
    changes carry shift_days. min_severity ('notable' or 'critical') drops lower levels. Reads the local snapshot DB only (no network call); changes exist only after snapshot_watch has run at least twice for a watch."""
    return Store(_db).changes(watch=watch, since=since, min_severity=min_severity)


@_tool("read")
def sponsor_pipeline(sponsor: str, max_records: int = 300) -> dict:
    """Summarize a sponsor's trial pipeline by phase and status, with active trials sorted by primary completion. sponsor is alias-resolved (company name or ticker, e.g. 'TERN')."""
    return _pipeline(search(_client, sponsor=sponsor, max_records=_clamp(max_records, 1000)))


@_tool("read")
def fda_approvals(sponsor: str | None = None, since: str | None = None, until: str | None = None,
                  application_number: str | None = None, novel_only: bool = False, max_results: int = 100) -> list[dict]:
    """Drugs@FDA submissions/approvals from openFDA (ORIG + supplements), newest first. sponsor is alias-resolved
    (e.g. 'Lilly', 'MDGL'); since/until filter submission status date YYYY-MM-DD; novel_only = original NME/BLA approvals."""
    from fdawatch.core import fda_approvals as _fa
    return _fa(_fda, sponsor=sponsor, since=since, until=until, application_number=application_number, novel_only=novel_only)[:_clamp(max_results, 1000)]


@_tool("read")
def company_profile(company: str, recent_days: int = 365, include_collaborations: bool = False, basic: bool = False,
                    preprint_days: int = 7) -> dict:
    """Merged company view: ClinicalTrials.gov pipeline (lead sponsor, alias-resolved) + FDA applications, novel approvals,
    recent FDA actions and label updates, plus (unless basic=True) NIH grants, PubMed papers (affiliation + key drugs),
    bioRxiv/medRxiv preprints via Europe PMC (last preprint_days; 0 = skip) and SEC 8-K PDUFA-date
    candidates (UNVERIFIED). Accepts name or ticker (e.g. 'Viking Therapeutics', 'TERN')."""
    from fdawatch.core import company_profile as _cp
    from grantwatch.core import ReporterClient
    from paperwatch.core import PubMedClient, RxivClient, EuropePMCClient
    from secwatch.core import SECClient
    kw = {} if basic else dict(grant_client=ReporterClient(), pubmed_client=PubMedClient(), sec_client=SECClient(),
                               rxiv_client=RxivClient() if preprint_days > 0 else None, preprint_days=max(preprint_days, 1),
                               epmc_client=EuropePMCClient() if preprint_days > 0 else None)
    return _cp(_client, _fda, company, recent_days=recent_days, include_collaborations=include_collaborations, **kw)


@_tool("local")
def fda_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Drugs@FDA submission and SPL label-revision changes only (new submissions, approvals, label version bumps) since an ISO date, from `bcf fda watch` (fdawatch) CLI watches. Not FAERS counts, not SPL section text, and not the FDA decision calendar: for PDUFA / AdCom / CRL / approval event changes recorded by snapshot_fda_decisions use fda_decision_changes_since. Reads the local snapshot DB only (no network call); changes exist only after the fdawatch CLI watch has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with the fdawatch CLI (`bcf fda watch`)."""
    from fdawatch.store import FDAStore
    return FDAStore(_db).changes(watch=watch, since=since)


@_tool("read")
def search_grants(org: list[str] | None = None, pi: str | None = None, keyword: str | None = None,
                  since: str | None = None, until: str | None = None, fiscal_years: list[int] | None = None,
                  org_exact: bool = False, max_results: int = 100, pi_exact: bool = False, exclude: list[str] | None = None,
                  rank: bool = False, include_future: bool = True) -> list[dict]:
    """NIH RePORTER grants by organization (wildcard unless org_exact), PI name ('Jane A. Doe' or 'Doe, Jane A'; middle
    initials respected, pi_exact for strict), keyword (title/terms/abstract; quote phrases, OR allowed) and award notice
    date window YYYY-MM-DD. Newest award notice first; future-dated awards flagged and listed after current ones
    (include_future=False drops them). exclude drops grants mentioning any term; rank sorts by relevance."""
    from grantwatch.core import ReporterClient, search_grants as _sg
    return _sg(ReporterClient(), org=org, pi=pi, keyword=keyword, since=since, until=until, fiscal_years=fiscal_years,
               org_exact=org_exact, max_records=_clamp(max_results, 500), pi_exact=pi_exact, exclude=exclude, rank=rank,
               include_future=include_future)


@_tool("read")
def get_grant(ids: list[str]) -> dict:
    """Get NIH RePORTER grants by ID (up to 50): application id (appl_id, e.g. '11304574'), full project number (one budget year, e.g. '5R01CA200994-11') or core project number (every year, e.g. 'R01CA200994'). One network call per ID type, changes nothing. Returns {grants, not_found, invalid}; grant records have the same fields as search_grants (title, org_name, pis, agency, award_amount, award_notice_date, project dates, url). Use search_grants to find IDs by organization, PI or keyword."""
    from grantwatch.core import ReporterClient, get_grants
    return get_grants(ReporterClient(), list(ids or [])[:50])


@_tool("snapshot")
def snapshot_grants(name: str, org: list[str] | None = None, pi: str | None = None, keyword: str | None = None,
                    since: str | None = None, org_exact: bool = False) -> dict:
    """Snapshot a grant query into the local DB; returns new awards / amount / end-date changes since the previous snapshot. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use search_grants for one-off lookups (no write) and grant_changes_since to re-read stored changes later."""
    from grantwatch.core import ReporterClient, run_watch, store
    return run_watch(ReporterClient(), store(_db), name, org=org, pi=pi, keyword=keyword, since=since, org_exact=org_exact)


@_tool("local")
def grant_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected grant changes (new_award, award_amount_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_grants has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_grants."""
    from grantwatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def search_papers(affiliation: list[str] | None = None, drug: list[str] | None = None, keyword: str | None = None,
                  since: str | None = None, preprint_days: int = 14, max_results: int = 50,
                  sources: list[str] | None = None, exclude: list[str] | None = None, rank: bool = False,
                  include_global: bool = False, global_sources: list[str] | None = None) -> dict:
    """Search PubMed, Europe PMC and preprints. Set `include_global: true` to flag papers from studies run outside US/EU oversight (`jurisdiction_flag`). Off by default.
    include_global: Opt-in. Adds non-FDA/EMA sources that may follow different, sometimes lighter, regulatory
    standards. Results are labelled. Not an endorsement or medical or investment advice. Flags come from
    author-affiliation countries ("unknown" when none found); keep the label and global_disclaimer when showing them.
    Papers from PubMed, Europe PMC and bioRxiv/medRxiv preprints (via Europe PMC keyword search; bioRxiv API as
    fallback), deduplicated by DOI/PMID. sources subset of ["pubmed","europepmc","preprints"] (default all).
    affiliation/drug lists are OR'd; keyword is raw query syntax; since = YYYY-MM-DD. exclude drops titles containing
    any term; rank sorts by relevance. Metadata + links only."""
    from paperwatch.core import PubMedClient, RxivClient, EuropePMCClient, search_all
    src = set(sources or ["pubmed", "europepmc", "preprints"])
    epmc = EuropePMCClient() if src & {"europepmc", "preprints"} else None
    res = search_all(PubMedClient() if "pubmed" in src else None, epmc if "europepmc" in src else None, None,
                     affiliation, drug, keyword, since=since, preprint_days=0, max_records=_clamp(max_results, 500))
    if "preprints" in src and preprint_days > 0:
        from paperwatch.core import search_preprints_fast, combined
        pre = search_preprints_fast(epmc, RxivClient(), affiliation, drug, keyword, days=preprint_days, max_records=_clamp(max_results, 500))
        res["papers"] = res["papers"] + pre
    from paperwatch.core import combined
    res["papers"] = combined(res["papers"], (affiliation, drug, keyword), exclude, rank)
    if include_global:
        from biowatch import globalcov as gc
        gc.parse_sources(global_sources)
        try:
            affs = gc.lookup_affiliations(epmc or EuropePMCClient(), res["papers"])
        except Exception as e:
            affs = {}; res.setdefault("errors", {})["global_affiliations"] = f"{type(e).__name__}: {e}"
        gc.annotate_papers(res["papers"], affs)
        if any(gc.is_global(r) for r in res["papers"]): res["global_disclaimer"] = gc.GLOBAL_DISCLAIMER
    return res


@_tool("read")
def get_paper(ids: list[str]) -> dict:
    """Get papers or preprints by ID (up to 50): PubMed PMID ('35658024'), DOI ('10.1056/NEJMoa2206038' or a doi.org URL), PubMed Central PMCID ('PMC1234567') or Europe PMC preprint id ('PPR123456'). PMIDs go to PubMed E-utilities in one call; the other IDs go to Europe PMC (one call each). Changes nothing. Returns {papers, not_found, invalid}; paper records have the same fields as search_papers (title, authors, journal, date, doi, url, requested_id). Metadata and links only, no abstracts or full text. Use search_papers to find IDs by affiliation, drug or keyword."""
    from paperwatch.core import PubMedClient, EuropePMCClient, get_papers
    return get_papers(PubMedClient(), EuropePMCClient(), list(ids or [])[:50])


@_tool("snapshot")
def snapshot_papers(name: str, affiliation: list[str] | None = None, drug: list[str] | None = None,
                    keyword: str | None = None, since: str | None = None, preprint_days: int = 0) -> dict:
    """Snapshot a paper query (PubMed + optional preprints) and return papers new since the previous snapshot. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use search_papers for one-off lookups (no write) and paper_changes_since to re-read stored changes later."""
    from paperwatch.core import PubMedClient, RxivClient, EuropePMCClient, run_watch, store
    return run_watch(PubMedClient(), RxivClient() if preprint_days > 0 else None, store(_db), name, affiliation, drug,
                     keyword, since=since, preprint_days=preprint_days, epmc=EuropePMCClient())


@_tool("local")
def paper_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """New papers/preprints detected since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_papers has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_papers."""
    from paperwatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def sec_pdufa_mentions(company: str, since: str | None = None, until: str | None = None, max_docs: int = 10) -> list[dict]:
    """SEC EDGAR 8-K documents mentioning "PDUFA" for a company (name, ticker or CIK), with candidate PDUFA dates and
    source links. Candidates are UNVERIFIED regex extractions; best=True marks the date nearest each mention."""
    from secwatch.core import SECClient, pdufa_mentions
    from secwatch.cli import _cik
    c = SECClient()
    return pdufa_mentions(c, _cik(c, company), since=since, until=until, max_docs=_clamp(max_docs, 25))


@_tool("read")
def ema_medicines(holder: list[str] | None = None, drug: list[str] | None = None, keyword: str | None = None,
                  status: list[str] | None = None, since: str | None = None, until: str | None = None,
                  orphan: bool = False, prime: bool = False, max_results: int = 100, exclude: list[str] | None = None,
                  rank: bool = False) -> list[dict]:
    """European Medicines Agency (EU) centrally authorised human medicines: CHMP opinions, EC authorisations,
    refusals, withdrawals, suspensions. Filter by holder/applicant, drug (name/INN/substance), keyword (indication or
    therapeutic area), status (e.g. 'Opinion', 'Authorised', 'Refused'), latest regulatory event date window
    YYYY-MM-DD, orphan / PRIME flags. Newest event first. Data: European Medicines Agency (EMA); cite EMA as the source."""
    from emawatch.core import EMAClient, search_medicines
    return search_medicines(EMAClient(), holder=holder, drug=drug, keyword=keyword, status=status, since=since, until=until,
                            orphan=orphan, prime=prime, max_records=_clamp(max_results, 500), exclude=exclude, rank=rank)


@_tool("snapshot")
def snapshot_ema(name: str, holder: list[str] | None = None, drug: list[str] | None = None, keyword: str | None = None,
                 status: list[str] | None = None, since: str | None = None) -> dict:
    """Snapshot an EMA medicines query into the local DB; returns new medicines and status / opinion / EC decision /
    withdrawal changes since the previous snapshot. Data: European Medicines Agency (EMA). Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use ema_medicines for one-off lookups (no write) and ema_changes_since to re-read stored changes later."""
    from emawatch.core import EMAClient, run_watch, store
    return run_watch(EMAClient(), store(_db), name, holder=holder, drug=drug, keyword=keyword, status=status, since=since)


@_tool("local")
def ema_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected EMA changes (new_medicine, status_change, opinion_date_change, ec_decision_date_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_ema has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_ema."""
    from emawatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def fda_adcom_meetings(since: str | None = None, until: str | None = None, area: list[str] | None = None,
                       committee: str | None = None, keyword: str | None = None, upcoming: bool = False,
                       agenda: bool = True, max_results: int = 25, exclude: list[str] | None = None) -> list[dict]:
    """FDA advisory committee (AdCom) meeting notices from the Federal Register: committee, meeting date, kind
    (meeting / amendment / postponement / cancellation), and, parsed from the notice's agenda, the NDA/BLA numbers and
    sponsors under discussion. since/until filter the notice publication date (YYYY-MM-DD; default last 365 days).
    area: drugs, biologics, devices, tobacco, other (default all but tobacco). upcoming=True keeps meetings dated today
    or later. keyword matches title/agenda/sponsor (e.g. a drug or company). agenda=True costs one request per notice.
    Source: Federal Register (U.S. government, public domain); check the notice and fda.gov for late changes."""
    from datetime import date, timedelta
    from adcomwatch.core import FRClient, meetings
    return meetings(FRClient(), since=since or (date.today() - timedelta(days=365)).isoformat(), until=until, area=area,
                    committee=committee, keyword=keyword, upcoming=upcoming, agenda=agenda,
                    max_records=_clamp(max_results, 100), exclude=exclude)


@_tool("snapshot")
def snapshot_adcom(name: str, since: str | None = None, area: list[str] | None = None, committee: str | None = None,
                   keyword: str | None = None) -> dict:
    """Snapshot FDA advisory committee notices into the local DB; returns new notices (new meetings, amendments,
    postponements, cancellations) and meeting-date changes since the previous snapshot. Source: Federal Register. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use fda_adcom_meetings for one-off lookups (no write) and adcom_changes_since to re-read stored changes later."""
    from datetime import date, timedelta
    from adcomwatch.core import FRClient, run_watch, store
    return run_watch(FRClient(), store(_db), name, since=since or (date.today() - timedelta(days=365)).isoformat(),
                     area=area, committee=committee, keyword=keyword)


@_tool("local")
def adcom_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected FDA advisory committee changes (new_notice, meeting_date_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_adcom has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_adcom."""
    from adcomwatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def fda_complete_response_letters(company: list[str] | None = None, application: str | None = None,
                                  since: str | None = None, until: str | None = None, status: list[str] | None = None,
                                  keyword: str | None = None, topic: list[str] | None = None, max_results: int = 25,
                                  exclude: list[str] | None = None, include_text: bool = False) -> list[dict]:
    """FDA complete response letters (CRLs) for NDAs/BLAs from openFDA, newest letter first: company, application
    number, best-effort product name, letter date, application_status ('Approved' = approved since, 'Unapproved' =
    not yet), deficiency topics (facility, product_quality, clinical, clinical_pharmacology, nonclinical, safety,
    human_factors) parsed from the letter's section headings, an excerpt of the first deficiency, and the PDF link.
    since/until filter the letter date (YYYY-MM-DD). application: 'NDA 218705', 'BLA 761308' or '218705'.
    keyword matches drug/product/company or any word in the letter. include_text adds the full OCR text (large).
    FDA publishes CRLs with a lag and redactions. Source: FDA / openFDA (public domain)."""
    from crlwatch.core import letters
    return letters(_fda, since=since, until=until, company=company, application=application, status=status,
                   keyword=keyword, topic=topic, exclude=exclude, include_text=include_text,
                   max_records=_clamp(max_results, 200))


@_tool("snapshot")
def snapshot_crl(name: str, company: list[str] | None = None, since: str | None = None, keyword: str | None = None,
                 status: list[str] | None = None) -> dict:
    """Snapshot FDA complete response letters into the local DB; returns new letters and application_status flips
    (Unapproved -> Approved) since the previous snapshot. Source: FDA / openFDA. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use fda_complete_response_letters for one-off lookups (no write) and crl_changes_since to re-read stored changes later."""
    from crlwatch.core import run_watch, store
    return run_watch(_fda, store(_db), name, company=company, since=since, keyword=keyword, status=status)


@_tool("local")
def crl_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected FDA CRL changes (new_letter, application_status_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_crl has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_crl."""
    from crlwatch.core import store
    return store(_db).changes(watch=watch, since=since)


_ob = None


def _orange_book():
    global _ob
    if _ob is None:
        from obwatch.core import OrangeBookClient
        _ob = OrangeBookClient()
    return _ob


@_tool("read")
def orange_book_protections(company: list[str] | None = None, ingredient: list[str] | None = None,
                            trade_name: list[str] | None = None, application: str | None = None,
                            kind: list[str] | None = None, since: str | None = None, until: str | None = None,
                            upcoming_days: int | None = None, include_expired: bool = False, keyword: str | None = None,
                            exclude: list[str] | None = None, max_results: int = 50) -> list[dict]:
    """FDA Orange Book patent and exclusivity listings for NDAs/ANDAs, soonest expiry first: application, brand,
    ingredient, applicant, kind (patent / exclusivity), code (patent number, '*PED' = pediatric extension; or
    exclusivity code such as NCE, ODE, PED, NP, M-xx, I-xxx, D-xxx, PC, CGT), expiry date, drug substance / drug
    product flags, patent use codes, delist flag, product numbers and the Orange Book page. Patents are as listed by
    the applicant; FDA does not verify them, and actual generic entry can differ (litigation, settlements, 30-month
    stays). Data refreshes monthly. Source: FDA Orange Book data files (public domain)."""
    from obwatch.core import protections
    return protections(_orange_book(), company=company, ingredient=ingredient, trade_name=trade_name,
                       application=application, kind=kind, since=since, until=until,
                       upcoming_days=None if upcoming_days is None else _clamp(upcoming_days, 3650, 0),
                       include_expired=include_expired, keyword=keyword, exclude=exclude, max_records=_clamp(max_results, 500))


@_tool("read")
def orange_book_loe(company: list[str] | None = None, ingredient: list[str] | None = None,
                    trade_name: list[str] | None = None, application: str | None = None, since: str | None = None,
                    until: str | None = None, upcoming_days: int | None = None, keyword: str | None = None,
                    exclude: list[str] | None = None, max_results: int = 50) -> list[dict]:
    """Loss-of-exclusivity view from the FDA Orange Book: one row per application with its last listed protection
    (latest unexpired patent or exclusivity expiry and which one), counts of listed patents and exclusivities, soonest
    first. since/until/upcoming_days filter the individual listings first. This is when no *listed* protection blocks
    generics any more, not a prediction of generic launch. Source: FDA Orange Book data files (public domain)."""
    from obwatch.core import loe
    return loe(_orange_book(), company=company, ingredient=ingredient, trade_name=trade_name, application=application,
               since=since, until=until, upcoming_days=None if upcoming_days is None else _clamp(upcoming_days, 3650, 0),
               keyword=keyword, exclude=exclude, max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_orange_book(name: str, company: list[str] | None = None, ingredient: list[str] | None = None,
                         trade_name: list[str] | None = None, until: str | None = None) -> dict:
    """Snapshot FDA Orange Book patent/exclusivity listings into the local DB; returns new listings and changed expiry
    dates, delist flags, drug substance/product flags and use codes since the previous snapshot. Source: FDA Orange Book. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use orange_book_protections for one-off lookups (no write) and orange_book_changes_since to re-read stored changes later."""
    from obwatch.core import run_watch, store
    return run_watch(_orange_book(), store(_db), name, company=company, ingredient=ingredient, trade_name=trade_name, until=until)


@_tool("local")
def orange_book_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected Orange Book changes (new_listing, expires_change, delisted_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_orange_book has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_orange_book."""
    from obwatch.core import store
    return store(_db).changes(watch=watch, since=since)

_hc = None


def _health_canada():
    global _hc
    if _hc is None:
        from hcwatch.core import NOCClient
        _hc = NOCClient()
    return _hc


@_tool("read")
def health_canada_notices(company: list[str] | None = None, ingredient: list[str] | None = None,
                          brand: list[str] | None = None, submission: list[str] | None = None,
                          new_active_substance: bool = False, with_conditions: bool = False, priority: bool = False,
                          since: str | None = None, until: str | None = None, recent_days: int | None = None,
                          keyword: str | None = None, include_admin: bool = False, include_veterinary: bool = False,
                          exclude: list[str] | None = None, max_results: int = 50) -> list[dict]:
    """Health Canada Notices of Compliance (NOCs): Canadian drug and biologic approvals, newest first: NOC number and
    date, manufacturer, brand names, DINs, medicinal ingredients, submission (NDS new drug, SNDS supplement, ANDS
    generic, SANDS generic supplement), submission class, new_active_substance, priority, with_conditions (NOC/c,
    confirmatory studies required), reason (e.g. new indication), Canadian reference product for generics, and the NOC
    database page. Administrative NOCs and veterinary drugs are excluded unless asked for. Updated nightly by Health
    Canada; the tables are cached locally for 24 h. Source: Health Canada Notice of Compliance Database (Open
    Government Licence - Canada)."""
    from hcwatch.core import notices
    return notices(_health_canada(), company=company, ingredient=ingredient, brand=brand, submission=submission,
                   new_active_substance=new_active_substance, with_conditions=with_conditions, priority=priority,
                   since=since, until=until, recent_days=None if recent_days is None else _clamp(recent_days, 11000, 0),
                   keyword=keyword, include_admin=include_admin, include_veterinary=include_veterinary,
                   exclude=exclude, max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_health_canada(name: str, company: list[str] | None = None, ingredient: list[str] | None = None,
                           submission: list[str] | None = None, new_active_substance: bool = False) -> dict:
    """Snapshot Health Canada Notices of Compliance (last 365 days) into the local DB; returns new NOCs and changes to
    date, active status (suspensions), NOC/c status, brand names and ingredients since the previous snapshot. Source:
    Health Canada NOC Database. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use health_canada_notices for one-off lookups (no write) and health_canada_changes_since to re-read stored changes later."""
    from hcwatch.core import run_watch, store
    return run_watch(_health_canada(), store(_db), name, company=company, ingredient=ingredient, submission=submission,
                     new_active_substance=new_active_substance)


@_tool("local")
def health_canada_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected Health Canada NOC changes (new_noc, active_change, with_conditions_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_health_canada has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_health_canada."""
    from hcwatch.core import store
    return store(_db).changes(watch=watch, since=since)

_pb = None


def _purple_book():
    global _pb
    if _pb is None:
        from pbwatch.core import PurpleBookClient
        _pb = PurpleBookClient()
    return _pb


@_tool("read")
def purple_book_products(company: list[str] | None = None, product: list[str] | None = None, reference: list[str] | None = None,
                         license_type: list[str] | None = None, application: str | None = None, center: str | None = None,
                         since: str | None = None, until: str | None = None, recent_days: int | None = None,
                         monthly_changes: bool = False, include_revoked: bool = False, keyword: str | None = None,
                         exclude: list[str] | None = None, max_results: int = 50) -> list[dict]:
    """FDA Purple Book licensed biological products, one row per BLA, newest original approval first: applicant,
    proprietary and proper name, license types (351(a) originator, 351(k) biosimilar, 351(k) interchangeable),
    reference product for biosimilars, original / interchangeable approval dates, licensure (Licensed, Revoked,
    Voluntarily Revoked), licensed product numbers, marketing status, center (CDER/CBER), FDA-listed reference-product,
    first-interchangeable and orphan exclusivity expiry dates, patent-list flag, this month's FDA change flags (N/R/U) and
    the Purple Book page. FDA lists exclusivity only where it has made a determination (blank is not 'none'). Updated
    monthly by FDA; cached locally for 24 h. Source: FDA Purple Book (public domain)."""
    from pbwatch.core import products
    return products(_purple_book(), company=company, name=product, reference=reference, license_type=license_type,
                    application=application, center=center, since=since, until=until,
                    recent_days=None if recent_days is None else _clamp(recent_days, 36500, 0),
                    monthly_changes=monthly_changes, include_revoked=include_revoked, keyword=keyword, exclude=exclude,
                    max_records=_clamp(max_results, 500))


@_tool("read")
def purple_book_exclusivity(company: list[str] | None = None, product: list[str] | None = None, kind: list[str] | None = None,
                            since: str | None = None, until: str | None = None, upcoming_days: int | None = None,
                            include_expired: bool = False, keyword: str | None = None, exclude: list[str] | None = None,
                            max_results: int = 50) -> list[dict]:
    """Biologic exclusivity expiries listed in the FDA Purple Book, soonest first: kind ('reference' = 12-year
    reference product exclusivity under BPCIA, 'first_interchangeable', 'orphan'), expiry date, BLA, names, applicant
    and licensure. Only determinations FDA has published are listed; biosimilar entry also depends on patents and
    settlements. Source: FDA Purple Book (public domain)."""
    from pbwatch.core import exclusivities
    return exclusivities(_purple_book(), company=company, name=product, kind=kind, since=since, until=until,
                         upcoming_days=None if upcoming_days is None else _clamp(upcoming_days, 3650, 0),
                         include_expired=include_expired, keyword=keyword, exclude=exclude, max_records=_clamp(max_results, 500))


@_tool("read")
def purple_book_biosimilar_landscape(reference: list[str] | None = None, company: list[str] | None = None,
                                     keyword: str | None = None, include_unchallenged: bool = False,
                                     max_results: int = 50) -> list[dict]:
    """Biologic loss-of-exclusivity view from the FDA Purple Book (the biologics counterpart of orange_book_loe): one
    row per reference product with its 351(a) BLA(s) and applicant, FDA-listed reference exclusivity expiry (and
    whether it has passed), number of licensed biosimilars and interchangeables, first / latest biosimilar approval,
    and each biosimilar (BLA, name, applicant, approval, interchangeable date, first-interchangeable exclusivity). Most
    biosimilars first. Not a launch prediction (patents, settlements). Source: FDA Purple Book (public domain)."""
    from pbwatch.core import landscape
    return landscape(_purple_book(), reference=reference, company=company, keyword=keyword,
                     include_unchallenged=include_unchallenged, max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_purple_book(name: str, company: list[str] | None = None, product: list[str] | None = None,
                         reference: list[str] | None = None, license_type: list[str] | None = None) -> dict:
    """Snapshot FDA Purple Book licensed biologics (one record per BLA, revoked ones included) into the local DB;
    returns new BLAs and changes to licensure (revocations), license types (biosimilar -> interchangeable),
    interchangeable approval date, exclusivity dates, licensed products, marketing status, applicant and reference
    product since the previous snapshot. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use purple_book_products for one-off lookups (no write) and purple_book_changes_since to re-read stored changes later."""
    from pbwatch.core import run_watch, store
    return run_watch(_purple_book(), store(_db), name, company=company, name=product, reference=reference, license_type=license_type)


@_tool("local")
def purple_book_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected Purple Book changes (new_bla, licensure_change, license_types_change, interchangeable_approved_change, ref_exclusivity_expires_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_purple_book has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_purple_book."""
    from pbwatch.core import store
    return store(_db).changes(watch=watch, since=since)


_od = None


def _orphan():
    global _od
    if _od is None:
        from odwatch.core import OOPDClient
        _od = OOPDClient()
    return _od


@_tool("read")
def orphan_designations(company: list[str] | None = None, product: list[str] | None = None, condition: list[str] | None = None,
                        status: list[str] | None = None, country: list[str] | None = None, since: str | None = None,
                        until: str | None = None, recent_days: int | None = None, date_by: str = "designated",
                        keyword: str | None = None, exclude: list[str] | None = None, max_results: int = 50) -> list[dict]:
    """FDA orphan drug designations (Office of Orphan Products Development database), one row per designation, newest
    first: generic and trade names, designated condition, designation date, state (designated / approved / withdrawn)
    with FDA's status text and withdrawn/revoked date, sponsor (city, state, country), and every orphan approval of it
    (date, approved labeled indication, orphan exclusivity end date, exclusivity-protected indication), plus FDA's detail
    page. New designations appear within days (small and mid-cap sponsors often announce them). A designation is not an
    approval and says nothing about efficacy. Use date_by='approved' to list recent orphan approvals. Downloaded once a
    day (cached 24 h). Source: FDA OOPD database (public domain)."""
    from odwatch.core import designations
    return designations(_orphan(), company=company, product=product, condition=condition, status=status, country=country,
                        since=since, until=until, recent_days=None if recent_days is None else _clamp(recent_days, 16000, 0),
                        date_by=date_by, keyword=keyword, exclude=exclude, max_records=_clamp(max_results, 500))


@_tool("read")
def orphan_exclusivity(company: list[str] | None = None, product: list[str] | None = None, since: str | None = None,
                       until: str | None = None, upcoming_days: int | None = None, include_expired: bool = False,
                       exclude: list[str] | None = None, max_results: int = 50) -> list[dict]:
    """Orphan-drug exclusivity end dates (7 years from an orphan approval) from the FDA OOPD database, one row per
    approval, soonest first: end date, approval date, generic / trade name, sponsor, exclusivity-protected indication and
    the designation. Complements orange_book_loe and purple_book_exclusivity for loss-of-exclusivity views; generic or
    biosimilar entry also depends on patents and other exclusivities. FDA lists protected indications for approvals from
    2013 on. Source: FDA OOPD database (public domain)."""
    from odwatch.core import exclusivities
    return exclusivities(_orphan(), company=company, product=product, since=since, until=until,
                         upcoming_days=None if upcoming_days is None else _clamp(upcoming_days, 3650, 0),
                         include_expired=include_expired, exclude=exclude, max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_orphan_designations(name: str, company: list[str] | None = None, product: list[str] | None = None,
                                 condition: list[str] | None = None, status: list[str] | None = None,
                                 country: list[str] | None = None) -> dict:
    """Snapshot FDA orphan drug designations (all dates, one record per designation) into the local DB; returns new
    designations and changes to status (approved, withdrawn/revoked), withdrawn date, approval dates, orphan exclusivity
    end dates, trade names and sponsor (transfers) since the previous snapshot. Source: FDA OOPD database. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use orphan_designations for one-off lookups (no write) and orphan_changes_since to re-read stored changes later."""
    from odwatch.core import run_watch, store
    return run_watch(_orphan(), store(_db), name, company=company, product=product, condition=condition, status=status,
                     country=country)


@_tool("local")
def orphan_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected FDA orphan designation changes (new_designation, status_change, approved_change, withdrawn_change, approval_dates_change, sponsor_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_orphan_designations has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_orphan_designations."""
    from odwatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def ema_indication_extensions(holder: list[str] | None = None, drug: list[str] | None = None, keyword: str | None = None,
                              outcome: list[str] | None = None, since: str | None = None, until: str | None = None,
                              recent_days: int | None = None, orphan: bool = False, exclude: list[str] | None = None,
                              max_results: int = 50) -> list[dict]:
    """EMA (EU) extensions of indication for centrally authorised human medicines, newest first: CHMP opinions
    recommending a change to the marketing authorisation (in practice a new indication; positive opinions are published
    the day after each monthly CHMP meeting) and company withdrawals of such applications (often with EMA's provisional
    negative view). Each row: medicine, INN, holder, therapeutic area, outcome (positive / negative / withdrawn), opinion
    or withdrawal date, orphan / PRIME / conditional flags and the EMA page with the new indication text or withdrawal
    Q&A. A CHMP opinion is a recommendation; the European Commission decides later. Data: European Medicines Agency
    (EMA) daily post-authorisation JSON export; cite EMA as the source."""
    from emavarwatch.core import EMAVariationClient, search
    return search(EMAVariationClient(), holder=holder, drug=drug, keyword=keyword, outcome=outcome, since=since, until=until,
                  recent_days=None if recent_days is None else _clamp(recent_days, 16000, 0), orphan=orphan, exclude=exclude,
                  max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_ema_indications(name: str, holder: list[str] | None = None, drug: list[str] | None = None,
                             keyword: str | None = None, outcome: list[str] | None = None) -> dict:
    """Snapshot EMA extension-of-indication opinions and withdrawn applications (all dates) into the local DB; returns
    newly published procedures (new_procedure: a new CHMP opinion or withdrawal) and outcome / date / holder changes since
    the previous snapshot. Data: European Medicines Agency (EMA). Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use ema_indication_extensions for one-off lookups (no write) and ema_indication_changes_since to re-read stored changes later."""
    from emavarwatch.core import EMAVariationClient, run_watch, store
    return run_watch(EMAVariationClient(), store(_db), name, holder=holder, drug=drug, keyword=keyword, outcome=outcome)


@_tool("local")
def ema_indication_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected EMA extension-of-indication changes (new_procedure, outcome_change, opinion_date_change, withdrawn_date_change, holder_change) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_ema_indications has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_ema_indications."""
    from emavarwatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def rems_programs(product: list[str] | None = None, application: list[str] | None = None, keyword: str | None = None,
                  state: list[str] | None = None, element: list[str] | None = None, shared_system: bool | None = None,
                  since: str | None = None, until: str | None = None, recent_days: int | None = None, date_by: str = "any",
                  exclude: list[str] | None = None, max_results: int = 50) -> list[dict]:
    """FDA Risk Evaluation and Mitigation Strategies (REMS), newest event first: one record per REMS program with product
    names and application numbers (NDA / BLA / ANDA), approval date, latest modification date and number of versions,
    current elements (ETASU, patient enrollment, prescriber training ...), goals, shared-system flag, and state (active,
    inactive, or released = FDA removed the REMS). A new REMS marks a drug with a serious-risk program; a release or
    modification can precede label or commercial changes. No sponsor field is published; match on product or application
    number. A REMS is not an approval; FDA warns its active/inactive flag is inaccurate. Data: FDA REMS@FDA CSV files (public domain)."""
    from remswatch.core import RemsClient, search
    return search(RemsClient(), product=product, application=application, keyword=keyword, state=state, element=element,
                  shared_system=shared_system, since=since, until=until, date_by=date_by,
                  recent_days=None if recent_days is None else _clamp(recent_days, 16000, 0), exclude=exclude,
                  max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_rems(name: str, product: list[str] | None = None, application: list[str] | None = None, keyword: str | None = None,
                  state: list[str] | None = None, element: list[str] | None = None) -> dict:
    """Snapshot FDA REMS programs (all dates) into the local DB; returns newly listed REMS (new_rems) and state / released /
    modification-date / version-count / element / product-count changes since the previous snapshot. Data: FDA REMS@FDA (public domain). Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use rems_programs for one-off lookups (no write) and rems_changes_since to re-read stored changes later."""
    from remswatch.core import RemsClient, run_watch, store
    return run_watch(RemsClient(), store(_db), name, product=product, application=application, keyword=keyword, state=state,
                     element=element)


@_tool("local")
def rems_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected FDA REMS changes (new_rems, state_change, released_date_change, latest_version_date_change, version_count_change, elements_change, ...) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_rems has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_rems."""
    from remswatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def fda_drug_recalls(firm: list[str] | None = None, drug: list[str] | None = None, application: list[str] | None = None,
                     classification: list[str] | None = None, status: list[str] | None = None, keyword: str | None = None,
                     rx_only: bool = False, since: str | None = None, until: str | None = None, recent_days: int | None = None,
                     date_by: str = "report", exclude: list[str] | None = None, max_results: int = 50) -> list[dict]:
    """FDA drug recalls (openFDA drug enforcement reports), newest first: one record per recalled product with
    classification (Class I = reasonable probability of serious harm, II, III), status (Ongoing / Completed /
    Terminated), recalling firm, openFDA-mapped brand / generic names and NDA / ANDA / BLA numbers, product
    description, reason for recall (e.g. CGMP deviations, sterility, impurities, subpotency), distribution, voluntary
    or FDA-mandated, and initiation / classification / report / termination dates. A Class I recall of a marketed drug or
    a manufacturing-quality recall can matter for a sponsor's supply and inspections. FDA updates weekly. A recall is
    not a finding about the drug's safety in general. Data: FDA via openFDA (public domain); results are unvalidated."""
    from recallwatch.core import search
    from fdawatch.client import OpenFDAClient
    return search(OpenFDAClient(), firm=firm, drug=drug, application=application, classification=classification,
                  status=status, keyword=keyword, rx_only=rx_only, since=since, until=until, date_by=date_by,
                  recent_days=None if recent_days is None else _clamp(recent_days, 16000, 0), exclude=exclude,
                  max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_recalls(name: str, firm: list[str] | None = None, drug: list[str] | None = None,
                     application: list[str] | None = None, classification: list[str] | None = None,
                     rx_only: bool = False, recent_days: int | None = None) -> dict:
    """Snapshot FDA drug recalls (default: reported in the last 365 days) into the local DB; returns new recalls
    (new_recall) and classification / status / recall-number / termination-date changes since the previous snapshot. Data: FDA via openFDA (public domain). Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use fda_drug_recalls for one-off lookups (no write) and recall_changes_since to re-read stored changes later."""
    from recallwatch.core import run_watch, store
    from fdawatch.client import OpenFDAClient
    return run_watch(OpenFDAClient(), store(_db), name, firm=firm, drug=drug, application=application,
                     classification=classification, rx_only=rx_only,
                     recent_days=None if recent_days is None else _clamp(recent_days, 16000, 1))


@_tool("local")
def recall_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected FDA drug recall changes (new_recall, classification_change, status_change, recall_number_change, termination_date_change, classified_date_change) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_recalls has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_recalls."""
    from recallwatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def fda_device_pma(applicant: list[str] | None = None, device: list[str] | None = None,
                   pma_number: list[str] | None = None, committee: list[str] | None = None,
                   decision_code: list[str] | None = None, supplement_type: list[str] | None = None,
                   keyword: str | None = None, since: str | None = None, until: str | None = None,
                   recent_days: int | None = None, date_by: str = "decision",
                   originals_only: bool = False, include_all_supplements: bool = False,
                   expedited_only: bool = False, exclude: list[str] | None = None,
                   max_results: int = 50) -> list[dict]:
    """FDA Class III medical device and companion diagnostic (CDx) Premarket Approvals (PMAs) from openFDA, newest first.
    By default returns original PMAs (new Class III device / CDx approvals, e.g. Oncomine Dx Express, PGDx elio CDx,
    Freenome SimpleScreen CRC) and Panel-Track supplements (major new indications), skipping high-volume 30-Day Notices
    unless include_all_supplements=True or supplement_type is specified. Each record carries pma_number, supplement_number,
    is_original, applicant, trade_name, generic_name, advisory_committee_description, decision_date, decision_code,
    expedited_review, ao_statement (approval order summary) and the official FDA CDRH PMA URL. Data: FDA CDRH via openFDA
    (public domain / CC0); results are unvalidated."""
    from pmawatch.core import search
    from fdawatch.client import OpenFDAClient
    return search(OpenFDAClient(), applicant=applicant, device=device, pma_number=pma_number, committee=committee,
                  decision_code=decision_code, supplement_type=supplement_type, keyword=keyword, since=since,
                  until=until, recent_days=None if recent_days is None else _clamp(recent_days, 16000, 0),
                  date_by=date_by, originals_only=originals_only, include_all_supplements=include_all_supplements,
                  expedited_only=expedited_only, exclude=exclude, max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_fda_device_pma(name: str, applicant: list[str] | None = None, device: list[str] | None = None,
                            pma_number: list[str] | None = None, committee: list[str] | None = None,
                            decision_code: list[str] | None = None, originals_only: bool = False,
                            include_all_supplements: bool = False, expedited_only: bool = False,
                            recent_days: int | None = None) -> dict:
    """Snapshot FDA device PMAs (default: original PMAs + Panel-Track supplements decided in the last 365 days) into
    the local DB; returns new PMAs (new_pma) and decision-code / date / supplement-type / expedited-review changes since
    the previous snapshot. Data: FDA CDRH via openFDA (public domain / CC0). Network call + local write: stores a new run
    under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail};
    the first call for a name is a baseline with no changes. Use fda_device_pma for one-off lookups (no write) and
    fda_device_pma_changes_since to re-read stored changes later."""
    from pmawatch.core import run_watch, store
    from fdawatch.client import OpenFDAClient
    return run_watch(OpenFDAClient(), store(_db), name, applicant=applicant, device=device, pma_number=pma_number,
                     committee=committee, decision_code=decision_code, originals_only=originals_only,
                     include_all_supplements=include_all_supplements, expedited_only=expedited_only,
                     recent_days=365 if recent_days is None else _clamp(recent_days, 16000, 1))


@_tool("local")
def fda_device_pma_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected FDA device PMA changes (new_pma, decision_code_change, decision_date_change, supplement_type_change,
    expedited_review_change, trade_name_change) since an ISO date. Reads the local snapshot DB only (no network call);
    changes exist only after snapshot_fda_device_pma has run at least twice for a watch. Returns a list of change records
    {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes
    were stored since that date. Create or refresh the watch with snapshot_fda_device_pma."""
    from pmawatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def has_smr_asmr(product: list[str] | None = None, dossier: list[str] | None = None, asmr: list[str] | None = None,
                added_value_only: bool = False, smr: list[str] | None = None, insufficient_only: bool = False,
                motif: list[str] | None = None, keyword: str | None = None, since: str | None = None,
                until: str | None = None, recent_days: int | None = None, exclude: list[str] | None = None,
                max_results: int = 50) -> list[dict]:
    """French HAS (Haute Autorite de sante) Transparency Commission drug evaluations, newest opinion first: the SMR
    (medical benefit: Important, Modere, Faible, Insuffisant = unfavourable to reimbursement) and ASMR (added clinical
    value vs existing treatments: I major, II important, III moderate, IV minor, V none) ratings that drive French
    reimbursement and price negotiation, e.g. Braftovi ASMR III, Yeytuo (lenacapavir) ASMR IV, Myqorzo ASMR III in 2026.
    One record per HAS dossier: dossier, motif (request type, e.g. Inscription, Extension d'indication), opinion_date,
    products, asmr / best_asmr / added_value, smr / smr_insufficient, the French rating labels, t0 (complete dossier
    received), ceps_sent, and the link to the full opinion. HAS publishes no company field; text is French. An HAS
    opinion is a reimbursement / pricing assessment, not a marketing authorisation. Data: HAS "Evaluation des
    medicaments" CSV files on data.gouv.fr, reusable under the French CRPA with source and update date (carried on
    every record)."""
    from haswatch.core import HasClient, search
    return search(HasClient(), product=product, dossier=dossier, asmr=asmr, added_value_only=added_value_only, smr=smr,
                  insufficient_only=insufficient_only, motif=motif, keyword=keyword, since=since, until=until,
                  recent_days=None if recent_days is None else _clamp(recent_days, 16000, 0),
                  exclude=exclude, max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_has_smr_asmr(name: str, product: list[str] | None = None, asmr: list[str] | None = None,
                         added_value_only: bool = False, insufficient_only: bool = False, motif: list[str] | None = None,
                         recent_days: int | None = None) -> dict:
    """Snapshot French HAS SMR / ASMR opinions (default: opinions of the last 365 days) into the local DB; returns new
    opinions (new_has_opinion) and ASMR / SMR rating, opinion-date, request-type or CEPS-transmission changes since the
    previous snapshot. Data: HAS via data.gouv.fr (CRPA reuse, source and update date on every record). Network call +
    local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline,
    records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use has_smr_asmr for
    one-off lookups (no write) and has_smr_asmr_changes_since to re-read stored changes later."""
    from haswatch.core import HasClient, run_watch, store
    return run_watch(HasClient(), store(_db), name, product=product, asmr=asmr, added_value_only=added_value_only,
                     insufficient_only=insufficient_only, motif=motif,
                     recent_days=365 if recent_days is None else _clamp(recent_days, 16000, 1))


@_tool("local")
def has_smr_asmr_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected French HAS evaluation changes (new_has_opinion, asmr_change, smr_change, opinion_date_change,
    motif_change, ceps_sent_change, products_change) since an ISO date. Reads the local snapshot DB only (no network
    call); changes exist only after snapshot_has_smr_asmr has run at least twice for a watch. Returns a list of change
    records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no
    changes were stored since that date. Create or refresh the watch with snapshot_has_smr_asmr."""
    from haswatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def fda_faers_counts(drug: str, since: str | None = None, until: str | None = None, recent_days: int | None = None,
                     top: int = 10) -> dict:
    """Aggregate openFDA FAERS counts for one drug (brand or substance name): total reports, serious reports, and the
    top MedDRA reaction terms. Does not return individual patient reports, narratives or reporter details. FAERS
    reports are voluntary / spontaneous: counts are not incidence rates and do not establish causality. Use
    fda_drug_label for SPL label sections, fda_drug_recalls for enforcement recalls, and fda_approvals for Drugs@FDA
    submissions. Not medical advice."""
    from faerswatch.core import summary
    return summary(_fda, drug, since=since, until=until,
                   recent_days=None if recent_days is None else _clamp(recent_days, 16000, 0),
                   top=_clamp(top, 25))


@_tool("read")
def fda_drug_label(drug: str | None = None, application: str | None = None, set_id: str | None = None,
                   max_results: int = 3) -> list[dict]:
    """Selected FDA SPL drug-label sections from openFDA (boxed warning, indications, contraindications, warnings,
    adverse reactions, interactions, dosage, specific populations) plus a DailyMed link. `bcf fda labels` /
    company_profile only list recent label version metadata; this tool returns section excerpts. Need drug,
    application or set_id. Use fda_faers_counts for FAERS aggregate report counts. Label text is informational;
    not medical advice."""
    from labelwatch.core import search
    if not (drug or application or set_id):
        raise ValueError("need drug, application or set_id")
    return search(_fda, drug=drug, application=application, set_id=set_id, max_records=_clamp(max_results, 10))


@_tool("read")
def cash_runway(company: list[str], max_quarters: int = 4) -> list[dict]:
    """Company cash runway ESTIMATE from SEC EDGAR XBRL financial data, one record per company (ticker, CIK or name):
    cash and cash equivalents and short-term investments at the latest reported balance-sheet date, the last up-to-4
    quarters of operating cash flow (single quarters derived from year-to-date 10-Q / 10-K values where needed, flagged),
    average and last-quarter operating cash burn, and an ESTIMATED runway in months = (cash + short-term investments) /
    average monthly burn, with status burning_cash / operating_cash_flow_positive / insufficient_data, notes (stale balance
    sheet, derived quarters, restricted cash) and the XBRL tag, form, filing date and accession behind each figure.
    Simple arithmetic on reported filings, NOT a forecast: it ignores financing, debt, milestones and spending changes.
    Not investment advice. Data: SEC EDGAR XBRL companyconcept API (public U.S. government data)."""
    from runwaywatch.core import RunwayClient, search
    names = [company] if isinstance(company, str) else list(company or [])
    if not names: raise ValueError("company is required (ticker, CIK or name)")
    return search(RunwayClient(), names[:_clamp(len(names), 10)], max_quarters=_clamp(max_quarters, 8))


@_tool("snapshot")
def snapshot_cash_runway(name: str, company: list[str]) -> dict:
    """Snapshot cash runway ESTIMATES (SEC XBRL) for up to 25 companies into the local DB; returns new companies and
    changes in balance-sheet date (cash_as_of), cash + short-term investments, average quarterly burn, estimated runway
    months or status since the previous snapshot. Data: SEC EDGAR XBRL (public U.S. government data). Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use cash_runway for one-off lookups (no write) and cash_runway_changes_since to re-read stored changes later. Estimates only, not investment advice."""
    from runwaywatch.core import RunwayClient, run_watch, store
    names = [company] if isinstance(company, str) else list(company or [])
    if not names: raise ValueError("company is required (ticker, CIK or name)")
    return run_watch(RunwayClient(), store(_db), name, names[:25])


@_tool("local")
def cash_runway_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected cash runway estimate changes (new_company, cash_as_of_change, liquidity_change, avg_quarterly_burn_change, runway_months_estimate_change, status_change) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_cash_runway has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_cash_runway."""
    from runwaywatch.core import store
    return store(_db).changes(watch=watch, since=since)

@_tool("read")
def licensing_deal_terms(company: str | None = None, partner: str | None = None, keyword: str | None = None,
                         days: int = 90, since: str | None = None, until: str | None = None,
                         with_terms_only: bool = False, max_records: int = 25, max_docs: int = 40) -> list[dict]:
    """Licensing and collaboration DEAL TERMS disclosed in SEC EDGAR 8-K filings (Item 1.01, Entry into a Material
    Definitive Agreement) by biotech and pharma issuers (SIC 2833, 2834, 2835, 2836, 8731), newest filing first.
    Per deal: issuer, ticker, CIK, filing date, agreement type, counterparty (partner), and snippets of the filing
    sentences that state upfront payments (cash or equity), milestone payments (development, regulatory,
    commercial/sales), royalty terms and profit/cost sharing, where the filing states them, plus a link to the filing.
    UNVERIFIED: terms are extracted by regular expressions from the Item 1.01 text and may be incomplete, misread or
    mix several agreements in one filing; read the linked filing. Financial terms only: no medical, efficacy or
    comparative claims and no approval odds. Not investment advice. Data: U.S. SEC EDGAR (public U.S. government data)."""
    from dealwatch.core import DealClient, search
    return search(DealClient(), company=company, partner=partner, keyword=keyword, recent_days=days, since=since,
                  until=until, with_terms_only=with_terms_only, max_records=_clamp(max_records, 100),
                  max_docs=_clamp(max_docs, 80))


@_tool("snapshot")
def snapshot_licensing_deals(name: str, company: str | None = None, partner: str | None = None,
                             keyword: str | None = None, days: int = 90) -> dict:
    """Snapshot licensing / collaboration deals from biotech and pharma 8-Ks (Item 1.01) into the local DB; returns new
    deals (new_deal) and changes to extracted partner, upfront, milestone or royalty terms since the previous snapshot.
    UNVERIFIED regex extraction; read the linked filing. Not investment advice. Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use licensing_deal_terms for one-off lookups (no write) and licensing_deal_changes_since to re-read stored changes later."""
    from dealwatch.core import DealClient, run_watch, store
    return run_watch(DealClient(), store(_db), name, company=company, partner=partner, keyword=keyword, recent_days=days)


@_tool("local")
def licensing_deal_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected licensing-deal changes (new_deal, partner_change, upfront_change, milestones_change, royalties_change) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_licensing_deals has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_licensing_deals."""
    from dealwatch.core import store
    return store(_db).changes(watch=watch, since=since)



@_tool("read")
def health_canada_submissions(company: list[str] | None = None, ingredient: list[str] | None = None, keyword: str | None = None,
                              stage: list[str] | None = None, submission: list[str] | None = None, outcome: list[str] | None = None,
                              new_active_substance: bool = False, priority: bool = False, since: str | None = None,
                              until: str | None = None, recent_days: int | None = None, exclude: list[str] | None = None,
                              max_results: int = 50) -> list[dict]:
    """Health Canada Submissions Under Review (SUR), newest first: new drug submissions (NDS) and supplements (SNDS)
    accepted into review in Canada (company, ingredient, therapeutic area, month accepted, new active substance /
    priority / NOC/c / biosimilar / HTA-aligned flags) and completed ones with their outcome (Notice of Compliance,
    NOC/c, cancelled by sponsor, NON/NOD-withdrawal), control number and accepted / concluded dates. A filing signal
    before approval, and a rare public record of sponsor cancellations. Accepted is not approved; lists refresh about
    monthly. Data: Health Canada SUR lists (monthly Excel on canada.ca); contains information licensed under the Open
    Government Licence - Canada."""
    from hcsurwatch.core import SURClient, search
    return search(SURClient(), company=company, ingredient=ingredient, keyword=keyword, stage=stage, submission=submission,
                  outcome=outcome, new_active_substance=new_active_substance, priority=priority, since=since, until=until,
                  recent_days=None if recent_days is None else _clamp(recent_days, 16000, 0), exclude=exclude,
                  max_records=_clamp(max_results, 500))


@_tool("snapshot")
def snapshot_health_canada_submissions(name: str, company: list[str] | None = None, ingredient: list[str] | None = None,
                                       keyword: str | None = None, stage: list[str] | None = None,
                                       submission: list[str] | None = None, new_active_substance: bool = False) -> dict:
    """Snapshot Health Canada submissions under review and completed (all dates) into the local DB; returns submissions
    newly accepted into review or newly listed as completed (new_entry, with outcome) and outcome / concluded / company /
    class changes since the previous snapshot. Data: Health Canada SUR lists (Open Government Licence - Canada). Network call + local write: stores a new run under `name` in the local DB (BIOCATALYSTFEED_DB) and returns {run_id, baseline, records, changes, changes_detail}; the first call for a name is a baseline with no changes. Use health_canada_submissions for one-off lookups (no write) and health_canada_submission_changes_since to re-read stored changes later."""
    from hcsurwatch.core import SURClient, run_watch, store
    return run_watch(SURClient(), store(_db), name, company=company, ingredient=ingredient, keyword=keyword, stage=stage,
                     submission=submission, new_active_substance=new_active_substance)


@_tool("local")
def health_canada_submission_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected Health Canada submissions-under-review changes (new_entry, outcome_change, concluded_change, company_change, classes_change) since an ISO date. Reads the local snapshot DB only (no network call); changes exist only after snapshot_health_canada_submissions has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_health_canada_submissions."""
    from hcsurwatch.core import store
    return store(_db).changes(watch=watch, since=since)



def _dec_clients():
    from adcomwatch.core import FRClient
    from secwatch.core import SECClient
    return _fda, FRClient(), SECClient()


@_tool("read")
def fda_decisions(drug: str | None = None, company: str | None = None, condition: str | None = None,
                  kinds: list[str] | None = None, since: str | None = None, until: str | None = None,
                  upcoming_days: int | None = None, max_results: int = 50, max_docs: int = 20) -> dict:
    """FDA decision calendar: upcoming and recent FDA decision events in one list, upcoming soonest first, then past
    newest first. Kinds: 'pdufa' = PDUFA / target action dates disclosed by companies in SEC 8-K filings (FDA does not
    publish them; confidence 'company-disclosed', UNVERIFIED regex extraction - read the linked filing), 'adcom' = FDA
    advisory committee meetings from Federal Register notices (confidence 'scheduled'; status scheduled / postponed /
    cancelled / held), 'approval' = original approvals and efficacy supplements from Drugs@FDA (confidence 'confirmed'),
    'crl' = complete response letters from openFDA (confirmed, published with a lag). Each event has date,
    date_precision (day/month/quarter/half), confidence, status, company, ticker, drug, title, url (official record) and
    provenance {source, field, method}. Use this for "what FDA decisions are coming for X"; use snapshot_fda_decisions to
    watch for new events and moved dates. Returns {events, errors}; a failing source is listed in errors and the
    others still return. Scheduling/reference data, not investment advice."""
    from decisionwatch.core import decisions
    errors: list = []
    ev = decisions(*_dec_clients(), kinds=kinds, drug=drug, company=company, condition=condition, since=since, until=until,
                   upcoming_days=None if upcoming_days is None else _clamp(upcoming_days, 730, 0),
                   max_records=_clamp(max_results, 300), max_docs=_clamp(max_docs, 40), errors=errors)
    return {"events": ev, "errors": errors}


@_tool("snapshot")
def snapshot_fda_decisions(name: str, drug: str | None = None, company: str | None = None, condition: str | None = None,
                           kinds: list[str] | None = None, upcoming_days: int | None = None, max_docs: int = 20) -> dict:
    """FDA decision calendar watch only (PDUFA dates from 8-Ks, AdCom meetings, Drugs@FDA approvals, CRLs). Snapshot
    the same filters as fda_decisions into the local DB and return what changed since the previous snapshot of this
    watch name: new_decision_event, date_change, status_change and confidence_change. Not Drugs@FDA submission/label
    diffs (those are `bcf fda watch` + fda_changes_since) and not trial-record diffs (snapshot_watch). The first run is
    a baseline with no changes. Run it on a schedule (cron) for notifications; read results later with
    fda_decision_changes_since or changes_feed(tool='fda-decisions')."""
    from decisionwatch.core import run_watch, store
    return run_watch(*_dec_clients(), store(_db), name, kinds=kinds, drug=drug, company=company, condition=condition,
                     upcoming_days=None if upcoming_days is None else _clamp(upcoming_days, 730, 0), max_docs=_clamp(max_docs, 40))


@_tool("local")
def fda_decision_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected FDA decision-calendar changes only (new_decision_event, date_change, status_change, confidence_change)
    since an ISO date. Not Drugs@FDA submission/label changes (use fda_changes_since) and not trial changes (use
    trial_changes_since). Reads the local snapshot DB only (no network call); changes exist only after
    snapshot_fda_decisions has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_fda_decisions."""
    from decisionwatch.core import store
    return store(_db).changes(watch=watch, since=since)


def _sec_client():
    from secwatch.core import SECClient
    return SECClient()


def _phases(phases):
    from readoutwatch.core import DEFAULT_PHASES
    return DEFAULT_PHASES if phases is None else (None if phases == ["any"] or phases == [] else phases)


@_tool("read")
def readout_calendar(sponsor: str | None = None, condition: str | None = None, intervention: str | None = None,
                     phases: list[str] | None = None, since: str | None = None, until: str | None = None,
                     upcoming_days: int | None = None, industry_only: bool = True, ticker_only: bool = False,
                     max_results: int = 100) -> list[dict]:
    """Market-wide clinical trial readout calendar from ClinicalTrials.gov: trials whose PRIMARY COMPLETION DATE (last
    participant examined for the primary outcome; top-line data usually follow weeks to months later) falls in the
    window, soonest first. Default: industry-sponsored PHASE2/PHASE3 trials that are active (not yet recruiting,
    recruiting, enrolling by invitation, active not recruiting), next 90 days. Each record: nct_id, title, readout_date,
    date_precision (day/month), readout_date_type (ESTIMATED = sponsor's anticipated date, often slips; ACTUAL),
    completion_date, status, phase, sponsor, ticker, ticker_confidence (0-1), ticker_method, conditions, interventions,
    enrollment, primary_outcomes, overdue, url, and provenance fields verified_as_of, verify_hash, source_url. Use
    snapshot_readouts to watch for slips; trials_at_risk for stopped/overdue/delayed trials. Not investment advice."""
    from readoutwatch.core import readouts
    return readouts(_client, sponsor=sponsor, condition=condition, intervention=intervention, phases=_phases(phases),
                    since=since, until=until, upcoming_days=None if upcoming_days is None else _clamp(upcoming_days, 1095, 0),
                    industry_only=industry_only, ticker_only=ticker_only, max_records=_clamp(max_results, 1000), sec=_sec_client())


@_tool("snapshot")
def snapshot_readouts(name: str, sponsor: str | None = None, condition: str | None = None, intervention: str | None = None,
                      phases: list[str] | None = None, upcoming_days: int | None = None, industry_only: bool = True,
                      ticker_only: bool = False) -> dict:
    """Snapshot a readout-calendar query (same filters as readout_calendar) into the local DB and return what changed
    since the previous snapshot of this watch name: new_readout (a trial entered the window), readout_date_change
    (with direction 'delayed' or 'pulled_in'), readout_date_type_change (ESTIMATED -> ACTUAL: primary completion
    reached), status_change (e.g. -> SUSPENDED/TERMINATED), enrollment_change, phase_change. The first run is a baseline
    with no changes. Run on a schedule for notifications; history also powers trials_at_risk's delayed and enrollment
    flags. Read later with readout_changes_since or changes_feed(tool='readouts')."""
    from readoutwatch.core import run_watch, store
    info = run_watch(_client, store(_db), name, sponsor=sponsor, condition=condition, intervention=intervention,
                     phases=_phases(phases), upcoming_days=None if upcoming_days is None else _clamp(upcoming_days, 1095, 0),
                     industry_only=industry_only, ticker_only=ticker_only, sec=_sec_client())
    info.pop("readouts")
    return info


@_tool("local")
def readout_changes_since(since: str, watch: str | None = None) -> list[dict]:
    """Detected readout changes (new_readout, readout_date_change, readout_date_type_change, status_change,
    enrollment_change, phase_change) since an ISO date. Reads the local snapshot DB only (no network call); changes
    exist only after snapshot_readouts has run at least twice for a watch. Returns a list of change records {watch, key, kind, field, old, new, title, url, detected_at, run_id}, oldest first; an empty list means no changes were stored since that date. Create or refresh the watch with snapshot_readouts."""
    from readoutwatch.core import store
    return store(_db).changes(watch=watch, since=since)


@_tool("read")
def drug_program_lookup(query: str, max_trials: int = 10, max_indications: int = 8) -> dict:
    """Find a canonical drug or clinical-program record from a name, brand, development code, synonym, RxCUI, or Open
    Targets ID (e.g. 'semaglutide', 'Ozempic', 'lecanemab', 'tirzepatide'). Returns canonical name, synonyms, modality,
    targets and mechanisms of action, lead indications and highest clinical stage, sponsors, active or upcoming
    ClinicalTrials.gov trials, and identifiers (Open Targets ID, RxCUI, NCI Thesaurus code, NCT IDs). Sources: Open
    Targets Platform (CC0), RxNorm, NCI Thesaurus, ClinicalTrials.gov. Annotation and registry data only; not medical
    or investment advice."""
    from .programs import drug_program_lookup as _lookup
    return _lookup(query, max_trials=_clamp(max_trials, 25), max_indications=_clamp(max_indications, 20))


@_tool("read")
def programs_by_target(target: str, min_phase: str | None = None, modality: str | None = None,
                       limit: int = 15, max_trials: int = 3) -> dict:
    """Find known drug programs for a gene symbol, target name, or Ensembl ID (e.g. 'GLP1R', 'PCSK9', 'PDCD1', 'KRAS').
    Each program has canonical drug name, modality, mechanism of action, indications, max clinical stage, sponsors, and
    a short ClinicalTrials.gov trial summary with key NCT IDs. Optional filters: min_phase, modality, limit. Sources:
    Open Targets Platform (CC0) and ClinicalTrials.gov. Annotation and registry data only; not medical or investment advice."""
    from .programs import programs_by_target as _by_target
    return _by_target(target, min_phase=min_phase, modality=modality, limit=_clamp(limit, 25),
                      max_trials=_clamp(max_trials, 5, 0))


@_tool("read")
def trials_at_risk(sponsor: str | None = None, condition: str | None = None, intervention: str | None = None,
                   phases: list[str] | None = None, industry_only: bool = True, lookback_days: int = 180,
                   flags: list[str] | None = None, max_results: int = 100) -> list[dict]:
    """Trials at Risk: trials showing signs of delay or failure, highest risk_score first. Flags (severity 1-3):
    stopped (SUSPENDED/TERMINATED/WITHDRAWN, updated within lookback_days; why_stopped in detail), overdue (active trial
    whose ESTIMATED primary completion date passed), stale_overdue (overdue and record not updated for a year), and,
    from local snapshot history (needs snapshot_readouts), delayed (primary completion moved later), enrollment_shortfall
    (ACTUAL enrollment < 80% of the estimate) and enrollment_cut (target cut >= 20%). Each record has the
    readout_calendar fields plus risk_flags [{flag, severity, detail}] and risk_score. Not investment advice."""
    from readoutwatch.risk import trials_at_risk as _risk
    return _risk(_client, sponsor=sponsor, condition=condition, intervention=intervention, phases=_phases(phases),
                 industry_only=industry_only, lookback_days=_clamp(lookback_days, 1095), flags=flags,
                 db_path=_db if os.path.exists(_db) else None, max_records=_clamp(max_results, 500), sec=_sec_client())


@_tool("local")
def list_watches(tool: str | None = None) -> list[dict]:
    """List the watches (named saved queries) already stored in the local snapshot DB, newest run first: tool, watch name,
    number of runs, first/last run time, records in the last run, changes stored, the saved query, and which snapshot_* and
    *_changes_since tool to use for it. Call this before creating a watch (to reuse an existing name) or before reading
    changes (to find watch names). Reads the local DB only (no network call); an empty list means nothing has been watched yet.
    tool: optional filter, one of trials, fda, grants, papers, sec, ema, adcom, crl, orange-book, health-canada, purple-book, orphan, ema-indications, health-canada-review, rems, recalls, pma, has, runway, deals, fda-decisions, readouts. FAERS counts and SPL label sections are one-off lookups (fda_faers_counts, fda_drug_label) and have no watches."""
    from biowatch.watches import list_watches as _lw, TOOLS
    if tool is not None and tool not in {v[0] for v in TOOLS.values()}:
        raise ValueError("tool must be one of " + ", ".join(v[0] for v in TOOLS.values()))
    return _lw(_db, tool)


@_tool("local")
def changes_feed(tool: str = "papers", since: str | None = None, watch: str | None = None, format: str = "json") -> str:
    """Digest of detected changes as a document: format 'json' = JSON Feed 1.1, 'rss' = RSS 2.0, 'markdown' = rendered
    Markdown digest, 'html' = rendered standalone HTML digest (email-ready; nothing is sent).
    tool: trials | fda | grants | papers | sec | ema | adcom | crl | orange-book | health-canada | purple-book | orphan | ema-indications | health-canada-review | rems | recalls | runway | fda-decisions | readouts. Reads the local snapshot DB only (no network call)."""
    if tool not in ("trials", "fda", "grants", "papers", "sec", "ema", "adcom", "crl", "orange-book", "health-canada", "purple-book", "orphan", "ema-indications", "health-canada-review", "rems", "recalls", "runway", "deals", "fda-decisions", "readouts"):
        raise ValueError("tool must be one of trials, fda, grants, papers, sec, ema, adcom, crl, orange-book, health-canada, purple-book, orphan, ema-indications, health-canada-review, rems, recalls, runway, deals, fda-decisions, readouts")
    if format not in ("json", "rss", "markdown", "html"): raise ValueError("format must be 'json', 'rss', 'markdown' or 'html'")
    from biowatch import digest
    import json as _json
    if tool == "trials": ch = Store(_db).changes(watch=watch, since=since)
    elif tool == "fda":
        from fdawatch.store import FDAStore; ch = FDAStore(_db).changes(watch=watch, since=since)
    else:
        mod = {"grants": "grantwatch", "papers": "paperwatch", "sec": "secwatch", "ema": "emawatch", "adcom": "adcomwatch", "crl": "crlwatch", "orange-book": "obwatch", "health-canada": "hcwatch", "purple-book": "pbwatch", "orphan": "odwatch", "ema-indications": "emavarwatch", "health-canada-review": "hcsurwatch", "rems": "remswatch", "recalls": "recallwatch", "runway": "runwaywatch", "deals": "dealwatch", "deals": "dealwatch", "deals": "dealwatch", "deals": "dealwatch", "deals": "dealwatch", "deals": "dealwatch", "fda-decisions": "decisionwatch", "readouts": "readoutwatch"}[tool]
        ch = __import__(f"{mod}.core", fromlist=["store"]).store(_db).changes(watch=watch, since=since)
    title = f"BioCatalystFeed {tool}: {watch or 'all watches'}"
    if format == "markdown": return digest.markdown(title, ch)
    if format == "html": return digest.html(title, ch)
    return digest.rss(title, ch) if format == "rss" else _json.dumps(digest.json_feed(title, ch), default=str)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
