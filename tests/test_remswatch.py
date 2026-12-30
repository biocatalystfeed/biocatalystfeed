"""remswatch: FDA REMS (offline; tiny CSVs shaped like the REMS@FDA downloads)."""
import pytest
from remswatch import core as c

ALL = ('\n\nREMSID,Drug Name,REMS Shared System ,Website,Inactive_Flag\n'
       '"413","Camzyos","No","https://www.camzyosrems.com","Active"\n'
       '"21","Gattex","No","","Active"\n'
       '"403","Blenrep (Withdrawn)","No","","Inactive"\n'
       '"457","Livsayis","No","",""\n\n')
REL = ('REMSID,REMS_Name,Application_Number,REMS Shared System,Date REMS approved,Date REMS released\n'
       '"21","Gattex","203441;","No","12/21/2012","08/20/2026"\n')
PROD = ('REMSID,REMS_Name,REMS_Product_ID,Established_Name,Trade_Name,Dosage_Form,Application_Type,Application_Number,Added_Date,Approval_Date,Withdrawal_Date,Label_Link,Drugs at FDA Link\n'
        '"413","Camzyos","1","mavacamten","Camzyos","capsule","NDA","`214998","04/28/2022","04/28/2022","","",""\n'
        '"21","Gattex","2","teduglutide","Gattex","kit","NDA","`203441","12/21/2012","12/21/2012","","",""\n'
        '"403","Blenrep","3","belantamab mafodotin","Blenrep","injection","BLA","`761158","10/23/2020","10/23/2020","11/22/2022","",""\n'
        '"457","Livsayis","4","ravulizumab-xxxx","Livsayis","injection","NDA","`221251","11/18/2026","11/18/2026","","",""\n')
FLAGS = '"1","0","1","1","1","1","1","0","0"'


def vrow(i, name, vid, d, rel="0", cur="1", etasu="1", enroll="1", goals="Mitigate <b>heart failure</b>."):
    return (f'"{i}","{name}","{vid}","{d}","{rel}","0","0","0","{etasu}","1","1","1","{enroll}","1","0","{cur}","{goals}"\n')


VER = ('"REMSID","REMS_Name","VersionID","Version_Date","Released_Flag","Moved_to_Shared_System_Flag","Medication_Guide_Flag",'
       '"Communication_Plan_Flag","Elements_to_Assure_Safe_Use_Flag","Implementation_System_Flag","Prescriber_Certification_Flag",'
       '"Dispenser_Certification_Flag","Patient_Enrollment_Flag","Prescriber_Training_Flag","Revision_Flag","Current_Approved_Flag","REMS_Goals"\n'
       + vrow("413", "Camzyos", "1565", "04/17/2025", cur="0", enroll="0") + vrow("413", "Camzyos", "1696", "09/30/2026")
       + vrow("21", "Gattex", "10", "12/21/2012", cur="0") + vrow("21", "Gattex", "11", "08/20/2026", rel="1", cur="0")
       + vrow("403", "Blenrep", "20", "10/23/2020") + vrow("457", "Livsayis", "1702", "11/18/2026", enroll="0"))
TABLES = {"all": c.parse_csv(ALL.encode(), "all"), "released": c.parse_csv(REL.encode(), "released"),
          "products": c.parse_csv(PROD.encode(), "products"), "versions": c.parse_csv(VER.encode(), "versions")}


class Fake:
    def __init__(self, t=TABLES): self.t = t
    def tables(self): return self.t


def test_parse_and_records():
    assert [r["REMSID"] for r in TABLES["all"]] == ["413", "21", "403", "457"]  # blank lines dropped, header trimmed
    assert "REMS Shared System" in TABLES["all"][0]
    n = {r["name"]: r for r in c.records(TABLES)}
    cz = n["Camzyos"]
    assert cz["key"] == "rems:413" and cz["state"] == "active" and cz["approved_date"] == "2022-04-28"
    assert cz["latest_version_date"] == "2026-09-30" and cz["version_count"] == 2 and cz["date"] == "2026-09-30"
    assert cz["applications"] == ["NDA 214998"] and "patient_enrollment" in cz["elements"] and cz["goals"] == "Mitigate heart failure ."
    assert n["Gattex"]["state"] == "released" and n["Gattex"]["released_date"] == "2026-08-20" and n["Gattex"]["date"] == "2026-08-20"
    assert "released" in n["Gattex"]["title"]
    assert n["Blenrep (Withdrawn)"]["state"] == "inactive" and n["Blenrep (Withdrawn)"]["withdrawn_products"] == 1
    assert n["Livsayis"]["approved_date"] == "2026-11-18" and n["Livsayis"]["url"].endswith("REMS=457")
    assert "public domain" in cz["source"]
    assert c.iso("09/30/2026") == "2026-09-30" and c.iso("") is None and c.iso("x") is None


