"""runwaywatch: cash runway ESTIMATE from SEC XBRL companyconcept data (offline)."""
import pytest
from runwaywatch import core as c


def fact(val, end, start=None, form="10-Q", filed=None, fy=2026, fp="Q3", accn="0001-26-000001"):
    f = {"val": val, "end": end, "form": form, "filed": filed or end, "fy": fy, "fp": fp, "accn": accn}
    if start: f["start"] = start
    return f


def doc(*fs): return {"units": {"USD": list(fs)}}


CASH = doc(fact(300e6, "2025-12-31", form="10-K", fp="FY"), fact(250e6, "2026-03-31"), fact(200e6, "2026-06-30"),
           fact(160e6, "2026-09-30", filed="2026-11-05"), fact(1e9, "2026-09-30", form="8-K"))  # 8-K ignored
STI = doc(fact(40e6, "2026-09-30"), fact(55e6, "2026-06-30"))
# FY2025 10-K (12 months), then FY2026 YTD 3 / 6 / 9 months: quarters -45, -50, -40 (derived), Q4 2025 = -150 - (-110)
OCF = doc(fact(-110e6, "2025-09-30", start="2025-01-01"), fact(-150e6, "2025-12-31", start="2025-01-01", form="10-K", fp="FY"),
          fact(-45e6, "2026-03-31", start="2026-01-01"), fact(-95e6, "2026-06-30", start="2026-01-01"),
          fact(-135e6, "2026-09-30", start="2026-01-01"),
          fact(-30e6, "2025-12-31", start="2025-10-01", form="10-K", filed="2026-02-01"))  # superseded by later filing below
OCF["units"]["USD"].append(fact(-40e6, "2025-12-31", start="2025-10-01", form="10-K", filed="2026-03-01"))


def test_facts_keep_latest_filing_and_periodic_forms():
    fs = c.facts(OCF)
    q4 = [f for f in fs if f.get("start") == "2025-10-01"]
    assert len(q4) == 1 and q4[0]["val"] == -40e6
    assert all(f["form"] != "8-K" for f in c.facts(CASH))


def test_quarters_direct_and_derived():
    qs = c.quarters(c.facts(OCF))
    by_end = {q["period_end"]: q for q in qs}
    assert by_end["2025-12-31"]["value"] == -40e6 and by_end["2025-12-31"]["derived"] is False
    assert by_end["2026-03-31"]["value"] == -45e6 and by_end["2026-03-31"]["derived"] is False
    assert by_end["2026-06-30"]["value"] == -50e6 and by_end["2026-06-30"]["derived"] is True
    assert by_end["2026-09-30"]["value"] == -40e6 and by_end["2026-09-30"]["period_start"] == "2026-06-30"


def test_estimate_runway_arithmetic_and_labels():
    r = c.estimate("1607678", "Example Bio Inc", "EXBI", {"CashAndCashEquivalentsAtCarryingValue": CASH,
                   "ShortTermInvestments": STI, "NetCashProvidedByUsedInOperatingActivities": OCF}, today="2026-12-16")
    assert r["cash_as_of"] == "2026-09-30" and r["cash_and_equivalents"]["value"] == 160e6
    assert r["short_term_investments"]["value"] == 40e6 and r["liquidity"] == 200e6
    assert [q["value"] for q in r["quarterly_operating_cash_flow"]] == [-40e6, -45e6, -50e6, -40e6]
    assert r["avg_quarterly_burn"] == 43750000 and r["last_quarter_burn"] == 40000000
    assert r["runway_months_estimate"] == round(200e6 / (43.75e6 / 3), 1) == 13.7
    assert r["runway_months_last_quarter"] == 15.0
    assert r["status"] == "burning_cash" and r["quarters_used"] == 4
    assert "ESTIMATE" in r["label"] and "not investment advice" in r["label"].lower()
    assert r["title"].startswith("Example Bio Inc: est. runway 13.7 months (ESTIMATE")
    assert r["key"] == "runway:1607678" and r["cik"] == "0001607678" and "0001607678" in r["url"]
    assert any("derived" in n for n in r["notes"])


