"""FDA Risk Evaluation and Mitigation Strategies (REMS@FDA), newest event first.

Source: U.S. Food and Drug Administration, CDER, "Approved Risk Evaluation and Mitigation Strategies (REMS)"
(https://www.accessdata.fda.gov/scripts/cder/rems/index.cfm?event=RemsData.page). That page lists CSV downloads of the
whole data set; four are read here (REMS list, released REMS, products, versions/modifications; ~2 MB together, about 3 s),
each cached locally for 24 h, with a descriptive User-Agent. No browser User-Agent, cookies or session handling.
U.S. government work, public domain (FDA website policies).

One record per REMS program. FDA publishes no sponsor field in these files; products carry the application number
(NDA / BLA / ANDA), so match on product name, active ingredient or application number. FDA itself warns that the
active/inactive flag in the historical file "is not accurate", so the state shown comes from the released-REMS list
(`released`), then FDA's inactive flag (`inactive`), otherwise `active`. A REMS release means FDA removed the program.
"""
from __future__ import annotations
import csv, io, os, re, time, urllib.error, urllib.request
from datetime import date, timedelta
from biowatch import filters
from biowatch.store import ItemStore

BASE = "https://www.accessdata.fda.gov/scripts/cder/rems/index.cfm?event="
FILES = {"all": "csvAllRems", "released": "csvReleasedReportRems", "products": "csvRemsProduct", "versions": "csvModification"}
PAGE = "https://www.accessdata.fda.gov/scripts/cder/rems/index.cfm?event=IndvRemsDetails.page&REMS={i}"
SOURCE = ("U.S. FDA, CDER, REMS@FDA (accessdata.fda.gov/scripts/cder/rems); U.S. government work, public domain")
UA = "BioCatalystFeed (https://github.com/biocatalystfeed/biocatalystfeed; contact@biocat.ai)"
CAVEAT = ("A REMS is a safety program, not an approval; FDA publishes no sponsor field and warns that its active/inactive "
          "flag in the historical file is inaccurate (state here prefers the released-REMS list). Check FDA before relying on it.")
NEEDS = {"all": ("REMSID", "Drug Name"), "released": ("REMSID", "Date REMS released"),
         "products": ("REMSID", "Application_Number", "Approval_Date"),
         "versions": ("REMSID", "Version_Date", "Released_Flag", "Current_Approved_Flag")}
ELEMENTS = {"Medication_Guide_Flag": "medication_guide", "Communication_Plan_Flag": "communication_plan",
            "Elements_to_Assure_Safe_Use_Flag": "etasu", "Implementation_System_Flag": "implementation_system",
            "Prescriber_Certification_Flag": "prescriber_certification", "Dispenser_Certification_Flag": "dispenser_certification",
            "Patient_Enrollment_Flag": "patient_enrollment", "Prescriber_Training_Flag": "prescriber_training"}
STATES = ("active", "inactive", "released")
DATE_BY = ("any", "approved", "modified", "released")
TRACKED = ("state", "released_date", "latest_version_date", "version_count", "elements", "shared_system", "product_count",
           "withdrawn_products", "name")


class RemsClient:
    """Downloads the four CSV files (cached 24 h); `tables()` returns {name: [row dicts]}."""

    def __init__(self, cache_dir: str | None = None, max_age_hours: float = 24, timeout: int = 120):
        self.dir = cache_dir or os.path.expanduser("~/.cache/biocatalystfeed")
        self.max_age, self.timeout = max_age_hours * 3600, timeout
        self._t = None

    def _get(self, url: str) -> bytes:
        for attempt in (0, 1):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=self.timeout) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if attempt or e.code not in (429, 500, 502, 503, 504): raise
                time.sleep(2)

    def fetch(self, name: str) -> bytes:
        path = os.path.join(self.dir, f"fda_rems_{name}.csv")
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < self.max_age:
            with open(path, "rb") as f: return f.read()
        data = self._get(BASE + FILES[name] + ".page")
        parse_csv(data, name)  # validates the header before caching
        os.makedirs(self.dir, exist_ok=True)
        with open(path + ".tmp", "wb") as f: f.write(data)
        os.replace(path + ".tmp", path)
        return data

    def tables(self) -> dict:
        if self._t is None: self._t = {n: parse_csv(self.fetch(n), n) for n in FILES}
        return self._t


def parse_csv(data: bytes, name: str) -> list[dict]:
    text = data.decode("utf-8-sig", "replace").lstrip()
    rd = csv.DictReader(io.StringIO(text))
    rd.fieldnames = [(h or "").strip() for h in (rd.fieldnames or [])]
    miss = [c for c in NEEDS[name] if c not in rd.fieldnames]
    if miss: raise RuntimeError(f"FDA REMS {name} file is missing column(s) {miss} (blocked or format changed?)")
    rows = [{k: (v or "").strip() for k, v in r.items() if k} for r in rd]
    return [r for r in rows if r.get("REMSID")]


def iso(d: str | None) -> str | None:
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*", d or "")
    return f"{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}" if m else None


def _app(n: str) -> str:
    return (n or "").strip().lstrip("`'").strip()


def _text(s: str, n: int = 400) -> str | None:
    s = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()
    return (s[:n].rstrip() + "...") if len(s) > n else (s or None)


