"""Hosted Worker Wave 2: 30 read-only tools, cash_runway kept off, drug-program tools wired."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "worker" / "src" / "index.js").read_text()
WAVE1 = (ROOT / "worker" / "src" / "wave1.js").read_text()
WAVE2 = (ROOT / "worker" / "src" / "wave2.js").read_text()
LAND = (ROOT / "worker" / "src" / "landscape.js").read_text()
REG = (ROOT / "worker" / "src" / "regulatory.js").read_text()
RET = (ROOT / "worker" / "src" / "retraction.js").read_text()

HOSTED = [
    "search_trials", "get_trial", "fda_approvals", "search_papers", "fda_complete_response_letters",
    "fda_decisions", "readout_calendar", "trials_at_risk", "fda_adcom_meetings", "paper_retraction_check",
    "condition_landscape", "condition_momentum", "rems_programs", "health_canada_submissions", "fda_drug_recalls",
    "sponsor_pipeline", "company_profile", "orange_book_protections", "orange_book_loe", "purple_book_products",
    "purple_book_exclusivity", "purple_book_biosimilar_landscape", "orphan_designations", "orphan_exclusivity",
    "ema_medicines", "ema_indication_extensions", "health_canada_notices", "licensing_deal_terms",
    "drug_program_lookup", "programs_by_target",
]


def test_hosted_wave2_tools_are_wired_and_cash_runway_stays_off():
    blob = "\n".join([SRC, WAVE1, WAVE2, LAND, REG, RET])
    for name in HOSTED:
        assert re.search(rf"\b{name}\s*:", blob), name
    assert "cash_runway:" not in blob
    assert "makeWave2Tools" in SRC
    assert "api.platform.opentargets.org/api/v4/graphql" in WAVE2
    assert "rxnav.nlm.nih.gov" in WAVE2 and "api-evsrest.nci.nih.gov" in WAVE2
    assert "clinicaltrials.gov/api/v2/studies" in WAVE2
    assert "www.ebi.ac.uk/chembl" not in WAVE2
    assert "TimeoutError" in WAVE2 and "rate-limited" in WAVE2


def test_hosted_wave2_descriptions_are_outcome_oriented():
    blob = "\n".join([SRC, WAVE1, WAVE2, LAND, REG, RET])
    desc = re.findall(r'description:\s*(?:`([^`]+)`|"([^"]+)")', blob)
    hosted = [a or b for a, b in desc if (a or b).startswith(("Find", "Track", "Inspect", "Verify", "Compare"))]
    assert len(hosted) >= 30
    joined = " ".join(hosted)
    assert "source_url" in joined and "verify_hash" in joined
    assert "drug_program_lookup" in SRC or "makeWave2Tools" in SRC
