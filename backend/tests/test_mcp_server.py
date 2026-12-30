"""TDD test suite for `aim-md-mcp` stdio MCP server tools & containment security."""

from __future__ import annotations

from pathlib import Path
import pytest

from aim_md.mcp_server import build_mcp_server
from aim_md.vault_fs import PathContainmentError, ReadOnlyVaultError


@pytest.mark.asyncio
async def test_mcp_server_tools_search_read_write_daily_query_and_containment(tmp_path: Path) -> None:
    cfg_path = tmp_path / "mcp-config.yaml"
    vault = tmp_path / "agent_vault"
    vault.mkdir()
    (vault / "Projects").mkdir()
    (vault / "Projects" / "Roadmap.md").write_text(
        "---\nstatus: active\npriority: 1\ntags: [roadmap]\n---\n"
        "# Roadmap\nShip [[MCPServer]] for cross-harness agents.\n"
        "- [ ] Wire stdio transport #mcp\n",
        encoding="utf-8",
    )
    (vault / "MCPServer.md").write_text(
        "# MCP Server\nExposes containment-guarded tools.\n",
        encoding="utf-8",
    )

    server, service = build_mcp_server(config_path=cfg_path, default_vault_path=vault)
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert {
        "vault_list",
        "vault_search",
        "vault_read",
        "vault_write",
        "vault_daily_append",
        "vault_query",
        "vault_query_tasks",
        "vault_backlinks",
    }.issubset(tool_names)

    vaults_info = service.vault_list()
    vid = vaults_info["active_vault_id"]
    assert vid is not None

    # Search
    hits = service.vault_search("cross-harness agents", vault_id=vid, semantic=False)
    assert hits["results"][0]["path"] == "Projects/Roadmap.md"

    # Read + ETag
    note = service.vault_read("Projects/Roadmap.md", vault_id=vid)
    assert note["frontmatter"]["status"] == "active"
    assert len(note["etag"]) == 64

    # Path traversal blocked via MCP
    with pytest.raises(PathContainmentError):
        service.vault_read("../../etc/passwd", vault_id=vid)

    # Atomic write with ETag check
    written = service.vault_write(
        path="AgentScratch.md",
        content="# Agent Note\nLinked to [[Roadmap]].\n",
        vault_id=vid,
    )
    assert written["path"] == "AgentScratch.md"

    # Daily note append
    daily = service.vault_daily_append(
        text="- [ ] Logged by MCP agent",
        date_str="2026-12-29",
        vault_id=vid,
    )
    assert "Logged by MCP agent" in daily["content"]

    # Query & Tasks & Backlinks
    q_res = service.vault_query('TABLE status, priority FROM "Projects"', syntax="dataview", vault_id=vid)
    assert q_res["count"] == 1

    t_res = service.vault_query_tasks(status="open", vault_id=vid)
    assert t_res["count"] >= 2

    bl_res = service.vault_backlinks("MCPServer.md", vault_id=vid)
    assert bl_res["backlinks"][0]["source_path"] == "Projects/Roadmap.md"


def test_mcp_service_respects_read_only_vault_guard(tmp_path: Path) -> None:
    cfg_path = tmp_path / "ro-mcp.yaml"
    ro_vault = tmp_path / "ro_vault"
    ro_vault.mkdir()
    (ro_vault / "Locked.md").write_text("# Locked\n", encoding="utf-8")

    _, service = build_mcp_server(
        config_path=cfg_path,
        default_vault_path=ro_vault,
        default_vault_read_only=True,
    )
    with pytest.raises(ReadOnlyVaultError):
        service.vault_write("Hacked.md", "# Nope")