def test_positive_cash_flow_and_missing_data():
    pos = doc(fact(20e6, "2026-03-31", start="2026-01-01"), fact(50e6, "2026-06-30", start="2026-01-01"))
    r = c.estimate("1", "Cashflow Co", None, {"CashAndCashEquivalentsAtCarryingValue": CASH, "NetCashProvidedByUsedInOperatingActivities": pos}, today="2026-12-16")
    assert r["status"] == "operating_cash_flow_positive" and r["runway_months_estimate"] is None and r["avg_quarterly_burn"] is None
    e = c.estimate("2", "Empty Co", None, {}, today="2026-12-16")
    assert e["status"] == "insufficient_data" and e["liquidity"] is None and e["runway_months_estimate"] is None


def test_stale_balance_sheet_and_gap_handling():
    old_cash = doc(fact(100e6, "2025-03-31"))
    gap = doc(fact(-10e6, "2024-03-31", start="2024-01-01"), fact(-20e6, "2025-03-31", start="2025-01-01"))
    r = c.estimate("3", "Stale Co", None, {"CashAndCashEquivalentsAtCarryingValue": old_cash, "NetCashProvidedByUsedInOperatingActivities": gap}, today="2026-12-16")
    assert r["quarters_used"] == 1 and r["runway_months_estimate"] == 15.0
    assert any("days old" in n for n in r["notes"]) and any("only 1 consecutive" in n for n in r["notes"])


class Fake:
    def __init__(self): self.calls = []
    def tickers(self): return [{"cik_str": 1607678, "ticker": "EXBI", "title": "Example Bio Inc"}, {"cik_str": 99, "ticker": "OTHR", "title": "Other Example Therapeutics"}]
    def concept(self, cik, tag):
        self.calls.append((cik, tag))
        return {"CashAndCashEquivalentsAtCarryingValue": CASH, "ShortTermInvestments": STI, "NetCashProvidedByUsedInOperatingActivities": OCF}.get(tag) if cik == "1607678" else None


def test_resolve_and_search():
    f = Fake()
    assert c.resolve(f, "exbi") == ("1607678", "Example Bio Inc", "EXBI")
    assert c.resolve(f, "CIK0001607678")[0] == "1607678"
    assert c.resolve(f, "other example")[2] == "OTHR"
    with pytest.raises(ValueError): c.resolve(f, "Nonexistent Private Co")
    rows = c.search(f, ["EXBI", "OTHR", "Nonexistent Private Co"], today="2026-12-16")
    assert rows[0]["runway_months_estimate"] == 13.7
    assert "error" in rows[1] and "no XBRL" in rows[1]["error"]
    assert "error" in rows[2]
    assert all(call[0] in ("1607678", "99") for call in f.calls)


def test_watch_detects_new_balance_sheet(tmp_path):
    st = c.store(str(tmp_path / "w.db"))
    a = st.ingest("w", [c.estimate("1", "A", "A", {"CashAndCashEquivalentsAtCarryingValue": doc(fact(100e6, "2026-06-30")),
                                                   "NetCashProvidedByUsedInOperatingActivities": doc(fact(-30e6, "2026-06-30", start="2026-04-01"))}, today="2026-12-16")])
    b = st.ingest("w", [c.estimate("1", "A", "A", {"CashAndCashEquivalentsAtCarryingValue": doc(fact(80e6, "2026-09-30")),
                                                   "NetCashProvidedByUsedInOperatingActivities": doc(fact(-20e6, "2026-09-30", start="2026-07-01"))}, today="2026-12-16")])
    assert a["baseline"] and b["changes"] >= 3
    kinds = {x["kind"] for x in st.changes(watch="w")}
    assert {"cash_as_of_change", "liquidity_change", "runway_months_estimate_change"} <= kinds


def test_mcp_tool_registered():
    from trialwatch import mcp_server as m
    import asyncio
    names = {t.name for t in asyncio.run(m.mcp.list_tools())}
    assert {"cash_runway", "snapshot_cash_runway", "cash_runway_changes_since"} <= names
