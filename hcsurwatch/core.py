"""Health Canada Drug and Health Product Submissions Under Review (SUR): new drug submissions (NDS) and supplements
(SNDS) accepted into review in Canada, and how completed ones ended (NOC, NOC/c, cancelled by sponsor, NON/NOD-withdrawal).

Source: Health Canada, "Drug and Health Product Submissions Under Review (SUR)" lists,
https://www.canada.ca/en/health-canada/services/drug-health-product-review-approval/submissions-under-review.html.
The overview page links a monthly Excel version of all four lists (`submissions-under-review-YYYY-MM.xlsx`, ~0.3 MB;
version 2026-10-31 had 85 NDS and 70 SNDS under review, 824 NDS and 734 SNDS completed). The lists are registered on
open.canada.ca (e.g. dataset 80106243-6653-4c95-96a0-ee093ea71cbf) under the Open Government Licence - Canada:
"Contains information licensed under the Open Government Licence - Canada" is carried on every record.

What a row is: one submission. Under-review rows have ingredient(s), company (since 2018-10-01), therapeutic area,
submission class flags (new active substance, priority, NOC/c, biosimilar, HTA-aligned ...) and the month accepted into
review; they have no control number. Completed rows add the submission control number, exact accepted / concluded dates,
Project Orbis / Access Consortium flags and the outcome. Health Canada lists only some submission types (see the overview
page); generics are on a separate list not used here. The list lags: it is refreshed about monthly."""
from __future__ import annotations
import io, os, re, time, urllib.request, zipfile
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from biowatch import filters
from biowatch.store import ItemStore

BASE = "https://www.canada.ca"
OVERVIEW = BASE + "/en/health-canada/services/drug-health-product-review-approval/submissions-under-review.html"
PAGES = {("NDS", "under_review"): "new-drug-submissions-under-review", ("SNDS", "under_review"): "supplemental-submissions-under-review",
         ("NDS", "completed"): "new-drug-submissions-completed", ("SNDS", "completed"): "supplemental-submissions-completed"}
PAGE = BASE + "/en/health-canada/services/drug-health-product-review-approval/submissions-under-review/{}.html"
SOURCE = ("Health Canada, Drug and Health Product Submissions Under Review (SUR) lists (canada.ca); "
          "contains information licensed under the Open Government Licence - Canada")
UA = "BioCatalystFeed (https://github.com/biocatalystfeed/biocatalystfeed; contact@biocat.ai)"
CAVEAT = ("Accepted into review is not an approval; Health Canada lists only some submission types and refreshes the "
          "lists about monthly. 'Cancelled by sponsor' and NON/NOD-withdrawal end a submission without a NOC.")
STAGES = ("under_review", "completed")
SUBMISSIONS = ("NDS", "SNDS")
OUTCOMES = ("approved", "cancelled", "negative", "other")
TRACKED = ("outcome", "concluded", "company", "classes")
# Header fragment of a "Submission 'Class': ...?" column -> short flag name.
CLASSES = (("access consortium", "access_consortium"), ("extraordinary use", "extraordinary_use"), ("new active substance", "new_active_substance"), ("biosimilar", "biosimilar"),
           ("priority review", "priority"), ("notice of compliance with conditions", "noc_c"), ("third-party data", "third_party_data"),
           ("aligned review", "hta_aligned"), ("covid-19", "covid19"), ("orbis type a", "orbis_a"), ("orbis type b", "orbis_b"),
           ("orbis type c", "orbis_c"))  # first match wins (the Access Consortium header also says "New Active Substance")
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def xlsx_link(html: str) -> str | None:
    """The newest SUR Excel link on the overview page (absolute URL)."""
    links = sorted(set(re.findall(r'href="([^"]*submissions-under-review-(\d{4}-\d{2})\.xlsx)"', html)), key=lambda x: x[1])
    if not links: return None
    u = links[-1][0]
    return u if u.startswith("http") else BASE + u


