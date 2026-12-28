"""Parameter descriptions and MCP tool annotations for the stdio server.

Every tool parameter gets a JSON-schema `description` (from PARAMS, with per-tool overrides in TOOL_PARAMS), and every
tool gets MCP ToolAnnotations so clients know what it does to the world:
  read     : calls a public source, changes nothing (readOnly, idempotent, open world)
  local    : reads changes already stored in the local snapshot DB; no network call (readOnly, idempotent, closed world)
  snapshot : calls a public source and writes a new snapshot run to the local DB (not read-only, not destructive:
             it only appends; calling it twice records two runs)
Descriptions are attached via typing.Annotated + pydantic Field on the function signature, which both mcp 1.x
(FastMCP) and 2.x (MCPServer) read when building the input schema."""
from __future__ import annotations
import inspect
from typing import Annotated

_DATE = "YYYY-MM-DD"
PARAMS: dict[str, str] = {
    "sponsor": "Sponsor/company name as free text (ClinicalTrials.gov query.spons). Known companies and tickers are alias-resolved, e.g. 'TERN' -> 'Terns, Inc.'.",
    "condition": "Condition or disease, free text (e.g. 'obesity', 'NASH').",
    "intervention": "Drug or intervention name, free text (e.g. 'semaglutide', 'VK2735').",
    "phases": "Trial phases to keep, any of EARLY_PHASE1, PHASE1, PHASE2, PHASE3, PHASE4, NA.",
    "statuses": "Overall statuses to keep, e.g. RECRUITING, ACTIVE_NOT_RECRUITING, COMPLETED, TERMINATED.",
    "changed_since": f"Only trials whose ClinicalTrials.gov record was updated on or after this date ({_DATE}).",
    "max_records": "Maximum number of records to return (capped server-side).",
    "max_results": "Maximum number of results to return (capped server-side).",
    "max_docs": "Maximum number of SEC documents to fetch and parse (capped at 25).",
    "exclude": "Drop results whose text fields contain any of these terms (whole word, case-insensitive; trailing * = prefix).",
    "rank": "If true, sort by relevance to the query terms instead of newest first.",
    "include_global": "Opt-in (default false): add labelled links to non-FDA/EMA registries or jurisdiction flags. Keep the label and global_disclaimer when showing them.",
    "global_sources": "With include_global: limit to these sources, subset of ['chictr', 'ictrp'].",
    "nct_id": "ClinicalTrials.gov ID: 'NCT' followed by 8 digits, e.g. NCT04184622.",
    "name": "Watch name: a label you choose for this saved query. Reuse the same name to diff against its previous snapshot.",
    "watch": "Only changes from this watch name (as given to the matching snapshot_* tool). Omit for all watches.",
    "since": f"Start date, inclusive ({_DATE}).",
    "until": f"End date, inclusive ({_DATE}).",
    "min_severity": "Drop lower-severity changes: 'notable' or 'critical'. Omit for all.",
    "application_number": "FDA application number, e.g. 'NDA215866' or 'BLA761269'.",
    "novel_only": "If true, only original approvals of new molecular entities / new BLAs.",
    "company": "Company name or ticker (alias-resolved for known companies).",
    "recent_days": "Window in days for 'recent' FDA actions and trial updates.",
    "include_collaborations": "If true, also keep trials where the company is only a collaborator, not the lead sponsor.",
    "basic": "If true, return only the trials + FDA part (faster; skips grants, papers, preprints and SEC).",
    "preprint_days": "Look back this many days for bioRxiv/medRxiv preprints; 0 skips preprints.",
    "org": "NIH RePORTER organization names (wildcard match unless org_exact).",
    "org_exact": "If true, org must match the RePORTER organization name exactly.",
    "pi": "Principal investigator, 'Jane A. Doe' or 'Doe, Jane A'.",
    "pi_exact": "If true, middle initials must match exactly (blank or different middle names are rejected).",
    "keyword": "Keyword or phrase (quote phrases; OR allowed where the source supports it).",
    "fiscal_years": "NIH fiscal years to include, e.g. [2025, 2026].",
    "include_future": "If false, drop awards whose notice date is after today.",
    "affiliation": "Author affiliation phrases, OR'd (e.g. 'Viking Therapeutics').",
    "drug": "Drug names or codes, OR'd.",
    "sources": "Paper sources, subset of ['pubmed', 'europepmc', 'preprints'] (default all).",
    "holder": "Marketing authorisation holder / applicant names, OR'd.",
    "status": "Status values to keep (source-specific; see the tool description).",
    "orphan": "If true, only orphan-designated medicines.",
    "prime": "If true, only medicines in EMA's PRIME scheme.",
    "area": "Committee areas, any of drugs, biologics, devices, tobacco, other (default all but tobacco).",
    "committee": "Advisory committee name or part of it (e.g. 'Oncologic Drugs').",
    "upcoming": "If true, keep only meetings dated today or later.",
    "agenda": "If true, fetch each notice's full text to parse agenda, NDA/BLA numbers and sponsors (one request per notice).",
    "application": "NDA/BLA number, e.g. 'NDA 218705', 'BLA 761308' or '218705'.",
    "topic": "Deficiency topics to keep: facility, product_quality, clinical, clinical_pharmacology, nonclinical, safety, human_factors.",
    "include_text": "If true, include the full OCR letter text (large).",
    "tool": "Which change store to read: trials, fda, grants, papers, sec, ema, adcom, crl, orange-book, health-canada, purple-book, orphan, ema-indications, health-canada-review, rems, recalls, runway, deals, fda-decisions or readouts.",
    "ingredient": "Active ingredient names, OR'd (e.g. 'semaglutide').",
    "trade_name": "Brand / trade names, OR'd (e.g. 'Ozempic').",
    "kind": "Listing kinds to keep: 'patent', 'exclusivity' (default both).",
    "include_expired": "If true, also return listings that have already expired.",
    "kinds": "FDA decision event kinds to include, any of pdufa, adcom, approval, crl (default all).",
    "upcoming_days": "Only upcoming pdufa/adcom events from today to today+N days (overrides since/until; 0-730).",
    "format": "'json' (JSON Feed 1.1), 'rss' (RSS 2.0), 'markdown' or 'html' (rendered digest).",
    "industry_only": "If true (default), only trials whose lead sponsor class is INDUSTRY; false adds academic, NIH and other sponsors.",
    "ticker_only": "If true, keep only trials whose sponsor was matched to a stock ticker (see ticker_confidence).",
    "lookback_days": "Days back to look for newly stopped trials and passed primary completion dates (default 180).",
    "flags": "Keep only trials with any of these risk flags: stopped, overdue, stale_overdue, delayed, enrollment_shortfall, enrollment_cut.",
    "query": "Drug name, brand, development code, synonym, RxCUI, or Open Targets ID (e.g. 'semaglutide', 'Ozempic', 'CHEMBL2108724').",
    "target": "Gene symbol, target name, or Ensembl gene ID (e.g. 'GLP1R', 'PCSK9', 'ENSG00000112164').",
    "min_phase": "Keep programs at or above this clinical stage: PHASE1, PHASE2, PHASE3, PHASE4, or APPROVAL (also 1-4).",
    "modality": "Keep programs whose Open Targets drug type contains this text (e.g. 'Antibody', 'Small molecule', 'Protein').",
    "limit": "Maximum programs to return (capped server-side).",
    "max_trials": "Maximum ClinicalTrials.gov trials to attach (capped server-side).",
    "max_indications": "Maximum lead indications to return, highest clinical stage first.",
}

