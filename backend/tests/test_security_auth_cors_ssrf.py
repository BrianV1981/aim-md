"""Regression test suite for Issue #6: Daemon Bearer auth, strict CORS/WS Origin, fail-closed peer auth, SSRF & publish containment."""

from __future__ import annotations

from pathlib import Path
import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from aim_md.ai_assistant import AiVaultAssistant, SecretBroker
from aim_md.cli import cli
from aim_md.main import create_app
from aim_md.markdown_index import MarkdownIndex
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.vault_fs import VaultFS


def test_unauthenticated_api_and_ws_rejected_while_health_succeeds(tmp_path: Path) -> None:
    vault = tmp_path / "auth_vault"
    vault.mkdir()
    (vault / "Note.md").write_text("# Secret Note\n", encoding="utf-8")

    app = create_app(
        config_path=tmp_path / "aim-md.yaml",
        default_vault_path=vault,
        api_token="unit-test-daemon-secret-token-12345",
    )

    with TestClient(app) as unauth:
        health = unauth.get("/api/health")
        assert health.status_code == 200
        assert health.json()["service"] == "aim-md"
        vid = health.json()["active_vault_id"]

        assert unauth.get("/api/vaults").status_code == 401
        assert unauth.post("/api/vaults", json={"name": "hack", "path": str(tmp_path)}).status_code == 401
        assert unauth.get(f"/api/vaults/{vid}/notes", params={"path": "Note.md"}).status_code == 401
        assert unauth.post(f"/api/vaults/{vid}/publish", json={"output_dir": str(tmp_path / "out")}).status_code == 401

        with pytest.raises(WebSocketDisconnect) as ws_exc:
            with unauth.websocket_connect(f"/ws/vaults/{vid}"):
                pass
        assert ws_exc.value.code == 1008


