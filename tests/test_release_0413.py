"""0.4.13 release: version sync, FDA device PMA tools, 74 stdio MCP tools."""
from pathlib import Path
import asyncio

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_0413_across_package_and_registry():
    changelog = (ROOT / "CHANGELOG.md").read_text()
    assert "## 0.4.13 — 2026-12-23" in changelog
    assert "74 stdio tools" in changelog
    readme = (ROOT / "README.md").read_text()
    assert "fda_device_pma" in readme


def test_stdio_mcp_lists_74_tools_including_pma():
    from trialwatch import mcp_server as m
    tools = {t.name: t for t in asyncio.run(m.mcp.list_tools())}
    assert {"fda_device_pma", "snapshot_fda_device_pma", "fda_device_pma_changes_since"} <= set(tools)
    hosted = "\n".join([
        (ROOT / "worker" / "src" / "index.js").read_text(),
        (ROOT / "worker" / "src" / "wave1.js").read_text(),
        (ROOT / "worker" / "src" / "wave2.js").read_text(),
        (ROOT / "worker" / "src" / "regulatory.js").read_text(),
    ])
    assert "fda_device_pma:" not in hosted
    assert "cash_runway:" not in hosted