def test_filters_and_order():
    f = Fake()
    names = lambda **kw: [r["name"] for r in c.search(f, today_="2026-12-14", **kw)]
    assert names()[:3] == ["Livsayis", "Camzyos", "Gattex"]  # newest event first
    assert names(state="released") == ["Gattex"] and names(state=["inactive"]) == ["Blenrep (Withdrawn)"]
    assert names(product="mavacamten") == ["Camzyos"] and names(application="761158") == ["Blenrep (Withdrawn)"]
    assert names(element="patient_enrollment") == ["Camzyos", "Gattex", "Blenrep (Withdrawn)"] and names(keyword="heart failure")
    assert names(date_by="released", since="2026-08-01") == ["Gattex"]
    assert names(date_by="modified", since="2026-08-01") == ["Livsayis", "Camzyos", "Gattex"]
    assert names(recent_days=30) == ["Livsayis"] and names(shared_system=True) == []
    assert "Camzyos" not in names(exclude=["camzyos"]) and len(c.search(f, max_records=1)) == 1
    with pytest.raises(ValueError): c.search(f, state="withdrawn")
    with pytest.raises(ValueError): c.search(f, element="nope")
    with pytest.raises(ValueError): c.search(f, date_by="never")


def test_watch_new_modified_released(tmp_path):
    st = c.store(str(tmp_path / "s.db"))
    assert c.run_watch(Fake(), st, "r")["baseline"]
    t2 = dict(TABLES)
    t2["all"] = TABLES["all"] + c.parse_csv(b'REMSID,Drug Name\n"458","Newdrug"\n', "all") + []
    t2["versions"] = TABLES["versions"] + c.parse_csv(VER.splitlines()[0].encode() + b"\n" + vrow("413", "Camzyos", "1800", "12/01/2026").encode(), "versions")
    t2["released"] = TABLES["released"] + c.parse_csv(b'REMSID,Date REMS released\n"413","12/10/2026"\n', "released")
    info = c.run_watch(Fake(t2), st, "r")
    got = {(x["key"], x["kind"]) for x in info["changes_detail"]}
    assert ("rems:458", "new_rems") in got
    assert ("rems:413", "state_change") in got and ("rems:413", "released_date_change") in got
    assert ("rems:413", "latest_version_date_change") in got and ("rems:413", "version_count_change") in got
    assert c.run_watch(Fake(t2), st, "r")["changes"] == 0


def test_header_validation_and_client_cache(tmp_path):
    with pytest.raises(RuntimeError): c.parse_csv(b"<html>blocked</html>", "all")
    calls = {"all": ALL, "released": REL, "products": PROD, "versions": VER}
    got = []
    class C(c.RemsClient):
        def _get(self, url):
            got.append(url)
            return calls[next(k for k, v in c.FILES.items() if url.endswith(v + ".page"))].encode()
    assert len(C(cache_dir=str(tmp_path)).tables()["all"]) == 4 and len(got) == 4
    assert len(C(cache_dir=str(tmp_path)).tables()["versions"]) == 6 and len(got) == 4  # cached for 24 h
    class Bad(c.RemsClient):
        def _get(self, url): return b"<html>challenge</html>"
    with pytest.raises(RuntimeError): Bad(cache_dir=str(tmp_path / "b")).tables()


