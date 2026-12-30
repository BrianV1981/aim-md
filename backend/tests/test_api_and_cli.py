"""TDD test suite for FastAPI REST/WebSocket endpoints & aim-md CLI."""

from __future__ import annotations

import json
from pathlib import Path
from click.testing import CliRunner
from fastapi.testclient import TestClient

from aim_md.cli import cli
from aim_md.main import create_app


def test_fastapi_vault_lifecycle_etag_conflict_calendar_and_search(tmp_path: Path) -> None:
    cfg_path = tmp_path / "aim-md.yaml"
    vault_dir = tmp_path / "demo_vault"
    vault_dir.mkdir()
    (vault_dir / "Welcome.md").write_text(
        "---\ntags: [welcome]\n---\n# Welcome\nLink to [[Roadmap]].\n- [ ] Test task\n",
        encoding="utf-8",
    )
    (vault_dir / "Roadmap.md").write_text(
        "# Roadmap\nPhase 1 ships CodeMirror 6 and FastAPI.\n",
        encoding="utf-8",
    )

    app = create_app(config_path=cfg_path, default_vault_path=vault_dir)
    auth_headers = {"Authorization": f"Bearer {app.state.api_token}"}
    with TestClient(app, headers=auth_headers) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        vault_id = health.json()["active_vault_id"]
        assert vault_id is not None

        # Tree endpoint
        tree = client.get(f"/api/vaults/{vault_id}/tree")
        assert tree.status_code == 200
        assert "Welcome.md" in tree.json()["files"]

        # Read note + ETag
        read_res = client.get(f"/api/vaults/{vault_id}/notes", params={"path": "Welcome.md"})
        assert read_res.status_code == 200
        etag = read_res.json()["etag"]
        assert len(etag) == 64

        # Path traversal returns 403
        escape_res = client.get(f"/api/vaults/{vault_id}/notes", params={"path": "../aim-md.yaml"})
        assert escape_res.status_code == 403

        # Update note with matching ETag
        put_ok = client.put(
            f"/api/vaults/{vault_id}/notes",
            json={
                "path": "Welcome.md",
                "content": "# Welcome\nLink to [[Roadmap]].\n- [ ] Test task\nUpdated!\n",
                "expected_etag": etag,
            },
        )
        assert put_ok.status_code == 200
        new_etag = put_ok.json()["etag"]
        assert new_etag != etag

        # Stale ETag returns 409 Conflict with current server state
        put_conflict = client.put(
            f"/api/vaults/{vault_id}/notes",
            json={
                "path": "Welcome.md",
                "content": "# Overwrite attempt\n",
                "expected_etag": etag,
            },
        )
        assert put_conflict.status_code == 409
        assert put_conflict.json()["detail"]["current_etag"] == new_etag

        # Atomic task toggle
        toggle_res = client.post(
            f"/api/vaults/{vault_id}/notes/toggle-task",
            json={"path": "Welcome.md", "line_number": 3, "expected_etag": new_etag},
        )
        assert toggle_res.status_code == 200
        assert "- [x] Test task" in toggle_res.json()["content"]

        # Backlinks on Roadmap.md
        bl = client.get(f"/api/vaults/{vault_id}/backlinks", params={"path": "Roadmap.md"})
        assert bl.status_code == 200
        assert bl.json()["backlinks"][0]["source_path"] == "Welcome.md"

        # Graph endpoint
        graph = client.get(f"/api/vaults/{vault_id}/graph")
        assert graph.status_code == 200
        assert len(graph.json()["nodes"]) == 2
        assert len(graph.json()["edges"]) == 1

        # Calendar Daily Note auto-create
        daily = client.post(f"/api/vaults/{vault_id}/calendar/daily/2026-12-28")
        assert daily.status_code == 200
        assert daily.json()["created"] is True
        assert "2026-12-28" in daily.json()["note"]["content"]

        # Search endpoint (offline semantic graceful fallback)
        search = client.get(
            f"/api/vaults/{vault_id}/search",
            params={"q": "CodeMirror", "semantic": "false"},
        )
        assert search.status_code == 200
        assert search.json()["results"][0]["path"] == "Roadmap.md"

        # WebSocket live handshake
        with client.websocket_connect(f"/ws/vaults/{vault_id}?token={app.state.api_token}") as ws:
            hello = ws.receive_json()
            assert hello == {"type": "connected", "vault_id": vault_id}


def test_aim_md_cli_commands(tmp_path: Path) -> None:
    cfg_path = tmp_path / "cli-config.yaml"
    vault_dir = tmp_path / "cli_vault"
    vault_dir.mkdir()
    (vault_dir / "Alpha.md").write_text("# Alpha\nReferences [[Beta]].\n", encoding="utf-8")
    (vault_dir / "Beta.md").write_text("# Beta\nSovereign Markdown CLI test.\n", encoding="utf-8")

    runner = CliRunner()
    env = {"AIM_MD_CONFIG": str(cfg_path)}

    res_idx = runner.invoke(cli, ["index", "--vault", str(vault_dir), "--json"], env=env)
    assert res_idx.exit_code == 0, res_idx.output
    assert json.loads(res_idx.output)["indexed"] == 2

    res_search = runner.invoke(
        cli,
        ["search", "Sovereign Markdown", "--vault", str(vault_dir), "--no-semantic", "--json"],
        env=env,
    )
    assert res_search.exit_code == 0, res_search.output
    payload = json.loads(res_search.output)
    assert payload["results"][0]["path"] == "Beta.md"

    res_read = runner.invoke(cli, ["read", "Beta.md", "--vault", str(vault_dir)], env=env)
    assert res_read.exit_code == 0
    assert "Sovereign Markdown CLI test." in res_read.output

    res_bl = runner.invoke(cli, ["backlinks", "Beta.md", "--vault", str(vault_dir), "--json"], env=env)
    assert res_bl.exit_code == 0
    assert json.loads(res_bl.output)["backlinks"][0]["source_path"] == "Alpha.md"

    res_daily = runner.invoke(
        cli,
        ["daily", "2026-12-28", "--vault", str(vault_dir), "--append", "- [ ] CLI captured note", "--json"],
        env=env,
    )
    assert res_daily.exit_code == 0, res_daily.output
    daily_payload = json.loads(res_daily.output)
    assert "CLI captured note" in daily_payload["content"]

    res_tasks = runner.invoke(
        cli,
        ["tasks", "--status", "open", "--vault", str(vault_dir), "--json"],
        env=env,
    )
    assert res_tasks.exit_code == 0, res_tasks.output
    assert json.loads(res_tasks.output)["count"] == 2

    res_query = runner.invoke(
        cli,
        ["query", "TABLE title, path", "--syntax", "dataview", "--vault", str(vault_dir), "--json"],
        env=env,
    )
    assert res_query.exit_code == 0, res_query.output
    assert json.loads(res_query.output)["count"] == 3
