"""0.4.12 release: version sync, hosted favicon redirect, licensing_deal_terms hardening, cash_runway stays off."""
from pathlib import Path
import json
import re

from biocatalystfeed import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_0412_across_package_and_registry():
    assert __version__ == "0.4.12"
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert re.search(r'^version = "0.4.12"$', pyproject, re.M)
    server = json.loads((ROOT / "server.json").read_text())
    assert server["version"] == "0.4.12"
    assert server["packages"][0]["version"] == "0.4.12"
    assert "0.4.12" in (ROOT / "CHANGELOG.md").read_text()
    hosted = (ROOT / "worker" / "src" / "index.js").read_text()
    assert 'version: "0.4.12"' in hosted
    assert "BioCatalystFeed-hosted/0.4.12" in hosted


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