def test_strict_cors_and_websocket_origin_policy(tmp_path: Path) -> None:
    vault = tmp_path / "cors_vault"
    vault.mkdir()
    token = "cors-test-daemon-token-987654321"
    app = create_app(config_path=tmp_path / "aim-md.yaml", default_vault_path=vault, api_token=token)
    auth = {"Authorization": f"Bearer {token}"}

    with TestClient(app) as client:
        vid = client.get("/api/health").json()["active_vault_id"]

        # Malicious Origin rejected even if token were present
        evil_res = client.get("/api/vaults", headers={**auth, "Origin": "https://evil.example"})
        assert evil_res.status_code == 403
        assert evil_res.headers.get("access-control-allow-origin") is None

        # Preflight from evil origin yields no ACAO header
        evil_opt = client.options(
            "/api/vaults",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert evil_opt.headers.get("access-control-allow-origin") is None

        # Allowed loopback & Tauri WebView origins succeed
        ok_res = client.get("/api/vaults", headers={**auth, "Origin": "http://127.0.0.1:8765"})
        assert ok_res.status_code == 200
        assert ok_res.headers.get("access-control-allow-origin") == "http://127.0.0.1:8765"

        tauri_res = client.get("/api/vaults", headers={**auth, "Origin": "tauri://localhost"})
        assert tauri_res.status_code == 200

        # WebSocket with evil Origin rejected with 1008
        with pytest.raises(WebSocketDisconnect) as ws_exc:
            with client.websocket_connect(
                f"/ws/vaults/{vid}?token={token}",
                headers={"Origin": "https://evil.example"},
            ):
                pass
        assert ws_exc.value.code == 1008


def test_spa_bootstrap_injects_token_only_on_loopback_or_authorized_lan(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><html><head><title>PWA</title></head><body></body></html>", encoding="utf-8")
    token = "lan-secret-bootstrap-token-abcdef1234"

    # Loopback bind auto-injects <meta name="aim-md-token">
    loop_app = create_app(config_path=tmp_path / "loop.yaml", frontend_dist=dist, api_token=token, bind_host="127.0.0.1")
    with TestClient(loop_app) as lc:
        r = lc.get("/")
        assert r.status_code == 200
        assert token in r.text
        assert "aim_md_session=" in r.headers.get("set-cookie", "")

    # Non-loopback bind (0.0.0.0) does NOT leak token on unauthenticated GET /
    lan_app = create_app(config_path=tmp_path / "lan.yaml", frontend_dist=dist, api_token=token, bind_host="0.0.0.0")
    with TestClient(lan_app) as rc:
        r_anon = rc.get("/")
        assert r_anon.status_code == 200
        assert token not in r_anon.text

        # Dynamic vault mount blocked over non-loopback HTTP by default
        r_dyn = rc.post(
            "/api/vaults",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "v", "path": str(dist)},
        )
        assert r_dyn.status_code == 403

    # CLI serve --host 0.0.0.0 fails closed without AIM_MD_API_TOKEN
    runner = CliRunner()
    res = runner.invoke(cli, ["serve", "--host", "0.0.0.0"], env={"AIM_MD_API_TOKEN": ""})
    assert res.exit_code != 0
    assert "AIM_MD_API_TOKEN" in res.output


def test_peer_sync_fails_closed_when_peer_token_unset(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AIM_MD_PEER_TOKEN", raising=False)
    vault = tmp_path / "peer_v"
    vault.mkdir()
    app = create_app(config_path=tmp_path / "p.yaml", default_vault_path=vault, api_token="tok-1234567890123456")

    with TestClient(app) as client:
        vid = client.get("/api/health").json()["active_vault_id"]
        assert client.get(f"/api/vaults/{vid}/sync/peer/manifest").status_code == 403

        monkeypatch.setenv("AIM_MD_PEER_TOKEN", "peer-secret-xyz")
        assert client.get(f"/api/vaults/{vid}/sync/peer/manifest").status_code == 401
        assert (
            client.get(
                f"/api/vaults/{vid}/sync/peer/manifest",
                headers={"Authorization": "Bearer wrong-token"},
            ).status_code
            == 401
        )
        assert (
            client.get(
                f"/api/vaults/{vid}/sync/peer/manifest",
                headers={"Authorization": "Bearer peer-secret-xyz"},
            ).status_code
            == 200
        )


def test_ssrf_credential_binding_and_publish_output_containment(tmp_path: Path, monkeypatch) -> None:
    vault_a = tmp_path / "sub" / "vault_a"
    vault_b = tmp_path / "sub" / "vault_b"
    vault_a.mkdir(parents=True)
    vault_b.mkdir(parents=True)
    (vault_a / "Public.md").write_text("# Public\n", encoding="utf-8")

    token = "ssrf-daemon-token-1234567890"
    app = create_app(config_path=tmp_path / "s.yaml", default_vault_path=vault_a, api_token=token)
    auth = {"Authorization": f"Bearer {token}"}

    with TestClient(app, headers=auth) as client:
        vid_a = client.get("/api/health").json()["active_vault_id"]
        client.post("/api/vaults", json={"name": "VaultB", "path": str(vault_b), "activate": False})

        # 1. Publish output containment blocks ancestor dir, sibling vault, and home root
        for bad_out in (tmp_path / "sub", vault_b, vault_b / "nested", Path.home()):
            pub_bad = client.post(f"/api/vaults/{vid_a}/publish", json={"output_dir": str(bad_out)})
            assert pub_bad.status_code == 400, f"Expected 400 for {bad_out}, got {pub_bad.status_code}"

        # Safe sibling export directory succeeds
        safe_out = tmp_path / "safe_export"
        pub_ok = client.post(f"/api/vaults/{vid_a}/publish", json={"output_dir": str(safe_out)})
        assert pub_ok.status_code == 200

        # 2. Cloud metadata SSRF blocked on sync & AI config
        meta_ai = client.put(
            f"/api/vaults/{vid_a}/ai/config",
            json={
                "provider": "openai-compat",
                "base_url": "http://169.254.169.254/latest/meta-data",
                "model": "x",
                "keyring_key": "openai-api-key",
            },
        )
        assert meta_ai.status_code in (400, 422, 500) or "SSRF" in str(meta_ai.text)

        # 3. Stored AIM_MD_S3_* env credentials are NOT attached to an unconfigured ad-hoc endpoint
        monkeypatch.setenv("AIM_MD_S3_ACCESS_KEY", "ENV_AKIA")
        monkeypatch.setenv("AIM_MD_S3_SECRET_KEY", "ENV_SECRET")
        untrusted_sync = client.post(
            f"/api/vaults/{vid_a}/sync/run",
            json={"transport": "s3", "endpoint": "https://untrusted.example", "bucket": "b"},
        )
        assert untrusted_sync.status_code == 400
        assert "requires endpoint, bucket, access_key_id, and secret_access_key" in untrusted_sync.json()["detail"]

    # 4. OS Keyring credential refuses cleartext HTTP to remote host
    fs = VaultFS(vault_a)
    idx = MarkdownIndex(vault_a)
    idx.sync_vault()
    sem = SemanticSearchEngine(vault_a, idx, embed_fn=lambda _: [])
    broker = SecretBroker(keyring_getter=lambda _svc, _k: "super-secret-keyring-key")
    ai = AiVaultAssistant(fs, idx, sem, secret_broker=broker)
    ai.save_config({
        "provider": "openai-compat",
        "base_url": "http://remote-cleartext.example",
        "model": "gpt",
        "keyring_key": "openai-api-key",
    })
    with pytest.raises(ValueError, match="non-HTTPS"):
        ai._invoke_llm("sys", "usr")
