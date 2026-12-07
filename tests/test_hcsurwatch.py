"""hcsurwatch: Health Canada Submissions Under Review (offline; a tiny workbook shaped like Health Canada's SUR Excel)."""
import io, zipfile
import pytest
from hcsurwatch import core as c

CLS = "Submission 'Class': "
REVIEW_HEAD = ["Medicinal Ingredient(s)", "Company Name (available for submissions accepted into review on or after October 1, 2018)",
               "Therapeutic Area", CLS + "New active substance?", CLS + "Being reviewed under the Priority Review Policy?",
               "Year, Month Accepted into Review*\n*note this may display as yyyy-mm-01"]
DONE_HEAD = ["Submission Control Number", "Medicinal Ingredient(s)", "Company Name", "Therapeutic Area", CLS + "New active substance?",
             CLS + "Biosimilar?", CLS + "Reviewed under the Access Consortium: New Active Substance Work Sharing Initiative?",
             "Date Accepted into Review", "Outcome of Submission (Hyperlinked if applicable)", "Date Submission Concluded"]
# Excel serials: 46235 = 2026-08-01, 46143 = 2026-05-01, 46014 = 2025-12-23, 46300 = 2026-10-05, 46304 = 2026-10-09, 45904 = 2025-09-04
SHEETS = {
    "New drug sub's under review": [["Drug and Health Product Submissions Under Review (SUR): New Drug Submissions Under Review"],
                                    ["(version: 2026-10-31)"], REVIEW_HEAD,
                                    ["Acoramidis hydrochloride", "BRIDGEBIO EUROPE B.V.", "Cardiac therapy", "ü", None, "46143"],
                                    ["Rusfertide", "TAKEDA CANADA INC", "Other hematological agents", "ü", "ü", "46235"]],
    "New drug sub's completed": [["(version: 2026-10-31)"], DONE_HEAD,
                                 ["301707", "Icotrokinra", "JANSSEN INC", "Immunosuppressants", "ü", None, "ü", "46014", "Cancelled by sponsor", "46300"],
                                 ["299917", "(18F)PSMA-1007", "CENTRE FOR PROBE DEVELOPMENT", "Diagnostic radiopharmaceuticals", "ü", None, None,
                                  "45904", "Issued Notice of Compliance", "46304"],
                                 ["200001", "Exampleximab", "EXAMPLE BIO", "Antineoplastic agents", "ü", None, None, "45904",
                                  "Issued Notice of Non-compliance - Withdrawal", "46235"]],
    "Supplemental sub's under review": [["(version: 2026-10-31)"], REVIEW_HEAD[:3] + [REVIEW_HEAD[5]],
                                        ["Zanidatamab", "JAZZ PHARMACEUTICALS IRELAND LIMITED", "Antineoplastic agents", "46143"]],
}


