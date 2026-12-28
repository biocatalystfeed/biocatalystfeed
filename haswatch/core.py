"""French HAS Transparency Commission drug evaluations (SMR / ASMR), newest opinion first.

Source: Haute Autorite de sante (HAS), dataset "Evaluation des medicaments" on data.gouv.fr
(https://www.data.gouv.fr/datasets/evaluation-des-medicaments). Bulk CSV files (ASMR, SMR, links to the full opinions,
evaluation calendar) are listed by the public data.gouv.fr API and replaced when HAS publishes an update (about weekly);
the current file URLs are read from that API each time, so dated file names are never hard-coded. Files are cached
locally for 24 h and fetched with a descriptive User-Agent.

Reuse: HAS legal notice (https://www.has-sante.fr/jcms/c_518191/fr/mentions-legales): HAS site content is public
information freely and gratuitously reusable under articles L321-1 et seq. of the Code des relations entre le public et
l'administration (CRPA), provided it is not altered or its meaning distorted and the source and the date of its last
update are mentioned. data.gouv.fr lists the dataset licence as "not specified", which data.gouv.fr defines as "the CRPA
applies". Every record therefore carries the source and the data update date, and HAS text (ratings, labels) is copied
verbatim apart from whitespace / encoding-artifact cleanup.

One record per HAS dossier (Code Evamed, e.g. CT-21874): the ASMR (added clinical value, I = major ... V = none) and SMR
(medical benefit: Important, Modere, Faible, Insuffisant = unfavourable to reimbursement) ratings given in that opinion,
the request type (first listing, extension of indication, re-evaluation ...), the products, the opinion date, the
evaluation timeline (T0 = complete dossier received, final opinion, sent to CEPS) and the link to the full opinion.
HAS publishes no company / sponsor field in these files. Text is French. Only the most recent evaluation of each product
is in the files, per HAS's own description.
"""
from __future__ import annotations
import csv, io, json, os, re, time, urllib.error, urllib.request
from datetime import date, timedelta
from biowatch import filters
from biowatch.store import ItemStore

DATASET_API = "https://www.data.gouv.fr/api/1/datasets/evaluation-des-medicaments/"
DATASET_PAGE = "https://www.data.gouv.fr/datasets/evaluation-des-medicaments"
LEGAL = "https://www.has-sante.fr/jcms/c_518191/fr/mentions-legales"
UA = "BioCatalystFeed (https://github.com/biocatalystfeed/biocatalystfeed; contact@biocat.ai)"
FILES = ("asmr", "smr", "url", "calendar")
PREFIX = {"asmr": "asmr-", "smr": "smr-", "url": "url-has-", "calendar": "ct-calendrierevaluation-"}
SOURCE_BASE = ("Haute Autorite de sante (HAS), Evaluation des medicaments (data.gouv.fr/datasets/evaluation-des-medicaments); "
               "reusable under the French CRPA (L321-1 et seq.) with source and update date, content not altered")
CAVEAT = ("An HAS opinion is a French reimbursement / pricing assessment, not a marketing authorisation. ASMR I-IV = major "
          "to minor added clinical value, V = none; SMR Insuffisant = unfavourable to reimbursement. HAS publishes no "
          "company field; the full French opinion is the reference.")
ASMR_RANK = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}
ASMR_VALUES = ("I", "II", "III", "IV", "V")
TRACKED = ("asmr", "smr", "opinion_date", "motif", "ceps_sent", "products")


def source_line(updated: str | None) -> str:
    return SOURCE_BASE + (f"; data updated {updated}" if updated else "")


class HasClient:
    """Reads the data.gouv.fr dataset metadata and downloads the four CSV files (cached 24 h)."""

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

    def _cached(self, name: str, url: str, check=None) -> bytes:
        path = os.path.join(self.dir, name)
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < self.max_age:
            with open(path, "rb") as f: return f.read()
        data = self._get(url)
        if check: check(data)
        os.makedirs(self.dir, exist_ok=True)
        with open(path + ".tmp", "wb") as f: f.write(data)
        os.replace(path + ".tmp", path)
        return data

    def resources(self) -> dict:
        """{kind: (url, stamp)} for the newest file of each kind, plus 'updated' (dataset date YYYY-MM-DD)."""
        raw = self._cached("has_evaluation_medicaments.json", DATASET_API)
        meta = json.loads(raw.decode("utf-8"))
        out = {}
        for res in meta.get("resources", []):
            title = (res.get("title") or "").lower()
            for kind, pre in PREFIX.items():
                if title.startswith(pre) and title.endswith(".csv"):
                    m = re.search(r"(\d{8})", title)
                    stamp = m[1] if m else (res.get("last_modified") or "")[:10].replace("-", "")
                    if kind not in out or stamp > out[kind][1]:
                        out[kind] = (res["url"], stamp)
        miss = [k for k in FILES if k not in out]
        if miss: raise RuntimeError(f"HAS dataset on data.gouv.fr is missing file(s) {miss} (format changed?)")
        stamps = sorted(out[k][1] for k in FILES)
        s = stamps[-1]
        out["updated"] = f"{s[:4]}-{s[4:6]}-{s[6:8]}" if re.fullmatch(r"\d{8}", s) else None
        return out

    def tables(self) -> dict:
        if self._t is None:
            res = self.resources()
            t = {}
            for kind in FILES:
                url, stamp = res[kind]
                data = self._cached(f"has_{kind}_{stamp}.csv", url, lambda d, k=kind: parse_csv(d, k))
                t[kind] = parse_csv(data, kind)
            t["updated"] = res["updated"]
            self._t = t
        return self._t


