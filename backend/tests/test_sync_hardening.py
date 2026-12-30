"""Regression test suite for Issue #8: empty-remote wipe guard, SigV4 %20/+ encoding, peer E2EE & tombstones, diff3 trailing-newline/CRLF, binary media/.props sync, SHA-256 blob integrity, and Git read-only/Unicode."""

from __future__ import annotations

import json
import struct
import subprocess
from pathlib import Path
from typing import Any
import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from aim_md.cli import cli
from aim_md.crypto_aimenc1 import AIMENC1Error, HEADER_STRUCT, MAGIC, decrypt_bytes, decrypt_file, encrypt_file
from aim_md.main import create_app
from aim_md.markdown_index import MarkdownIndex
from aim_md.merge_engine import three_way_merge
from aim_md.sigv4 import _canonicalize_query_string, _canonicalize_uri_path, sign_s3_request
from aim_md.sync_engine import (
    GitSyncTransport,
    InMemoryRemoteTransport,
    LanPeerSyncTransport,
    S3SyncTransport,
    SyncEngine,
    WebDavSyncTransport,
)
from aim_md.vault_fs import ReadOnlyVaultError, VaultFS


def test_empty_remote_switch_never_wipes_local_vault_while_tombstones_and_modify_vs_delete_work(tmp_path: Path) -> None:
    vault_a = tmp_path / "vault_a"
    vault_b = tmp_path / "vault_b"
    vault_a.mkdir()
    vault_b.mkdir()

    fs_a = VaultFS(vault_a)
    sync_a = SyncEngine(fs_a, MarkdownIndex(vault_a), device_id="dev-a")
    fs_b = VaultFS(vault_b)
    sync_b = SyncEngine(fs_b, MarkdownIndex(vault_b), device_id="dev-b")

    for name in ("Alpha.md", "Beta.md", "Daily Notes/2026-12-29.md"):
        fs_a.write_note(name, f"# {name}\nSovereign data.\n")

    bucket_1 = InMemoryRemoteTransport()
    res1 = sync_a.sync_with_transport(bucket_1)
    assert res1["pushed"] == 3

    # CRITICAL (MD-001): Switching `sync_a` to a brand-new empty remote MUST push all 3 notes (0 deletions)!
    bucket_2_empty = InMemoryRemoteTransport()
    res_switch = sync_a.sync_with_transport(bucket_2_empty)
    assert res_switch["pushed"] == 3
    assert res_switch["pulled"] == 0
    assert len(fs_a.list_markdown_files()) == 3

    # Even if `bucket_2_empty` is completely wiped externally (manifest.json deleted), local files survive!
    bucket_2_empty.objects.clear()
    res_wiped_bucket = sync_a.sync_with_transport(bucket_2_empty)
    assert res_wiped_bucket["pushed"] == 3
    assert len(fs_a.list_markdown_files()) == 3

    # Genuine deletion tombstone on the SAME repo_uuid deletes unchanged local note, while modify-vs-delete saves conflict copy
    sync_b.sync_with_transport(bucket_2_empty)
    assert len(fs_b.list_markdown_files()) == 3

    # Device B deletes Alpha.md AND Beta.md, while Device A concurrently modifies Beta.md!
    fs_b.delete_note("Alpha.md")
    fs_b.delete_note("Beta.md")
    sync_b.sync_with_transport(bucket_2_empty)

    fs_a.write_note("Beta.md", "# Beta.md\nModified locally before seeing remote delete!\n")
    res_reconcile = sync_a.sync_with_transport(bucket_2_empty)
    assert res_reconcile["pulled"] == 1  # Alpha.md cleanly deleted
    assert res_reconcile["conflicts"] == 1  # Beta.md preserved via conflict copy!

    remaining_a = fs_a.list_markdown_files()
    assert "Alpha.md" not in remaining_a
    assert "Beta.md" not in remaining_a
    beta_conflicts = [p for p in remaining_a if p.startswith("Beta.conflict-dev-a-")]
    assert len(beta_conflicts) == 1
    assert "Modified locally before seeing remote delete!" in fs_a.read_note(beta_conflicts[0]).content


