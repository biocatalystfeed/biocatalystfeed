"""Selected SPL label sections from openFDA (https://api.fda.gov/drug/label.json).

`bcf fda labels` already lists recent SPL versions (set id, brand, manufacturer, effective date) without section text.
This module returns selected sections and a DailyMed link. Label text can include third-party copyrighted material;
sections are truncated excerpts plus the official source link. Not medical advice.
"""
from __future__ import annotations
import re
from fdawatch.client import OpenFDAClient, quote
from fdawatch.normalize import iso

PATH = "/drug/label.json"
SOURCE = "U.S. FDA Structured Product Labeling (SPL) via openFDA (open.fda.gov); public domain / CC0 unless marked"
CAVEAT = ("Label excerpts are informational. Read the official DailyMed / FDA label before relying on them. "
          "openFDA results are unvalidated; not medical advice.")
SECTIONS = (
    "boxed_warning", "indications_and_usage", "contraindications", "warnings_and_cautions", "warnings",
    "adverse_reactions", "drug_interactions", "dosage_and_administration", "use_in_specific_populations",
)
DAILYMED = "https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={id}"


def _q(v: str) -> str:
    return quote(v).replace(" ", "+")


def build_search(drug: str | None = None, application: str | None = None, set_id: str | None = None) -> str:
    parts = []
    if set_id:
        sid = set_id.strip()
        if not re.fullmatch(r"[0-9a-fA-F-]{8,}", sid): raise ValueError("set_id must be a DailyMed SPL set id")
        parts.append(f"set_id:{_q(sid)}")
    if application:
        digits = re.sub(r"\D", "", application)
        if len(digits) < 3: raise ValueError("application must contain an NDA / ANDA / BLA number")
        parts.append(f"openfda.application_number:*{digits}")
    if drug:
        q = _q(drug.strip())
        parts.append(f'(openfda.brand_name:{q}+openfda.generic_name:{q}+openfda.substance_name:{q})')
    if not parts: raise ValueError("need drug, application or set_id")
    return "+AND+".join(parts)


def _excerpt(val, n: int = 1200) -> str | None:
    if isinstance(val, list): val = " ".join(str(x) for x in val if x)
    s = re.sub(r"\s+", " ", str(val or "")).strip()
    if not s: return None
    return (s[:n].rsplit(" ", 1)[0] + " ...") if len(s) > n else s


def normalize(rec: dict, sections: tuple[str, ...] = SECTIONS) -> dict:
    of = rec.get("openfda") or {}
    first = lambda k: (of.get(k) or [None])[0]
    sid = rec.get("set_id")
    out_sections = {}
    for name in sections:
        text = _excerpt(rec.get(name))
        if text: out_sections[name] = text
    brand, generic = first("brand_name"), first("generic_name")
    rec_out = {
        "key": sid,
        "set_id": sid,
        "id": rec.get("id"),
        "version": rec.get("version"),
        "effective_time": iso(rec.get("effective_time")),
        "brand_name": brand,
        "generic_name": generic,
        "manufacturer": first("manufacturer_name"),
        "application_number": first("application_number"),
        "sections": out_sections,
        "url": DAILYMED.format(id=sid) if sid else None,
        "source": SOURCE,
        "caveat": CAVEAT,
    }
    rec_out["title"] = f"{brand or generic or sid} SPL label {rec_out['effective_time'] or ''}".strip()
    rec_out["date"] = rec_out["effective_time"]
    return rec_out


def search(client: OpenFDAClient, drug: str | None = None, application: str | None = None, set_id: str | None = None,
           max_records: int = 5) -> list[dict]:
    q = build_search(drug, application, set_id)
    rows = client.query(PATH, q, max_records=max(1, min(int(max_records), 10)), sort="effective_time:desc")
    return [normalize(r) for r in rows]
