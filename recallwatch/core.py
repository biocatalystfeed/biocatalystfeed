"""FDA drug recalls from openFDA drug enforcement reports (https://api.fda.gov/drug/enforcement.json), newest first.

Source: U.S. Food and Drug Administration, Recall Enterprise System, via openFDA. Documented public JSON API, no key
required (an optional OPENFDA_API_KEY raises rate limits). openFDA data is public domain / CC0
(https://open.fda.gov/license/). FDA updates the endpoint weekly; a record appears once FDA has classified the recall
(Class I = reasonable probability of serious harm or death, II = temporary or reversible harm, III = unlikely to cause
harm) or, rarely, as "Not Yet Classified" with recall number "N/A".

One record per recalled product (an FDA recall event can cover several products). The key is the event id plus the
product description and lot codes, so a record keeps its key when FDA later assigns a recall number or changes its status.
The recalling firm's street address and postal code are not copied into BCF records. openFDA's own disclaimer applies:
do not rely on openFDA to make decisions about medical care; results are unvalidated.
"""
from __future__ import annotations
import hashlib, re
from datetime import date, timedelta
from biowatch import filters
from biowatch.store import ItemStore
from fdawatch.client import OpenFDAClient, date_range, quote

PATH = "/drug/enforcement.json"
SOURCE = "U.S. Food and Drug Administration, openFDA drug enforcement reports (open.fda.gov); public domain"
CAVEAT = ("A recall is a firm's removal or correction of product, classified by FDA; it is not a finding about every lot "
          "or about the drug's safety in general. openFDA results are unvalidated; check FDA before relying on them.")
URL = "https://api.fda.gov/drug/enforcement.json?search=recall_number:%22{n}%22"
EVENT_URL = "https://api.fda.gov/drug/enforcement.json?search=event_id:%22{e}%22"
CLASSES = ("Class I", "Class II", "Class III", "Not Yet Classified")
STATUSES = ("Ongoing", "Completed", "Terminated")
DATE_BY = {"report": "report_date", "initiated": "recall_initiation_date", "classified": "center_classification_date"}
TRACKED = ("classification", "status", "recall_number", "termination_date", "classified_date")
RX = "HUMAN PRESCRIPTION DRUG"


def iso(d: str | None) -> str | None:
    """openFDA enforcement dates are YYYYMMDD."""
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", (d or "").strip())
    return f"{m[1]}-{m[2]}-{m[3]}" if m else None


def _L(x): return [x] if isinstance(x, str) else list(x or [])


def _cls(c: str) -> str:
    c = (c or "").strip()
    for k in CLASSES:
        if c.lower() == k.lower(): return k
    m = re.fullmatch(r"(?i)(?:class\s*)?(i{1,3}|[123])", c)
    if m: return "Class " + {"1": "I", "2": "II", "3": "III"}.get(m[1], m[1].upper())
    raise ValueError(f"classification must be among {', '.join(CLASSES)} (or 1 / 2 / 3)")


def _short(s: str | None, n: int = 300) -> str | None:
    s = re.sub(r"\s+", " ", s or "").strip()
    return (s[:n].rsplit(" ", 1)[0] + " ...") if len(s) > n else (s or None)


def _app(a: str) -> str:
    m = re.fullmatch(r"\s*(?:NDA|ANDA|BLA|BL)?\s*0*(\d{4,6})\s*", a or "", re.I)
    if not m: raise ValueError("application must look like 'NDA 021402', 'ANDA 202882', 'BLA 761308' or '021402'")
    return m[1].zfill(6)


def normalize(r: dict) -> dict:
    o = r.get("openfda") or {}
    num = (r.get("recall_number") or "").strip()
    num = None if num.upper() in ("", "N/A") else num
    desc = re.sub(r"\s+", " ", r.get("product_description") or "").strip()
    ident = desc + "|" + re.sub(r"\s+", " ", r.get("code_info") or "").strip()
    key = f"recall:{r.get('event_id') or num}:{hashlib.sha1(ident.encode()).hexdigest()[:10]}"
    brand, generic = o.get("brand_name") or [], o.get("generic_name") or []
    drug = (brand[0] if brand else generic[0] if generic else None)
    rec = {"key": key, "recall_number": num, "event_id": r.get("event_id"), "classification": r.get("classification"),
           "status": r.get("status"), "recalling_firm": (r.get("recalling_firm") or "").strip() or None,
           "manufacturers": o.get("manufacturer_name") or [], "brand_names": brand, "generic_names": generic,
           "applications": o.get("application_number") or [], "product_type": (o.get("product_type") or [None])[0],
           "route": o.get("route") or [], "product": _short(desc), "reason": _short(r.get("reason_for_recall"), 400),
           "voluntary_mandated": r.get("voluntary_mandated"), "distribution": _short(r.get("distribution_pattern"), 160),
           "quantity": _short(r.get("product_quantity"), 120), "country": r.get("country"),
           "initiated_date": iso(r.get("recall_initiation_date")), "classified_date": iso(r.get("center_classification_date")),
           "report_date": iso(r.get("report_date")), "termination_date": iso(r.get("termination_date")),
           "url": URL.format(n=num) if num else EVENT_URL.format(e=r.get("event_id")), "source": SOURCE}
    rec["date"] = rec["report_date"]
    name = drug or (desc.split(",")[0][:60] if desc else "product")
    rec["title"] = " ".join(x for x in (f"{rec['classification'] or 'Unclassified'} recall", rec["report_date"],
                                         rec["recalling_firm"], f"({name})") if x)
    return rec