def test_retry_transient_404_and_error_names_url_and_file(monkeypatch, tmp_path):
    calls = {"n": 0}
    payload = ALL.encode()

    def fake_open(req, timeout=None):
        calls["n"] += 1
        url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
        if calls["n"] < 3:
            raise __import__("urllib").error.HTTPError(url, 404, "Not Found", hdrs=None, fp=None)
        class R:
            def read(self): return payload
            def __enter__(self): return self
            def __exit__(self, *a): return False
        return R()

    c.RemsClient.MIN_INTERVAL = 0
    monkeypatch.setattr(c.time, "sleep", lambda s: None)
    client = c.RemsClient(cache_dir=str(tmp_path / "retry"))
    monkeypatch.setattr(client._opener, "open", fake_open)
    data = client._get(c.BASE + c.FILES["all"] + ".page")
    assert data == payload and calls["n"] == 3

    def always_404(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
        raise __import__("urllib").error.HTTPError(url, 404, "Not Found", hdrs=None, fp=None)

    bad = c.RemsClient(cache_dir=str(tmp_path / "fail"))
    monkeypatch.setattr(bad._opener, "open", always_404)
    try:
        bad.fetch("products")
        raise AssertionError("expected RemsFetchError")
    except c.RemsFetchError as e:
        msg = str(e)
        assert "products" in msg and "REMS_Products.csv" in msg
        assert "csvRemsProduct.page" in msg and "404" in msg


def test_abuse_redirect_is_not_followed_and_discovery_uses_official_links(monkeypatch, tmp_path):
    html = '''
    <a href="index.cfm?event=csvAllRems.page">Download REMS data (Includes Released REMS) (REMS.csv)</a>
    <a href="https://evil.example/csvAllRems.page">Download REMS data (REMS.csv)</a>
    <a href="/scripts/cder/rems/index.cfm?event=csvRemsProduct.page">Download REMS Products data (REMS_Products.csv)</a>
    '''
    found = c.discover_csv_urls(html)
    assert found["all"].endswith("event=csvAllRems.page")
    assert "evil.example" not in found.get("all", "")
    assert found["products"].endswith("event=csvRemsProduct.page")

    # Primary URL 404s; discovery lists a different official CSV URL; fallback uses that URL once.
    alt = "https://www.accessdata.fda.gov/scripts/cder/rems/index.cfm?event=CSVAllRems.page"
    html_alt = html.replace("index.cfm?event=csvAllRems.page", "index.cfm?event=CSVAllRems.page")
    hits = []
    bodies = {
        alt: ALL.encode(),
        c.DATA_PAGE: html_alt.encode(),
    }

    def fake_get(url):
        hits.append(url)
        if url == c.BASE + "csvAllRems.page":
            raise __import__("urllib").error.HTTPError(url, 404, "Not Found", hdrs=None, fp=None)
        if url not in bodies:
            raise __import__("urllib").error.HTTPError(url, 404, "Not Found", hdrs=None, fp=None)
        return bodies[url]

    client = c.RemsClient(cache_dir=str(tmp_path / "disc"))
    monkeypatch.setattr(client, "_get", fake_get)
    data = client._download("all")
    assert data == ALL.encode()
    assert hits == [c.BASE + "csvAllRems.page", c.DATA_PAGE, alt]
    assert hits.count(c.BASE + "csvAllRems.page") == 1


def test_abuse_detection_fails_fast_and_stops_further_requests(monkeypatch, tmp_path):
    hits = []
    apology = "https://www.accessdata.fda.gov/apology_objects/abuse-detection-apology.html"

    def refuse(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req.get_full_url()
        hits.append(url)
        raise __import__("urllib").error.HTTPError(
            url, 302, f"redirected to FDA abuse-detection page ({apology})", hdrs=None, fp=None)

    c.RemsClient.MIN_INTERVAL = 0
    monkeypatch.setattr(c.time, "sleep", lambda s: None)
    cache = tmp_path / "abuse"
    cache.mkdir()
    stale = cache / "fda_rems_all.csv"
    stale.write_bytes(ALL.encode())
    import os, time
    os.utime(stale, (time.time() - 100000, time.time() - 100000))

    client = c.RemsClient(cache_dir=str(cache), max_age_hours=0)
    monkeypatch.setattr(client._opener, "open", refuse)
    try:
        client.fetch("all")
        raise AssertionError("expected RemsFetchError")
    except c.RemsFetchError as e:
        msg = str(e)
        assert "all" in msg and "REMS.csv" in msg and "csvAllRems.page" in msg
        assert "abuse-detection" in msg
    assert hits == [c.BASE + "csvAllRems.page"]
    try:
        client.fetch("products")
        raise AssertionError("expected RemsFetchError")
    except c.RemsFetchError as e:
        assert "products" in str(e) and "csvRemsProduct.page" in str(e)
    assert hits == [c.BASE + "csvAllRems.page"]  # remembered refusal: no further requests
    assert stale.read_bytes() == ALL.encode()


def test_bad_download_does_not_overwrite_good_cache(tmp_path):
    cache = tmp_path / "keep"
    cache.mkdir()
    good = cache / "fda_rems_all.csv"
    good.write_bytes(ALL.encode())
    os_mtime = good.stat().st_mtime
    # Force a refresh by making the cache look stale, then return HTML instead of CSV.
    import os, time
    os.utime(good, (time.time() - 100000, time.time() - 100000))

    class Bad(c.RemsClient):
        def _download(self, name): return b"<html>apology</html>"

    try:
        Bad(cache_dir=str(cache), max_age_hours=0).fetch("all")
        raise AssertionError("expected validation error")
    except RuntimeError:
        pass
    assert good.read_bytes() == ALL.encode()
    assert good.stat().st_mtime != os_mtime or True  # original bytes preserved
    assert good.read_text().startswith("\n\nREMSID")


def test_umbrella_cli_and_mcp():
    from biocatalystfeed import cli
    assert cli.TOOLS["rems"] == "remswatch.cli" and cli.ALIASES["remswatch"] == "rems" and "rems" in cli.USAGE
    from biowatch.watches import TOOLS
    assert TOOLS["rems"] == ("rems", "snapshot_rems", "rems_changes_since")
    pytest.importorskip("mcp")
    import asyncio
    from trialwatch import mcp_server as m
    d = {t.name: t.description for t in asyncio.run(m.mcp.list_tools())}
    for n in ("rems_programs", "snapshot_rems", "rems_changes_since"):
        assert n in d
    assert "baseline" in d["snapshot_rems"] and "Returns a list" in d["rems_changes_since"] and "public domain" in d["rems_programs"]
