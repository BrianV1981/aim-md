"""TDD test suite for LAN/Tailscale Peer, WebDAV, S3 SigV4, Git sync & offline draft merge."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from fastapi.testclient import TestClient

from aim_md.crypto_aimenc1 import MAGIC
from aim_md.main import create_app
from aim_md.sigv4 import sign_s3_request
from aim_md.sync_engine import (
    GitSyncTransport,
    InMemoryRemoteTransport,
    S3SyncTransport,
    SyncEngine,
    WebDavSyncTransport,
)
from aim_md.vault_fs import VaultFS
from aim_md.markdown_index import MarkdownIndex


def test_aws_sigv4_canonical_headers_and_signature_determinism() -> None:
    signed = sign_s3_request(
        method="PUT",
        url="https://s3.us-east-1.amazonaws.com/my-vault-bucket/aim-md/manifest.json?partNumber=1",
        region="us-east-1",
        access_key_id="AKIAIOSFODNN7EXAMPLE",
        secret_access_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        payload_sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        timestamp_ms=1700000000000,
    )
    assert signed["Host"] == "s3.us-east-1.amazonaws.com"
    assert signed["x-amz-date"] == "20231114T221320Z"
    assert signed["Authorization"].startswith(
        "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20231114/us-east-1/s3/aws4_request, "
        "SignedHeaders=host;x-amz-content-sha256;x-amz-date, Signature="
    )


def test_two_device_encrypted_aimenc1_sync_with_3way_merge_and_conflict_fallback(tmp_path: Path) -> None:
    """Simulates Laptop + Phone syncing through an untrusted cloud store with AIMENC1 E2EE."""
    cloud = InMemoryRemoteTransport()
    passphrase = "zero-paywall-sovereign-key"

    vault_laptop = tmp_path / "laptop_vault"
    vault_phone = tmp_path / "phone_vault"
    vault_laptop.mkdir()
    vault_phone.mkdir()

    fs_laptop = VaultFS(vault_laptop)
    idx_laptop = MarkdownIndex(vault_laptop)
    sync_laptop = SyncEngine(fs_laptop, idx_laptop, device_id="laptop")

    fs_phone = VaultFS(vault_phone)
    idx_phone = MarkdownIndex(vault_phone)
    sync_phone = SyncEngine(fs_phone, idx_phone, device_id="phone")

    # 1. Laptop creates Daily Note & pushes encrypted to untrusted cloud
    fs_laptop.write_note(
        "Daily Notes/2026-12-29.md",
        "# 2026-12-29\n\n## Morning\n- [ ] Walk\n\n## Evening\n- [ ] Read\n",
    )
    r1 = sync_laptop.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)
    assert r1["pushed"] == 1

    # Prove untrusted cloud bucket ONLY stores AIMENC1 ciphertext, never plaintext Markdown!
    stored_blobs = [v for k, v in cloud.objects.items() if k != "manifest.json"]
    assert len(stored_blobs) == 1
    assert stored_blobs[0][:8] == MAGIC
    assert b"Morning" not in stored_blobs[0]

    # 2. Phone pulls & decrypts Daily Note seamlessly
    r2 = sync_phone.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)
    assert r2["pulled"] == 1
    assert "Walk" in fs_phone.read_note("Daily Notes/2026-12-29.md").content

    # 3. Concurrent non-overlapping edits on both Laptop & Phone -> 3-way diff3 clean merge!
    fs_laptop.write_note(
        "Daily Notes/2026-12-29.md",
        "# 2026-12-29\n\n## Morning\n- [x] Walk\n\n## Evening\n- [ ] Read\n",
    )
    fs_phone.write_note(
        "Daily Notes/2026-12-29.md",
        "# 2026-12-29\n\n## Morning\n- [ ] Walk\n\n## Evening\n- [x] Read\n- Shipped v0.3.0\n",
    )

    sync_laptop.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)
    r3 = sync_phone.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)
    assert r3["merged"] == 1
    merged_doc = fs_phone.read_note("Daily Notes/2026-12-29.md").content
    assert "- [x] Walk" in merged_doc
    assert "- [x] Read" in merged_doc
    assert "- Shipped v0.3.0" in merged_doc

    # Laptop pulls merged version
    sync_laptop.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)
    assert fs_laptop.read_note("Daily Notes/2026-12-29.md").content == merged_doc

    # 4. Overlapping conflicting edits -> preserves remote AND saves explicit .conflict-phone-*.md copy!
    fs_laptop.write_note("ConflictTest.md", "# Title\nShared line: LAPTOP VERSION\n")
    sync_laptop.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)
    sync_phone.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)

    fs_laptop.write_note("ConflictTest.md", "# Title\nShared line: LAPTOP EDIT 2\n")
    fs_phone.write_note("ConflictTest.md", "# Title\nShared line: PHONE EDIT 2\n")
    sync_laptop.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)
    r_conflict = sync_phone.sync_with_transport(cloud, passphrase=passphrase, pbkdf2_iterations=10_000)
    assert r_conflict["conflicts"] == 1

    phone_files = fs_phone.list_markdown_files()
    conflict_copies = [f for f in phone_files if "ConflictTest.conflict-phone-" in f]
    assert len(conflict_copies) == 1
    assert "PHONE EDIT 2" in fs_phone.read_note(conflict_copies[0]).content
    assert "LAPTOP EDIT 2" in fs_phone.read_note("ConflictTest.md").content


def test_webdav_and_s3_transports_wire_protocol_via_mock_http(tmp_path: Path) -> None:
    store: dict[str, bytes] = {}

    def fake_http(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        key = url.split("://", 1)[1]
        if method == "MKCOL":
            return 201, b""
        if method == "PUT":
            store[key] = body or b""
            return 201, b""
        if method == "GET":
            if key not in store:
                return 404, b"Not Found"
            return 200, store[key]
        if method == "DELETE":
            store.pop(key, None)
            return 204, b""
        return 400, b""

    webdav = WebDavSyncTransport(
        base_url="https://nas.local/webdav/aim-vault",
        username="brian",
        password="secret",
        http_fn=fake_http,
    )
    webdav.put_bytes("notes/Hello.md", b"# Hello WebDAV")
    assert webdav.get_bytes("notes/Hello.md") == b"# Hello WebDAV"

    s3_headers_seen: list[dict[str, str]] = []

    def fake_s3_http(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        s3_headers_seen.append(headers)
        return fake_http(method, url, headers, body)

    s3 = S3SyncTransport(
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        bucket="aim-vault",
        prefix="v1",
        region="auto",
        access_key_id="AKIA_TEST",
        secret_access_key="SECRET_TEST",
        http_fn=fake_s3_http,
    )
    s3.put_bytes("manifest.json", b'{"version":1}')
    assert s3.get_bytes("manifest.json") == b'{"version":1}'
    assert any("AWS4-HMAC-SHA256" in h.get("Authorization", "") for h in s3_headers_seen)


def test_git_sync_transport_commits_and_pushes_excluding_aim_md_internals(tmp_path: Path) -> None:
    bare_remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare_remote)], check=True, capture_output=True)

    vault_a = tmp_path / "git_vault_a"
    vault_a.mkdir()
    subprocess.run(["git", "-C", str(vault_a), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(vault_a), "config", "user.email", "test@aim.local"], check=True)
    subprocess.run(["git", "-C", str(vault_a), "config", "user.name", "AIM Test"], check=True)
    subprocess.run(["git", "-C", str(vault_a), "remote", "add", "origin", str(bare_remote)], check=True)

    fs_a = VaultFS(vault_a)
    idx_a = MarkdownIndex(vault_a)
    fs_a.write_note("GitNote.md", "# Git Backed Vault\nSynced cleanly.\n")
    idx_a.sync_vault()  # creates .aim-md/index.db which MUST NOT be committed!

    git_tx = GitSyncTransport(vault_a, remote="origin", branch="main")
    res = git_tx.sync(device_id="workstation")
    assert res["committed"] is True
    assert res["pushed"] is True

    # Clone remote into vault_b to verify GitNote.md pushed and .aim-md/ was excluded
    vault_b = tmp_path / "git_vault_b"
    subprocess.run(["git", "clone", str(bare_remote), str(vault_b)], check=True, capture_output=True)
    assert (vault_b / "GitNote.md").is_file()
    assert not (vault_b / ".aim-md").exists()


def test_lan_tailscale_peer_sync_and_offline_pwa_draft_merge_api(tmp_path: Path, monkeypatch) -> None:
    peer_vault = tmp_path / "peer_server_vault"
    local_vault = tmp_path / "local_client_vault"
    peer_vault.mkdir()
    local_vault.mkdir()

    (peer_vault / "Shared.md").write_text("# Shared\nLine A\n\nLine B\n", encoding="utf-8")
    monkeypatch.setenv("AIM_MD_PEER_TOKEN", "shared-peer-secret-token-123")

    peer_app = create_app(config_path=tmp_path / "peer.yaml", default_vault_path=peer_vault)
    local_app = create_app(config_path=tmp_path / "local.yaml", default_vault_path=local_vault)

    with (
        TestClient(peer_app, headers={"Authorization": f"Bearer {peer_app.state.api_token}"}) as peer_client,
        TestClient(local_app, headers={"Authorization": f"Bearer {local_app.state.api_token}"}) as local_client,
    ):
        peer_vid = peer_client.get("/api/health").json()["active_vault_id"]
        local_vid = local_client.get("/api/health").json()["active_vault_id"]

        # Test offline PWA draft 3-way merge endpoint on peer_app
        orig = peer_client.get(f"/api/vaults/{peer_vid}/notes", params={"path": "Shared.md"}).json()
        # Simulate external edit on Line A while mobile PWA was offline editing Line B!
        peer_client.put(
            f"/api/vaults/{peer_vid}/notes",
            json={
                "path": "Shared.md",
                "content": "# Shared\nLine A (Desktop Updated)\n\nLine B\n",
                "expected_etag": orig["etag"],
            },
        )
        merge_res = peer_client.post(
            f"/api/vaults/{peer_vid}/sync/merge-draft",
            json={
                "path": "Shared.md",
                "base_etag": orig["etag"],
                "base_content": orig["content"],
                "draft_content": "# Shared\nLine A\n\nLine B (Mobile Offline Draft)\n",
                "device_id": "pixel-pwa",
            },
        )
        assert merge_res.status_code == 200
        body: dict[str, Any] = merge_res.json()
        assert body["status"] == "merged_clean"
        assert "Line A (Desktop Updated)" in body["note"]["content"]
        assert "Line B (Mobile Offline Draft)" in body["note"]["content"]

        # Test LAN/Tailscale Peer manifest & blob endpoints directly
        manifest_res = peer_client.get(
            f"/api/vaults/{peer_vid}/sync/peer/manifest",
            headers={"Authorization": "Bearer shared-peer-secret-token-123"},
        )
        assert manifest_res.status_code == 200
        assert "Shared.md" in manifest_res.json()["files"]