def build_search(since=None, until=None, date_by="report", firm=None, drug=None, application=None,
                 classification=None, status=None, rx_only=False) -> str:
    if date_by not in DATE_BY: raise ValueError(f"date_by must be one of {', '.join(DATE_BY)}")
    parts = [f"{DATE_BY[date_by]}:{date_range(since, until)}"]
    q = lambda v: quote(v).replace(" ", "+")
    if firm:
        parts.append("(" + "+".join(f"recalling_firm:{q(f)}+openfda.manufacturer_name:{q(f)}" for f in _L(firm)) + ")")
    if drug:
        parts.append("(" + "+".join(f"openfda.brand_name:{q(d)}+openfda.generic_name:{q(d)}+openfda.substance_name:{q(d)}"
                                    f"+product_description:{q(d)}" for d in _L(drug)) + ")")
    if application:
        parts.append("(" + "+".join(f"openfda.application_number:*{_app(a)}" for a in _L(application)) + ")")
    if classification:
        parts.append("(" + "+".join(f"classification:{q(_cls(c))}" for c in _L(classification)) + ")")
    if status:
        ss = [s.capitalize() for s in _L(status)]
        bad = [s for s in ss if s not in STATUSES]
        if bad: raise ValueError(f"status must be among {', '.join(STATUSES)}")
        parts.append("(" + "+".join(f"status:{q(s)}" for s in ss) + ")")
    if rx_only: parts.append(f"openfda.product_type:{q(RX)}")
    return "+AND+".join(parts)


def search(client: OpenFDAClient, firm=None, drug=None, application=None, classification=None, status=None,
           keyword: str | None = None, since: str | None = None, until: str | None = None, recent_days: int | None = None,
           date_by: str = "report", rx_only: bool = False, exclude=None, max_records: int = 50, scan: int = 1000,
           today_: str | None = None) -> list[dict]:
    """Drug recalls newest first by the date chosen in date_by (report = FDA enforcement report week, default;
    initiated; classified). firm / drug / application / classification / status / rx_only / dates are filtered by
    openFDA; keyword (any word in product, reason, firm) is filtered locally over up to `scan` records."""
    if recent_days is not None:
        lo = (date.fromisoformat(today_ or date.today().isoformat()) - timedelta(days=int(recent_days))).isoformat()
        since = max(since, lo) if since else lo
    s = build_search(since, until, date_by, firm, drug, application, classification, status, rx_only)
    local = bool(keyword or exclude)
    raw = client.query(PATH, s, max_records=max(scan, max_records) if local else max_records,
                       sort=f"{DATE_BY[date_by]}:desc")
    out = []
    for r in raw:
        n = normalize(r)
        if keyword and not filters._hit(" ".join(str(x or "") for x in (n["product"], n["reason"], n["recalling_firm"],
                                                                      " ".join(n["brand_names"] + n["generic_names"]))).lower(), keyword):
            continue
        out.append(n)
    out = filters.exclude(out, exclude, fields=("title", "product", "reason"))
    return out[:max_records]


def store(path: str) -> ItemStore:
    return ItemStore(path, "recall", TRACKED, new_kind="new_recall")


def run_watch(client: OpenFDAClient, st: ItemStore, watch: str, **kw) -> dict:
    """Snapshot matching recalls (default: reported in the last 365 days, up to 2,000) and diff vs the previous run:
    new recalls, classification changes, status Ongoing -> Completed / Terminated, newly assigned recall numbers."""
    kw.setdefault("max_records", 2000)
    if not any(kw.get(k) for k in ("since", "until", "recent_days")): kw["recent_days"] = 365
    rows = search(client, **kw)
    info = st.ingest(watch, rows, query={k: v for k, v in kw.items() if k != "today_"})
    info["changes_detail"] = st.changes(watch=watch, run_id=info["run_id"])
    return info
