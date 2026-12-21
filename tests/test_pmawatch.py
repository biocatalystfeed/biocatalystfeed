"""pmawatch: FDA device Premarket Approvals from openFDA device/pma (offline)."""
import pytest
from pmawatch import core as c

R1 = {
    "pma_number": "P260014", "supplement_number": "", "applicant": "Life Technologies Corporation",
    "street_1": "7335 Executive Way", "city": "Frederick", "state": "MD", "zip": "21704",
    "trade_name": "Oncomine Dx Express Test",
    "generic_name": "Next generation sequencing oncology panel, somatic or germline variant detection system",
    "product_code": "PQP", "advisory_committee": "PA", "advisory_committee_description": "Pathology",
    "supplement_type": "", "supplement_reason": "", "expedited_review_flag": "N",
    "date_received": "2026-03-23", "decision_date": "2026-12-02", "decision_code": "APPR",
    "ao_statement": "Approval for the Oncomine Dx Express Test as a companion diagnostic for targeted therapy.",
}
R2 = {
    "pma_number": "P190032", "supplement_number": "S031", "applicant": "Foundation Medicine, Inc.",
    "trade_name": "FoundationOne Liquid CDx", "generic_name": "NGS companion diagnostic",
    "product_code": "PQP", "advisory_committee": "PA", "advisory_committee_description": "Pathology",
    "supplement_type": "Panel Track",
    "supplement_reason": "Labeling Change - Indications/instructions/shelf life/tradename",
    "expedited_review_flag": "Y", "date_received": "2026-05-01", "decision_date": "2026-11-16",
    "decision_code": "APPR", "ao_statement": "Approval for expanded indication.",
}


class Fake:
    def __init__(self, rows): self.rows, self.calls = rows, []
    def query(self, path, search, max_records=500, sort=None):
        self.calls.append((path, search, max_records, sort))
        return [dict(r) for r in self.rows][:max_records]


def test_normalize_fields_and_privacy():
    r = c.normalize(R1)
    assert r["key"] == "pma:P260014" and r["is_original"] is True and r["supplement_number"] is None
    assert r["decision_date"] == "2026-12-02" and r["date"] == "2026-12-02" and r["date_received"] == "2026-03-23"
    assert r["decision_code"] == "APPR" and r["expedited_review"] is False
    assert r["url"] == "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpma/pma.cfm?id=P260014"
    assert r["source"] == c.SOURCE and r["title"].startswith("Original PMA P260014 APPR 2026-12-02")
    flat = repr(r)
    assert "7335 Executive Way" not in flat and "21704" not in flat
    s = c.normalize(R2)
    assert s["key"] == "pma:P190032S031" and s["is_original"] is False and s["expedited_review"] is True
    assert s["supplement_type"] == "Panel Track" and "P190032S031" in s["url"]


def test_build_search():
    s = c.build_search("2026-01-01", "2026-12-21", applicant=["Foundation Medicine"], device="Oncomine",
                       pma_number=["P260014", "P190032S031"], committee=["PA"], decision_code=["appr"],
                       expedited_only=True)
    assert s.startswith("decision_date:[20260101+TO+20261221]")
    assert '(applicant:"Foundation+Medicine")' in s
    assert 'trade_name:"Oncomine"+generic_name:"Oncomine"+ao_statement:"Oncomine"' in s
    assert "(pma_number:P260014+(pma_number:P190032+AND+supplement_number:S031))" in s
    assert '(supplement_number:""+supplement_type.exact:"Panel+Track")' in s
    assert "expedited_review_flag:Y" in s
    assert 'supplement_number:""' in c.build_search(originals_only=True)
    assert "supplement_number" not in c.build_search(major_only=False)
    for bad in (dict(date_by="x"), dict(pma_number="BAD123")):
        with pytest.raises(ValueError): c.build_search(**bad)


def test_search_keyword_exclude_and_recent_days():
    f = Fake([R1, R2])
    rows = c.search(f, keyword="companion diagnostic", max_records=10)
    assert [r["pma_number"] for r in rows] == ["P260014", "P190032"]
    rows = c.search(f, exclude=["Oncomine"])
    assert [r["pma_number"] for r in rows] == ["P190032"]
    c.search(f, recent_days=30, today_="2026-12-21")
    assert f.calls[-1][1].startswith("decision_date:[20261121+TO+")
    c.search(f, date_by="received", include_all_supplements=True)
    assert f.calls[-1][3] == "date_received:desc"


def test_watch_reports_new_and_changes(tmp_path):
    st = c.store(str(tmp_path / "w.db"))
    info = c.run_watch(Fake([R1]), st, "cdx", today_="2026-12-21")
    assert info["baseline"] and info["changes"] == 0
    info = c.run_watch(Fake([dict(R1, decision_code="APWD"), R2]), st, "cdx", today_="2026-12-21")
    kinds = sorted(x["kind"] for x in info["changes_detail"])
    assert kinds == ["decision_code_change", "new_pma"]


def test_cli_and_watch_registry():
    from biocatalystfeed import cli
    from biowatch import watches
    assert cli.TOOLS["pma"] == "pmawatch.cli" and cli.ALIASES["pmawatch"] == "pma"
    assert watches.TOOLS["pma"] == ("pma", "snapshot_fda_device_pma", "fda_device_pma_changes_since")