NEEDS = {"asmr": ("Code Evamed", "Date avis definitif", "Valeur ASMR"), "smr": ("Code Evamed", "Date avis definitif", "Valeur SMR"),
         "calendar": ("Code dossier", "T0")}


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _clean(s: str | None) -> str:
    s = (s or "").replace("\u00a3", " ").replace("\ufffd", " ")
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", s)
    return re.sub(r"\s+", " ", s).strip().strip("$").strip()


def _hdr(h: str) -> str:
    h = _clean(h)
    # header accents differ between files; compare accent-free
    return h.translate(str.maketrans("éèêà", "eeea"))


def parse_csv(data: bytes, kind: str) -> list[dict]:
    text = _decode(data)
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    if not rows: raise RuntimeError(f"HAS {kind} file is empty")
    if kind == "url":
        return [{"dossier": _clean(r[0]), "url": _clean(r[1])} for r in rows if len(r) >= 2 and _clean(r[0]).startswith("CT-")]
    hdr = [_hdr(h) for h in rows[0]]
    miss = [c for c in NEEDS[kind] if c not in hdr]
    if miss: raise RuntimeError(f"HAS {kind} file is missing column(s) {miss} (blocked or format changed?)")
    out = []
    for r in rows[1:]:
        if not any(x.strip() for x in r): continue
        out.append({h: _clean(v) for h, v in zip(hdr, r) if h})
    return out


def iso(d: str | None) -> str | None:
    s = (d or "").strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m: return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
    return f"{m[1]}-{m[2]}-{m[3]}" if m else None


def _short(s: str | None, n: int = 400) -> str | None:
    s = (s or "").strip()
    return (s[:n].rstrip() + " ...") if len(s) > n else (s or None)


def _uniq(xs):
    return list(dict.fromkeys(x for x in xs if x))


def _name(r: dict) -> str:
    return r.get("Denomination specialite") or r.get("Denomination") or ""


def records(t: dict) -> list[dict]:
    urls = {}
    for u in t["url"]: urls.setdefault(u["dossier"], u["url"])
    cal = {}
    for c in t["calendar"]:
        d = c["Code dossier"]
        e = cal.setdefault(d, {"t0": None, "suspensions": [], "ceps_sent": None})
        e["t0"] = e["t0"] or iso(c.get("T0"))
        e["ceps_sent"] = e["ceps_sent"] or iso(c.get("Date envoi CEPS"))
        if c.get("Debut suspension"):
            e["suspensions"].append({"start": iso(c.get("Debut suspension")), "end": iso(c.get("Fin suspension"))})
    groups: dict[str, dict] = {}
    for kind in ("asmr", "smr"):
        for r in t[kind]:
            d = r["Code Evamed"]
            g = groups.setdefault(d, {"asmr": [], "smr": [], "products": [], "cis": [], "motif": None, "date": None})
            g["motif"] = g["motif"] or r.get("Motif de demande") or None
            g["date"] = g["date"] or iso(r.get("Date avis definitif"))
            g["products"].append(_name(r))
            g["cis"].append(r.get("Code CIS"))
            if kind == "asmr":
                g["asmr"].append({"value": r.get("Valeur ASMR") or None, "label": _short(r.get("Libelle ASMR")),
                                  "product": _name(r) or None})
            else:
                g["smr"].append({"value": r.get("Valeur SMR") or None, "label": _short(r.get("Libelle SMR")),
                                 "product": _name(r) or None})
    src = source_line(t.get("updated"))
    out = []
    for d, g in groups.items():
        asmr = _uniq_dicts(g["asmr"])
        smr = _uniq_dicts(g["smr"])
        vals = _uniq(a["value"] for a in asmr)
        ranked = [v for v in vals if v in ASMR_RANK]
        best = min(ranked, key=lambda v: ASMR_RANK[v]) if ranked else None
        products = _uniq(g["products"])
        c = cal.get(d, {})
        rec = {
            "key": f"has:{d}", "dossier": d, "motif": g["motif"], "opinion_date": g["date"], "date": g["date"],
            "products": products, "product": products[0] if products else None, "cis": _uniq(g["cis"]),
            "asmr": vals, "best_asmr": best, "added_value": bool(best and ASMR_RANK[best] <= 4),
            "asmr_details": asmr, "smr": _uniq(s["value"] for s in smr), "smr_details": smr,
            "smr_insufficient": any((s["value"] or "").lower().startswith("insuffisant") for s in smr),
            "t0": c.get("t0"), "ceps_sent": c.get("ceps_sent"), "suspensions": c.get("suspensions", []),
            "url": urls.get(d) or DATASET_PAGE, "data_updated": t.get("updated"), "source": src,
        }
        name = (products[0].split(",")[0] if products else d)
        rating = f"ASMR {best}" if best else ("ASMR " + "/".join(vals) if vals else "ASMR n/a")
        rec["title"] = f"HAS {d} {g['date'] or ''}: {name} - {rating}; SMR {'/'.join(rec['smr']) or 'n/a'} ({g['motif'] or ''})".strip()
        out.append(rec)
    return sorted(out, key=lambda x: (x["date"] or "", x["dossier"]), reverse=True)


