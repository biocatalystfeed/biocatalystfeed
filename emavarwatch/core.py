"""EMA extensions of indication: CHMP opinions on, and withdrawals of, applications to change a centrally authorised
medicine's authorisation (official daily JSON export "post-authorisation procedures" on EMA's "Download website data in
JSON format" page).

Source: European Medicines Agency, https://www.ema.europa.eu/en/about-us/about-website/download-website-data-json-data-format.
EMA permits reproduction and distribution, including commercial use, provided EMA is acknowledged as the source in each
copy (EMA legal notice). Every record therefore carries a `source` attribution field.

What is in the export (checked 2026-11-30): one row per EMA "variation" page, i.e. a CHMP opinion recommending a change to
the marketing authorisation (in practice a new indication; positive opinions published since late 2025) or a company's
withdrawal of such an application (published since 2006, usually with EMA's provisional view at the time). The new
indication text and the withdrawal reasons are on the linked EMA page only; they are not in the export."""
from __future__ import annotations
import re
from datetime import date, timedelta
from biowatch import filters
from biowatch.http import Throttled
from biowatch.store import ItemStore

URL = "https://www.ema.europa.eu/en/documents/report/medicines-output-post_authorisation_json-report_en.json"
PAGE = "https://www.ema.europa.eu/en/about-us/about-website/download-website-data-json-data-format"
SOURCE = "European Medicines Agency (EMA), ema.europa.eu"
CAVEAT = ("A CHMP opinion is a recommendation; the European Commission then makes the legally binding decision. A "
          "withdrawn application ends that procedure only; the medicine stays authorised for its existing indications. The new "
          "indication and withdrawal reasons are on the EMA page (url).")
OUTCOMES = ("positive", "negative", "withdrawn")
FLAGS = ("orphan_medicine", "prime_priority_medicine", "conditional_approval", "accelerated_assessment", "advanced_therapy",
         "biosimilar", "generic", "exceptional_circumstances", "additional_monitoring")
TRACKED = ("outcome", "opinion_status", "opinion_date", "withdrawn_date", "holder")


class EMAVariationClient:
    """Fetches the whole post-authorisation export once per client (about 0.2 MB, refreshed by EMA overnight)."""

    def __init__(self, http: Throttled | None = None, url: str = URL):
        self.http, self.url, self._rows = http or Throttled(min_interval=1.0), url, None

    def rows(self) -> list[dict]:
        if self._rows is None:
            d = self.http.get_json(self.url)
            rows = d.get("data") if isinstance(d, dict) else d
            if not isinstance(rows, list):
                raise RuntimeError(f"unexpected EMA post-authorisation export format from {self.url}")
            self._rows = rows
        return self._rows


def iso(d: str | None) -> str | None:
    """EMA dates are DD/MM/YYYY; return YYYY-MM-DD (None for blanks/unparseable)."""
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*", d or "")
    return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}" if m else None


def _yes(v) -> bool:
    return str(v or "").strip().lower() in ("yes", "true", "1")


def outcome(r: dict) -> str | None:
    st, op = (r.get("post_authorisation_procedure_status") or "").lower(), (r.get("post_authorisation_opinion_status") or "").lower()
    if "withdrawn" in st: return "withdrawn"
    if op.startswith("pos"): return "positive"
    if op.startswith("neg"): return "negative"
    return op or st or None


def normalize(r: dict) -> dict:
    url = (r.get("medicine_url") or "").strip() or None
    slug = url.rstrip("/").rsplit("/", 1)[-1] if url else None
    o = outcome(r)
    n = {"key": "emavar:" + (slug or f"{r.get('ema_product_number')}:{r.get('withdrawal_of_application_date') or r.get('post_authorisation_opinion_date')}"),
         "product_number": r.get("ema_product_number") or None, "name": r.get("name_of_medicine") or None,
         "inn": r.get("international_non_proprietary_name_common_name") or None,
         "active_substance": r.get("active_substance") or None, "category": r.get("category") or None,
         "holder": (r.get("marketing_authorisation_developer_applicant_holder") or "").strip() or None,
         "therapeutic_area": r.get("therapeutic_area_mesh") or None, "atc": r.get("atc_code_human") or None,
         "outcome": o, "procedure_status": r.get("post_authorisation_procedure_status") or None,
         "opinion_status": r.get("post_authorisation_opinion_status") or None,
         "opinion_date": iso(r.get("post_authorisation_opinion_date")), "withdrawn_date": iso(r.get("withdrawal_of_application_date")),
         "authorisation_date": iso(r.get("marketing_authorisation_date")), "first_published": iso(r.get("first_published_date")),
         "last_updated": iso(r.get("last_updated_date")), "url": url, "source": SOURCE}
    for f in FLAGS: n[f] = _yes(r.get(f))
    n["date"] = n["withdrawn_date"] or n["opinion_date"] or n["first_published"]
    what = {"positive": "CHMP positive opinion on a change to the authorisation (new indication)",
            "negative": "CHMP negative opinion on a change to the authorisation",
            "withdrawn": "application to change the authorisation (e.g. new indication) withdrawn"}.get(o, o or "post-authorisation procedure")
    n["title"] = f"{n['name'] or n['inn']}: {what} ({n['holder'] or 'holder n/a'}) {n['date'] or ''}".strip()
    return n


def _L(x):
    return [x] if isinstance(x, str) else [s for s in (x or []) if s]


def _any(hay, needles) -> bool:
    h = (hay or "").lower()
    return any(s.lower() in h for s in needles)


def search(client, holder=None, drug=None, keyword: str | None = None, outcome=None, category: str | None = "Human",
           since: str | None = None, until: str | None = None, recent_days: int | None = None, orphan: bool = False,
           exclude=None, max_records: int = 100, today_: str | None = None) -> list[dict]:
    """Opinions / withdrawals, newest event first. outcome: positive, negative, withdrawn (OR'd)."""
    holder, drug, outs = _L(holder), _L(drug), [o.lower() for o in _L(outcome)]
    if recent_days is not None:
        lo = (date.fromisoformat(today_ or date.today().isoformat()) - timedelta(days=int(recent_days))).isoformat()
        since = max(since, lo) if since else lo
    out = []
    for n in map(normalize, client.rows()):
        if category and (n["category"] or "").lower() != category.lower(): continue
        if holder and not _any(n["holder"], holder): continue
        if drug and not any(_any(n[f], drug) for f in ("name", "inn", "active_substance")): continue
        if keyword and not filters._hit(" ".join(str(n[f] or "") for f in ("name", "inn", "active_substance", "therapeutic_area", "holder")).lower(), keyword): continue
        if outs and n["outcome"] not in outs: continue
        if orphan and not n["orphan_medicine"]: continue
        if since and not (n["date"] and n["date"] >= since): continue
        if until and not (n["date"] and n["date"] <= until): continue
        out.append(n)
    out.sort(key=lambda n: (n["date"] or "", n["key"]), reverse=True)
    out = filters.exclude(out, exclude, fields=("name", "inn", "active_substance", "therapeutic_area", "holder"))
    return out[:max_records]


def store(path: str) -> ItemStore:
    return ItemStore(path, "emavar", TRACKED, new_kind="new_procedure")


def run_watch(client, st: ItemStore, watch: str, **kw) -> dict:
    """Snapshot every matching record (all dates by default, so a newly published opinion or withdrawal is a new_procedure)."""
    kw.setdefault("max_records", 100000)
    rows = search(client, **kw)
    info = st.ingest(watch, rows, query={k: v for k, v in kw.items() if k != "max_records"})
    info["changes_detail"] = st.changes(watch=watch, run_id=info["run_id"])
    return info
