"""Company cash runway ESTIMATE from SEC EDGAR XBRL financial data (data.sec.gov companyconcept API; free, public).

Source: U.S. Securities and Exchange Commission, EDGAR XBRL APIs (https://www.sec.gov/search-filings/edgar-application-
programming-interfaces): per-company "companyconcept" JSON for the us-gaap tags below, as reported in 10-Q / 10-K
(and 20-F / 40-F) filings. Public U.S. government data, accessed under the SEC fair-access policy (declared User-Agent with
a contact email, <=10 requests/second; we space requests 0.2 s apart). Set SEC_USER_AGENT to override the User-Agent.

What is reported, per company:
  * cash and cash equivalents at the latest balance-sheet date (CashAndCashEquivalentsAtCarryingValue, falling back to
    the cash + restricted cash total), and short-term investments / current marketable securities when they are reported
    for the same date;
  * quarterly operating cash flow (NetCashProvidedByUsedInOperatingActivities). Most 10-Qs report this year-to-date
    (3, 6, 9 months; the 10-K 12 months), so single quarters are derived by subtracting consecutive year-to-date values
    from the same fiscal year; derived quarters are flagged;
  * an ESTIMATED runway in months = (cash and equivalents + short-term investments) / average monthly operating cash
    burn over the last up-to-4 quarters (and, separately, the last quarter alone).

This is simple arithmetic on what the company reported. It ignores financing (equity raises, ATM programs, debt and its
repayment), milestone or licensing receipts, planned spending changes, restricted cash and going-concern disclosures. It
is NOT a forecast, a rating or investment advice; read the filings and the company's own liquidity disclosure."""
from __future__ import annotations
import re
from datetime import date
from secwatch.core import SECClient, not_registered_message
from biowatch.store import ItemStore

API = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{tag}.json"
FILINGS = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=10-&dateb=&owner=include&count=40"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
SOURCE = "U.S. SEC EDGAR XBRL financial data (data.sec.gov companyconcept API, us-gaap tags from 10-Q / 10-K filings); public U.S. government data"
LABEL = ("ESTIMATE from reported SEC filings: (cash and equivalents + short-term investments) / average monthly operating "
         "cash burn. Ignores financing, debt, milestones and spending changes. Not a forecast and not investment advice.")
CAVEAT = ("Runway is simple arithmetic on the latest reported XBRL figures, not a forecast: it ignores equity raises, ATM "
          "programs, debt, milestone receipts, restricted cash and planned spending changes, and the balance-sheet date can "
          "be months old. Check the filing and the company's own liquidity disclosure. Not investment advice.")
CASH_TAGS = ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash")
STI_TAGS = ("ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
            "HeldToMaturitySecuritiesCurrent", "OtherShortTermInvestments")
