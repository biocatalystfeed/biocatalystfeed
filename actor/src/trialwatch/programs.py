"""Canonical drug-program lookups from terms-clean public sources only.

Sources (no ChEMBL API, no paid or scraped sources):
- Open Targets Platform GraphQL (CC0 1.0): https://api.platform.opentargets.org/api/v4/graphql
- RxNorm / RxNav (NLM, public domain): https://rxnav.nlm.nih.gov/REST
- NCI Thesaurus EVS REST (public domain): https://api-evsrest.nci.nih.gov
- ClinicalTrials.gov API v2 (NLM, public domain)

Open Targets drug identifiers can look like CHEMBL accessions because that is the Platform's
drug key. This module never calls the ChEMBL API.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote, urlencode

from biowatch.http import Throttled
from biowatch.provenance import stamp

OT_GQL = "https://api.platform.opentargets.org/api/v4/graphql"
OT_DRUG = "https://platform.opentargets.org/drug/"
OT_TARGET = "https://platform.opentargets.org/target/"
RXNAV = "https://rxnav.nlm.nih.gov/REST"
NCI = "https://api-evsrest.nci.nih.gov/api/v1"
CTGOV = "https://clinicaltrials.gov/api/v2/studies"
UA = "BioCatalystFeed/0.4 (+https://biocat.ai; contact@biocat.ai)"
DISCLAIMER = (
    "Annotation and registry data only. Not medical, legal, or investment advice. "
    "No efficacy, comparative, or approval-likelihood claims."
)
ACTIVE_STATUSES = (
    "NOT_YET_RECRUITING",
    "RECRUITING",
    "ENROLLING_BY_INVITATION",
    "ACTIVE_NOT_RECRUITING",
)
STAGE_RANK = {
    "APPROVAL": 80,
    "PHASE_4": 70,
    "PHASE4": 70,
    "PHASE_3": 60,
    "PHASE3": 60,
    "PHASE_2_3": 50,
    "PHASE2_3": 50,
    "PHASE_2": 40,
    "PHASE2": 40,
    "PHASE_1_2": 30,
    "PHASE1_2": 30,
    "PHASE_1": 20,
    "PHASE1": 20,
    "EARLY_PHASE_1": 10,
    "EARLY_PHASE1": 10,
    "IND": 5,
    "PRECLINICAL": 1,
    "UNKNOWN": 0,
    "WITHDRAWAL": 0,
}
GENERIC_SYNONYMS = {
    "glp-1 ra", "glp-1 ras", "glp-1ra", "glp1 ra", "glp1ra", "drug", "tablet", "injection",
}
CHEMBL_ID = re.compile(r"^CHEMBL\d+$", re.I)
ENSG_ID = re.compile(r"^ENSG\d{11}$", re.I)
RXCUI = re.compile(r"^\d{2,8}$")
NCT_ID = re.compile(r"NCT\d{8}", re.I)

DRUG_QUERY = """
query DrugProgram($id: String!) {
  drug(chemblId: $id) {
    id name drugType maximumClinicalStage
    synonyms { label }
    tradeNames { label }
    mechanismsOfAction {
      rows { mechanismOfAction actionType targetName targets { id approvedSymbol approvedName } }
    }
    indications { count rows { maxClinicalStage disease { id name } } }
  }
}
"""
SEARCH_QUERY = """
query SearchEntities($q: String!, $entities: [String!]) {
  search(queryString: $q, entityNames: $entities, page: {index: 0, size: 8}) {
    hits { id name entity score }
  }
}
"""
TARGET_QUERY = """
query TargetPrograms($id: String!) {
  target(ensemblId: $id) {
    id approvedSymbol approvedName
    drugAndClinicalCandidates {
      count
      rows {
        maxClinicalStage
        drug {
          id name drugType maximumClinicalStage
          mechanismsOfAction { rows { mechanismOfAction actionType targetName } }
        }
        diseases { disease { id name } }
      }
    }
  }
}
"""


class ProgramError(ValueError):
    """User-facing lookup error (bad query, no match, or upstream failure)."""


def _clamp(n, hi: int, lo: int = 1, default: int | None = None) -> int:
    try:
        v = int(n)
    except (TypeError, ValueError):
        v = default if default is not None else lo
    return max(lo, min(v, hi))


def _norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def _clean_query(q: str | None, what: str = "query") -> str:
    s = " ".join(str(q or "").split())
    if len(s) < 2:
        raise ProgramError(f"{what} must be at least 2 characters")
    if len(s) > 80:
        raise ProgramError(f"{what} must be 80 characters or fewer")
    return s


def stage_rank(stage: str | None) -> int:
    if not stage:
        return 0
    key = str(stage).strip().upper().replace(" ", "_").replace("-", "_")
    if key in STAGE_RANK:
        return STAGE_RANK[key]
    m = re.search(r"([1-4])", key)
    return int(m.group(1)) * 20 if m else 0


def parse_min_phase(min_phase: str | int | None) -> int:
    if min_phase is None or min_phase == "":
        return 0
    if isinstance(min_phase, (int, float)) or str(min_phase).strip().isdigit():
        n = int(min_phase)
        if n <= 0:
            return 0
        if n >= 4:
            return STAGE_RANK["APPROVAL"] if n > 4 else STAGE_RANK["PHASE_4"]
        return n * 20
    key = str(min_phase).strip().upper().replace(" ", "_").replace("-", "_")
    aliases = {
        "APPROVED": "APPROVAL", "APPROVAL": "APPROVAL", "PHASE4": "PHASE_4", "PHASE_4": "PHASE_4",
        "PHASE3": "PHASE_3", "PHASE_3": "PHASE_3", "PHASE2": "PHASE_2", "PHASE_2": "PHASE_2",
        "PHASE1": "PHASE_1", "PHASE_1": "PHASE_1", "EARLY_PHASE1": "EARLY_PHASE_1",
        "EARLY_PHASE_1": "EARLY_PHASE_1",
    }
    mapped = aliases.get(key, key)
    if mapped not in STAGE_RANK:
        raise ProgramError("min_phase must be a clinical stage such as PHASE2, PHASE3, PHASE4, or APPROVAL")
    return STAGE_RANK[mapped]


def _uniq(items, limit: int | None = None) -> list:
    out, seen = [], set()
    for x in items or []:
        if x is None:
            continue
        s = str(x).strip()
        if not s:
            continue
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(s)
        if limit and len(out) >= limit:
            break
    return out


def _labels(rows) -> list[str]:
    out = []
    for r in rows or []:
        lab = r.get("label") if isinstance(r, dict) else r
        if not lab:
            continue
        if str(lab).strip().lower() in GENERIC_SYNONYMS:
            continue
        if len(str(lab).strip()) < 3:
            continue
        out.append(str(lab).strip())
    return _uniq(out, 30)


class ProgramClient:
    """Small HTTP facade so tests can inject fixtures without network calls."""

    def __init__(self, http: Throttled | None = None):
        self.http = http or Throttled(min_interval=0.15, user_agent=UA)

    def get_json(self, url: str) -> Any:
        try:
            return self.http.get_json(url, timeout=20)
        except Exception as e:
            raise ProgramError(_upstream_msg(url, e)) from e

    def post_json(self, url: str, payload: dict) -> Any:
        try:
            return self.http.post_json(url, payload)
        except Exception as e:
            raise ProgramError(_upstream_msg(url, e)) from e

    def graphql(self, query: str, variables: dict | None = None) -> dict:
        data = self.post_json(OT_GQL, {"query": query, "variables": variables or {}})
        if not isinstance(data, dict):
            raise ProgramError("Open Targets returned a non-JSON response")
        if data.get("errors") and not data.get("data"):
            msg = "; ".join(str(e.get("message") or e) for e in data["errors"][:3])
            raise ProgramError(f"Open Targets GraphQL error: {msg}")
        return data.get("data") or {}


def _upstream_msg(url: str, err: Exception) -> str:
    host = "upstream"
    try:
        host = url.split("/")[2]
    except Exception:
        pass
    name = type(err).__name__
    if "Timeout" in name or "timed out" in str(err).lower():
        return f"{host} timed out; try again later"
    status = getattr(getattr(err, "response", None), "status_code", None)
    if status == 429:
        return f"{host} rate-limited the request; try again later"
    if status:
        return f"{host} HTTP {status}"
    return f"{host} unavailable ({name})"


def _client(client: ProgramClient | None) -> ProgramClient:
    return client or ProgramClient()


def rxnorm_resolve(client: ProgramClient, query: str) -> dict:
    """Resolve a name, brand, or RxCUI to an ingredient RxCUI and related names. Empty dict if unknown."""
    out: dict[str, Any] = {"rxcui": None, "ingredient": None, "ingredient_rxcui": None, "names": []}
    rxcui = None
    if RXCUI.match(query):
        rxcui = query
    else:
        d = client.get_json(f"{RXNAV}/rxcui.json?name={quote(query)}")
        ids = ((d or {}).get("idGroup") or {}).get("rxnormId") or []
        if ids:
            rxcui = str(ids[0])
        else:
            approx = client.get_json(f"{RXNAV}/approximateTerm.json?term={quote(query)}&maxEntries=5")
            for c in ((approx or {}).get("approximateGroup") or {}).get("candidate") or []:
                nm = c.get("name") or ""
                if nm and _norm(nm) == _norm(query) and c.get("rxcui"):
                    rxcui = str(c["rxcui"])
                    break
    if not rxcui:
        return out
    props = client.get_json(f"{RXNAV}/rxcui/{quote(rxcui)}/properties.json")
    pname = ((props or {}).get("properties") or {}).get("name")
    tty = ((props or {}).get("properties") or {}).get("tty")
    related = client.get_json(f"{RXNAV}/rxcui/{quote(rxcui)}/related.json?tty=IN+BN")
    ingredient = ingredient_rxcui = None
    brands = []
    for g in ((related or {}).get("relatedGroup") or {}).get("conceptGroup") or []:
        for p in g.get("conceptProperties") or []:
            if g.get("tty") == "IN" and p.get("name"):
                ingredient, ingredient_rxcui = p["name"], str(p.get("rxcui") or "")
            if g.get("tty") == "BN" and p.get("name"):
                brands.append(p["name"])
    if tty == "IN" and pname:
        ingredient, ingredient_rxcui = pname, rxcui
    out.update({
        "rxcui": ingredient_rxcui or rxcui,
        "ingredient": ingredient or (pname if tty == "IN" else None),
        "ingredient_rxcui": ingredient_rxcui or (rxcui if tty == "IN" else None),
        "names": _uniq([pname, ingredient, *brands], 20),
        "tty": tty,
    })
    return out


def nci_resolve(client: ProgramClient, query: str) -> dict:
    """Resolve a name or code in NCI Thesaurus. Used for synonyms and fallback naming only."""
    out: dict[str, Any] = {"code": None, "name": None, "synonyms": []}
    d = client.get_json(f"{NCI}/concept/ncit/search?term={quote(query)}&pageSize=5")
    concepts = (d or {}).get("concepts") or []
    hit = None
    qn = _norm(query)
    for c in concepts:
        if _norm(c.get("name")) == qn:
            hit = c
            break
    if hit is None and concepts:
        hit = concepts[0]
    if not hit or not hit.get("code"):
        return out
    detail = client.get_json(f"{NCI}/concept/ncit/{quote(hit['code'])}?include=summary")
    syns = []
    for s in (detail or {}).get("synonyms") or []:
        if s.get("name"):
            syns.append(s["name"])
    names = _uniq([(detail or {}).get("name") or hit.get("name"), *syns], 30)
    if not any(_norm(n) == qn or qn in _norm(n) or _norm(n) in qn for n in names if n):
        return out
    out.update({"code": hit["code"], "name": (detail or {}).get("name") or hit.get("name"), "synonyms": _uniq(syns, 25)})
    return out


def ot_search(client: ProgramClient, query: str, entity: str) -> list[dict]:
    data = client.graphql(SEARCH_QUERY, {"q": query, "entities": [entity]})
    return list(((data.get("search") or {}).get("hits") or []))


def pick_hit(hits: list[dict], *needles: str) -> dict | None:
    if not hits:
        return None
    norms = [_norm(n) for n in needles if n]
    for h in hits:
        hn = _norm(h.get("name"))
        if hn and hn in norms:
            return h
    for h in hits:
        hn = _norm(h.get("name"))
        if hn and any(n and (n == hn or n in hn or hn in n) for n in norms):
            return h
    return hits[0]


def _moa_rows(drug: dict) -> list[dict]:
    rows = []
    for r in ((drug.get("mechanismsOfAction") or {}).get("rows") or []):
        targets = []
        for t in r.get("targets") or []:
            targets.append({
                "ensembl_id": t.get("id"),
                "symbol": t.get("approvedSymbol"),
                "name": t.get("approvedName"),
            })
        rows.append({
            "mechanism": r.get("mechanismOfAction"),
            "action_type": r.get("actionType"),
            "target_name": r.get("targetName"),
            "targets": targets,
        })
    return rows


def _lead_indications(drug: dict, limit: int) -> list[dict]:
    rows = []
    for r in ((drug.get("indications") or {}).get("rows") or []):
        dis = r.get("disease") or {}
        if not dis.get("name"):
            continue
        rows.append({
            "name": dis.get("name"),
            "id": dis.get("id"),
            "max_clinical_stage": r.get("maxClinicalStage"),
        })
    rows.sort(key=lambda x: (-stage_rank(x.get("max_clinical_stage")), x.get("name") or ""))
    # keep unique disease names, highest stage first
    seen, out = set(), []
    for r in rows:
        k = (r.get("name") or "").lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
        if len(out) >= limit:
            break
    return out


def ctgov_trials(client: ProgramClient, intervention: str, max_trials: int, active_only: bool = True) -> dict:
    params = {
        "format": "json",
        "pageSize": str(max_trials),
        "countTotal": "true",
        "query.intr": intervention,
        "fields": "NCTId,BriefTitle,OverallStatus,Phase,LeadSponsorName,Condition,InterventionName,StartDate,PrimaryCompletionDate",
        "sort": "LastUpdatePostDate:desc",
    }
    if active_only:
        params["filter.overallStatus"] = ",".join(ACTIVE_STATUSES)
    url = f"{CTGOV}?{urlencode(params)}"
    d = client.get_json(url) or {}
    trials = []
    sponsors = []
    for s in d.get("studies") or []:
        p = s.get("protocolSection") or {}
        ident = p.get("identificationModule") or {}
        st = p.get("statusModule") or {}
        design = p.get("designModule") or {}
        spons = ((p.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name")
        nct = ident.get("nctId")
        if not nct:
            continue
        if spons:
            sponsors.append(spons)
        trials.append({
            "nct_id": nct,
            "title": ident.get("briefTitle"),
            "status": st.get("overallStatus"),
            "phases": design.get("phases") or [],
            "sponsor": spons,
            "conditions": (p.get("conditionsModule") or {}).get("conditions") or [],
            "url": f"https://clinicaltrials.gov/study/{nct}",
            "source_url": f"https://clinicaltrials.gov/api/v2/studies/{nct}",
        })
    return {
        "trials": trials,
        "active_trial_count": d.get("totalCount") if d.get("totalCount") is not None else len(trials),
        "sponsors": _uniq(sponsors, 12),
        "nct_ids": [t["nct_id"] for t in trials],
        "query_url": url,
    }


def drug_program_lookup(query: str, max_trials: int = 10, max_indications: int = 8,
                        client: ProgramClient | None = None) -> dict:
    """Resolve a drug name, brand, code, synonym, RxCUI, or Open Targets ID to one program record."""
    q = _clean_query(query)
    max_trials = _clamp(max_trials, 25, 1, 10)
    max_indications = _clamp(max_indications, 20, 1, 8)
    c = _client(client)
    resolved_via = []
    rx = {"rxcui": None, "ingredient": None, "names": []}
    nci = {"code": None, "name": None, "synonyms": []}
    ot_id = q.upper() if CHEMBL_ID.match(q) else None

    if not ot_id:
        try:
            rx = rxnorm_resolve(c, q)
            if rx.get("ingredient") or rx.get("rxcui"):
                resolved_via.append("rxnorm")
        except ProgramError:
            rx = {"rxcui": None, "ingredient": None, "names": []}
        try:
            nci = nci_resolve(c, q)
            if nci.get("code"):
                resolved_via.append("nci_thesaurus")
        except ProgramError:
            nci = {"code": None, "name": None, "synonyms": []}

        search_terms = _uniq([rx.get("ingredient"), nci.get("name"), q, *(rx.get("names") or [])], 5)
        hit = None
        for term in search_terms:
            hits = ot_search(c, term, "drug")
            hit = pick_hit(hits, term, rx.get("ingredient") or "", nci.get("name") or "", q)
            if hit:
                ot_id = hit["id"]
                resolved_via.append("open_targets_search")
                break
        if not ot_id:
            raise ProgramError(f"no Open Targets drug program matched {q!r}")

    data = c.graphql(DRUG_QUERY, {"id": ot_id})
    drug = data.get("drug")
    if not drug:
        raise ProgramError(f"Open Targets has no drug record for {ot_id}")
    resolved_via.append("open_targets_drug")

    synonyms = _labels(drug.get("synonyms"))
    trade = _labels(drug.get("tradeNames"))
    extra_syn = _uniq([*(rx.get("names") or []), *(nci.get("synonyms") or [])], 20)
    synonyms = _uniq([*synonyms, *extra_syn], 30)
    canon = drug.get("name") or q
    intervention = rx.get("ingredient") or canon

    trials_info = {"trials": [], "active_trial_count": 0, "sponsors": [], "nct_ids": [], "query_url": None}
    trials_error = None
    try:
        trials_info = ctgov_trials(c, intervention, max_trials, active_only=True)
        resolved_via.append("clinicaltrials_gov")
    except ProgramError as e:
        trials_error = str(e)

    targets = []
    for row in _moa_rows(drug):
        for t in row["targets"]:
            if t.get("ensembl_id") or t.get("symbol"):
                targets.append(t)
    # unique targets
    uniq_t, seen = [], set()
    for t in targets:
        k = t.get("ensembl_id") or t.get("symbol")
        if k in seen:
            continue
        seen.add(k)
        uniq_t.append(t)

    rec = {
        "key": f"drug:{drug.get('id')}",
        "query": q,
        "canonical_name": canon,
        "synonyms": synonyms,
        "trade_names": trade,
        "modality": drug.get("drugType"),
        "drug_type": drug.get("drugType"),
        "max_clinical_stage": drug.get("maximumClinicalStage"),
        "targets": uniq_t,
        "mechanisms_of_action": _moa_rows(drug),
        "lead_indications": _lead_indications(drug, max_indications),
        "indication_count": ((drug.get("indications") or {}).get("count")),
        "sponsors": trials_info["sponsors"],
        "active_trial_count": trials_info["active_trial_count"],
        "trials": trials_info["trials"],
        "identifiers": {
            "open_targets_id": drug.get("id"),
            "rxcui": rx.get("rxcui") or rx.get("ingredient_rxcui"),
            "nci_thesaurus_code": nci.get("code"),
            "nct_ids": trials_info["nct_ids"],
        },
        "resolved_via": _uniq(resolved_via),
        "url": OT_DRUG + str(drug.get("id")),
        "source_url": OT_DRUG + str(drug.get("id")),
        "sources": [
            "Open Targets Platform GraphQL (CC0 1.0)",
            "RxNorm / RxNav (NLM, public domain)",
            "NCI Thesaurus EVS REST (public domain)",
            "ClinicalTrials.gov API v2 (NLM, public domain)",
        ],
        "disclaimer": DISCLAIMER,
    }
    if trials_error:
        rec["trials_error"] = trials_error
    for t in rec["trials"]:
        stamp(t, t.get("source_url") or t.get("url"))
    return stamp(rec, rec["source_url"])


def _program_diseases(row: dict, limit: int = 8) -> list[dict]:
    out, seen = [], set()
    for d in row.get("diseases") or []:
        dis = d.get("disease") or {}
        name = dis.get("name")
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({"name": name, "id": dis.get("id")})
        if len(out) >= limit:
            break
    return out


def programs_by_target(target: str, min_phase: str | int | None = None, modality: str | None = None,
                       limit: int = 15, max_trials: int = 3, client: ProgramClient | None = None) -> dict:
    """List known drug programs for a gene symbol, target name, or Ensembl gene ID."""
    q = _clean_query(target, "target")
    limit = _clamp(limit, 25, 1, 15)
    max_trials = _clamp(max_trials, 5, 0, 3)
    min_rank = parse_min_phase(min_phase)
    modality_f = (modality or "").strip().lower() or None
    c = _client(client)

    ensembl = q.upper() if ENSG_ID.match(q) else None
    if not ensembl:
        hits = ot_search(c, q, "target")
        hit = pick_hit(hits, q)
        if not hit:
            raise ProgramError(f"no Open Targets target matched {q!r}")
        ensembl = hit["id"]

    data = c.graphql(TARGET_QUERY, {"id": ensembl})
    tgt = data.get("target")
    if not tgt:
        raise ProgramError(f"Open Targets has no target record for {ensembl}")

    rows = []
    for row in ((tgt.get("drugAndClinicalCandidates") or {}).get("rows") or []):
        drug = row.get("drug") or {}
        if not drug.get("id"):
            continue
        stage = row.get("maxClinicalStage") or drug.get("maximumClinicalStage")
        if stage_rank(stage) < min_rank:
            continue
        dtype = drug.get("drugType") or ""
        if modality_f and modality_f not in dtype.lower():
            continue
        moa = []
        for m in ((drug.get("mechanismsOfAction") or {}).get("rows") or []):
            moa.append({
                "mechanism": m.get("mechanismOfAction"),
                "action_type": m.get("actionType"),
                "target_name": m.get("targetName"),
            })
        rows.append({
            "key": f"program:{tgt.get('id')}:{drug.get('id')}",
            "canonical_name": drug.get("name"),
            "open_targets_id": drug.get("id"),
            "modality": dtype or None,
            "drug_type": dtype or None,
            "max_clinical_stage": stage,
            "drug_max_clinical_stage": drug.get("maximumClinicalStage"),
            "mechanisms_of_action": moa,
            "indications": _program_diseases(row),
            "target_symbol": tgt.get("approvedSymbol"),
            "ensembl_id": tgt.get("id"),
            "url": OT_DRUG + str(drug.get("id")),
            "source_url": OT_DRUG + str(drug.get("id")),
            "sponsors": [],
            "trial_summary": {"active_trial_count": None, "key_ncts": [], "trials": []},
            "disclaimer": DISCLAIMER,
        })

    rows.sort(key=lambda r: (-stage_rank(r.get("max_clinical_stage")), r.get("canonical_name") or ""))
    rows = rows[:limit]

    if max_trials:
        for rec in rows:
            name = rec.get("canonical_name")
            if not name:
                continue
            try:
                info = ctgov_trials(c, name, max_trials, active_only=True)
            except ProgramError as e:
                rec["trials_error"] = str(e)
                continue
            rec["sponsors"] = info["sponsors"]
            rec["trial_summary"] = {
                "active_trial_count": info["active_trial_count"],
                "key_ncts": info["nct_ids"],
                "trials": info["trials"],
            }
            for t in rec["trial_summary"]["trials"]:
                stamp(t, t.get("source_url") or t.get("url"))
    for rec in rows:
        stamp(rec, rec["source_url"])

    out = {
        "key": f"target:{tgt.get('id')}",
        "query": q,
        "ensembl_id": tgt.get("id"),
        "target_symbol": tgt.get("approvedSymbol"),
        "target_name": tgt.get("approvedName"),
        "candidate_count": ((tgt.get("drugAndClinicalCandidates") or {}).get("count")),
        "returned": len(rows),
        "filters": {"min_phase": min_phase, "modality": modality, "limit": limit},
        "programs": rows,
        "url": OT_TARGET + str(tgt.get("id")),
        "source_url": OT_TARGET + str(tgt.get("id")),
        "sources": [
            "Open Targets Platform GraphQL (CC0 1.0)",
            "ClinicalTrials.gov API v2 (NLM, public domain)",
        ],
        "disclaimer": DISCLAIMER,
    }
    return stamp(out, out["source_url"])
