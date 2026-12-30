"""TDD suite for Issue #16: 1-Click `aimpair1:` Pairing, OS Keyring Secret Store & Saved-Profile Auto-Sync."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from click.testing import CliRunner
from fastapi.testclient import TestClient

from aim_md.cli import cli
from aim_md.main import create_app
from aim_md.sync_engine import LanPeerSyncTransport
from aim_md.sync_pairing import clear_memory_keyring_for_tests, parse_pairing_code


def _auth(app: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {app.state.api_token}"}


def test_two_device_aimpair1_e2ee_pairing_keyring_autosync_and_revocation(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("AIM_MD_KEYRING_BACKEND", "memory")
    monkeypatch.delenv("AIM_MD_PEER_TOKEN", raising=False)
    monkeypatch.delenv("AIM_MD_SYNC_PASSPHRASE", raising=False)
    clear_memory_keyring_for_tests()

    host_dir = tmp_path / "host_vault"
    client_dir = tmp_path / "client_vault"
    host_dir.mkdir()
    client_dir.mkdir()
    (host_dir / "EncryptedWelcome.md").write_text(
        "# Effortless E2EE\nSynced with zero terminal env vars!\n",
        encoding="utf-8",
    )

    host_app = create_app(config_path=tmp_path / "host.yaml", default_vault_path=host_dir)
    client_app = create_app(config_path=tmp_path / "client.yaml", default_vault_path=client_dir)

    with TestClient(host_app) as host_http, TestClient(client_app) as client_http:
        host_vid = host_http.get("/api/vaults", headers=_auth(host_app)).json()["active_vault_id"]
        client_vid = client_http.get("/api/vaults", headers=_auth(client_app)).json()["active_vault_id"]

        # Before generating an invite (and with AIM_MD_PEER_TOKEN unset), /sync/peer/* fails closed (403)
        closed_res = host_http.get(f"/api/vaults/{host_vid}/sync/peer/manifest")
        assert closed_res.status_code == 403

        # 1. Host generates a 1-click pairing invite & stores E2EE passphrase in OS Keyring
        create_res = host_http.post(
            f"/api/vaults/{host_vid}/sync/pairing/create",
            headers=_auth(host_app),
            json={
                "endpoint": "http://testserver",
                "encrypt_aimenc1": True,
                "passphrase": "sovereign-e2ee-passphrase",
                "remember_secrets": True,
            },
        )
        assert create_res.status_code == 200, create_res.text
        invite_data = create_res.json()["invite"]
        pairing_code = invite_data["pairing_code"]
        assert pairing_code.startswith("aimpair1:")

        # Verify zero plaintext token or passphrase exists anywhere on disk in host_dir/.aim-md!
        pairing_disk = (host_dir / ".aim-md" / "sync" / "peer_pairing.json").read_text(encoding="utf-8")
        parsed_invite = parse_pairing_code(pairing_code)
        assert parsed_invite["auth_token"] not in pairing_disk
        assert "sovereign-e2ee-passphrase" not in pairing_disk

        # Verify GET /sync/status NEVER leaks raw secret values (boolean flags only!)
        st_raw = host_http.get(f"/api/vaults/{host_vid}/sync/status", headers=_auth(host_app)).text
        assert "sovereign-e2ee-passphrase" not in st_raw
        assert parsed_invite["auth_token"] not in st_raw
        st_json = json.loads(st_raw)
        assert st_json["stored_secrets"]["has_passphrase"] is True
        assert st_json["host_pairing"]["active"] is True

        # Wrong token is rejected with 401
        bad_tok_res = host_http.get(
            f"/api/vaults/{host_vid}/sync/peer/manifest",
            headers={"Authorization": "Bearer wrong-token-1234567890"},
        )
        assert bad_tok_res.status_code == 401

        # 2. Client applies the `aimpair1:` code + passphrase into its OS Keyring
        apply_res = client_http.post(
            f"/api/vaults/{client_vid}/sync/pairing/apply",
            headers=_auth(client_app),
            json={
                "pairing_code": pairing_code,
                "passphrase": "sovereign-e2ee-passphrase",
                "remember_secrets": True,
                "auto_sync_enabled": True,
                "auto_sync_interval_sec": 60,
            },
        )
        assert apply_res.status_code == 200, apply_res.text
        applied_cfg = apply_res.json()["config"]
        assert applied_cfg["auto_sync_enabled"] is True
        assert applied_cfg["encrypt_aimenc1"] is True

        # Route LanPeerSyncTransport in-process to host_http so we prove full AIMENC1 wire E2EE
        def _inproc_http(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
            rel = url.replace("http://testserver", "")
            resp = host_http.request(method=method, url=rel, headers=headers, content=body)
            return resp.status_code, resp.content

        orig_init = LanPeerSyncTransport.__init__

        def _patched_init(self: Any, peer_url: str, peer_vault_id: str, auth_token: str | None = None, http_fn: Any = None) -> None:
            orig_init(self, peer_url, peer_vault_id, auth_token=auth_token, http_fn=_inproc_http)

        monkeypatch.setattr(LanPeerSyncTransport, "__init__", _patched_init)

        # 3. Background Auto-Sync runs with an EMPTY `{}` body (resolving saved config + OS Keyring!)
        auto_res = client_http.post(
            f"/api/vaults/{client_vid}/sync/run",
            headers=_auth(client_app),
            json={},
        )
        assert auto_res.status_code == 200, auto_res.text
        receipt = auto_res.json()
        assert receipt["encrypted"] is True
        assert receipt["pulled"] == 1
        assert (client_dir / "EncryptedWelcome.md").read_text(encoding="utf-8").startswith("# Effortless E2EE")

        # 4. Revoking the host pairing invite immediately shuts the door (403)
        rev_res = host_http.delete(f"/api/vaults/{host_vid}/sync/pairing", headers=_auth(host_app))
        assert rev_res.status_code == 200
        blocked_after_revoke = client_http.post(
            f"/api/vaults/{client_vid}/sync/run",
            headers=_auth(client_app),
            json={},
        )
        assert blocked_after_revoke.status_code == 502

        # 5. Forgetting saved OS Keyring credentials clears all boolean presence flags
        clr_res = client_http.delete(f"/api/vaults/{client_vid}/sync/credentials", headers=_auth(client_app))
        assert clr_res.status_code == 200
        assert clr_res.json()["stored_secrets"]["has_passphrase"] is False
        assert clr_res.json()["stored_secrets"]["has_peer_token"] is False


def test_cli_sync_pair_init_pair_join_and_forget_keys(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AIM_MD_KEYRING_BACKEND", "memory")
    monkeypatch.setenv("AIM_MD_SYNC_PASSPHRASE", "cli-passphrase-256")
    clear_memory_keyring_for_tests()

    runner = CliRunner()
    cfg_file = tmp_path / "cli-aim-md.yaml"
    v_host = tmp_path / "v_host"
    v_join = tmp_path / "v_join"
    v_host.mkdir()
    v_join.mkdir()

    runner.invoke(cli, ["--config", str(cfg_file), "vaults", "add", "HostVault", str(v_host)])
    runner.invoke(cli, ["--config", str(cfg_file), "vaults", "add", "JoinVault", str(v_join)])

    init_res = runner.invoke(
        cli,
        [
            "--config",
            str(cfg_file),
            "sync",
            "pair-init",
            "--vault",
            "hostvault",
            "--endpoint",
            "http://100.64.0.42:18765",
        ],
    )
    assert init_res.exit_code == 0, init_res.output
    code = init_res.output.strip()
    assert code.startswith("aimpair1:")

    join_res = runner.invoke(
        cli,
        ["--config", str(cfg_file), "sync", "pair-join", code, "--vault", "joinvault", "--json"],
    )
    assert join_res.exit_code == 0, join_res.output
    joined = json.loads(join_res.output)
    assert joined["config"]["endpoint"] == "http://100.64.0.42:18765"
    assert joined["config"]["peer_vault_id"] == "hostvault"
    assert joined["stored_secrets"]["has_peer_token"] is True
    assert joined["stored_secrets"]["has_passphrase"] is True

    forget_res = runner.invoke(
        cli,
        ["--config", str(cfg_file), "sync", "forget-keys", "--vault", "joinvault"],
    )
    assert forget_res.exit_code == 0, forget_res.output
