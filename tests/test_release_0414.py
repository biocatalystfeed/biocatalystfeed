"""0.4.14 release: version sync, HAS + FAERS + SPL tools, 79 stdio MCP tools."""
from pathlib import Path
import asyncio
import json
import re

from biocatalystfeed import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_0414_across_package_and_registry():
    assert __version__ == "0.4.14"
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert re.search(r'^version = "0.4.14"$', pyproject, re.M)
    server = json.loads((ROOT / "server.json").read_text())
    assert server["version"] == "0.4.14"
    assert server["packages"][0]["version"] == "0.4.14"
    changelog = (ROOT / "CHANGELOG.md").read_text()
    assert "## 0.4.14 — 2026-12-30" in changelog
    assert "79 stdio tools" in changelog
    hosted = (ROOT / "worker" / "src" / "index.js").read_text()
    assert 'version: "0.4.14"' in hosted
    assert "BioCatalystFeed-hosted/0.4.14" in hosted
    readme = (ROOT / "README.md").read_text()
    assert "79 stdio tools" in readme
    assert "Package and hosted Worker version: **0.4.14**" in readme
    assert "fda_faers_counts" in readme and "fda_drug_label" in readme
    assert "has_smr_asmr" in readme


def test_stdio_mcp_lists_79_tools_including_has_faers_label():
    from trialwatch import mcp_server as m
    tools = {t.name: t for t in asyncio.run(m.mcp.list_tools())}
    assert {"has_smr_asmr", "snapshot_has_smr_asmr", "has_smr_asmr_changes_since"} <= set(tools)
    assert {"fda_faers_counts", "fda_drug_label"} <= set(tools)
    assert len(tools) == 79
    hosted = "\n".join([
        (ROOT / "worker" / "src" / "index.js").read_text(),
        (ROOT / "worker" / "src" / "wave1.js").read_text(),
        (ROOT / "worker" / "src" / "wave2.js").read_text(),
        (ROOT / "worker" / "src" / "regulatory.js").read_text(),
    ])
    assert "fda_faers_counts:" not in hosted
    assert "fda_drug_label:" not in hosted
    assert "has_smr_asmr:" not in hosted
    assert "fda_device_pma:" not in hosted
    assert "cash_runway:" not in hosted
    snap = tools["snapshot_watch"].description
    assert "Trials only" in snap and "snapshot_readouts" in snap
    assert "fda_decision_changes_since" in tools["fda_changes_since"].description
    assert "fda_changes_since" in tools["fda_decision_changes_since"].description