def _uniq_dicts(xs: list[dict]) -> list[dict]:
    seen, out = set(), []
    for x in xs:
        k = (x["value"], x["label"])
        if k in seen: continue
        seen.add(k); out.append(x)
    return out


def _L(x): return [x] if isinstance(x, str) else list(x or [])


def _match(v, terms) -> bool:
    text = (" ".join(str(i) for i in v) if isinstance(v, list) else str(v or "")).lower()
    return any(filters._hit(text, t) for t in terms)


def _texts(r) -> list[str]:
    return r["products"] + [r["dossier"]] + [x["label"] or "" for x in r["asmr_details"] + r["smr_details"]]


def search(client, product=None, dossier=None, asmr=None, smr=None, motif=None, keyword: str | None = None,
           added_value_only: bool = False, insufficient_only: bool = False, since: str | None = None,
           until: str | None = None, recent_days: int | None = None, exclude=None, max_records: int = 50,
           today_: str | None = None) -> list[dict]:
    """HAS Transparency Commission opinions, newest opinion date first.

    asmr: ASMR levels to keep (I, II, III, IV, V); added_value_only: best ASMR is I-IV; insufficient_only: at least one
    SMR Insuffisant (unfavourable to reimbursement). product matches product names and opinion text (incl. INN)."""
    levels = [a.strip().upper() for a in _L(asmr)]
    if any(a not in ASMR_VALUES for a in levels): raise ValueError(f"asmr must be among {', '.join(ASMR_VALUES)}")
    if recent_days is not None:
        lo = (date.fromisoformat(today_ or date.today().isoformat()) - timedelta(days=int(recent_days))).isoformat()
        since = max(since, lo) if since else lo
    out = []
    for r in records(client.tables()):
        d = r["date"]
        if (since or until) and not d: continue
        if since and d < since: continue
        if until and d > until: continue
        if levels and not any(v in levels for v in r["asmr"]): continue
        if added_value_only and not r["added_value"]: continue
        if insufficient_only and not r["smr_insufficient"]: continue
        if smr and not _match(r["smr"], _L(smr)): continue
        if motif and not _match(r["motif"], _L(motif)): continue
        if dossier and r["dossier"].upper() not in {x.strip().upper() for x in _L(dossier)}: continue
        if product and not _match(_texts(r), _L(product)): continue
        if keyword and not _match(_texts(r) + [r["motif"] or ""], [keyword]): continue
        out.append(r)
    out = filters.exclude(out, exclude, fields=("title", "product", "motif"))
    return out[:max_records]


def store(path: str) -> ItemStore:
    return ItemStore(path, "has", TRACKED, new_kind="new_has_opinion")


def run_watch(client, st: ItemStore, watch: str, **kw) -> dict:
    """Snapshot matching HAS opinions (default: opinions of the last 365 days) and diff vs the previous run: new
    opinions, and changed ASMR / SMR ratings, dates, request type or CEPS transmission."""
    kw.setdefault("max_records", 100000)
    if not any(kw.get(k) for k in ("since", "until", "recent_days")): kw["recent_days"] = 365
    today_ = kw.pop("today_", None)
    rows = search(client, today_=today_, **kw)
    info = st.ingest(watch, rows, query={k: v for k, v in kw.items()})
    info["changes_detail"] = st.changes(watch=watch, run_id=info["run_id"])
    return info
