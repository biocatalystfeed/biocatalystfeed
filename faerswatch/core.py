"""Aggregate FAERS counts from openFDA (https://api.fda.gov/drug/event.json).

Returns totals and top MedDRA reaction terms only. Individual case reports, patient ages, reporter identities and
narrative text are not requested or returned. FAERS reports are voluntary / spontaneous: counts are not incidence
rates and do not establish that a drug caused an event. Not medical advice.
"""
from __future__ import annotations
from datetime import date, timedelta
from fdawatch.client import OpenFDAClient, date_range, quote

PATH = "/drug/event.json"
SOURCE = "U.S. FDA Adverse Event Reporting System (FAERS) via openFDA (open.fda.gov); public domain / CC0"
CAVEAT = ("FAERS reports are voluntary and spontaneous. Counts are not incidence rates and do not establish that a "
          "drug caused an event. openFDA results are unvalidated; not medical advice.")
API_DOC = "https://open.fda.gov/apis/drug/event/"


def _q(v: str) -> str:
    return quote(v).replace(" ", "+")


def build_search(drug: str, since: str | None = None, until: str | None = None, serious_only: bool = False) -> str:
    t = (drug or "").strip()
    if not t: raise ValueError("drug is required")
    q = _q(t)
    parts = [f'(patient.drug.medicinalproduct:{q}+patient.drug.activesubstance.activesubstancename:{q})']
    if since or until: parts.append(f"receivedate:{date_range(since, until)}")
    if serious_only: parts.append("serious:1")
    return "+AND+".join(parts)


def summary(client: OpenFDAClient, drug: str, since: str | None = None, until: str | None = None,
            recent_days: int | None = None, top: int = 10, today_: str | None = None) -> dict:
    """One aggregate record: total reports, serious reports, and the top reaction terms. No patient-level rows."""
    if recent_days is not None:
        lo = (date.fromisoformat(today_ or date.today().isoformat()) - timedelta(days=int(recent_days))).isoformat()
        since = max(since, lo) if since else lo
    top = max(1, min(int(top), 25))
    base = build_search(drug, since, until)
    serious_q = build_search(drug, since, until, serious_only=True)
    total = client.count_total(PATH, base)
    serious = client.count_total(PATH, serious_q) if total else 0
    reactions = client.count_field(PATH, base, "patient.reaction.reactionmeddrapt.exact", top) if total else []
    top_reactions = [{"term": r.get("term"), "count": int(r.get("count") or 0)} for r in reactions if r.get("term")]
    url = f"https://api.fda.gov{PATH}?search={base}&limit=1"
    rec = {
        "key": f"faers:{(drug or '').strip().lower()}",
        "drug": drug.strip(),
        "since": since, "until": until,
        "total": total, "serious": serious,
        "top_reactions": top_reactions,
        "caveat": CAVEAT,
        "url": url,
        "source": SOURCE,
        "source_url": url,
        "title": f"FAERS aggregate counts for {drug.strip()}: {total} reports ({serious} serious)",
        "docs": API_DOC,
    }
    return rec
