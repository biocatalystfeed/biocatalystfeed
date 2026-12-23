"""0.4.12 release: hosted favicon redirect, licensing_deal_terms hardening, cash_runway stays off."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_changelog_records_0412():
    assert "0.4.12" in (ROOT / "CHANGELOG.md").read_text()


def test_hosted_favicon_redirects_to_biocat():
    src = (ROOT / "worker" / "src" / "index.js").read_text()
    assert 'url.pathname === "/favicon.ico"' in src
    assert 'req.method === "GET" || req.method === "HEAD"' in src
    assert 'Response.redirect("https://biocat.ai/favicon.ico", 301)' in src


def test_hosted_licensing_deal_terms_retries_sec_5xx_and_bare_calls():
    wave = (ROOT / "worker" / "src" / "wave1.js").read_text()
    assert "licensing_deal_terms:" in wave
    assert "SEC_RETRY" in wave and "secSearchIndex" in wave
    assert "temporarily unavailable" in wave
    assert "ciks" in wave
    src = (ROOT / "worker" / "src" / "index.js").read_text()
    wave2 = (ROOT / "worker" / "src" / "wave2.js").read_text()
    blob = src + wave + wave2
    assert "cash_runway:" not in blob