OCF_TAGS = ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")
FORMS = ("10-Q", "10-K", "10-Q/A", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A", "10-KT", "10-QT")
STALE_DAYS = 200
TRACKED = ("cash_as_of", "liquidity", "avg_quarterly_burn", "runway_months_estimate", "status")


def _d(s: str) -> date: return date.fromisoformat(s)


def _days(a: str, b: str) -> int: return (_d(b) - _d(a)).days


def facts(doc: dict | None) -> list[dict]:
    """USD facts from a companyconcept document, from periodic reports only, one per (start, end) period: the most
    recently filed value wins (amendments and later comparatives supersede earlier ones)."""
    best = {}
    for f in ((doc or {}).get("units") or {}).get("USD", []):
        if f.get("form") not in FORMS or f.get("val") is None or not f.get("end"): continue
        k = (f.get("start"), f["end"])
        if k not in best or (f.get("filed") or "") > (best[k].get("filed") or ""): best[k] = f
    return sorted(best.values(), key=lambda f: (f["end"], f.get("start") or ""))


def latest_instant(fs: list[dict]) -> dict | None:
    inst = [f for f in fs if not f.get("start")]
    return inst[-1] if inst else None


def quarters(fs: list[dict]) -> list[dict]:
    """Single fiscal quarters (80-100 days) from duration facts: direct 3-month values, else the difference between two
    year-to-date values that share a start date and end about a quarter apart. Oldest first."""
    q = {}
    dur = [f for f in fs if f.get("start")]
    for f in dur:
        if 80 <= _days(f["start"], f["end"]) <= 100:
            q[f["end"]] = {"period_start": f["start"], "period_end": f["end"], "value": f["val"], "derived": False,
                           "form": f.get("form"), "filed": f.get("filed"), "accession": f.get("accn")}
    by_start = {}
    for f in dur: by_start.setdefault(f["start"], []).append(f)
    for st, group in by_start.items():
        group.sort(key=lambda f: f["end"])
        for a, b in zip(group, group[1:]):
            if b["end"] in q or not 80 <= _days(a["end"], b["end"]) <= 100: continue
            q[b["end"]] = {"period_start": a["end"], "period_end": b["end"], "value": b["val"] - a["val"], "derived": True,
                           "form": b.get("form"), "filed": b.get("filed"), "accession": b.get("accn")}
    return [q[k] for k in sorted(q)]


def _point(f: dict | None, tag: str | None) -> dict | None:
    if not f: return None
    return {"value": f["val"], "as_of": f["end"], "xbrl_tag": tag, "form": f.get("form"), "filed": f.get("filed"),
            "accession": f.get("accn"), "fiscal_period": f"{f.get('fy') or ''} {f.get('fp') or ''}".strip() or None}


def estimate(cik: str, name: str | None, ticker: str | None, docs: dict, today: str | None = None, n_quarters: int = 4) -> dict:
    """Pure computation over companyconcept documents {tag: doc or None}."""
    today = today or date.today().isoformat()
    cash, cash_tag = None, None
    for t in CASH_TAGS:  # first tag in preference order whose latest instant is the newest seen
        f = latest_instant(facts(docs.get(t)))
        if f and (cash is None or f["end"] > cash["end"]): cash, cash_tag = f, t
    sti, sti_tag = None, None
    if cash:
        for t in STI_TAGS:
            f = next((x for x in facts(docs.get(t)) if not x.get("start") and x["end"] == cash["end"]), None)
            if f: sti, sti_tag = f, t; break
    qs, ocf_tag = [], None
    for t in OCF_TAGS:
        q = quarters(facts(docs.get(t)))
        if q and (not qs or q[-1]["period_end"] > qs[-1]["period_end"]): qs, ocf_tag = q, t
    recent = []
    for x in reversed(qs):  # newest first, stop at a gap (keep consecutive quarters only)
        if recent and _days(x["period_end"], recent[-1]["period_start"]) > 10: break
        recent.append(x)
        if len(recent) == n_quarters: break
    recent.reverse()
    liquidity = (cash["val"] + (sti["val"] if sti else 0)) if cash else None
    avg_q = sum(x["value"] for x in recent) / len(recent) if recent else None
    last_q = recent[-1]["value"] if recent else None
    burn_avg = -avg_q if avg_q is not None and avg_q < 0 else None
    burn_last = -last_q if last_q is not None and last_q < 0 else None
    months = round(liquidity / (burn_avg / 3), 1) if liquidity is not None and burn_avg else None
    months_last = round(liquidity / (burn_last / 3), 1) if liquidity is not None and burn_last else None
    if cash is None or not recent: status = "insufficient_data"
    elif avg_q is not None and avg_q >= 0: status = "operating_cash_flow_positive"
    else: status = "burning_cash"
    notes = []
    if cash and _days(cash["end"], today) > STALE_DAYS: notes.append(f"latest balance sheet is {_days(cash['end'], today)} days old ({cash['end']}); the company may have stopped filing or filed late")
    if recent and cash and recent[-1]["period_end"] != cash["end"]: notes.append(f"latest operating cash flow quarter ends {recent[-1]['period_end']}, balance sheet {cash['end']}")
    if recent and len(recent) < n_quarters: notes.append(f"only {len(recent)} consecutive quarter(s) of operating cash flow found")
    if any(x["derived"] for x in recent): notes.append("some quarters are derived by subtracting year-to-date values")
    if cash_tag and cash_tag != CASH_TAGS[0]: notes.append(f"cash uses {cash_tag} (includes restricted cash where reported)")
    if status == "operating_cash_flow_positive": notes.append("average operating cash flow is positive, so no burn-based runway is computed")
    c10 = str(cik).zfill(10)
    rec = {"key": f"runway:{int(cik)}", "cik": c10, "company": name, "ticker": ticker, "status": status,
           "cash_and_equivalents": _point(cash, cash_tag), "short_term_investments": _point(sti, sti_tag),
           "cash_as_of": cash["end"] if cash else None, "liquidity": liquidity,
           "quarterly_operating_cash_flow": recent, "operating_cash_flow_tag": ocf_tag,
           "avg_quarterly_burn": round(burn_avg) if burn_avg else None, "last_quarter_burn": round(burn_last) if burn_last else None,
           "runway_months_estimate": months, "runway_months_last_quarter": months_last, "quarters_used": len(recent),
           "currency": "USD", "label": LABEL, "notes": notes,
           "url": FILINGS.format(cik=c10), "data_url": API.format(cik=c10, tag=cash_tag or CASH_TAGS[0]), "source": SOURCE}
    rec["date"] = rec["cash_as_of"]
    who = name or ticker or c10
    rec["title"] = (f"{who}: est. runway {months} months (ESTIMATE, cash as of {rec['cash_as_of']})" if months is not None
                    else f"{who}: {status.replace('_', ' ')} (cash as of {rec['cash_as_of'] or 'n/a'})")
    return rec


class RunwayClient(SECClient):
    def concept(self, cik: str, tag: str) -> dict | None:
        r = self.request("GET", API.format(cik=str(cik).zfill(10), tag=tag))
        if r.status_code == 404: return None
        r.raise_for_status(); return r.json()

    def tickers(self) -> list[dict]:
        if not hasattr(self, "_tk"): self._tk = list(self.get_json(TICKERS).values())
        return self._tk


def resolve(client: RunwayClient, company: str) -> tuple[str, str | None, str | None]:
    """Ticker, CIK (digits) or company name -> (cik, name, ticker). Raises ValueError when nothing matches."""
    s = (company or "").strip()
    if not s: raise ValueError("company is required (ticker, CIK or name)")
    rows = client.tickers()
    if re.fullmatch(r"(?i)(cik)?\s*0*\d{1,10}", s):
        cik = int(re.sub(r"\D", "", s))
        r = next((r for r in rows if int(r["cik_str"]) == cik), None)
        return str(cik), (r or {}).get("title"), (r or {}).get("ticker")
    r = next((r for r in rows if r["ticker"].upper() == s.upper()), None)
    if not r:
        low = s.lower()
        cands = [r for r in rows if low in r["title"].lower()]
        r = next((x for x in cands if x["title"].lower().startswith(low)), cands[0] if cands else None)
    if not r: raise ValueError(not_registered_message(s))
    return str(r["cik_str"]), r["title"], r["ticker"]


def runway(client: RunwayClient, company: str, today: str | None = None, n_quarters: int = 4) -> dict:
    cik, name, ticker = resolve(client, company)
    docs = {t: client.concept(cik, t) for t in CASH_TAGS + OCF_TAGS}
    docs.update({t: client.concept(cik, t) for t in STI_TAGS})
    if not any(docs.get(t) for t in CASH_TAGS + OCF_TAGS):
        raise ValueError(f"{name or company!r} (CIK {cik}) has no XBRL cash or operating cash flow data on SEC EDGAR (not a US filer, too new, or files without XBRL)")
    return estimate(cik, name, ticker, docs, today=today, n_quarters=n_quarters)


def search(client: RunwayClient, companies, max_quarters: int = 4, today: str | None = None) -> list[dict]:
    """One runway estimate per company (ticker, CIK or name); unknown companies come back as {company, error}."""
    out = []
    for c in ([companies] if isinstance(companies, str) else list(companies or [])):
        try: out.append(runway(client, c, today=today, n_quarters=max(1, min(int(max_quarters), 8))))
        except ValueError as e: out.append({"company": c, "error": str(e)})
    return out


def store(path: str) -> ItemStore:
    return ItemStore(path, "runway", TRACKED, new_kind="new_company")


def run_watch(client: RunwayClient, st: ItemStore, watch: str, companies) -> dict:
    """Snapshot runway estimates for a list of companies; changes when a new balance sheet or quarter is reported."""
    rows = [r for r in search(client, companies) if "key" in r]
    info = st.ingest(watch, rows, query={"companies": list(companies) if not isinstance(companies, str) else [companies]})
    info["changes_detail"] = st.changes(watch=watch, run_id=info["run_id"])
    return info