TOOL_PARAMS: dict[str, dict[str, str]] = {
    "list_watches": {"tool": "Optional: only watches of this tool (trials, fda, grants, papers, sec, ema, adcom, crl, orange-book, health-canada, purple-book, fda-decisions, readouts). Omit for all."},
    "sponsor_pipeline": {"sponsor": PARAMS["sponsor"]},
    "fda_approvals": {"sponsor": "Drugs@FDA sponsor; alias-resolved for known companies and tickers (e.g. 'Lilly', 'MDGL').",
                      "since": f"Submission status date from ({_DATE}).", "until": f"Submission status date to ({_DATE})."},
    "search_grants": {"since": f"Award notice date from ({_DATE}).", "until": f"Award notice date to ({_DATE})."},
    "snapshot_grants": {"since": f"Award notice date from ({_DATE})."},
    "search_papers": {"since": f"Publication date from ({_DATE}).", "keyword": "Raw query syntax for PubMed / Europe PMC."},
    "snapshot_papers": {"since": f"Publication date from ({_DATE}).", "keyword": "Raw query syntax for PubMed / Europe PMC."},
    "sec_pdufa_mentions": {"company": "Company name, ticker or SEC CIK.", "since": f"8-K filing date from ({_DATE}).",
                           "until": f"8-K filing date to ({_DATE})."},
    "ema_medicines": {"status": "EMA statuses, e.g. 'Opinion', 'Authorised', 'Refused', 'Withdrawn', 'Suspended'.",
                      "keyword": "Indication or therapeutic area text.", "since": f"Latest regulatory event date from ({_DATE}).",
                      "until": f"Latest regulatory event date to ({_DATE})."},
    "snapshot_ema": {"status": "EMA statuses, e.g. 'Opinion', 'Authorised'.", "since": f"Latest regulatory event date from ({_DATE})."},
    "fda_adcom_meetings": {"since": f"Notice publication date from ({_DATE}; default 365 days ago).",
                           "until": f"Notice publication date to ({_DATE}).", "keyword": "Matches title, agenda or sponsor (e.g. a drug or company)."},
    "snapshot_adcom": {"since": f"Notice publication date from ({_DATE}; default 365 days ago)."},
    "fda_complete_response_letters": {"company": "Company names, OR'd.", "status": "Application status: 'Approved' (approved since the letter) or 'Unapproved'.",
                                      "since": f"Letter date from ({_DATE}).", "until": f"Letter date to ({_DATE})."},
    "snapshot_crl": {"company": "Company names, OR'd.", "status": "'Approved' or 'Unapproved'.", "since": f"Letter date from ({_DATE})."},
    "orange_book_protections": {"company": "Applicant names, OR'd (e.g. 'Novo Nordisk').", "application": "'NDA 209637', 'ANDA 215328' or '209637'.",
                                "since": f"Expiry date from ({_DATE}; default today).", "until": f"Expiry date to ({_DATE}).",
                                "upcoming_days": "Only listings expiring from today to today+N days (0-3650).",
                                "keyword": "Any word in brand, ingredient, applicant or patent/exclusivity code."},
    "orange_book_loe": {"company": "Applicant names, OR'd (e.g. 'Novo Nordisk').", "application": "'NDA 209637', 'ANDA 215328' or '209637'.",
                        "since": f"Listing expiry date from ({_DATE}; default today).", "until": f"Listing expiry date to ({_DATE}).",
                        "upcoming_days": "Only listings expiring from today to today+N days (0-3650).",
                        "keyword": "Any word in brand, ingredient, applicant or patent/exclusivity code."},
    "snapshot_orange_book": {"company": "Applicant names, OR'd.", "until": f"Expiry date to ({_DATE})."},
    "health_canada_notices": {"company": "Manufacturer names, OR'd (e.g. 'Novo Nordisk').", "ingredient": "Medicinal ingredient names, OR'd (e.g. 'semaglutide').",
                              "brand": "Brand names, OR'd (e.g. 'Wegovy').", "submission": "Submission types to keep: NDS (new drug), SNDS (supplement), ANDS (generic), SANDS (generic supplement).",
                              "new_active_substance": "If true, only new active substances (submission class New Active Substance or Priority-NAS).",
                              "with_conditions": "If true, only NOC/c (authorised with conditions; confirmatory studies required).",
                              "priority": "If true, only priority-review submissions.", "since": f"NOC date from ({_DATE}).", "until": f"NOC date to ({_DATE}).",
                              "recent_days": "Only NOCs issued in the last N days (0-11000).", "keyword": "Any word in brand, ingredient, manufacturer, reason or therapeutic class.",
                              "include_admin": "If true, keep administrative NOCs (manufacturer name or ownership changes).", "include_veterinary": "If true, keep veterinary drugs."},
    "snapshot_health_canada": {"company": "Manufacturer names, OR'd.", "ingredient": "Medicinal ingredient names, OR'd.",
                               "submission": "Submission types: NDS, SNDS, ANDS, SANDS.", "new_active_substance": "If true, only new active substances."},
    "purple_book_products": {"company": "Applicant / license holder names, OR'd (e.g. 'Amgen').",
                             "product": "Proprietary or proper names, OR'd (e.g. 'Humira', 'adalimumab'; 'adalimumab' also matches biosimilars such as adalimumab-aaty).",
                             "reference": "Reference product of biosimilars, OR'd (e.g. 'Stelara' or 'ustekinumab').",
                             "license_type": "Any of '351(a)' (originator BLAs), 'biosimilar' (all 351(k), incl. interchangeables), 'interchangeable'.",
                             "application": "'BLA 761378' or '761378'.", "center": "'CDER' or 'CBER'.",
                             "since": f"Original approval date from ({_DATE}).", "until": f"Original approval date to ({_DATE}).",
                             "recent_days": "Only BLAs first approved in the last N days (0-36500).",
                             "monthly_changes": "If true, only BLAs FDA flagged in the current monthly report (N newly approved, R added, U updated).",
                             "include_revoked": "If true, keep revoked / voluntarily revoked licenses.",
                             "keyword": "Any word in proprietary, proper or reference name, or applicant."},
    "purple_book_exclusivity": {"company": "Applicant names, OR'd.", "product": "Proprietary or proper names, OR'd.",
                                "kind": "Exclusivity kinds to keep: 'reference' (12-year reference product), 'first_interchangeable', 'orphan' (default all).",
                                "since": f"Expiry date from ({_DATE}; default today).", "until": f"Expiry date to ({_DATE}).",
                                "upcoming_days": "Only exclusivities expiring from today to today+N days (0-3650).",
                                "include_expired": "If true, also return exclusivities that have already expired.",
                                "keyword": "Any word in proprietary, proper or reference name, or applicant."},
    "purple_book_biosimilar_landscape": {"reference": "Reference products, OR'd (e.g. 'Stelara', 'ustekinumab').",
                                         "company": "Originator or biosimilar applicant names, OR'd.",
                                         "keyword": "Any word in reference / biosimilar names or applicants.",
                                         "include_unchallenged": "If true, add originator BLAs with an FDA-listed reference exclusivity date and no biosimilar yet."},
    "snapshot_purple_book": {"company": "Applicant names, OR'd.", "product": "Proprietary or proper names, OR'd.",
                             "reference": "Reference product of biosimilars, OR'd.",
                             "license_type": "Any of '351(a)', 'biosimilar', 'interchangeable' (default all)."},
    "orphan_designations": {"company": "Sponsor names, OR'd (e.g. 'Cardiff Oncology').", "product": "Generic or trade names, OR'd (e.g. 'onvansertib').",
                            "condition": "Words in the designated condition or approved indication, OR'd (e.g. 'small cell lung cancer').",
                            "status": "States to keep: 'designated' (active, not yet approved), 'approved', 'withdrawn' (withdrawn or revoked).",
                            "country": "Sponsor countries, OR'd (e.g. 'China').", "since": f"Date from ({_DATE}); which date is set by date_by.",
                            "until": f"Date to ({_DATE}).", "recent_days": "Only the last N days (0-16000) of the date chosen by date_by.",
                            "date_by": "Which date filters and sorts: 'designated' (default), 'approved' (any orphan approval), 'withdrawn', 'any' (latest event).",
                            "keyword": "Any word in product, designation, approved indication or sponsor."},
    "orphan_exclusivity": {"company": "Sponsor names, OR'd.", "product": "Generic or trade names, OR'd.",
                           "since": f"Exclusivity end date from ({_DATE}; default today).", "until": f"Exclusivity end date to ({_DATE}).",
                           "upcoming_days": "Only exclusivities ending from today to today+N days (0-3650).",
                           "include_expired": "If true, also return exclusivities that have already ended."},
    "snapshot_orphan_designations": {"company": "Sponsor names, OR'd.", "product": "Generic or trade names, OR'd.",
                                     "condition": "Words in the designated condition or approved indication, OR'd.",
                                     "status": "States: 'designated', 'approved', 'withdrawn' (default all).", "country": "Sponsor countries, OR'd."},
    "ema_indication_extensions": {"holder": "Marketing authorisation holder names, OR'd (substring, e.g. 'AstraZeneca').",
                                  "drug": "Medicine names, INNs or active substances, OR'd (e.g. 'obinutuzumab').",
                                  "keyword": "Word or phrase in names, MeSH therapeutic area or holder (the new indication text is on the EMA page only).",
                                  "outcome": "Outcomes to keep: 'positive', 'negative' (CHMP opinion) or 'withdrawn' (application withdrawn); default all.",
                                  "since": f"Opinion or withdrawal date from ({_DATE}).", "until": f"Opinion or withdrawal date to ({_DATE}).",
                                  "recent_days": "Only the last N days (0-16000) of opinion or withdrawal date.",
                                  "orphan": "If true, only medicines with an EU orphan designation."},
    "snapshot_ema_indications": {"holder": "Marketing authorisation holder names, OR'd.", "drug": "Medicine names, INNs or active substances, OR'd.",
                                 "keyword": "Word or phrase in names, therapeutic area or holder.",
                                 "outcome": "Outcomes: 'positive', 'negative', 'withdrawn' (default all)."},
    "rems_programs": {"product": "REMS, trade or active-ingredient names, OR'd (e.g. 'mavacamten').",
                      "application": "NDA / BLA / ANDA numbers, OR'd (e.g. '214998').",
                      "keyword": "Word or phrase in product, application number or REMS goals.",
                      "state": "States to keep: 'active', 'inactive', 'released' (FDA removed the REMS).",
                      "element": "Elements in the current version, all required: etasu, patient_enrollment, prescriber_training, prescriber_certification, dispenser_certification, implementation_system, medication_guide, communication_plan.",
                      "shared_system": "If true, only shared-system REMS; if false, only single-product REMS.",
                      "date_by": "Date that since/until/recent_days filter and sort on: any (latest event, default), approved, modified (latest version), released.",
                      "since": f"Date from ({_DATE}).", "until": f"Date to ({_DATE}).",
                      "recent_days": "Only the last N days (0-16000)."},
    "snapshot_rems": {"product": "REMS, trade or active-ingredient names, OR'd.", "application": "NDA / BLA / ANDA numbers, OR'd.",
                      "keyword": "Word or phrase in product, application number or REMS goals.",
                      "state": "States: 'active', 'inactive', 'released'.", "element": "Elements in the current version, all required (e.g. etasu)."},
    "fda_drug_recalls": {"firm": "Recalling firm or openFDA labeler names, OR'd (phrase, e.g. 'Pfizer').",
                         "drug": "Brand, generic or substance names, OR'd (phrase, matched in openFDA names and the product description).",
                         "application": "NDA / ANDA / BLA numbers, OR'd (e.g. 'NDA 021402' or '021402').",
                         "classification": "Classes to keep: 'Class I' (most serious), 'Class II', 'Class III', 'Not Yet Classified' (or 1 / 2 / 3).",
                         "status": "Statuses to keep: 'Ongoing', 'Completed', 'Terminated'.",
                         "keyword": "Word or phrase in product, reason for recall or firm (local filter, e.g. 'sterility', 'nitrosamine').",
                         "rx_only": "If true, only products openFDA maps to human prescription drugs (unmapped records are dropped).",
                         "date_by": "Date that since/until/recent_days filter and sort on: report (FDA enforcement report, default), initiated, classified.",
                         "since": f"Date from ({_DATE}).", "until": f"Date to ({_DATE}).",
                         "recent_days": "Only the last N days (0-16000)."},
    "cash_runway": {"company": "Companies, each a ticker, SEC CIK or name (e.g. 'VKTX', '0001607678', 'Viking Therapeutics'); up to 10.",
                    "max_quarters": "Consecutive quarters of operating cash flow averaged for the burn (1-8, default 4)."},
    "snapshot_cash_runway": {"name": "Watch name (e.g. 'obesity-smallcaps').", "company": "Companies (ticker, CIK or name), up to 25."},
    "licensing_deal_terms": {"company": "Issuer ticker, SEC CIK or name (optional).", "partner": "Counterparty name substring (optional).",
                             "keyword": "Word or phrase in the company, partner or Item 1.01 text, e.g. a drug or target (optional).",
                             "days": "Only 8-Ks filed in the last N days (default 90).", "since": "Filed from YYYY-MM-DD (optional).",
                             "until": "Filed up to YYYY-MM-DD (optional).", "with_terms_only": "Only deals where an upfront, milestone or royalty term was found.",
                             "max_records": "Maximum deals returned (1-100, default 25).", "max_docs": "Maximum 8-K documents downloaded (1-80, default 40)."},
    "snapshot_licensing_deals": {"name": "Watch name (e.g. 'biotech-licensing').", "company": "Issuer ticker, SEC CIK or name (optional).",
                                 "partner": "Counterparty name substring (optional).", "keyword": "Word or phrase filter (optional).", "days": "Lookback in days (default 90)."},
    "fda_device_pma": {"applicant": "Applicant / company names, OR'd (e.g. 'Foundation Medicine', 'Edwards Lifesciences').",
                       "device": "Trade name, generic name or approval statement terms, OR'd (e.g. 'Oncomine', 'companion diagnostic').",
                       "pma_number": "PMA numbers, OR'd (e.g. 'P260014', 'P190032S031').",
                       "committee": "Advisory committee codes or names, OR'd (e.g. 'PA', 'Pathology', 'Cardiovascular').",
                       "decision_code": "Decision codes, OR'd (e.g. 'APPR', 'DENY', 'WTDR').",
                       "supplement_type": "Exact supplement tracks, OR'd (e.g. 'Panel Track').",
                       "originals_only": "If true, only original PMAs (exclude supplements).",
                       "include_all_supplements": "If true, include all supplement tracks (default: original PMAs + Panel-Track supplements).",
                       "expedited_only": "If true, only expedited / breakthrough review PMAs.",
                       "date_by": "'decision' (FDA decision date, default) or 'received' (date received).",
                       "recent_days": "PMAs decided in the last N days."},
    "snapshot_fda_device_pma": {"applicant": "Applicant / company names, OR'd.", "device": "Device / trade name terms, OR'd.",
                                "pma_number": "PMA numbers, OR'd.", "committee": "Advisory committee codes or names, OR'd.",
                                "decision_code": "Decision codes, OR'd (e.g. 'APPR').",
                                "originals_only": "If true, only original PMAs.",
                                "include_all_supplements": "If true, include all supplement tracks.",
                                "expedited_only": "If true, only expedited / breakthrough review PMAs.",
                                "recent_days": "Snapshot PMAs decided in the last N days (default 365)."},
    "has_smr_asmr": {"product": "Product names or INNs, OR'd, matched in product names and opinion text (e.g. 'YEYTUO', 'lenacapavir').",
                    "dossier": "HAS dossier codes, OR'd (e.g. 'CT-21874').",
                    "asmr": "ASMR levels to keep, OR'd: 'I', 'II', 'III', 'IV', 'V'.",
                    "added_value_only": "If true, only opinions whose best ASMR is I-IV (added clinical value).",
                    "smr": "SMR values, OR'd (e.g. 'Important', 'Insuffisant').",
                    "insufficient_only": "If true, only opinions with at least one SMR Insuffisant (unfavourable to reimbursement).",
                    "motif": "Request types, OR'd (e.g. 'Inscription', 'Extension').",
                    "recent_days": "Opinions dated in the last N days."},
    "snapshot_has_smr_asmr": {"product": "Product names or INNs, OR'd.", "asmr": "ASMR levels to keep, OR'd ('I'-'V').",
                              "added_value_only": "If true, only opinions whose best ASMR is I-IV.",
                              "insufficient_only": "If true, only opinions with at least one SMR Insuffisant.",
                              "motif": "Request types, OR'd (e.g. 'Inscription', 'Extension').",
                              "recent_days": "Snapshot opinions dated in the last N days (default 365)."},
    "snapshot_recalls": {"firm": "Recalling firm or labeler names, OR'd.", "drug": "Brand, generic or substance names, OR'd.",
                         "application": "NDA / ANDA / BLA numbers, OR'd.", "classification": "Classes: 'Class I', 'Class II', 'Class III' (or 1 / 2 / 3).",
                         "rx_only": "If true, only human prescription drugs.",
                         "recent_days": "Snapshot recalls reported in the last N days (default 365)."},
    "health_canada_submissions": {"company": "Company names, OR'd (substring, e.g. 'BridgeBio').",
                                  "ingredient": "Medicinal ingredient names, OR'd (substring, e.g. 'acoramidis').",
                                  "keyword": "Word or phrase in ingredient, company, therapeutic area or outcome text.",
                                  "stage": "Stages to keep: 'under_review' (accepted, not concluded) and/or 'completed'; default both.",
                                  "submission": "Submission types: 'NDS' (new drug) and/or 'SNDS' (supplement, e.g. new indication); default both.",
                                  "outcome": "Completed only: 'approved' (NOC, NOC/c, interim order), 'cancelled' (by sponsor), 'negative' (NON/NOD-withdrawal), 'other'.",
                                  "new_active_substance": "If true, only new active substances.",
                                  "priority": "If true, only submissions under Health Canada's Priority Review Policy.",
                                  "since": f"Concluded date (completed) or accepted month (under review) from ({_DATE}).",
                                  "until": f"Concluded date or accepted month to ({_DATE}).",
                                  "recent_days": "Only the last N days (0-16000) of concluded date / accepted month."},
    "snapshot_health_canada_submissions": {"company": "Company names, OR'd.", "ingredient": "Medicinal ingredient names, OR'd.",
                                           "keyword": "Word or phrase in ingredient, company, therapeutic area or outcome.",
                                           "stage": "Stages: 'under_review', 'completed' (default both).",
                                           "submission": "Submission types: 'NDS', 'SNDS' (default both).",
                                           "new_active_substance": "If true, only new active substances."},
    "fda_decisions": {"drug": "Drug name or code (e.g. 'tirzepatide', 'VK2735'); matched against filings, agendas, Drugs@FDA names and CRL text.",
                      "company": "Company name or ticker (alias-resolved; unknown US tickers are looked up in SEC's ticker list).",
                      "condition": "Condition / disease text (e.g. 'obesity'); coarse for approvals (Drugs@FDA has no indication field).",
                      "since": f"Event date from ({_DATE}).", "until": f"Event date to ({_DATE}).",
                      "max_docs": "Maximum SEC 8-K documents to parse for PDUFA dates (capped at 40)."},
    "readout_calendar": {"sponsor": "Lead sponsor name or ticker (alias-resolved; unknown US tickers looked up in SEC's ticker list), e.g. 'VKTX' or 'Viking Therapeutics'.",
                         "phases": "Phases to keep (default ['PHASE2','PHASE3']); any of EARLY_PHASE1, PHASE1, PHASE2, PHASE3, PHASE4, NA, or ['any'] for all.",
                         "since": f"Primary completion (readout) date from ({_DATE}).", "until": f"Primary completion (readout) date to ({_DATE}; default since + 365 days).",
                         "upcoming_days": "Readouts from today to today+N days (default 90 when since/until are omitted; 0-1095)."},
    "trials_at_risk": {"sponsor": "Lead sponsor name or ticker (alias-resolved).",
                       "phases": "Phases to keep (default ['PHASE2','PHASE3']); ['any'] for all."},
    "drug_program_lookup": {"query": PARAMS["query"], "max_trials": "Maximum active or upcoming ClinicalTrials.gov trials to attach (1-25, default 10).",
                            "max_indications": PARAMS["max_indications"]},
    "programs_by_target": {"target": PARAMS["target"], "min_phase": PARAMS["min_phase"], "modality": PARAMS["modality"],
                           "limit": "Maximum programs to return (1-25, default 15).",
                           "max_trials": "Maximum active ClinicalTrials.gov trials to attach per program (0-5, default 3)."},
    "get_grant": {"ids": "NIH RePORTER IDs, up to 50: application ids ('11304574'), full project numbers ('5R01CA200994-11') or core project numbers ('R01CA200994', all years)."},
    "get_paper": {"ids": "Paper IDs, up to 50: PMIDs ('35658024'), DOIs ('10.1056/NEJMoa2206038' or https://doi.org/...), PMCIDs ('PMC1234567') or Europe PMC preprint ids ('PPR123456')."},
    "changes_feed": {"since": f"Only changes detected on or after this date ({_DATE})."},
}
for _t in ("trial_changes_since", "fda_changes_since", "grant_changes_since", "paper_changes_since", "ema_changes_since",
           "adcom_changes_since", "crl_changes_since", "orange_book_changes_since", "health_canada_changes_since", "purple_book_changes_since", "orphan_changes_since", "ema_indication_changes_since", "health_canada_submission_changes_since", "rems_changes_since", "recall_changes_since", "fda_device_pma_changes_since", "has_smr_asmr_changes_since", "cash_runway_changes_since", "licensing_deal_changes_since", "fda_decision_changes_since", "readout_changes_since"):
    TOOL_PARAMS.setdefault(_t, {})["since"] = f"Only changes detected on or after this date ({_DATE})."

