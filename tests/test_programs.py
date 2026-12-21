"""Canonical drug-program tools (offline fixtures; no ChEMBL API)."""
import asyncio
import os
import pytest
from trialwatch import programs as p
from biowatch import provenance as pv


DRUG = {
    "id": "CHEMBL2108724", "name": "SEMAGLUTIDE", "drugType": "Protein", "maximumClinicalStage": "APPROVAL",
    "synonyms": [{"label": "NN-9535"}, {"label": "Semaglutide"}, {"label": "glp-1 ra"}],
    "tradeNames": [{"label": "Ozempic"}, {"label": "Wegovy"}, {"label": "Rybelsus"}],
    "mechanismsOfAction": {"rows": [{
        "mechanismOfAction": "Glucagon-like peptide 1 receptor agonist", "actionType": "AGONIST",
        "targetName": "Glucagon-like peptide 1 receptor",
        "targets": [{"id": "ENSG00000112164", "approvedSymbol": "GLP1R", "approvedName": "glucagon like peptide 1 receptor"}],
    }]},
    "indications": {"count": 3, "rows": [
        {"maxClinicalStage": "PHASE_2", "disease": {"id": "MONDO_1", "name": "example phase 2 condition"}},
        {"maxClinicalStage": "APPROVAL", "disease": {"id": "MONDO_0005148", "name": "type 2 diabetes mellitus"}},
        {"maxClinicalStage": "APPROVAL", "disease": {"id": "MONDO_0011122", "name": "obesity disorder"}},
    ]},
}
TARGET = {
    "id": "ENSG00000112164", "approvedSymbol": "GLP1R", "approvedName": "glucagon like peptide 1 receptor",
    "drugAndClinicalCandidates": {"count": 3, "rows": [
        {"maxClinicalStage": "PHASE_2", "drug": {"id": "CHEMBL4518483", "name": "DANUGLIPRON", "drugType": "Small molecule",
            "maximumClinicalStage": "PHASE_2", "mechanismsOfAction": {"rows": [{"mechanismOfAction": "GLP1R agonist", "actionType": "AGONIST", "targetName": "GLP1R"}]}},
         "diseases": [{"disease": {"id": "MONDO_0005148", "name": "type 2 diabetes mellitus"}}]},
        {"maxClinicalStage": "PHASE_4", "drug": {"id": "CHEMBL2108724", "name": "SEMAGLUTIDE", "drugType": "Protein",
            "maximumClinicalStage": "APPROVAL", "mechanismsOfAction": {"rows": [{"mechanismOfAction": "GLP1R agonist", "actionType": "AGONIST", "targetName": "GLP1R"}]}},
         "diseases": [{"disease": {"id": "MONDO_0011122", "name": "obesity disorder"}}]},
        {"maxClinicalStage": "PHASE_3", "drug": {"id": "CHEMBL4297839", "name": "TIRZEPATIDE", "drugType": "Protein",
            "maximumClinicalStage": "APPROVAL", "mechanismsOfAction": {"rows": [{"mechanismOfAction": "GLP1R agonist", "actionType": "AGONIST", "targetName": "GLP1R"}]}},
         "diseases": [{"disease": {"id": "MONDO_0005148", "name": "type 2 diabetes mellitus"}}]},
    ]},
}
CT_STUDY = {"protocolSection": {
    "identificationModule": {"nctId": "NCT03574597", "briefTitle": "Semaglutide example"},
    "statusModule": {"overallStatus": "RECRUITING"},
    "designModule": {"phases": ["PHASE3"]},
    "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Novo Nordisk A/S"}},
    "conditionsModule": {"conditions": ["Obesity"]},
}}