class SURClient:
    """Finds the current Excel file on the overview page and caches it for 24 h; `sheets()` returns {sheet name: rows}."""

    def __init__(self, cache_dir: str | None = None, max_age_hours: float = 24, overview: str = OVERVIEW, timeout: int = 120):
        self.dir = cache_dir or os.path.expanduser("~/.cache/biocatalystfeed")
        self.max_age, self.overview, self.timeout = max_age_hours * 3600, overview, timeout
        self._sheets, self.xlsx_url = None, None

    def _get(self, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=self.timeout) as r: return r.read()

    def fetch(self) -> bytes:
        path = os.path.join(self.dir, "hc_sur.xlsx")
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < self.max_age:
            with open(path, "rb") as f: return f.read()
        url = xlsx_link(self._get(self.overview).decode("utf-8", "replace"))
        if not url: raise RuntimeError(f"no SUR Excel link found on {self.overview}")
        self.xlsx_url, data = url, self._get(url)
        if not data.startswith(b"PK"): raise RuntimeError(f"Health Canada SUR file {url} is not an Excel workbook")
        os.makedirs(self.dir, exist_ok=True)
        with open(path + ".tmp", "wb") as f: f.write(data)
        os.replace(path + ".tmp", path)
        return data

    def sheets(self) -> dict:
        if self._sheets is None: self._sheets = read_xlsx(self.fetch())
        return self._sheets


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(): n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(data: bytes) -> dict[str, list[list]]:
    """Minimal stdlib .xlsx reader: {sheet name: rows as lists of cell values (str, or numbers as str, None blank)}."""
    z = zipfile.ZipFile(io.BytesIO(data))
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        ss = ["".join(t.text or "" for t in si.iter(_NS + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(_NS + "si")]
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for s in ET.fromstring(z.read("xl/workbook.xml")).find(_NS + "sheets"):
        target = rels[s.get(_RNS + "id")].lstrip("/")
        target = target if target.startswith("xl/") else "xl/" + target
        rows = []
        for r in ET.fromstring(z.read(target)).iter(_NS + "row"):
            row = []
            for c in r.findall(_NS + "c"):
                v, t = c.find(_NS + "v"), c.get("t")
                if t == "s" and v is not None: val = ss[int(v.text)]
                elif t == "inlineStr": val = "".join(x.text or "" for x in c.iter(_NS + "t"))
                else: val = v.text if v is not None else None
                i = _col(c.get("r"))
                row += [None] * (i + 1 - len(row)); row[i] = val
            rows.append(row)
        out[s.get("name")] = rows
    return out


def xl_date(v, month: bool = False) -> str | None:
    """Excel serial (or ISO text) -> YYYY-MM-DD, or YYYY-MM when month=True."""
    v = (v or "").strip() if isinstance(v, str) else v
    if not v: return None
    try: d = (date(1899, 12, 30) + timedelta(days=int(float(v)))).isoformat()
    except (TypeError, ValueError):
        m = re.search(r"\d{4}-\d{2}(-\d{2})?", str(v))
        if not m: return None
        d = m.group()
    return d[:7] if month else d


def outcome(text: str | None) -> str | None:
    t = (text or "").lower()
    if not t: return None
    if "cancel" in t: return "cancelled"
    if "non-compliance" in t or "deficiency" in t or "refus" in t: return "negative"
    if ("notice of compliance" in t and "non" not in t) or t.startswith("authorized"): return "approved"
    return "other"


def _slug(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:60]


def _clean(s):
    return re.sub(r"\s+", " ", s).strip() if isinstance(s, str) else s


def records(sheets: dict) -> list[dict]:
    """One record per listed submission across the four sheets, newest event (concluded / accepted) first."""
    out, seen = [], {}
    for name, rows in sheets.items():
        low = name.lower()
        sub = "SNDS" if "supplement" in low else "NDS"
        stage = "completed" if "complete" in low else "under_review"
        version = next((xl_date(m.group(1)) for r in rows[:6] for c in r if isinstance(c, str)
                        for m in [re.search(r"version:\s*(\d{4}-\d{2}-\d{2})", c)] if m), None)
        hi = next((i for i, r in enumerate(rows[:15]) if any(isinstance(c, str) and "Medicinal Ingredient" in c for c in r)), None)
        if hi is None: continue
        head = [(_clean(h) or "").lower() for h in rows[hi]]
        for r in rows[hi + 1:]:
            cell = {h: (r[i] if i < len(r) else None) for i, h in enumerate(head) if h}
            g = lambda *pre: next((_clean(v) for h, v in cell.items() if h.startswith(pre)), None)  # header prefix match
            ingr = g("medicinal ingredient")
            if not ingr: continue
            classes = [next((short for frag, short in CLASSES if frag in h), h) for h, v in cell.items()
                       if h.startswith("submission 'class'") and _clean(v)]
            control = g("submission control number")
            accepted = xl_date(g("date accepted", "year, month accepted"), month=stage == "under_review")
            rec = {"submission": sub, "stage": stage, "control_number": control, "ingredients": ingr,
                   "company": g("company name"), "therapeutic_area": g("therapeutic area"), "classes": classes,
                   "new_active_substance": "new_active_substance" in classes, "priority": "priority" in classes,
                   "noc_c": "noc_c" in classes, "biosimilar": "biosimilar" in classes,
                   "accepted": accepted, "outcome_text": g("outcome of submission"), "outcome": outcome(g("outcome of submission")),
                   "concluded": xl_date(g("date submission concluded")), "list_version": version,
                   "url": PAGE.format(PAGES[(sub, stage)]), "source": SOURCE}
            if control: key = f"hcsur:{control}"
            else:
                key = f"hcsur:review:{sub}:{_slug(ingr)}:{_slug(rec['company'])}:{accepted}"
                seen[key] = seen.get(key, 0) + 1
                if seen[key] > 1: key += f":{seen[key]}"
            rec["key"] = key
            rec["date"] = rec["concluded"] or accepted
            tags = " ".join([sub] + (["NAS"] if rec["new_active_substance"] else []) + (["priority"] if rec["priority"] else []))
            what = (f"accepted into review {accepted}" if stage == "under_review"
                    else f"{rec['outcome_text'] or 'concluded'} {rec['concluded'] or ''}".strip())
            rec["title"] = f"{ingr} ({rec['company'] or 'company n/a'}) Health Canada {tags}: {what}"
            out.append(rec)
    return sorted(out, key=lambda x: (x["date"] or "", x["key"]), reverse=True)


def _L(x):
    return [x] if isinstance(x, str) else [s for s in (x or []) if s]


def _any(hay, needles) -> bool:
    h = (hay or "").lower()
    return any(s.lower() in h for s in needles)


def search(client, company=None, ingredient=None, keyword: str | None = None, stage=None, submission=None, outcome=None,
           new_active_substance: bool = False, priority: bool = False, since: str | None = None, until: str | None = None,
           recent_days: int | None = None, exclude=None, max_records: int = 100, today_: str | None = None) -> list[dict]:
    """SUR rows, newest event first. stage: under_review / completed; submission: NDS / SNDS; outcome: approved,
    cancelled, negative, other (completed rows only). Dates compare against concluded (completed) or accepted month."""
    company, ingredient = _L(company), _L(ingredient)
    stages, subs, outs = [s.lower() for s in _L(stage)], [s.upper() for s in _L(submission)], [o.lower() for o in _L(outcome)]
    for vals, ok, nm in ((stages, STAGES, "stage"), (subs, SUBMISSIONS, "submission"), (outs, OUTCOMES, "outcome")):
        bad = [v for v in vals if v not in ok]
        if bad: raise ValueError(f"{nm} must be among {', '.join(ok)}")
    if recent_days is not None:
        lo = (date.fromisoformat(today_ or date.today().isoformat()) - timedelta(days=int(recent_days))).isoformat()
        since = max(since, lo) if since else lo
    out = []
    for n in records(client.sheets()):
        if company and not _any(n["company"], company): continue
        if ingredient and not _any(n["ingredients"], ingredient): continue
        if keyword and not filters._hit(" ".join(str(n[f] or "") for f in ("ingredients", "company", "therapeutic_area", "outcome_text")).lower(), keyword): continue
        if stages and n["stage"] not in stages: continue
        if subs and n["submission"] not in subs: continue
        if outs and n["outcome"] not in outs: continue
        if new_active_substance and not n["new_active_substance"]: continue
        if priority and not n["priority"]: continue
        d = n["date"] or ""
        if since and not (d and d >= since[:len(d)]): continue
        if until and not (d and d <= until[:len(d)]): continue
        out.append(n)
    out = filters.exclude(out, exclude, fields=("ingredients", "company", "therapeutic_area"))
    return out[:max_records]


def store(path: str) -> ItemStore:
    return ItemStore(path, "hcsur", TRACKED, new_kind="new_entry")


def run_watch(client, st: ItemStore, watch: str, **kw) -> dict:
    """Snapshot every matching row (all dates): a submission newly accepted into review, or newly listed as completed
    (with its outcome), is a new_entry."""
    kw.setdefault("max_records", 100000)
    rows = search(client, **kw)
    info = st.ingest(watch, rows, query={k: v for k, v in kw.items() if k != "max_records"})
    info["changes_detail"] = st.changes(watch=watch, run_id=info["run_id"])
    return info
