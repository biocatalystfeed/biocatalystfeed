"""haswatch: French HAS Transparency Commission SMR / ASMR evaluations from data.gouv.fr CSVs (offline)."""
import json
import pytest
from haswatch import core as c

ASMR = ("$Code Evamed$;$Motif de demande$;$Code CIS$;$Code CIP$;$D\u00e9nomination sp\u00e9cialit\u00e9$;$Date avis d\u00e9finitif$;$ASMR$;$Valeur ASMR$;$Libell\u00e9 ASMR$ \r\n"
        "$CT-21874$;$Inscription (CT)$;$61788234$;$3400930327500$;$YEYTUO 300 mg, comprim\u00e9 pellicul\u00e9$;$02/12/2026$;$ASMR$;$IV$;$Au m\u00eame titre qu\u2019APRETUDE, YEYTUO (l\u00e9nacapavir) apporte une am\u00e9lioration mineure.$\r\n"
        "$CT-21874$;$Inscription (CT)$;$64969713$;$3400930327517$;$YEYTUO 464 mg, solution injectable$;$02/12/2026$;$ASMR$;$IV$;$Au m\u00eame titre qu\u2019APRETUDE, YEYTUO (l\u00e9nacapavir) apporte une am\u00e9lioration mineure.$\r\n"
        "$CT-22069$;$Inscription (CT)$;$63448077$;$3400930348376$;$ENSPRYNG 120 mg, solution injectable en stylo pr\u00e9rempli$;$02/12/2026$;$ASMR$;$V$;$Compl\u00e9ment de gamme.$\r\n"
        "$CT-21965$;$Extension d'indication$;$60000001$;$3400900000001$;$BRAFTOVI 75 mg, g\u00e9lule$;$23/09/2026$;$ASMR$;$III$;$Compte tenu :\u00a3\u00a3?\tde la d\u00e9monstration.$\r\n"
        ).encode("cp1252")
SMR = ("$Code Evamed$;$Motif de demande$;$Code CIS$;$Code CIP$;$D\u00e9nomination$;$Date avis d\u00e9finitif$;$SMR$;$Valeur SMR$;$Libell\u00e9 SMR$\r\n"
       "$CT-21874$;$Inscription (CT)$;$61788234$;$3400930327500$;$YEYTUO 300 mg, comprim\u00e9 pellicul\u00e9$;$02/12/2026$;$SMR$;$Important$;$Le SMR est important.$\r\n"
       "$CT-22069$;$Inscription (CT)$;$63448077$;$3400930348376$;$ENSPRYNG 120 mg$;$02/12/2026$;$SMR$;$Important$;$Important.$\r\n"
       "$CT-22069$;$Inscription (CT)$;$63448077$;$3400930348376$;$ENSPRYNG 120 mg$;$02/12/2026$;$SMR$;$Insuffisant$;$Insuffisant ailleurs.$\r\n"
       "$CT-21965$;$Extension d'indication$;$60000001$;$3400900000001$;$BRAFTOVI 75 mg, g\u00e9lule$;$23/09/2026$;$SMR$;$Important$;$Important.$\r\n"
       "$CT-20001$;$Renouvellement d'inscription (CT)$;$60000002$;$3400900000002$;$OLDDRUG 10 mg$;$15/01/2026$;$SMR$;$Mod\u00e9r\u00e9$;$Mod\u00e9r\u00e9.$\r\n"
       ).encode("cp1252")
URL = b"CT-21874;https://www.has-sante.fr/jcms/p_4630393\nCT-21965;https://www.has-sante.fr/jcms/p_4000001\n"
CAL = ("Code dossier;T0;D\u00e9but suspension;Fin suspension;Date avis d\u00e9finitif;Date envoi CEPS\r\n"
       "CT-21874;16/10/2026;;;02/12/2026;15/12/2026\r\n"
       "CT-21965;01/03/2026;10/04/2026;20/05/2026;23/09/2026;30/09/2026\r\n").encode("cp1252")


def tables():
    return {"asmr": c.parse_csv(ASMR, "asmr"), "smr": c.parse_csv(SMR, "smr"), "url": c.parse_csv(URL, "url"),
            "calendar": c.parse_csv(CAL, "calendar"), "updated": "2026-12-18"}


class Fake:
    def __init__(self, t=None): self.t = t or tables()
    def tables(self): return self.t


def test_parse_cp1252_dollar_quotes_and_artifacts():
    rows = c.parse_csv(ASMR, "asmr")
    assert len(rows) == 4 and rows[0]["Code Evamed"] == "CT-21874"
    assert rows[0]["Denomination specialite"] == "YEYTUO 300 mg, comprim\u00e9 pellicul\u00e9"
    b = [r for r in rows if r["Code Evamed"] == "CT-21965"][0]
    assert "\u00a3" not in b["Libelle ASMR"] and b["Libelle ASMR"].startswith("Compte tenu :")
    assert c.parse_csv(URL, "url")[0] == {"dossier": "CT-21874", "url": "https://www.has-sante.fr/jcms/p_4630393"}
    with pytest.raises(RuntimeError): c.parse_csv(b"a;b\n1;2\n", "smr")


