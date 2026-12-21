"""Hosted Worker Wave 1 tools plus Wave 2 drug-program tools; cash_runway kept off."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "worker" / "src" / "index.js").read_text()
WAVE = (ROOT / "worker" / "src" / "wave1.js").read_text()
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


def test_hosted_wave1_tools_are_wired_and_cash_runway_stays_off():
    WAVE2 = (ROOT / "worker" / "src" / "wave2.js").read_text()
    blob = "\n".join([SRC, WAVE, WAVE2, LAND, REG, RET])
    for name in HOSTED:
        assert re.search(rf"\b{name}\s*:", blob), name
    assert "cash_runway:" not in blob
    assert "makeWave1Tools" in SRC
    assert "paper_retraction_check: RETRACTION_TOOL" in SRC
    assert "...makeRegulatoryTools(getJSON)" in SRC


def test_hosted_descriptions_are_outcome_oriented():
    WAVE2 = (ROOT / "worker" / "src" / "wave2.js").read_text()
    blob = "\n".join([SRC, WAVE, WAVE2, LAND, REG, RET])
    desc = re.findall(r'description:\s*(?:`([^`]+)`|"([^"]+)")', blob)
    hosted = [a or b for a, b in desc if (a or b).startswith(("Find", "Track", "Inspect", "Verify", "Compare"))]
    assert len(hosted) >= 30
    joined = " ".join(hosted)
    assert "source_url" in joined and "verify_hash" in joined
    assert "Pipeline-Pulse" not in joined
    assert "competitor" not in joined.lower()
