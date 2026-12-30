"""FAERS aggregate counts and SPL label sections (offline + optional live smoke)."""
import os
import pytest
from faerswatch import core as faers
from labelwatch import core as labels


class FakeFDA:
    def __init__(self):
        self.calls = []

    def count_total(self, path, search):
        self.calls.append(("total", path, search))
        if "serious:1" in search: return 12
        return 40

    def count_field(self, path, search, field, limit=10):
        self.calls.append(("count", path, search, field, limit))
        return [{"term": "NAUSEA", "count": 9}, {"term": "HEADACHE", "count": 4}]

    def query(self, path, search, max_records=500, sort=None):
        self.calls.append(("query", path, search, max_records, sort))
        return [{
            "set_id": "27f15fac-7d98-4114-a2ec-92494a91da98",
            "id": "abc",
            "version": "12",
            "effective_time": "20261223",
            "boxed_warning": ["WARNING: RISK OF THYROID C-CELL TUMORS"],
            "indications_and_usage": ["indicated as an adjunct to diet"],
            "adverse_reactions": ["nausea vomiting"],
            "openfda": {"brand_name": ["OZEMPIC"], "generic_name": ["SEMAGLUTIDE"],
                        "manufacturer_name": ["Novo Nordisk"], "application_number": ["NDA209637"]},
            "patient": "SHOULD NOT APPEAR",
        }][:max_records]


def test_faers_search_and_aggregate_only():
    s = faers.build_search("semaglutide", since="2026-01-01", until="2026-12-30")
    assert 'patient.drug.medicinalproduct:"semaglutide"' in s
    assert "receivedate:[20260101+TO+20261230]" in s
    rec = faers.summary(FakeFDA(), "semaglutide", recent_days=30, today_="2026-12-30", top=5)
    assert rec["total"] == 40 and rec["serious"] == 12
    assert rec["top_reactions"][0] == {"term": "NAUSEA", "count": 9}
    assert "voluntary" in rec["caveat"].lower() and "incidence" in rec["caveat"].lower()
    blob = repr(rec).lower()
    assert "safetyreportid" not in blob and "patientonsetage" not in blob
    with pytest.raises(ValueError):
        faers.build_search("  ")


def test_label_sections_and_dailymed_link():
    q = labels.build_search(drug="Ozempic")
    assert 'openfda.brand_name:"Ozempic"' in q
    rows = labels.search(FakeFDA(), drug="Ozempic", max_records=1)
    r = rows[0]
    assert r["brand_name"] == "OZEMPIC" and r["effective_time"] == "2026-12-23"
    assert "boxed_warning" in r["sections"] and "indications_and_usage" in r["sections"]
    assert r["url"].startswith("https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid=")
    assert "patient" not in r
    with pytest.raises(ValueError):
        labels.build_search()


def test_cli_and_mcp_tools_not_hosted():
    import asyncio
    from pathlib import Path
    from biocatalystfeed import cli
    from trialwatch import mcp_server as m
    assert cli.TOOLS["faers"] == "faerswatch.cli" and cli.TOOLS["drug-label"] == "labelwatch.cli"
    tools = {t.name: t.description for t in asyncio.run(m.mcp.list_tools())}
    assert "fda_faers_counts" in tools and "fda_drug_label" in tools
    assert "voluntary" in tools["fda_faers_counts"].lower()
    assert "DailyMed" in tools["fda_drug_label"]
    root = Path(__file__).resolve().parents[1]
    hosted = "\n".join((root / "worker" / "src" / n).read_text() for n in
                       ("index.js", "wave1.js", "wave2.js", "regulatory.js"))
    assert "fda_faers_counts:" not in hosted and "fda_drug_label:" not in hosted


@pytest.mark.skipif(not os.environ.get("TRIALWATCH_LIVE"), reason="live API")
def test_live_faers_and_label_smoke():
    from fdawatch.client import OpenFDAClient
    c = OpenFDAClient()
    rec = faers.summary(c, "semaglutide", top=5)
    assert rec["total"] > 0 and rec["serious"] <= rec["total"]
    assert rec["top_reactions"] and rec["caveat"]
    assert "safetyreportid" not in rec
    rows = labels.search(c, drug="Ozempic", max_records=1)
    assert rows and rows[0]["url"] and rows[0]["sections"]
