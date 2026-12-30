"""TDD suite for Issue #19: Cross-OS Host Directory Browser (`/api/fs/browse` & `/api/fs/mkdir`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from aim_md.main import create_app


def _auth(app: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {app.state.api_token}"}


def test_fs_browse_breadcrumbs_vault_hints_hidden_toggle_and_mkdir(tmp_path: Path) -> None:
    sandbox = tmp_path / "host_tree"
    obs_vault = sandbox / "MyObsidianNotes"
    (obs_vault / ".obsidian").mkdir(parents=True)
    (obs_vault / "Welcome.md").write_text("# Secret Note Content Must Never Leak\n", encoding="utf-8")

    plain_folder = sandbox / "ScratchFolder"
    plain_folder.mkdir(parents=True)

    hidden_dir = sandbox / ".dot_secret"
    hidden_dir.mkdir(parents=True)

    default_vault = tmp_path / "active_v"
    default_vault.mkdir()

    app = create_app(config_path=tmp_path / "fs-aim-md.yaml", default_vault_path=default_vault)

    with TestClient(app) as client:
        # Unauthenticated request fails with 401
        unauth = client.get("/api/fs/browse", params={"path": str(sandbox)})
        assert unauth.status_code == 401

        # Default browse hides `.dot_secret` and identifies `MyObsidianNotes` as an Obsidian vault
        res = client.get(
            "/api/fs/browse",
            params={"path": str(sandbox)},
            headers=_auth(app),
        )
        assert res.status_code == 200, res.text
        payload = res.json()
        assert "Secret Note Content Must Never Leak" not in res.text
        assert Path(payload["current_path"]) == sandbox.resolve()
        assert len(payload["breadcrumbs"]) >= 2
        assert len(payload["quick_roots"]) >= 1

        names = [d["name"] for d in payload["directories"]]
        assert names == ["MyObsidianNotes", "ScratchFolder"]

        obs_entry = next(d for d in payload["directories"] if d["name"] == "MyObsidianNotes")
        assert obs_entry["has_obsidian"] is True
        assert obs_entry["md_count"] == 1
        assert obs_entry["is_vault_candidate"] is True

        plain_entry = next(d for d in payload["directories"] if d["name"] == "ScratchFolder")
        assert plain_entry["is_vault_candidate"] is False

        # Enabling show_hidden reveals `.dot_secret`
        hidden_res = client.get(
            "/api/fs/browse",
            params={"path": str(sandbox), "show_hidden": "true"},
            headers=_auth(app),
        ).json()
        assert ".dot_secret" in [d["name"] for d in hidden_res["directories"]]

        # Create a brand-new vault folder via POST /api/fs/mkdir
        mk_res = client.post(
            "/api/fs/mkdir",
            headers=_auth(app),
            json={"parent_path": str(sandbox), "name": "FreshSovereignVault"},
        )
        assert mk_res.status_code == 200, mk_res.text
        created_path = mk_res.json()["path"]
        assert Path(created_path).is_dir()

        # Duplicate mkdir fails with 409 Conflict
        dup_res = client.post(
            "/api/fs/mkdir",
            headers=_auth(app),
            json={"parent_path": str(sandbox), "name": "FreshSovereignVault"},
        )
        assert dup_res.status_code == 409

        # Path traversal & Windows reserved device names fail closed with 400
        for bad_name in ("../escape", "sub/nested", "CON", "nul.txt", "trailing."):
            bad_res = client.post(
                "/api/fs/mkdir",
                headers=_auth(app),
                json={"parent_path": str(sandbox), "name": bad_name},
            )
            assert bad_res.status_code == 400, f"Expected 400 for {bad_name!r}"


def test_fs_browse_blocked_in_readonly_and_non_loopback_daemon_modes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AIM_MD_ALLOW_DYNAMIC_VAULTS", raising=False)
    v = tmp_path / "v"
    v.mkdir()

    # 1. Read-only daemon blocks /api/fs/browse & /api/fs/mkdir (403)
    ro_app = create_app(
        config_path=tmp_path / "ro.yaml",
        default_vault_path=v,
        default_vault_read_only=True,
    )
    with TestClient(ro_app) as ro_client:
        assert ro_client.get("/api/fs/browse", headers=_auth(ro_app)).status_code == 403

    # 2. Non-loopback bind blocks /api/fs/browse unless AIM_MD_ALLOW_DYNAMIC_VAULTS=1
    lan_app = create_app(
        config_path=tmp_path / "lan.yaml",
        default_vault_path=v,
        bind_host="0.0.0.0",
        api_token="lan-strong-secret-token-123456",
    )
    with TestClient(lan_app) as lan_client:
        assert lan_client.get("/api/fs/browse", headers=_auth(lan_app)).status_code == 403
        monkeypatch.setenv("AIM_MD_ALLOW_DYNAMIC_VAULTS", "1")
        assert lan_client.get("/api/fs/browse", params={"path": str(tmp_path)}, headers=_auth(lan_app)).status_code == 200
