"""FDA device Premarket Approvals (PMAs) from openFDA (https://api.fda.gov/device/pma.json), newest first.

Source: U.S. Food and Drug Administration, CDRH Premarket Approval (PMA) database, via openFDA. Documented public JSON
API, no key required (an optional OPENFDA_API_KEY raises rate limits). openFDA data is public domain / CC0
(https://open.fda.gov/license/). FDA updates the endpoint weekly.

Covers Class III medical devices, companion diagnostics (CDx for oncology / precision medicine), drug-device combinations
and implantable therapeutics. By default (major_only=True), returns original PMAs (new device / CDx approvals) and
Panel-Track supplements (major label expansions / new clinical indications), skipping high-volume routine manufacturing
changes (30-Day Notices, Real-Time supplements) unless include_all_supplements=True or supplement_type is set.

The applicant's street address and postal code are not copied into BCF records. openFDA's own disclaimer applies: do not
rely on openFDA to make decisions regarding medical care; results are unvalidated.
"""
from __future__ import annotations
import re
from datetime import date, timedelta
from biowatch import filters
from biowatch.store import ItemStore
from fdawatch.client import OpenFDAClient, date_range, quote

PATH = "/device/pma.json"
SOURCE = "U.S. Food and Drug Administration, CDRH PMA database via openFDA (open.fda.gov); public domain"
CAVEAT = ("A PMA approval covers the specific Class III device or companion diagnostic and indication in the FDA "
          "approval order. openFDA results are unvalidated; check FDA before relying on them.")
PMA_URL = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpma/pma.cfm?id={id}"
DATE_BY = {"decision": "decision_date", "received": "date_received"}
DECISION_CODES = ("APPR", "DENY", "WTDR", "APWD", "OK30", "NO30", "LETR", "WD30")
TRACKED = ("decision_code", "decision_date", "supplement_type", "expedited_review", "trade_name")


def _iso(d: str | None) -> str | None:
    s = (d or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s): return s
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
    return f"{m[1]}-{m[2]}-{m[3]}" if m else None


def _L(x): return [x] if isinstance(x, str) else list(x or [])


def _short(s: str | None, n: int = 500) -> str | None:
    s = re.sub(r"\s+", " ", s or "").strip()
    return (s[:n].rsplit(" ", 1)[0] + " ...") if len(s) > n else (s or None)


def _pma_id(p: str) -> str:
    s = re.sub(r"\s+", "", p or "").upper()
    if not re.fullmatch(r"[PH]\d{6}(?:S\d{3})?", s):
        raise ValueError("pma_number must look like 'P260014', 'P190032S031', or 'H200001'")
    return s


def normalize(r: dict) -> dict:
    pma = (r.get("pma_number") or "").strip().upper()
    supp = (r.get("supplement_number") or "").strip().upper()
    full_id = f"{pma}{supp}"
    is_orig = not supp
    applicant = (r.get("applicant") or "").strip() or None
    trade = (r.get("trade_name") or "").strip() or None
    generic = (r.get("generic_name") or "").strip() or None
    supp_type = (r.get("supplement_type") or "").strip() or None
    dec_code = (r.get("decision_code") or "").strip().upper() or None
    dec_date = _iso(r.get("decision_date"))
    rec_date = _iso(r.get("date_received"))
    expedited = (r.get("expedited_review_flag") or "").strip().upper() == "Y"
    rec = {
        "key": f"pma:{full_id}",
        "pma_number": pma,
        "supplement_number": supp or None,
        "is_original": is_orig,
        "applicant": applicant,
        "trade_name": trade,
        "generic_name": generic,
        "product_code": (r.get("product_code") or "").strip() or None,
        "advisory_committee": (r.get("advisory_committee") or "").strip() or None,
        "advisory_committee_description": (r.get("advisory_committee_description") or "").strip() or None,
        "supplement_type": supp_type,
        "supplement_reason": _short(r.get("supplement_reason"), 240),
        "expedited_review": expedited,
        "date_received": rec_date,
        "decision_date": dec_date,
        "date": dec_date,
        "decision_code": dec_code,
        "ao_statement": _short(r.get("ao_statement"), 500),
        "url": PMA_URL.format(id=full_id),
        "source": SOURCE,
    }
    kind = "Original PMA" if is_orig else (f"PMA {supp_type}" if supp_type else "PMA supplement")
    name = trade or generic or full_id
    rec["title"] = " ".join(x for x in (kind, full_id, dec_code, dec_date, applicant, f"({name})") if x)
    return rec