TOOL_PARAMS["snapshot_readouts"] = {k: v for k, v in TOOL_PARAMS["readout_calendar"].items() if k not in ("since", "until")}
TOOL_PARAMS["snapshot_fda_decisions"] = {k: v for k, v in TOOL_PARAMS["fda_decisions"].items() if k not in ("since", "until")}

KINDS = {
    "read": dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True),
    "local": dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
    "snapshot": dict(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True),
}


def describe(fn):
    """Return fn with a __signature__ whose parameters carry Field(description=...)."""
    from pydantic import Field
    sig = inspect.signature(fn, eval_str=True)
    docs = {**PARAMS, **TOOL_PARAMS.get(fn.__name__, {})}
    ps = []
    for p in sig.parameters.values():
        d = docs.get(p.name)
        ps.append(p.replace(annotation=Annotated[p.annotation, Field(description=d)]) if d else p)
    fn.__signature__ = sig.replace(parameters=ps)
    return fn


def tool(server, kind: str):
    """Decorator: register fn on server with parameter descriptions and annotations (annotations skipped on SDKs
    that don't support them)."""
    def deco(fn):
        describe(fn)
        import functools
        orig = fn

        @functools.wraps(orig)
        def fn(*a, **k):  # every record returned carries verified_as_of / verify_hash / source_url / ticker_confidence
            from biowatch import provenance as pv
            res = orig(*a, **k)
            return pv.enrich(res) if not isinstance(res, str) else res
        fn.__signature__ = orig.__signature__
        try:
            from mcp.types import ToolAnnotations
            server.tool(annotations=ToolAnnotations(**KINDS[kind]))(fn)
        except (ImportError, TypeError):  # pragma: no cover (old mcp)
            server.tool()(fn)
        return fn
    return deco