class Fake:
    def __init__(self, fail_ct=False, miss=False):
        self.fail_ct, self.miss, self.gets, self.posts = fail_ct, miss, [], []

    def get_json(self, url):
        self.gets.append(url)
        if "rxnav.nlm.nih.gov" in url:
            if "approximateTerm" in url:
                return {"approximateGroup": {"candidate": []}}
            if "rxcui.json?name=Ozempic" in url or "name=Ozempic" in url:
                return {"idGroup": {"rxnormId": ["1991307"]}}
            if "rxcui.json?name=semaglutide" in url or "name=semaglutide" in url:
                return {"idGroup": {"rxnormId": ["1991302"]}}
            if "rxcui.json" in url:
                return {"idGroup": {}}
            if "/rxcui/1991307/properties.json" in url:
                return {"properties": {"rxcui": "1991307", "name": "Ozempic", "tty": "BN"}}
            if "/rxcui/1991302/properties.json" in url:
                return {"properties": {"rxcui": "1991302", "name": "semaglutide", "tty": "IN"}}
            if "/related.json" in url:
                return {"relatedGroup": {"conceptGroup": [
                    {"tty": "BN", "conceptProperties": [{"rxcui": "1991307", "name": "Ozempic"}]},
                    {"tty": "IN", "conceptProperties": [{"rxcui": "1991302", "name": "semaglutide"}]},
                ]}}
            return {}
        if "api-evsrest.nci.nih.gov" in url:
            if "/search?" in url:
                if self.miss:
                    return {"concepts": []}
                return {"concepts": [{"code": "C152328", "name": "Semaglutide"}]}
            if "/concept/ncit/C152328" in url:
                return {"code": "C152328", "name": "Semaglutide", "synonyms": [{"name": "Ozempic"}, {"name": "NN-9535"}]}
            return {"concepts": []}
        if "clinicaltrials.gov" in url:
            if self.fail_ct:
                raise p.ProgramError("clinicaltrials.gov timed out; try again later")
            return {"totalCount": 12, "studies": [CT_STUDY]}
        raise AssertionError(url)

    def post_json(self, url, payload):
        self.posts.append((url, payload))
        assert "opentargets.org" in url
        assert "ebi.ac.uk/chembl" not in url
        q = payload.get("query") or ""
        vars = payload.get("variables") or {}
        if self.miss and "SearchEntities" in q:
            return {"data": {"search": {"hits": []}}}
        if "SearchEntities" in q:
            term = (vars.get("q") or "").lower()
            entity = (vars.get("entities") or ["drug"])[0]
            if entity == "target":
                if "glp1r" in term or "ensg00000112164" in term or "glucagon" in term:
                    return {"data": {"search": {"hits": [{"id": "ENSG00000112164", "name": "GLP1R", "entity": "target"}]}}}
                return {"data": {"search": {"hits": []}}}
            if any(x in term for x in ("semaglutide", "ozempic", "nn-9535")):
                return {"data": {"search": {"hits": [
                    {"id": "CHEMBL2108724", "name": "SEMAGLUTIDE", "entity": "drug"},
                    {"id": "CHEMBL4084119", "name": "LIRAGLUTIDE", "entity": "drug"},
                ]}}}
            return {"data": {"search": {"hits": []}}}
        if "DrugProgram" in q:
            if vars.get("id") == "CHEMBL2108724":
                return {"data": {"drug": DRUG}}
            return {"data": {"drug": None}}
        if "TargetPrograms" in q:
            if vars.get("id") == "ENSG00000112164":
                return {"data": {"target": TARGET}}
            return {"data": {"target": None}}
        raise AssertionError(q[:80])

    def graphql(self, query, variables=None):
        data = self.post_json(p.OT_GQL, {"query": query, "variables": variables or {}})
        return data.get("data") or {}


def test_stage_and_min_phase_parsing():
    assert p.stage_rank("APPROVAL") > p.stage_rank("PHASE_3") > p.stage_rank("PHASE_2")
    assert p.parse_min_phase("PHASE2") == p.stage_rank("PHASE_2")
    assert p.parse_min_phase(3) == p.stage_rank("PHASE_3")
    with pytest.raises(p.ProgramError):
        p.parse_min_phase("not-a-phase")


def test_rejects_short_or_long_query():
    with pytest.raises(p.ProgramError):
        p.drug_program_lookup("x", client=Fake())
    with pytest.raises(p.ProgramError):
        p.programs_by_target("G" * 81, client=Fake())


