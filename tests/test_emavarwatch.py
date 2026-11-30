"""emavarwatch: EMA extensions of indication (offline, rows shaped like EMA's post-authorisation JSON export)."""
import pytest
from emavarwatch import core as c


def row(name, inn, holder, status, op="", op_date="", wd_date="", url_slug=None, cat="Human", area="", orphan="No", pub=""):
    return {"category": cat, "name_of_medicine": name, "ema_product_number": f"EMEA/H/C/{abs(hash(name)) % 10**6:06d}",
            "active_substance": inn, "international_non_proprietary_name_common_name": inn, "therapeutic_area_mesh": area,
            "atc_code_human": "", "atcvet_code_veterinary": "", "species_veterinary": "", "accelerated_assessment": "No",
            "additional_monitoring": "No", "advanced_therapy": "No", "biosimilar": "No", "conditional_approval": "No",
            "exceptional_circumstances": "No", "generic": "No", "orphan_medicine": orphan, "prime_priority_medicine": "No",
            "marketing_authorisation_developer_applicant_holder": holder, "post_authorisation_procedure_status": status,
            "post_authorisation_opinion_status": op, "post_authorisation_opinion_date": op_date,
            "withdrawal_of_application_date": wd_date, "marketing_authorisation_date": "17/06/2024",
            "first_published_date": pub, "last_updated_date": pub,
            "medicine_url": f"https://www.ema.europa.eu/en/medicines/human/variation/{url_slug or name.lower()}"}


ROWS = [
    row("Gazyvaro", "obinutuzumab", "Roche Registration GmbH", "Opinion", "Positive", "12/11/2026", url_slug="gazyvaro-0",
        area="Leukemia, Lymphocytic, Chronic, B-Cell", pub="13/11/2026"),
    row("Isturisa", "osilodrostat", "Recordati Rare Diseases", "Opinion", "Positive", "12/11/2026", area="Cushing Syndrome", orphan="Yes"),
    row("Truqap", "capivasertib", "AstraZeneca AB", "Application withdrawn", wd_date="16/09/2026", area="Breast Neoplasms", pub="03/11/2026"),
    row("Kaftrio", "ivacaftor;tezacaftor;elexacaftor", "Vertex Pharmaceuticals (Ireland) Limited", "Application withdrawn",
        wd_date="01/09/2026", area="Cystic Fibrosis", orphan="Yes"),
    row("Credelio", "lotilaner", "", "Opinion", "Positive", "05/11/2026", cat="Veterinary"),
]


class Fake:
    def __init__(self, rows=ROWS): self.r = rows
    def rows(self): return self.r


def test_normalize_fields_and_attribution():
    n = {x["name"]: x for x in c.search(Fake(), category=None)}
    g = n["Gazyvaro"]
    assert g["key"] == "emavar:gazyvaro-0" and g["outcome"] == "positive" and g["opinion_date"] == "2026-11-12"
    assert g["date"] == "2026-11-12" and g["first_published"] == "2026-11-13" and g["holder"] == "Roche Registration GmbH"
    assert "new indication" in g["title"] and g["url"].endswith("/variation/gazyvaro-0") and "EMA" in g["source"]
    t = n["Truqap"]
    assert t["outcome"] == "withdrawn" and t["withdrawn_date"] == "2026-09-16" and t["date"] == "2026-09-16"
    assert t["opinion_date"] is None and "withdrawn" in t["title"]
    assert n["Isturisa"]["orphan_medicine"] is True and n["Gazyvaro"]["orphan_medicine"] is False
    assert c.outcome({"post_authorisation_procedure_status": "Opinion", "post_authorisation_opinion_status": "Negative"}) == "negative"


def test_filters_and_order():
    f = Fake()
    names = lambda **kw: [r["name"] for r in c.search(f, today_="2026-11-30", **kw)]
    assert names() == ["Isturisa", "Gazyvaro", "Truqap", "Kaftrio"]  # human only by default, newest event first
    assert "Credelio" in names(category=None)
    assert names(outcome="withdrawn") == ["Truqap", "Kaftrio"] and names(outcome=["positive"]) == ["Isturisa", "Gazyvaro"]
    assert names(holder="astrazeneca") == ["Truqap"] and names(drug="ivacaftor") == ["Kaftrio"]
    assert names(keyword="cystic") == ["Kaftrio"] and names(orphan=True) == ["Isturisa", "Kaftrio"]
    assert names(recent_days=30) == ["Isturisa", "Gazyvaro"] and names(since="2026-09-10", until="2026-10-01") == ["Truqap"]
    assert "Truqap" not in names(exclude=["capivasertib"]) and len(c.search(f, max_records=1)) == 1


def test_watch_new_opinion_and_outcome_change(tmp_path):
    st = c.store(str(tmp_path / "b.db"))
    assert c.run_watch(Fake(), st, "eu-ext")["baseline"]
    rows2 = ROWS + [row("Welireg", "belzutifan", "Merck Sharp & Dohme B.V.", "Opinion", "Positive", "10/12/2026")]
    rows2[0] = dict(rows2[0], post_authorisation_procedure_status="Application withdrawn", post_authorisation_opinion_status="",
                    withdrawal_of_application_date="20/11/2026")
    info = c.run_watch(Fake(rows2), st, "eu-ext")
    got = {(x["key"], x["kind"]) for x in info["changes_detail"]}
    assert ("emavar:welireg", "new_procedure") in got
    assert {("emavar:gazyvaro-0", k) for k in ("outcome_change", "opinion_status_change", "withdrawn_date_change")} <= got
    assert c.run_watch(Fake(rows2), st, "eu-ext")["changes"] == 0


def test_client_reads_data_list_once():
    class H:
        n = 0
        def get_json(self, url):
            H.n += 1; assert url == c.URL
            return {"meta": {"total_records": len(ROWS)}, "data": ROWS}
    cl = c.EMAVariationClient(http=H())
    assert len(cl.rows()) == 5 and len(cl.rows()) == 5 and H.n == 1
    class Bad:
        def get_json(self, url): return {"error": "x"}
    with pytest.raises(RuntimeError): c.EMAVariationClient(http=Bad()).rows()


def test_umbrella_cli_and_mcp():
    from biocatalystfeed import cli
    assert cli.TOOLS["ema-indications"] == "emavarwatch.cli" and cli.ALIASES["ema-variations"] == "ema-indications"
    assert "ema-indications" in cli.USAGE
    from biowatch.watches import TOOLS
    assert TOOLS["emavar"] == ("ema-indications", "snapshot_ema_indications", "ema_indication_changes_since")
    pytest.importorskip("mcp")
    import asyncio
    from trialwatch import mcp_server as m
    d = {t.name: t.description for t in asyncio.run(m.mcp.list_tools())}
    for n in ("ema_indication_extensions", "snapshot_ema_indications", "ema_indication_changes_since"):
        assert n in d
    assert "baseline" in d["snapshot_ema_indications"] and "Returns a list" in d["ema_indication_changes_since"]
    assert "EMA" in d["ema_indication_extensions"]