def build_search(since=None, until=None, date_by="decision", applicant=None, device=None, pma_number=None,
                 committee=None, decision_code=None, supplement_type=None, originals_only=False,
                 major_only=True, expedited_only=False) -> str:
    if date_by not in DATE_BY:
        raise ValueError(f"date_by must be one of {', '.join(DATE_BY)}")
    parts = [f"{DATE_BY[date_by]}:{date_range(since, until)}"]
    q = lambda v: quote(v).replace(" ", "+")
    if applicant:
        parts.append("(" + "+".join(f"applicant:{q(a)}" for a in _L(applicant)) + ")")
    if device:
        parts.append("(" + "+".join(f"trade_name:{q(d)}+generic_name:{q(d)}+ao_statement:{q(d)}" for d in _L(device)) + ")")
    if pma_number:
        pma_terms = []
        for raw in _L(pma_number):
            pid = _pma_id(raw)
            m = re.fullmatch(r"([PH]\d{6})(S\d{3})?", pid)
            assert m
            pma_terms.append(f"(pma_number:{m[1]}+AND+supplement_number:{m[2]})" if m[2] else f"pma_number:{m[1]}")
        parts.append("(" + "+".join(pma_terms) + ")")
    if committee:
        parts.append("(" + "+".join(f"advisory_committee:{q(c.upper())}+advisory_committee_description:{q(c)}"
                                    for c in _L(committee)) + ")")
    if decision_code:
        codes = [c.strip().upper() for c in _L(decision_code)]
        parts.append("(" + "+".join(f"decision_code:{q(c)}" for c in codes) + ")")
    if supplement_type:
        parts.append("(" + "+".join(f"supplement_type.exact:{q(s)}" for s in _L(supplement_type)) + ")")
    elif originals_only:
        parts.append('supplement_number:""')
    elif major_only:
        parts.append('(supplement_number:""+supplement_type.exact:"Panel+Track")')
    if expedited_only:
        parts.append("expedited_review_flag:Y")
    return "+AND+".join(parts)


def search(client: OpenFDAClient, applicant=None, device=None, pma_number=None, committee=None, decision_code=None,
           supplement_type=None, keyword: str | None = None, since: str | None = None, until: str | None = None,
           recent_days: int | None = None, date_by: str = "decision", originals_only: bool = False,
           include_all_supplements: bool = False, expedited_only: bool = False, exclude=None,
           max_records: int = 50, scan: int = 1000, today_: str | None = None) -> list[dict]:
    """FDA device PMAs newest first by decision_date (default) or date_received.

    By default returns original PMAs and Panel-Track supplements (major new indications / companion diagnostics); set
    include_all_supplements=True for all supplement tracks, or originals_only=True for original PMAs only.
    """
    if recent_days is not None:
        lo = (date.fromisoformat(today_ or date.today().isoformat()) - timedelta(days=int(recent_days))).isoformat()
        since = max(since, lo) if since else lo
    major_only = not include_all_supplements
    q = build_search(since, until, date_by, applicant, device, pma_number, committee, decision_code,
                     supplement_type, originals_only, major_only, expedited_only)
    need_post = bool(keyword or exclude)
    raw = client.query(PATH, q, max_records=max(max_records, scan) if need_post else max_records,
                       sort=f"{DATE_BY[date_by]}:desc")
    rows = [normalize(r) for r in raw]
    if keyword:
        kw = keyword.lower()
        rows = [r for r in rows if kw in " ".join(str(r.get(k) or "") for k in
                ("trade_name", "generic_name", "applicant", "advisory_committee_description",
                 "supplement_reason", "ao_statement", "pma_number")).lower()]
    rows = filters.exclude(rows, exclude, fields=("title", "trade_name", "generic_name", "applicant",
                                                  "ao_statement", "supplement_reason"))
    return rows[:max_records]


def store(path: str) -> ItemStore:
    return ItemStore(path, "pma", TRACKED, new_kind="new_pma")


def run_watch(client: OpenFDAClient, st: ItemStore, watch: str, **kw) -> dict:
    """Snapshot matching PMAs (default: original PMAs + Panel-Track supplements decided in the last 365 days) and diff
    vs the previous run: new PMAs, decision code/date changes, supplement-type or expedited-review changes."""
    kw.setdefault("max_records", 500)
    if not any(kw.get(k) for k in ("since", "until", "recent_days")): kw["recent_days"] = 365
    rows = search(client, **kw)
    info = st.ingest(watch, rows, query={k: v for k, v in kw.items() if k != "today_"})
    info["changes_detail"] = st.changes(watch=watch, run_id=info["run_id"])
    return info