def _xlsx(sheets: dict) -> bytes:
    """Write a minimal .xlsx (shared strings for text, numbers inline) with the stdlib."""
    ss, idx = [], {}
    def si(t):
        if t not in idx: idx[t] = len(ss); ss.append(t)
        return idx[t]
    col = lambda i: "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i]
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;")
    sheet_xml = []
    for rows in sheets.values():
        out = []
        for ri, r in enumerate(rows, 2):
            cells = "".join(f'<c r="{col(ci)}{ri}"><v>{v}</v></c>' if v.isdigit() else f'<c r="{col(ci)}{ri}" t="s"><v>{si(v)}</v></c>'
                            for ci, v in enumerate(r) if v is not None)
            out.append(f'<row r="{ri}">{cells}</row>')
        sheet_xml.append(f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{"".join(out)}</sheetData></worksheet>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' +
                   "".join(f'<sheet name="{esc(n)}" sheetId="{i + 2}" r:id="rId{i + 1}"/>' for i, n in enumerate(sheets)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
                   "".join(f'<Relationship Id="rId{i + 1}" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(len(sheets))) + "</Relationships>")
        for i, x in enumerate(sheet_xml): z.writestr(f"xl/worksheets/sheet{i + 1}.xml", x)
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' +
                   "".join(f"<si><t>{esc(t)}</t></si>" for t in ss) + "</sst>")
    return b.getvalue()


class Fake:
    def __init__(self, sheets=SHEETS): self.s = c.read_xlsx(_xlsx(sheets))
    def sheets(self): return self.s


def test_read_xlsx_and_records():
    s = c.read_xlsx(_xlsx(SHEETS))
    assert list(s) == list(SHEETS) and s["New drug sub's under review"][3][0] == "Acoramidis hydrochloride"
    n = {r["ingredients"]: r for r in c.records(Fake().sheets())}
    a = n["Acoramidis hydrochloride"]
    assert a["stage"] == "under_review" and a["submission"] == "NDS" and a["accepted"] == "2026-05" and a["date"] == "2026-05"
    assert a["company"] == "BRIDGEBIO EUROPE B.V." and a["new_active_substance"] and not a["priority"] and a["control_number"] is None
    assert a["key"] == "hcsur:review:NDS:acoramidis-hydrochloride:bridgebio-europe-b-v:2026-05" and a["list_version"] == "2026-10-31"
    assert "Open Government Licence - Canada" in a["source"] and a["url"].endswith("new-drug-submissions-under-review.html")
    i = n["Icotrokinra"]
    assert i["key"] == "hcsur:301707" and i["outcome"] == "cancelled" and i["concluded"] == "2026-10-05" and i["accepted"] == "2025-12-23"
    # the Access Consortium header also says "New Active Substance"; it must not double-count
    assert i["classes"] == ["new_active_substance", "access_consortium"] and "Cancelled by sponsor 2026-10-05" in i["title"]
    assert n["(18F)PSMA-1007"]["outcome"] == "approved" and n["Exampleximab"]["outcome"] == "negative"
    z = n["Zanidatamab"]
    assert z["submission"] == "SNDS" and z["accepted"] == "2026-05" and z["company"].startswith("JAZZ")
    assert c.outcome("Issued Notice of Compliance under the NOC/c Guidance") == "approved" and c.outcome("Interim Order expired") == "other"
    assert c.outcome("Authorized under Interim Order") == "approved" and c.outcome(None) is None


def test_filters_and_order():
    f = Fake()
    names = lambda **kw: [r["ingredients"] for r in c.search(f, today_="2026-12-07", **kw)]
    assert names()[:2] == ["(18F)PSMA-1007", "Icotrokinra"]  # newest event first
    assert names(stage="under_review") == ["Rusfertide", "Zanidatamab", "Acoramidis hydrochloride"] or \
        names(stage="under_review") == ["Rusfertide", "Acoramidis hydrochloride", "Zanidatamab"]
    assert names(outcome=["cancelled", "negative"]) == ["Icotrokinra", "Exampleximab"]
    assert names(company="takeda") == ["Rusfertide"] and names(ingredient="zanidatamab") == ["Zanidatamab"]
    assert names(priority=True) == ["Rusfertide"] and names(submission="SNDS") == ["Zanidatamab"]
    assert names(keyword="cancelled") == ["Icotrokinra"] and "Icotrokinra" not in names(exclude=["janssen"])
    assert names(since="2026-08-01", until="2026-08-31") == ["Rusfertide", "Exampleximab"] or \
        names(since="2026-08-01", until="2026-08-31") == ["Exampleximab", "Rusfertide"]
    assert names(recent_days=70) == ["(18F)PSMA-1007", "Icotrokinra"]
    assert len(c.search(f, max_records=1)) == 1
    with pytest.raises(ValueError): c.search(f, stage="approved")
    with pytest.raises(ValueError): c.search(f, outcome="maybe")


def test_watch_new_entries_and_outcome_change(tmp_path):
    st = c.store(str(tmp_path / "s.db"))
    assert c.run_watch(Fake(), st, "ca")["baseline"]
    s2 = {k: [list(r) for r in v] for k, v in SHEETS.items()}
    s2["New drug sub's under review"].append(["Linvoseltamab", "REGENERON CANADA COMPANY", "Antineoplastic agents", "ü", None, "46296"])
    s2["New drug sub's completed"][2][8] = "Issued Notice of Compliance"  # Icotrokinra outcome corrected
    info = c.run_watch(Fake(s2), st, "ca")
    got = {(x["key"], x["kind"]) for x in info["changes_detail"]}
    assert ("hcsur:review:NDS:linvoseltamab:regeneron-canada-company:2026-10", "new_entry") in got
    assert ("hcsur:301707", "outcome_change") in got
    assert c.run_watch(Fake(s2), st, "ca")["changes"] == 0


def test_xlsx_link_and_client_cache(tmp_path):
    html = ('<a href="/content/dam/hc-sc/x/submissions-under-review-2026-09.xlsx">old</a>'
            '<a href="/content/dam/hc-sc/x/submissions-under-review-2026-10.xlsx">Excel</a>')
    assert c.xlsx_link(html) == "https://www.canada.ca/content/dam/hc-sc/x/submissions-under-review-2026-10.xlsx"
    assert c.xlsx_link("<p>no file</p>") is None
    calls, data = [], _xlsx(SHEETS)
    class C(c.SURClient):
        def _get(self, url):
            calls.append(url)
            return html.encode() if url == c.OVERVIEW else data
    assert len(C(cache_dir=str(tmp_path)).sheets()) == 3 and len(calls) == 2
    assert len(C(cache_dir=str(tmp_path)).sheets()) == 3 and len(calls) == 2  # cached for 24 h
    class Bad(c.SURClient):
        def _get(self, url): return b"<html>no link</html>"
    with pytest.raises(RuntimeError): Bad(cache_dir=str(tmp_path / "b")).sheets()


def test_umbrella_cli_and_mcp():
    from biocatalystfeed import cli
    assert cli.TOOLS["health-canada-review"] == "hcsurwatch.cli" and cli.ALIASES["sur"] == "health-canada-review"
    assert "health-canada-review" in cli.USAGE
    from biowatch.watches import TOOLS
    assert TOOLS["hcsur"] == ("health-canada-review", "snapshot_health_canada_submissions", "health_canada_submission_changes_since")
    pytest.importorskip("mcp")
    import asyncio
    from trialwatch import mcp_server as m
    d = {t.name: t.description for t in asyncio.run(m.mcp.list_tools())}
    for n in ("health_canada_submissions", "snapshot_health_canada_submissions", "health_canada_submission_changes_since"):
        assert n in d
    assert "baseline" in d["snapshot_health_canada_submissions"] and "Returns a list" in d["health_canada_submission_changes_since"]
    assert "Open" in d["health_canada_submissions"]