def records(t: dict) -> list[dict]:
    prods, vers, rel = {}, {}, {}
    for r in t["products"]: prods.setdefault(r["REMSID"], []).append(r)
    for r in t["versions"]: vers.setdefault(r["REMSID"], []).append(r)
    for r in t["released"]: rel[r["REMSID"]] = r
    out = []
    for a in t["all"]:
        i = a["REMSID"]
        ps = [{"trade_name": p.get("Trade_Name") or None, "established_name": p.get("Established_Name") or None,
               "dosage_form": p.get("Dosage_Form") or None,
               "application": (f"{p.get('Application_Type')} {_app(p.get('Application_Number'))}").strip() or None,
               "approved": iso(p.get("Approval_Date")), "withdrawn": iso(p.get("Withdrawal_Date"))} for p in prods.get(i, [])]
        vs = sorted(vers.get(i, []), key=lambda v: (iso(v.get("Version_Date")) or "", v.get("VersionID") or ""))
        cur = next((v for v in reversed(vs) if v.get("Current_Approved_Flag") == "1"), vs[-1] if vs else None)
        latest = iso(vs[-1]["Version_Date"]) if vs else None
        elements = [name for col, name in ELEMENTS.items() if cur and cur.get(col) == "1"]
        rr = rel.get(i)
        released = iso(rr["Date REMS released"]) if rr else None
        approved = (iso(rr.get("Date REMS approved")) if rr else None) or min((p["approved"] for p in ps if p["approved"]), default=None) \
            or (iso(vs[0]["Version_Date"]) if vs else None)
        state = "released" if rr else "inactive" if a.get("Inactive_Flag") == "Inactive" else "active"
        name = a["Drug Name"]
        rec = {"key": f"rems:{i}", "rems_id": i, "name": name, "shared_system": a.get("REMS Shared System", "").lower() == "yes",
               "website": a.get("Website") or None, "state": state, "approved_date": approved, "released_date": released,
               "latest_version_date": latest, "version_count": len(vs), "elements": elements,
               "goals": _text(cur.get("REMS_Goals")) if cur else None, "products": ps, "product_count": len(ps),
               "withdrawn_products": sum(1 for p in ps if p["withdrawn"]),
               "applications": sorted({p["application"] for p in ps if p["application"]}),
               "url": PAGE.format(i=i), "source": SOURCE}
        rec["date"] = max([d for d in (latest, released, approved) if d], default=None)
        what = "released" if state == "released" else ("modified" if latest and latest == rec["date"] and approved != latest else "approved")
        rec["title"] = f"{name} REMS: {what} {rec['date'] or ''} ({state})".strip()
        out.append(rec)
    return sorted(out, key=lambda x: (x["date"] or "", x["key"]), reverse=True)


def _L(x): return [x] if isinstance(x, str) else list(x or [])


def _match(v, terms) -> bool:
    text = (" ".join(v) if isinstance(v, list) else (v or "")).lower()
    return any(filters._hit(text, t) for t in terms)


def _names(r) -> list[str]:
    return [r["name"]] + [x for p in r["products"] for x in (p["trade_name"] or "", p["established_name"] or "")]


def search(client, product=None, application=None, keyword: str | None = None, state=None, element=None,
           shared_system: bool | None = None, since: str | None = None, until: str | None = None,
           recent_days: int | None = None, date_by: str = "any", exclude=None, max_records: int = 100,
           today_: str | None = None) -> list[dict]:
    """REMS programs, newest first by the date chosen in date_by: any (latest event) | approved | modified (latest
    version) | released. state: any of active, inactive, released. element: e.g. etasu, patient_enrollment."""
    sts = [s.lower() for s in _L(state)]
    if any(s not in STATES for s in sts): raise ValueError(f"state must be among {', '.join(STATES)}")
    if date_by not in DATE_BY: raise ValueError(f"date_by must be one of {', '.join(DATE_BY)}")
    els = [e.lower() for e in _L(element)]
    if any(e not in ELEMENTS.values() for e in els): raise ValueError(f"element must be among {', '.join(ELEMENTS.values())}")
    if recent_days is not None:
        lo = (date.fromisoformat(today_ or date.today().isoformat()) - timedelta(days=int(recent_days))).isoformat()
        since = max(since, lo) if since else lo
    field = {"any": "date", "approved": "approved_date", "modified": "latest_version_date", "released": "released_date"}[date_by]
    out = []
    for r in records(client.tables()):
        d = r[field]
        if (since or until) and not d: continue
        if since and d < since: continue
        if until and d > until: continue
        if sts and r["state"] not in sts: continue
        if els and not all(e in r["elements"] for e in els): continue
        if shared_system is not None and r["shared_system"] != shared_system: continue
        if product and not _match(_names(r), _L(product)): continue
        if application and not _match(r["applications"], _L(application)): continue
        if keyword and not _match(_names(r) + r["applications"] + [r["goals"] or ""], [keyword]): continue
        out.append(r)
    if date_by != "any": out.sort(key=lambda x: (x[field] or "", x["key"]), reverse=True)
    out = filters.exclude(out, exclude, fields=("name", "goals"))
    return out[:max_records]


def store(path: str) -> ItemStore:
    return ItemStore(path, "rems", TRACKED, new_kind="new_rems")


def run_watch(client, st: ItemStore, watch: str, **kw) -> dict:
    """Snapshot every matching REMS (all dates by default, so modifications and releases of old programs show as changes)."""
    kw.setdefault("max_records", 100000)
    rows = search(client, **kw)
    info = st.ingest(watch, rows, query=kw)
    info["changes_detail"] = st.changes(watch=watch, run_id=info["run_id"])
    return info