def test_records_join_ratings_calendar_and_attribution():
    recs = c.records(tables())
    by = {r["dossier"]: r for r in recs}
    assert [r["dossier"] for r in recs][:2] == ["CT-22069", "CT-21874"]  # newest first, dossier tiebreak
    y = by["CT-21874"]
    assert y["key"] == "has:CT-21874" and y["opinion_date"] == "2026-12-02" and y["date"] == "2026-12-02"
    assert y["asmr"] == ["IV"] and y["best_asmr"] == "IV" and y["added_value"] is True
    assert len(y["asmr_details"]) == 1 and len(y["products"]) == 2  # duplicate presentation rows collapsed
    assert y["t0"] == "2026-10-16" and y["ceps_sent"] == "2026-12-15"
    assert y["url"] == "https://www.has-sante.fr/jcms/p_4630393"
    assert y["data_updated"] == "2026-12-18" and "data updated 2026-12-18" in y["source"] and "HAS" in y["source"]
    e = by["CT-22069"]
    assert e["smr"] == ["Important", "Insuffisant"] and e["smr_insufficient"] is True and e["added_value"] is False
    assert e["url"] == c.DATASET_PAGE  # no link in the URL file
    b = by["CT-21965"]
    assert b["best_asmr"] == "III" and b["suspensions"] == [{"start": "2026-04-10", "end": "2026-05-20"}]
    o = by["CT-20001"]  # SMR-only dossier (renewal)
    assert o["asmr"] == [] and o["best_asmr"] is None and o["smr"] == ["Mod\u00e9r\u00e9"]


def test_search_filters():
    f = Fake()
    assert [r["dossier"] for r in c.search(f, added_value_only=True)] == ["CT-21874", "CT-21965"]
    assert [r["dossier"] for r in c.search(f, asmr=["III"])] == ["CT-21965"]
    assert [r["dossier"] for r in c.search(f, product=["l\u00e9nacapavir"])] == ["CT-21874"]
    assert [r["dossier"] for r in c.search(f, insufficient_only=True)] == ["CT-22069"]
    assert [r["dossier"] for r in c.search(f, motif=["Extension"])] == ["CT-21965"]
    assert [r["dossier"] for r in c.search(f, dossier=["ct-20001"])] == ["CT-20001"]
    assert [r["dossier"] for r in c.search(f, recent_days=30, today_="2026-12-20")] == ["CT-22069", "CT-21874"]
    assert [r["dossier"] for r in c.search(f, exclude=["YEYTUO"], since="2026-11-01")] == ["CT-22069"]
    with pytest.raises(ValueError): c.search(f, asmr=["VI"])


def test_resources_picks_newest_dated_files(tmp_path):
    meta = {"resources": [
        {"title": "asmr-20261201.csv", "url": "https://x/old-asmr.csv"},
        {"title": "asmr-20261218.csv", "url": "https://x/asmr.csv"},
        {"title": "smr-20261218.csv", "url": "https://x/smr.csv"},
        {"title": "url-has-20261218.csv", "url": "https://x/url.csv"},
        {"title": "ct-calendrierevaluation-20261218.csv", "url": "https://x/cal.csv"},
        {"title": "medicament-explication.pdf", "url": "https://x/e.pdf"}]}
    (tmp_path / "has_evaluation_medicaments.json").write_text(json.dumps(meta))
    cl = c.HasClient(cache_dir=str(tmp_path))
    res = cl.resources()
    assert res["asmr"] == ("https://x/asmr.csv", "20261218") and res["updated"] == "2026-12-18"
    meta["resources"] = meta["resources"][1:3]
    (tmp_path / "has_evaluation_medicaments.json").write_text(json.dumps(meta))
    with pytest.raises(RuntimeError): c.HasClient(cache_dir=str(tmp_path)).resources()


def test_watch_reports_new_and_changes(tmp_path):
    st = c.store(str(tmp_path / "w.db"))
    t = tables()
    base = dict(t, asmr=[r for r in t["asmr"] if r["Code Evamed"] != "CT-21965"],
                smr=[r for r in t["smr"] if r["Code Evamed"] != "CT-21965"])
    info = c.run_watch(Fake(base), st, "fr", since="2026-01-01")
    assert info["baseline"] and info["changes"] == 0
    changed = dict(t, asmr=[dict(r, **{"Valeur ASMR": "II"}) if r["Code Evamed"] == "CT-21874" else r for r in t["asmr"]])
    info = c.run_watch(Fake(changed), st, "fr", since="2026-01-01")
    kinds = sorted((x["kind"], x["key"]) for x in info["changes_detail"])
    assert kinds == [("asmr_change", "has:CT-21874"), ("new_has_opinion", "has:CT-21965")]


def test_cli_watch_registry_and_mcp_tools():
    import asyncio
    from biocatalystfeed import cli
    from biowatch import watches
    from trialwatch import mcp_server as m
    assert cli.TOOLS["has"] == "haswatch.cli" and cli.ALIASES["haswatch"] == "has"
    assert watches.TOOLS["has"] == ("has", "snapshot_has_smr_asmr", "has_smr_asmr_changes_since")
    names = {t.name for t in asyncio.run(m.mcp.list_tools())}
    assert {"has_smr_asmr", "snapshot_has_smr_asmr", "has_smr_asmr_changes_since"} <= names
