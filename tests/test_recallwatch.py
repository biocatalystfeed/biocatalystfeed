"""recallwatch: FDA drug recalls from openFDA drug enforcement reports (offline)."""
import pytest
from recallwatch import core as c

R1 = {"status": "Ongoing", "city": "Hauppauge", "state": "NY", "country": "United States", "classification": "Class II",
      "openfda": {"application_number": ["ANDA202882"], "brand_name": ["PANTOPRAZOLE SODIUM"], "generic_name": ["PANTOPRAZOLE"],
                  "manufacturer_name": ["Example Labeler Inc."], "product_ndc": ["72865-230", "72865-229"],
                  "product_type": ["HUMAN PRESCRIPTION DRUG"], "route": ["ORAL"]},
      "product_type": "Drugs", "event_id": "100241", "recalling_firm": "Example Pharma Inc.", "address_1": "1 Main St",
      "postal_code": "11788-3925", "voluntary_mandated": "Voluntary: Firm initiated", "distribution_pattern": "Nationwide in the USA",
      "recall_number": "D-0197-2027", "product_description": "Pantoprazole Sodium Delayed Release Tablets, USP, 40 mg, 1000-count bottle",
      "product_quantity": "7,212 bottles", "reason_for_recall": "Discoloration: unusual tablet appearance.",
      "recall_initiation_date": "20261027", "center_classification_date": "20261201", "report_date": "20261209",
      "code_info": "Lot # 1"}
R2 = {"status": "Ongoing", "classification": "Not Yet Classified", "event_id": "100300", "recall_number": "N/A",
      "recalling_firm": "Other Co", "product_description": "Phytonadione Injectable Emulsion, USP, 10 mg/mL",
      "reason_for_recall": "Presence of particulate matter.", "recall_initiation_date": "20261120", "report_date": "20261209"}


class Fake:
    def __init__(self, rows): self.rows, self.calls = rows, []
    def query(self, path, search, max_records=500, sort=None):
        self.calls.append((path, search, max_records, sort)); return [dict(r) for r in self.rows][:max_records]


def test_normalize_fields_and_privacy():
    r = c.normalize(R1)
    assert r["recall_number"] == "D-0197-2027" and r["classification"] == "Class II" and r["status"] == "Ongoing"
    assert r["report_date"] == "2026-12-09" and r["initiated_date"] == "2026-10-27" and r["classified_date"] == "2026-12-01"
    assert r["date"] == "2026-12-09" and r["applications"] == ["ANDA202882"] and r["brand_names"] == ["PANTOPRAZOLE SODIUM"]
    assert r["product_type"] == "HUMAN PRESCRIPTION DRUG" and r["termination_date"] is None
    assert "D-0197-2027" in r["url"] and r["source"] == c.SOURCE
    assert r["title"] == "Class II recall 2026-12-09 Example Pharma Inc. (PANTOPRAZOLE SODIUM)"
    flat = repr(r)
    assert "1 Main St" not in flat and "11788" not in flat  # street address / postal code not copied
    u = c.normalize(R2)
    assert u["recall_number"] is None and "event_id" in u["url"] and u["title"].startswith("Not Yet Classified recall")


def test_key_stable_when_recall_number_assigned():
    a = c.normalize(R2)
    b = c.normalize(dict(R2, recall_number="D-0201-2027", classification="Class II"))
    assert a["key"] == b["key"]
    assert c.normalize(R1)["key"] != a["key"]


def test_build_search():
    s = c.build_search("2026-11-01", "2026-12-16", "report", firm=["Pfizer"], drug="semaglutide",
                       application=["NDA 021402"], classification=["1", "class ii"], status=["ongoing"], rx_only=True)
    assert s.startswith("report_date:[20261101+TO+20261216]")
    assert '(recalling_firm:"Pfizer"+openfda.manufacturer_name:"Pfizer")' in s
    assert 'openfda.generic_name:"semaglutide"' in s and 'product_description:"semaglutide"' in s
    assert "(openfda.application_number:*021402)" in s
    assert '(classification:"Class+I"+classification:"Class+II")' in s and '(status:"Ongoing")' in s
    assert 'openfda.product_type:"HUMAN+PRESCRIPTION+DRUG"' in s
    assert c.build_search(date_by="initiated").startswith("recall_initiation_date:")
    for bad in (dict(classification="Class IV"), dict(status="Open"), dict(application="abc"), dict(date_by="x")):
        with pytest.raises(ValueError): c.build_search(**bad)


def test_search_keyword_exclude_and_recent_days():
    f = Fake([R1, R2])
    rows = c.search(f, keyword="particulate", max_records=10)
    assert [r["event_id"] for r in rows] == ["100300"] and f.calls[-1][2] == 1000 and f.calls[-1][3] == "report_date:desc"
    rows = c.search(f, exclude=["pantoprazole"])
    assert [r["event_id"] for r in rows] == ["100300"]
    c.search(f, recent_days=30, today_="2026-12-16")
    assert f.calls[-1][1].startswith("report_date:[20261116+TO+")
    c.search(f, date_by="classified")
    assert f.calls[-1][3] == "center_classification_date:desc"


def test_watch_reports_new_and_status_changes(tmp_path):
    st = c.store(str(tmp_path / "w.db"))
    info = c.run_watch(Fake([R1]), st, "rx", today_="2026-12-16")
    assert info["baseline"] and info["changes"] == 0
    info = c.run_watch(Fake([dict(R1, status="Terminated", termination_date="20261215"),
                             dict(R2, recall_number="D-0201-2027", classification="Class II")]), st, "rx", today_="2026-12-16")
    kinds = sorted(x["kind"] for x in info["changes_detail"])
    assert kinds == ["new_recall", "status_change", "termination_date_change"]


def test_cli_and_watch_registry():
    from biocatalystfeed import cli
    from biowatch import watches
    assert cli.TOOLS["recalls"] == "recallwatch.cli" and cli.ALIASES["recallwatch"] == "recalls"
    assert watches.TOOLS["recall"] == ("recalls", "snapshot_recalls", "recall_changes_since")