def test_brand_name_resolves_via_rxnorm_to_canonical_program():
    rec = p.drug_program_lookup("Ozempic", client=Fake())
    assert rec["canonical_name"] == "SEMAGLUTIDE"
    assert rec["modality"] == "Protein"
    assert rec["identifiers"]["open_targets_id"] == "CHEMBL2108724"
    assert rec["identifiers"]["rxcui"] == "1991302"
    assert rec["identifiers"]["nci_thesaurus_code"] == "C152328"
    assert "Ozempic" in rec["trade_names"] and "NN-9535" in rec["synonyms"]
    assert "glp-1 ra" not in [s.lower() for s in rec["synonyms"]]
    assert rec["targets"][0]["symbol"] == "GLP1R"
    assert rec["mechanisms_of_action"][0]["action_type"] == "AGONIST"
    assert rec["lead_indications"][0]["max_clinical_stage"] == "APPROVAL"
    assert rec["trials"][0]["nct_id"] == "NCT03574597"
    assert rec["sponsors"] == ["Novo Nordisk A/S"]
    assert rec["verify_hash"].startswith("sha256:") and rec["source_url"] and rec["verified_as_of"]
    assert pv.check(rec)
    assert "not medical" in rec["disclaimer"].lower()
    assert "rxnorm" in rec["resolved_via"]


def test_open_targets_id_skips_name_search():
    fake = Fake()
    rec = p.drug_program_lookup("CHEMBL2108724", client=fake)
    assert rec["canonical_name"] == "SEMAGLUTIDE"
    assert not any("SearchEntities" in (pl.get("query") or "") for _, pl in fake.posts)


def test_unknown_drug_and_trial_timeout_are_handled():
    with pytest.raises(p.ProgramError, match="no Open Targets drug"):
        p.drug_program_lookup("not-a-real-drug-xyz", client=Fake(miss=True))
    rec = p.drug_program_lookup("semaglutide", client=Fake(fail_ct=True))
    assert rec["canonical_name"] == "SEMAGLUTIDE"
    assert rec["trials"] == [] and "timed out" in rec["trials_error"]
    assert pv.check(rec)


def test_programs_by_target_filters_and_trial_summary():
    out = p.programs_by_target("GLP1R", min_phase="PHASE3", modality="Protein", limit=10, client=Fake())
    names = [r["canonical_name"] for r in out["programs"]]
    assert names == ["SEMAGLUTIDE", "TIRZEPATIDE"]  # phase then name; DANUGLIPRON dropped by phase+modality
    assert out["target_symbol"] == "GLP1R" and out["ensembl_id"] == "ENSG00000112164"
    top = out["programs"][0]
    assert top["trial_summary"]["key_ncts"] == ["NCT03574597"]
    assert top["sponsors"] == ["Novo Nordisk A/S"]
    assert pv.check(top) and pv.check(out)
    small = p.programs_by_target("ENSG00000112164", modality="small molecule", max_trials=0, client=Fake())
    assert [r["canonical_name"] for r in small["programs"]] == ["DANUGLIPRON"]
    assert small["programs"][0]["trial_summary"]["key_ncts"] == []


def test_unknown_target():
    with pytest.raises(p.ProgramError, match="no Open Targets target"):
        p.programs_by_target("NOTAREALGENE", client=Fake())


def test_sources_never_call_chembl_api():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    blob = (root / "trialwatch" / "programs.py").read_text() + (root / "worker" / "src" / "wave2.js").read_text()
    assert "api.platform.opentargets.org/api/v4/graphql" in blob
    assert "rxnav.nlm.nih.gov" in blob and "api-evsrest.nci.nih.gov" in blob
    assert "ebi.ac.uk/chembl" not in blob


def test_mcp_tools_registered_with_descriptions():
    from trialwatch import mcp_server as m
    tools = {t.name: t for t in asyncio.run(m.mcp.list_tools())}
    assert {"drug_program_lookup", "programs_by_target"} <= set(tools)
    assert len(tools) == 74
    for name in ("drug_program_lookup", "programs_by_target"):
        sch = getattr(tools[name], "input_schema", None) or tools[name].inputSchema
        assert all(v.get("description") for v in sch["properties"].values()), name
        assert tools[name].description.startswith("Find ")


@pytest.mark.skipif(not os.environ.get("TRIALWATCH_LIVE"), reason="live API")
def test_live_semaglutide_and_glp1r():
    rec = p.drug_program_lookup("semaglutide", max_trials=3)
    assert rec["canonical_name"].upper() == "SEMAGLUTIDE"
    assert rec["identifiers"]["open_targets_id"]
    assert rec["targets"]
    out = p.programs_by_target("GLP1R", min_phase="PHASE3", limit=5, max_trials=1)
    assert out["target_symbol"] == "GLP1R" and out["programs"]
