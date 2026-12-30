"""TDD suite for Issue #17: Native JSON Canvas 1.0 (`.canvas`), GFM Table Tools/Formulas & Weekly/Monthly Periodic Rollups."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from click.testing import CliRunner
from fastapi.testclient import TestClient
import pytest

from aim_md.cli import cli
from aim_md.main import create_app
from aim_md.mcp_server import build_mcp_server
from aim_md.vault_fs import VaultFS


def _auth(app: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {app.state.api_token}"}


def test_json_canvas_crud_etag_security_sync_cli_and_mcp(tmp_path: Path) -> None:
    vault = tmp_path / "canvas_vault"
    vault.mkdir()
    (vault / "Architecture.md").write_text(
        "# Sovereign Architecture\nPlain `.md` + JSON `.canvas` boards on disk.\n",
        encoding="utf-8",
    )

    cfg_path = tmp_path / "canvas-aim-md.yaml"
    app = create_app(config_path=cfg_path, default_vault_path=vault)

    with TestClient(app) as client:
        vid = client.get("/api/vaults", headers=_auth(app)).json()["active_vault_id"]

        # Create a JSON Canvas 1.0 board with group, text, file, link nodes + directed edge
        put_res = client.put(
            f"/api/vaults/{vid}/canvas",
            headers=_auth(app),
            json={
                "path": "Boards/SystemMap.canvas",
                "create_only": True,
                "nodes": [
                    {
                        "id": "grp1",
                        "type": "group",
                        "x": -40,
                        "y": -40,
                        "width": 720,
                        "height": 420,
                        "label": "Core Stack",
                        "color": "4",
                    },
                    {
                        "id": "n_note",
                        "type": "file",
                        "x": 0,
                        "y": 20,
                        "width": 280,
                        "height": 160,
                        "file": "Architecture.md",
                        "color": "1",
                    },
                    {
                        "id": "n_text",
                        "type": "text",
                        "x": 360,
                        "y": 20,
                        "width": 280,
                        "height": 160,
                        "text": "## Zero Unsandboxed JS\n100% native core.",
                        "color": "2",
                    },
                    {
                        "id": "n_link",
                        "type": "link",
                        "x": 360,
                        "y": 220,
                        "width": 280,
                        "height": 100,
                        "url": "https://jsoncanvas.org/spec/1.0/",
                    },
                ],
                "edges": [
                    {
                        "id": "e1",
                        "fromNode": "n_note",
                        "fromSide": "right",
                        "toNode": "n_text",
                        "toSide": "left",
                        "toEnd": "arrow",
                        "label": "enforces",
                    }
                ],
            },
        )
        assert put_res.status_code == 200, put_res.text
        board = put_res.json()
        etag1 = board["etag"]
        assert len(etag1) == 64
        assert board["file_previews"]["Architecture.md"]["exists"] is True
        assert board["file_previews"]["Architecture.md"]["title"] == "Sovereign Architecture"

        # Stale ETag fails with 409 Conflict
        stale_res = client.put(
            f"/api/vaults/{vid}/canvas",
            headers=_auth(app),
            json={
                "path": "Boards/SystemMap.canvas",
                "expected_etag": "0" * 64,
                "nodes": board["nodes"],
                "edges": board["edges"],
            },
        )
        assert stale_res.status_code == 409

        # Unsafe link schemes (`javascript:`), path traversal, and non-.canvas extensions fail closed
        xss_link = client.put(
            f"/api/vaults/{vid}/canvas",
            headers=_auth(app),
            json={
                "path": "Boards/BadLink.canvas",
                "nodes": [{"id": "x1", "type": "link", "x": 0, "y": 0, "width": 200, "height": 100, "url": "javascript:alert(1)"}],
                "edges": [],
            },
        )
        assert xss_link.status_code == 400

        escape_file = client.put(
            f"/api/vaults/{vid}/canvas",
            headers=_auth(app),
            json={
                "path": "Boards/BadFile.canvas",
                "nodes": [{"id": "f1", "type": "file", "x": 0, "y": 0, "width": 200, "height": 100, "file": "../../etc/passwd"}],
                "edges": [],
            },
        )
        assert escape_file.status_code == 403

        wrong_ext = client.put(
            f"/api/vaults/{vid}/canvas",
            headers=_auth(app),
            json={"path": "Boards/NotACanvas.md", "nodes": [], "edges": []},
        )
        assert wrong_ext.status_code == 403

        # List canvases
        listed = client.get(f"/api/vaults/{vid}/canvases", headers=_auth(app)).json()["canvases"]
        assert len(listed) == 1
        assert listed[0]["path"] == "Boards/SystemMap.canvas"
        assert listed[0]["node_count"] == 4
        assert listed[0]["edge_count"] == 1

    # Sync engine attachment whitelist includes `.canvas` boards automatically
    fs = VaultFS(vault)
    assert "Boards/SystemMap.canvas" in fs.list_syncable_attachments()

    # CLI `aim-md canvas` + MCP `vault_canvas_*` parity
    runner = CliRunner()
    c_init = runner.invoke(
        cli,
        ["--config", str(cfg_path), "canvas", "create", "CLI-Flow.canvas", "--vault", str(vault)],
    )
    assert c_init.exit_code == 0, c_init.output
    n1 = runner.invoke(
        cli,
        [
            "--config", str(cfg_path),
            "canvas", "add-node", "CLI-Flow.canvas",
            "--type", "text", "--id", "cli_a", "--text", "Start",
            "--vault", str(vault),
        ],
    )
    assert n1.exit_code == 0 and n1.output.strip() == "cli_a"
    n2 = runner.invoke(
        cli,
        [
            "--config", str(cfg_path),
            "canvas", "add-node", "CLI-Flow.canvas",
            "--type", "file", "--id", "cli_b", "--file", "Architecture.md",
            "--x", "320",
            "--vault", str(vault),
        ],
    )
    assert n2.exit_code == 0 and n2.output.strip() == "cli_b"
    e_cli = runner.invoke(
        cli,
        [
            "--config", str(cfg_path),
            "canvas", "connect", "CLI-Flow.canvas",
            "--from", "cli_a", "--to", "cli_b", "--label", "links to",
            "--vault", str(vault),
        ],
    )
    assert e_cli.exit_code == 0, e_cli.output

    _, mcp_service = build_mcp_server(config_path=cfg_path, default_vault_path=vault)
    mcp_board = mcp_service.vault_canvas_read("CLI-Flow.canvas")
    assert len(mcp_board["nodes"]) == 2
    assert mcp_board["edges"][0]["label"] == "links to"


def test_gfm_table_formatter_sorter_and_safe_formulas_ignore_fences(tmp_path: Path) -> None:
    vault = tmp_path / "table_vault"
    vault.mkdir()
    note_rel = "Finance/Budget.md"
    (vault / "Finance").mkdir()
    (vault / note_rel).write_text(
        "# Q4 Budget\n\n"
        "```markdown\n"
        "| Fenced | Value |\n"
        "| --- | --- |\n"
        "| Untouched | =SUM(B1:B2) |\n"
        "```\n\n"
        "| Item | Qty | UnitCost | LineTotal |\n"
        "| :--- | :---: | ---: | ---: |\n"
        "| NVMe\\|Gen5 | 2 | 150 | =B1*C1 |\n"
        "| MiniPC | 1 | 650 | =B2*C2 |\n"
        "| CablePack | 4 | 12.5 | =B3*C3 |\n"
        "| **Total** | =SUM(B1:B3) | =AVG(C1:C3) | =ROUND(SUM(D1:D3), 2) |\n",
        encoding="utf-8",
    )

    cfg_path = tmp_path / "table-aim-md.yaml"
    app = create_app(config_path=cfg_path, default_vault_path=vault)

    with TestClient(app) as client:
        vid = client.get("/api/vaults", headers=_auth(app)).json()["active_vault_id"]

        listed = client.get(
            f"/api/vaults/{vid}/tables",
            params={"path": note_rel},
            headers=_auth(app),
        ).json()
        # Fenced markdown example table MUST be ignored; only the real table is parsed!
        assert listed["count"] == 1
        assert listed["tables"][0]["headers"] == ["Item", "Qty", "UnitCost", "LineTotal"]
        assert listed["tables"][0]["rows"][0][0] == "NVMe\\|Gen5"

        fmt_res = client.post(
            f"/api/vaults/{vid}/tables/format",
            headers=_auth(app),
            json={"path": note_rel, "evaluate_formulas": True},
        )
        assert fmt_res.status_code == 200, fmt_res.text
        updated_md = fmt_res.json()["note"]["content"]

        # Fenced table was NOT mutated!
        assert "| Untouched | =SUM(B1:B2) |" in updated_md
        # Real table formulas evaluated accurately: 2*150=300, 1*650=650, 4*12.5=50 -> sum=1000, qty sum=7
        assert "<!-- =B1*C1 --> 300" in updated_md
        assert "<!-- =B2*C2 --> 650" in updated_md
        assert "<!-- =B3*C3 --> 50" in updated_md
        assert "<!-- =SUM(B1:B3) --> 7" in updated_md
        assert "<!-- =ROUND(SUM(D1:D3), 2) --> 1000" in updated_md

        # Test cycle & div-by-zero protection
        upd_cycle = client.post(
            f"/api/vaults/{vid}/tables/update",
            headers=_auth(app),
            json={
                "path": note_rel,
                "table_index": 0,
                "headers": ["A", "B"],
                "alignments": ["left", "right"],
                "rows": [
                    ["=B1", "=A1"],
                    ["10", "=A2/0"],
                ],
                "evaluate_formulas": True,
            },
        )
        assert upd_cycle.status_code == 200
        rows_after = upd_cycle.json()["table"]["rows"]
        assert "#CYCLE!" in rows_after[0][0]
        assert "#DIV/0!" in rows_after[1][1]


@pytest.mark.asyncio
async def test_weekly_and_monthly_periodic_notes_and_idempotent_rollup_refresh(tmp_path: Path) -> None:
    vault = tmp_path / "periodic_vault"
    (vault / "Daily Notes").mkdir(parents=True)
    (vault / "Daily Notes" / "2026-12-28.md").write_text(
        "---\ntags: [daily, sprint]\n---\n# 2026-12-28\n"
        "- [x] Ship Canvas engine #canvas\n"
        "- [ ] Write benchmark notes #perf\n",
        encoding="utf-8",
    )
    (vault / "Daily Notes" / "2026-12-29.md").write_text(
        "---\ntags: [daily]\n---\n# 2026-12-29\n"
        "- [x] Ship Table formula parser #tables\n",
        encoding="utf-8",
    )

    cfg_path = tmp_path / "periodic-aim-md.yaml"
    app = create_app(config_path=cfg_path, default_vault_path=vault)

    with TestClient(app) as client:
        vid = client.get("/api/vaults", headers=_auth(app)).json()["active_vault_id"]

        # 1. Create ISO Week 2026-W53 note (covers 2026-12-28 .. 2027-01-03)
        wk_res = client.post(
            f"/api/vaults/{vid}/calendar/weekly/2026-W53",
            headers=_auth(app),
        )
        assert wk_res.status_code == 200, wk_res.text
        wk_payload = wk_res.json()
        assert wk_payload["created"] is True
        assert wk_payload["period"] == "2026-W53"
        assert wk_payload["rollup"]["days_logged"] == 2
        assert wk_payload["rollup"]["total_tasks"] == 3
        assert wk_payload["rollup"]["completed_tasks"] == 2
        assert "Write benchmark notes" in wk_payload["note"]["content"]

        # 2. User edits custom reflections above the rollup marker
        wk_path = wk_payload["note"]["path"]
        edited_text = wk_payload["note"]["content"].replace(
            "- [ ] Key outcome for 2026-W53",
            "- [x] Custom human reflection that MUST NEVER be overwritten!",
        )
        save_res = client.put(
            f"/api/vaults/{vid}/notes",
            headers=_auth(app),
            json={"path": wk_path, "content": edited_text, "expected_etag": wk_payload["note"]["etag"]},
        )
        assert save_res.status_code == 200

        # 3. Add a 3rd Daily Note (2026-12-30) and refresh rollup in-place!
        client.put(
            f"/api/vaults/{vid}/notes",
            headers=_auth(app),
            json={
                "path": "Daily Notes/2026-12-30.md",
                "content": "# 2026-12-30\n- [ ] Finalize year-end review\n",
                "create_only": True,
            },
        )
        refreshed = client.post(
            f"/api/vaults/{vid}/calendar/weekly/2026-W53?refresh_rollup=true",
            headers=_auth(app),
        ).json()
        assert refreshed["created"] is False
        assert refreshed["rollup"]["days_logged"] == 3
        assert "Finalize year-end review" in refreshed["note"]["content"]
        assert "Custom human reflection that MUST NEVER be overwritten!" in refreshed["note"]["content"]

        # 4. Monthly rollup (`2026-12`) + Calendar month metadata (`weeks` & `monthly_note`)
        mo_res = client.post(
            f"/api/vaults/{vid}/calendar/monthly/2026-12",
            headers=_auth(app),
        ).json()
        assert mo_res["created"] is True
        assert mo_res["rollup"]["days_logged"] == 3

        cal_meta = client.get(
            f"/api/vaults/{vid}/calendar?year=2026&month=12",
            headers=_auth(app),
        ).json()
        assert cal_meta["monthly_note"]["exists"] is True
        w53_entry = next(w for w in cal_meta["weeks"] if w["period"] == "2026-W53")
        assert w53_entry["exists"] is True

    # CLI & MCP periodic verification
    runner = CliRunner()
    cli_mo = runner.invoke(
        cli,
        ["--config", str(cfg_path), "periodic", "monthly", "2026-12", "--vault", str(vault), "--json"],
    )
    assert cli_mo.exit_code == 0, cli_mo.output
    assert json.loads(cli_mo.output)["rollup"]["days_logged"] == 3

    server, mcp_service = build_mcp_server(config_path=cfg_path, default_vault_path=vault)
    tool_names = {t.name for t in await server.list_tools()}
    assert {
        "vault_periodic_rollup",
        "vault_canvas_list",
        "vault_canvas_read",
        "vault_canvas_write",
    }.issubset(tool_names)
    mcp_wk = mcp_service.vault_periodic_rollup(kind="weekly", period="2026-W53", refresh_rollup=True)
    assert mcp_wk["rollup"]["days_logged"] == 3