def test_s3_sigv4_single_encodes_spaces_unicode_and_preserves_plus_in_query() -> None:
    seen_urls: list[str] = []

    def fake_s3(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        seen_urls.append(url)
        # Recompute canonical URI directly to verify S3SyncTransport + sign_s3_request never double-encode %2520
        from urllib.parse import urlsplit

        path_part = urlsplit(url).path
        canon = _canonicalize_uri_path(path_part)
        assert "%2520" not in canon
        assert canon == "/mybucket/aim-md/notes/Daily%20Notes/2026-12-29%20%E6%97%A5%E8%A8%98.md"
        # Verify signature matches freshly signed raw unencoded path
        expected = sign_s3_request(
            method,
            "https://s3.us-east-1.amazonaws.com/mybucket/aim-md/notes/Daily Notes/2026-12-29 日記.md",
            "us-east-1",
            "AKIA_EXAMPLE",
            "SECRET_EXAMPLE",
            headers["x-amz-content-sha256"],
            timestamp_ms=1700000000000,
        )
        resigned_actual = sign_s3_request(
            method,
            url,
            "us-east-1",
            "AKIA_EXAMPLE",
            "SECRET_EXAMPLE",
            headers["x-amz-content-sha256"],
            timestamp_ms=1700000000000,
        )
        assert resigned_actual["Authorization"] == expected["Authorization"]
        return 200, b"ok"

    s3 = S3SyncTransport(
        endpoint_url="https://s3.us-east-1.amazonaws.com",
        bucket="mybucket",
        prefix="aim-md",
        region="us-east-1",
        access_key_id="AKIA_EXAMPLE",
        secret_access_key="SECRET_EXAMPLE",
        http_fn=fake_s3,
    )
    s3.put_bytes("notes/Daily Notes/2026-12-29 日記.md", b"# Daily\n")
    assert len(seen_urls) == 1
    assert _canonicalize_query_string("prefix=Daily+Notes&marker=a%2Bb") == "marker=a%2Bb&prefix=Daily%2BNotes"


def test_diff3_missing_trailing_newline_and_crlf_preservation_plus_empty_ancestor_merge(tmp_path: Path) -> None:
    # MD-018: Local edit strips trailing newline while remote appends a new task at EOF -> MUST NOT concatenate!
    base = "- [ ] Task A\n"
    local_no_nl = "- [x] Task A"
    remote_append = "- [ ] Task A\n- [ ] Task B\n"
    out = three_way_merge(base, local_no_nl, remote_append)
    assert out.clean is True
    assert out.merged_text == "- [x] Task A\n- [ ] Task B\n"

    # CRLF dominant line endings preserved
    crlf_out = three_way_merge(
        "# Note\r\n- [ ] A\r\n\r\n- [ ] B\r\n",
        "# Note\r\n- [x] A\r\n\r\n- [ ] B\r\n",
        "# Note\r\n- [ ] A\r\n\r\n- [x] B\r\n",
    )
    assert crlf_out.clean is True
    assert crlf_out.merged_text == "# Note\r\n- [x] A\r\n\r\n- [x] B\r\n"

    # MD-015: 0-byte `""` empty ancestor in merge_offline_draft merges cleanly instead of creating false conflict copy
    vault = tmp_path / "empty_anc_vault"
    vault.mkdir()
    fs = VaultFS(vault)
    engine = SyncEngine(fs, MarkdownIndex(vault), device_id="pwa")
    fs.write_note("Scratch.md", "")
    merged = engine.merge_offline_draft("Scratch.md", "# Drafted From Empty\n", base_content="")
    assert merged["status"] == "merged_clean"
    assert fs.read_note("Scratch.md").content == "# Drafted From Empty\n"


def test_binary_media_and_props_sync_integrity_checks_and_crypto_hardening(tmp_path: Path) -> None:
    v1 = tmp_path / "media_dev1"
    v2 = tmp_path / "media_dev2"
    v1.mkdir()
    v2.mkdir()

    audio_bytes = b"\x00\x00\x00\x1cftypM4A \x00\x00\x02\x00isomiso2\xff\xfe\xfd\x00BINARY_AUDIO"
    props_bytes = json.dumps({"schemaVersion": "2.1", "bookmarks": [{"offsetMs": 1200, "label": "Key point"}]}).encode("utf-8")
    photo_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01PHOTO_THUMB"

    (v1 / "Recordings" / ".props" / "media").mkdir(parents=True)
    (v1 / "Recordings" / "call.m4a").write_bytes(audio_bytes)
    (v1 / "Recordings" / ".props" / "call.json").write_bytes(props_bytes)
    (v1 / "Recordings" / ".props" / "media" / "call_1200.jpg").write_bytes(photo_bytes)
    (v1 / "Log.md").write_text("# Call Log\n![[Recordings/call.m4a]]\n", encoding="utf-8")

    cloud = InMemoryRemoteTransport()
    pw = "media-e2ee-passphrase"
    s1 = SyncEngine(VaultFS(v1), MarkdownIndex(v1), device_id="d1")
    s2 = SyncEngine(VaultFS(v2), MarkdownIndex(v2), device_id="d2")

    r_push = s1.sync_with_transport(cloud, passphrase=pw, pbkdf2_iterations=10_000)
    assert r_push["pushed"] == 4

    r_pull = s2.sync_with_transport(cloud, passphrase=pw, pbkdf2_iterations=10_000)
    assert r_pull["pulled"] == 4
    assert (v2 / "Recordings" / "call.m4a").read_bytes() == audio_bytes
    assert (v2 / "Recordings" / ".props" / "call.json").read_bytes() == props_bytes
    assert (v2 / "Recordings" / ".props" / "media" / "call_1200.jpg").read_bytes() == photo_bytes

    # MD-017: Tampering with manifest sha256 fails closed BEFORE writing corrupted note to v3
    v3 = tmp_path / "media_dev3"
    v3.mkdir()
    s3_eng = SyncEngine(VaultFS(v3), MarkdownIndex(v3), device_id="d3")
    raw_man = decrypt_bytes(cloud.objects["manifest.json"], passphrase=pw)
    tampered_man = json.loads(raw_man.decode("utf-8"))
    tampered_man["files"]["Log.md"]["sha256"] = "0" * 64
    from aim_md.crypto_aimenc1 import encrypt_bytes

    cloud.objects["manifest.json"] = encrypt_bytes(json.dumps(tampered_man).encode("utf-8"), passphrase=pw, iterations=10_000)
    with pytest.raises(RuntimeError, match="SHA-256 integrity mismatch"):
        s3_eng.sync_with_transport(cloud, passphrase=pw, pbkdf2_iterations=10_000)
    assert not (v3 / "Log.md").exists()

    # MD-017: Remote traversal key rejected & WebDAV MKCOL 403 fails closed
    s3_dummy = S3SyncTransport("https://s3.example.com", "bkt", "ak", "sk")
    with pytest.raises(ValueError, match="Traversal"):
        s3_dummy.get_bytes("notes/../../etc/passwd")

    dav = WebDavSyncTransport(
        "https://dav.example.com/vault",
        http_fn=lambda method, url, hdrs, body: (403, b"Forbidden") if method == "MKCOL" else (200, b""),
    )
    with pytest.raises(RuntimeError, match="MKCOL"):
        dav.put_bytes("Folder/Note.md", b"# Fail")

    # MD-017: Untrusted header PBKDF2 > 600_000 rejected in O(1) & decrypt_file preserves existing dst on failure
    malicious_header = HEADER_STRUCT.pack(MAGIC, 1, 5_000_000, b"s" * 16, b"i" * 12) + (b"x" * 32)
    with pytest.raises(AIMENC1Error, match="out of bounds"):
        decrypt_bytes(malicious_header, passphrase="any")

    good_src = tmp_path / "src.bin"
    enc_src = tmp_path / "src.aimenc"
    existing_dst = tmp_path / "existing_dst.bin"
    good_src.write_bytes(b"new-secret")
    existing_dst.write_bytes(b"KEEP_EXISTING_BYTES")
    encrypt_file(good_src, enc_src, passphrase="right-pw", iterations=10_000)
    with pytest.raises(AIMENC1Error):
        decrypt_file(enc_src, existing_dst, passphrase="wrong-pw")
    assert existing_dst.read_bytes() == b"KEEP_EXISTING_BYTES"


def test_peer_sync_e2ee_tombstones_attachments_and_git_encrypt_fail_closed(tmp_path: Path, monkeypatch) -> None:
    peer_dir = tmp_path / "peer_a"
    client_dir = tmp_path / "peer_b"
    peer_dir.mkdir()
    client_dir.mkdir()
    (peer_dir / "PeerNote.md").write_text("# Peer Secret\nEncrypted over LAN.\n", encoding="utf-8")
    (peer_dir / "clip.ogg").write_bytes(b"OggS_BINARY_CLIP")

    monkeypatch.setenv("AIM_MD_PEER_TOKEN", "peer-secret-token-888")
    peer_app = create_app(config_path=tmp_path / "pa.yaml", default_vault_path=peer_dir, api_token="tok-pa-1234567890")

    wire_payloads: list[bytes] = []

    with TestClient(peer_app, headers={"Authorization": "Bearer tok-pa-1234567890"}) as peer_http:
        peer_vid = peer_http.get("/api/health").json()["active_vault_id"]

        def asgi_http_fn(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
            if body:
                wire_payloads.append(body)
            from urllib.parse import urlsplit

            sp = urlsplit(url)
            path_q = f"{sp.path}?{sp.query}" if sp.query else sp.path
            resp = peer_http.request(method, path_q, headers=headers, content=body)
            wire_payloads.append(resp.content)
            return resp.status_code, resp.content

        tx = LanPeerSyncTransport(
            peer_url="http://127.0.0.1:18999",
            peer_vault_id=peer_vid,
            auth_token="peer-secret-token-888",
            http_fn=asgi_http_fn,
        )
        client_sync = SyncEngine(VaultFS(client_dir), MarkdownIndex(client_dir), device_id="peer-b")

        # 1. MD-009: If client requests E2EE (`passphrase=...`) while peer daemon lacks AIM_MD_SYNC_PASSPHRASE -> fails closed!
        monkeypatch.delenv("AIM_MD_SYNC_PASSPHRASE", raising=False)
        with pytest.raises(RuntimeError, match="AIM_MD_SYNC_PASSPHRASE"):
            client_sync.sync_with_peer(tx, passphrase="shared-e2ee-passphrase", pbkdf2_iterations=10_000)

        # 2. Both peers configure AIM_MD_SYNC_PASSPHRASE -> full AIMENC1 E2EE wire sync of notes + binary .ogg!
        wire_payloads.clear()
        monkeypatch.setenv("AIM_MD_SYNC_PASSPHRASE", "shared-e2ee-passphrase")
        r1 = client_sync.sync_with_peer(tx, passphrase="shared-e2ee-passphrase", pbkdf2_iterations=10_000)
        assert r1["encrypted"] is True
        assert r1["pulled"] == 2
        assert (client_dir / "PeerNote.md").read_text(encoding="utf-8") == "# Peer Secret\nEncrypted over LAN.\n"
        assert (client_dir / "clip.ogg").read_bytes() == b"OggS_BINARY_CLIP"
        # Verify ZERO wire payloads leaked plaintext "Encrypted over LAN" or "OggS_BINARY_CLIP"!
        for blob in wire_payloads:
            assert b"Encrypted over LAN" not in blob
            assert b"OggS_BINARY_CLIP" not in blob

        # 3. MD-015: Deleting `PeerNote.md` on client propagates deletion tombstone to peer without resurrection!
        VaultFS(client_dir).delete_note("PeerNote.md")
        r_del = client_sync.sync_with_peer(tx, passphrase="shared-e2ee-passphrase", pbkdf2_iterations=10_000)
        assert r_del["pushed"] == 1
        assert not (peer_dir / "PeerNote.md").exists()
        assert not (client_dir / "PeerNote.md").exists()

    # 4. MD-009 & MD-019: `aim-md sync --transport git --encrypt` fails closed, and GitSyncTransport honors read_only & Unicode
    runner = CliRunner()
    res_cli = runner.invoke(
        cli,
        ["sync", "run", "--vault", str(client_dir), "--transport", "git", "--encrypt"],
        env={"AIM_MD_CONFIG": str(tmp_path / "cli.yaml"), "AIM_MD_SYNC_PASSPHRASE": "pw"},
    )
    assert res_cli.exit_code != 0
    assert "not supported with Git sync" in res_cli.output

    git_vault = tmp_path / "unicode_git_vault"
    git_vault.mkdir()
    subprocess.run(["git", "-C", str(git_vault), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(git_vault), "config", "user.email", "test@aim.local"], check=True)
    subprocess.run(["git", "-C", str(git_vault), "config", "user.name", "AIM Test"], check=True)
    (git_vault / "Café 日記.md").write_text("# Unicode Git Sync\n", encoding="utf-8")

    with pytest.raises(ReadOnlyVaultError):
        GitSyncTransport(git_vault, read_only=True).sync()

    git_ok = GitSyncTransport(git_vault, read_only=False).sync()
    assert git_ok["committed"] is True
