"""Zero-Paywall Multi-Device Sync Engine (`$0` Forever).

Supports:
  1. LAN / Tailscale Direct Peer Sync (`LanPeerSyncTransport`)
  2. WebDAV (`WebDavSyncTransport`)
  3. S3 / Cloudflare R2 / Backblaze B2 / MinIO (`S3SyncTransport` via pure-Python SigV4)
  4. Git (`GitSyncTransport` with strict `.aim-md/` exclusion)
  5. Optional `AIMENC1` AES-256-GCM end-to-end encryption + deterministic `diff3` 3-way merge
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol
from urllib.parse import quote, urlsplit

import requests

from aim_md.crypto_aimenc1 import (
    DEFAULT_PBKDF2_ITERATIONS,
    ENCRYPTED_EXTENSION,
    decrypt_bytes,
    encrypt_bytes,
)
from aim_md.markdown_index import MarkdownIndex
from aim_md.merge_engine import three_way_merge
from aim_md.sigv4 import EMPTY_PAYLOAD_SHA256, sign_s3_request
from aim_md.vault_fs import NoteNotFoundError, VaultFS, atomic_write_bytes, compute_etag, cross_process_lock


HttpFn = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


_BLOCKED_METADATA_HOSTS = frozenset({
    "169.254.169.254",
    "100.100.100.200",
    "metadata.google.internal",
    "metadata",
    "fd00:ec2::254",
})


def validate_outbound_http_url(url: str) -> str:
    cleaned = (url or "").strip()
    parts = urlsplit(cleaned)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise ValueError(f"Outbound endpoint must be an explicit http(s) URL: {url!r}")
    host_low = parts.hostname.strip("[]").lower()
    if host_low in _BLOCKED_METADATA_HOSTS or host_low.startswith("169.254."):
        raise ValueError(f"Outbound endpoint host blocked by SSRF guard: {parts.hostname}")
    return cleaned.rstrip("/")


def _default_http_fn(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
) -> tuple[int, bytes]:
    validate_outbound_http_url(url)
    resp = requests.request(
        method=method,
        url=url,
        headers=headers,
        data=body,
        timeout=20.0,
        allow_redirects=False,
    )
    return resp.status_code, resp.content


class RemoteBlobTransport(Protocol):
    def get_bytes(self, key: str) -> bytes | None: ...
    def put_bytes(self, key: str, data: bytes) -> None: ...
    def delete_key(self, key: str) -> None: ...


class InMemoryRemoteTransport:
    """Deterministic in-memory remote blob transport for unit tests."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def get_bytes(self, key: str) -> bytes | None:
        return self.objects.get(key)

    def put_bytes(self, key: str, data: bytes) -> None:
        self.objects[key] = bytes(data)

    def delete_key(self, key: str) -> None:
        self.objects.pop(key, None)


class WebDavSyncTransport:
    """Standard WebDAV transport (Nextcloud, Synology NAS, OwnCloud)."""

    def __init__(
        self,
        base_url: str,
        username: str | None = None,
        password: str | None = None,
        bearer_token: str | None = None,
        http_fn: HttpFn | None = None,
    ) -> None:
        self.base_url = validate_outbound_http_url(base_url)
        self.username = username
        self.password = password
        self.bearer_token = bearer_token
        self.http_fn = http_fn or _default_http_fn
        self._ensured_dirs: set[str] = set()

    def _auth_headers(self) -> dict[str, str]:
        if self.bearer_token:
            return {"Authorization": f"Bearer {self.bearer_token.strip()}"}
        if self.username is not None and self.password is not None:
            raw = f"{self.username}:{self.password}".encode("utf-8")
            return {"Authorization": f"Basic {base64.b64encode(raw).decode('ascii')}"}
        return {}

    def _url_for(self, key: str) -> str:
        clean = key.lstrip("/")
        encoded = "/".join(quote(seg, safe="") for seg in clean.split("/") if seg)
        return f"{self.base_url}/{encoded}" if encoded else self.base_url

    def _ensure_parent_dirs(self, key: str) -> None:
        parts = [p for p in key.strip("/").split("/") if p][:-1]
        acc = ""
        for p in parts:
            acc = f"{acc}/{p}" if acc else p
            if acc not in self._ensured_dirs:
                self.http_fn("MKCOL", self._url_for(acc), self._auth_headers(), None)
                self._ensured_dirs.add(acc)

    def get_bytes(self, key: str) -> bytes | None:
        code, body = self.http_fn("GET", self._url_for(key), self._auth_headers(), None)
        if code == 404:
            return None
        if code >= 400:
            raise RuntimeError(f"WebDAV GET {key} failed with HTTP {code}")
        return body

    def put_bytes(self, key: str, data: bytes) -> None:
        self._ensure_parent_dirs(key)
        headers = {**self._auth_headers(), "Content-Type": "application/octet-stream"}
        code, _ = self.http_fn("PUT", self._url_for(key), headers, data)
        if code >= 400:
            raise RuntimeError(f"WebDAV PUT {key} failed with HTTP {code}")

    def delete_key(self, key: str) -> None:
        code, _ = self.http_fn("DELETE", self._url_for(key), self._auth_headers(), None)
        if code not in (200, 202, 204, 404):
            raise RuntimeError(f"WebDAV DELETE {key} failed with HTTP {code}")


class S3SyncTransport:
    """S3-compatible object storage transport signed via pure-Python AWS SigV4."""

    def __init__(
        self,
        endpoint_url: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        prefix: str = "aim-md",
        region: str = "auto",
        http_fn: HttpFn | None = None,
    ) -> None:
        self.endpoint_url = validate_outbound_http_url(endpoint_url)
        self.bucket = bucket.strip("/")
        self.prefix = prefix.strip("/")
        self.region = region or "auto"
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.http_fn = http_fn or _default_http_fn

    def _url_for(self, key: str) -> str:
        full_key = f"{self.prefix}/{key.lstrip('/')}" if self.prefix else key.lstrip("/")
        encoded_key = "/".join(quote(seg, safe="-_.~") for seg in full_key.split("/") if seg)
        return f"{self.endpoint_url}/{quote(self.bucket, safe='-_.~')}/{encoded_key}"

    def get_bytes(self, key: str) -> bytes | None:
        url = self._url_for(key)
        headers = sign_s3_request(
            "GET",
            url,
            self.region,
            self.access_key_id,
            self.secret_access_key,
            EMPTY_PAYLOAD_SHA256,
        )
        code, body = self.http_fn("GET", url, headers, None)
        if code == 404:
            return None
        if code >= 400:
            raise RuntimeError(f"S3 GET {key} failed with HTTP {code}")
        return body

    def put_bytes(self, key: str, data: bytes) -> None:
        url = self._url_for(key)
        payload_sha = hashlib.sha256(data).hexdigest()
        headers = sign_s3_request(
            "PUT",
            url,
            self.region,
            self.access_key_id,
            self.secret_access_key,
            payload_sha,
        )
        headers["Content-Type"] = "application/octet-stream"
        code, _ = self.http_fn("PUT", url, headers, data)
        if code >= 400:
            raise RuntimeError(f"S3 PUT {key} failed with HTTP {code}")

    def delete_key(self, key: str) -> None:
        url = self._url_for(key)
        headers = sign_s3_request(
            "DELETE",
            url,
            self.region,
            self.access_key_id,
            self.secret_access_key,
            EMPTY_PAYLOAD_SHA256,
        )
        code, _ = self.http_fn("DELETE", url, headers, None)
        if code not in (200, 202, 204, 404):
            raise RuntimeError(f"S3 DELETE {key} failed with HTTP {code}")


class LanPeerSyncTransport:
    """Direct peer-to-peer LAN / Tailscale sync against another `aim-md` daemon."""

    def __init__(
        self,
        peer_url: str,
        peer_vault_id: str,
        auth_token: str | None = None,
        http_fn: HttpFn | None = None,
    ) -> None:
        self.peer_url = validate_outbound_http_url(peer_url)
        self.peer_vault_id = peer_vault_id.strip()
        self.auth_token = auth_token
        self.http_fn = http_fn or _default_http_fn

    def _headers(self) -> dict[str, str]:
        if self.auth_token:
            return {"Authorization": f"Bearer {self.auth_token.strip()}"}
        return {}

    def fetch_peer_manifest(self) -> dict[str, str]:
        url = f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id)}/sync/peer/manifest"
        code, body = self.http_fn("GET", url, self._headers(), None)
        if code >= 400:
            raise RuntimeError(f"Peer manifest GET failed with HTTP {code}")
        return json.loads(body.decode("utf-8")).get("files", {})

    def fetch_peer_note(self, rel_path: str) -> str | None:
        url = (
            f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id)}/sync/peer/note"
            f"?path={quote(rel_path)}"
        )
        code, body = self.http_fn("GET", url, self._headers(), None)
        if code == 404:
            return None
        if code >= 400:
            raise RuntimeError(f"Peer note GET {rel_path} failed with HTTP {code}")
        return json.loads(body.decode("utf-8"))["content"]

    def push_peer_note(self, rel_path: str, content: str, base_content: str | None, device_id: str) -> dict[str, Any]:
        url = f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id)}/sync/peer/note"
        payload = json.dumps({
            "path": rel_path,
            "content": content,
            "base_content": base_content,
            "device_id": device_id,
        }).encode("utf-8")
        headers = {**self._headers(), "Content-Type": "application/json"}
        code, body = self.http_fn("PUT", url, headers, payload)
        if code >= 400:
            raise RuntimeError(f"Peer note PUT {rel_path} failed with HTTP {code}")
        return json.loads(body.decode("utf-8"))


class GitSyncTransport:
    """Git vault sync transport with surgical staging and strict `.aim-md/` exclusion."""

    def __init__(self, vault_root: Path | str, remote: str = "origin", branch: str = "main") -> None:
        self.root = Path(os.path.realpath(str(Path(vault_root).expanduser())))
        self.remote = remote
        self.branch = branch

    def _run_git(self, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            check=check,
        )

    def _ensure_internal_exclude(self) -> None:
        exclude_file = self.root / ".git" / "info" / "exclude"
        if exclude_file.parent.is_dir():
            existing = exclude_file.read_text(encoding="utf-8") if exclude_file.exists() else ""
            if ".aim-md/" not in existing:
                sep = "" if (not existing or existing.endswith("\n")) else "\n"
                exclude_file.write_text(f"{existing}{sep}.aim-md/\n*.tmp\n", encoding="utf-8")

    def sync(self, device_id: str = "local") -> dict[str, Any]:
        if not (self.root / ".git").exists():
            raise ValueError(f"Vault at {self.root} is not initialized as a Git repository.")

        self._ensure_internal_exclude()

        # Surgically stage only non-hidden Markdown and media paths (never `git add .`)
        status = self._run_git(["status", "--porcelain", "-uall"])
        paths_to_stage: list[str] = []
        for line in status.stdout.splitlines():
            if len(line) < 4:
                continue
            rel = line[3:].strip().strip('"')
            if " -> " in rel:
                rel = rel.split(" -> ", 1)[1].strip('"')
            norm = rel.replace("\\", "/")
            if norm.startswith(".aim-md/") or norm == ".aim-md" or norm.endswith(".tmp"):
                continue
            paths_to_stage.append(norm)

        committed = False
        if paths_to_stage:
            self._run_git(["add", "--", *paths_to_stage])
            diff_cached = self._run_git(["diff", "--cached", "--quiet"], check=False)
            if diff_cached.returncode != 0:
                stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                self._run_git(["commit", "-m", f"sync(aim-md): {device_id} {stamp}"])
                committed = True

        remotes = self._run_git(["remote"]).stdout.split()
        pulled = False
        pushed = False
        if self.remote in remotes:
            ls_remote = self._run_git(["ls-remote", "--heads", self.remote, self.branch], check=False)
            if ls_remote.returncode == 0 and ls_remote.stdout.strip():
                pull_res = self._run_git(
                    ["pull", "--rebase", "--autostash", self.remote, self.branch],
                    check=False,
                )
                if pull_res.returncode != 0:
                    self._run_git(["rebase", "--abort"], check=False)
                    raise RuntimeError(f"Git rebase conflict detected; aborted cleanly: {pull_res.stderr.strip()}")
                pulled = True

            push_res = self._run_git(["push", "-u", self.remote, f"HEAD:{self.branch}"], check=False)
            if push_res.returncode != 0:
                raise RuntimeError(f"Git push failed: {push_res.stderr.strip()}")
            pushed = True

        return {"transport": "git", "committed": committed, "pulled": pulled, "pushed": pushed}


class SyncEngine:
    """Coordinates 3-way merge, ancestor base cache, AIMENC1 E2EE, and pluggable transports."""

    def __init__(
        self,
        vault_fs: VaultFS,
        markdown_index: MarkdownIndex,
        device_id: str | None = None,
    ) -> None:
        self.fs = vault_fs
        self.index = markdown_index
        self.sync_dir = self.index.meta_dir / "sync"
        self.base_dir = self.sync_dir / "base"
        self.state_path = self.sync_dir / "state.json"
        self.config_path = self.sync_dir / "config.json"
        self._lock_file = self.sync_dir / ".sync.lock"

        default_dev = re.sub(r"[^a-zA-Z0-9_-]+", "", device_id or platform.node() or "local").lower() or "local"
        self.device_id = default_dev[:32]

    def _load_state(self) -> dict[str, Any]:
        if not self.state_path.is_file():
            return {"device_id": self.device_id, "base_hashes": {}, "last_sync_iso": None, "last_result": None}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        return {"device_id": self.device_id, "base_hashes": {}, "last_sync_iso": None, "last_result": None}

    def _save_state(self, state: dict[str, Any]) -> None:
        atomic_write_bytes(self.state_path, json.dumps(state, indent=2).encode("utf-8"))

    def get_sync_status(self) -> dict[str, Any]:
        st = self._load_state()
        cfg = self.load_target_config()
        return {
            "device_id": st.get("device_id") or self.device_id,
            "last_sync_iso": st.get("last_sync_iso"),
            "last_result": st.get("last_result"),
            "tracked_files": len(st.get("base_hashes") or {}),
            "target_config": cfg,
        }

    def save_target_config(self, config: dict[str, Any]) -> dict[str, Any]:
        """Stores non-secret sync target configuration (never persists passphrases or secret keys)."""
        safe_cfg = {
            "transport": str(config.get("transport") or "peer"),
            "endpoint": str(config.get("endpoint") or ""),
            "peer_vault_id": str(config.get("peer_vault_id") or ""),
            "bucket": str(config.get("bucket") or ""),
            "prefix": str(config.get("prefix") or "aim-md"),
            "region": str(config.get("region") or "auto"),
            "git_remote": str(config.get("git_remote") or "origin"),
            "git_branch": str(config.get("git_branch") or "main"),
            "encrypt_aimenc1": bool(config.get("encrypt_aimenc1", False)),
            "device_id": str(config.get("device_id") or self.device_id),
        }
        self.fs._ensure_writable()
        with cross_process_lock(self._lock_file):
            atomic_write_bytes(self.config_path, json.dumps(safe_cfg, indent=2).encode("utf-8"))
        self.device_id = re.sub(r"[^a-zA-Z0-9_-]+", "", safe_cfg["device_id"]).lower() or self.device_id
        return safe_cfg

    def load_target_config(self) -> dict[str, Any]:
        if not self.config_path.is_file():
            return {
                "transport": "peer",
                "endpoint": "",
                "peer_vault_id": "",
                "bucket": "",
                "prefix": "aim-md",
                "region": "auto",
                "git_remote": "origin",
                "git_branch": "main",
                "encrypt_aimenc1": False,
                "device_id": self.device_id,
            }
        try:
            return json.loads(self.config_path.read_text(encoding="utf-8"))
        except Exception:
            return {"transport": "peer", "device_id": self.device_id, "encrypt_aimenc1": False}

    def _store_base_snapshot(self, content: str) -> str:
        raw = content.encode("utf-8")
        sha = compute_etag(raw)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        snap = self.base_dir / f"{sha}.txt"
        if not snap.exists():
            snap.write_bytes(raw)
        return sha

    def _read_base_snapshot(self, sha: str | None) -> str:
        if not sha:
            return ""
        snap = self.base_dir / f"{sha}.txt"
        if snap.is_file():
            return snap.read_bytes().decode("utf-8", errors="replace")
        return ""

    def merge_offline_draft(
        self,
        rel_path: str,
        draft_content: str,
        base_etag: str | None = None,
        base_content: str | None = None,
        device_id: str | None = None,
    ) -> dict[str, Any]:
        """Replays an offline PWA IndexedDB draft using deterministic 3-way merge."""
        dev = device_id or self.device_id
        try:
            current_doc = self.fs.read_note(rel_path)
        except NoteNotFoundError:
            created = self.fs.write_note(rel_path, draft_content)
            self.index.index_file(created.path)
            return {"status": "created", "note": created.to_dict(), "conflict_path": None}

        if base_etag and current_doc.etag == base_etag:
            updated = self.fs.write_note(rel_path, draft_content, expected_etag=current_doc.etag)
            self.index.index_file(updated.path)
            return {"status": "fast_forward", "note": updated.to_dict(), "conflict_path": None}

        if current_doc.content == draft_content:
            return {"status": "unchanged", "note": current_doc.to_dict(), "conflict_path": None}

        ancestor = base_content if base_content is not None else self._read_base_snapshot(base_etag)
        if ancestor:
            outcome = three_way_merge(ancestor, draft_content, current_doc.content)
            if outcome.clean and outcome.merged_text is not None:
                merged_doc = self.fs.write_note(
                    rel_path,
                    outcome.merged_text,
                    expected_etag=current_doc.etag,
                )
                self.index.index_file(merged_doc.path)
                return {"status": "merged_clean", "note": merged_doc.to_dict(), "conflict_path": None}

        conflict_doc = self.fs.save_conflict_copy(rel_path, draft_content, device_tag=dev)
        self.index.index_file(conflict_doc.path)
        return {
            "status": "conflict_copy_saved",
            "note": current_doc.to_dict(),
            "conflict_path": conflict_doc.path,
        }

    def get_local_manifest(self) -> dict[str, str]:
        manifest: dict[str, str] = {}
        for rel in self.fs.list_markdown_files():
            doc = self.fs.read_note(rel)
            manifest[rel] = doc.etag
        return manifest

    def sync_with_peer(self, peer_tx: LanPeerSyncTransport) -> dict[str, Any]:
        self.fs._ensure_writable()
        with cross_process_lock(self._lock_file):
            return self._sync_with_peer_locked(peer_tx)

    def _sync_with_peer_locked(self, peer_tx: LanPeerSyncTransport) -> dict[str, Any]:
        state = self._load_state()
        base_hashes: dict[str, str] = dict(state.get("base_hashes") or {})
        local_files = self.get_local_manifest()
        peer_files = peer_tx.fetch_peer_manifest()

        pushed = 0
        pulled = 0
        merged = 0
        conflicts = 0
        unchanged = 0

        all_paths = sorted(set(local_files.keys()) | set(peer_files.keys()))
        for rel in all_paths:
            l_sha = local_files.get(rel)
            r_sha = peer_files.get(rel)
            b_sha = base_hashes.get(rel)

            if l_sha == r_sha and l_sha is not None:
                base_hashes[rel] = self._store_base_snapshot(self.fs.read_note(rel).content)
                unchanged += 1
                continue

            if r_sha is None and l_sha is not None:
                l_text = self.fs.read_note(rel).content
                peer_tx.push_peer_note(rel, l_text, None, self.device_id)
                base_hashes[rel] = self._store_base_snapshot(l_text)
                pushed += 1
                continue

            if l_sha is None and r_sha is not None:
                r_text = peer_tx.fetch_peer_note(rel)
                if r_text is not None:
                    self.fs.write_note(rel, r_text)
                    base_hashes[rel] = self._store_base_snapshot(r_text)
                    pulled += 1
                continue

            if l_sha == b_sha and r_sha is not None:
                r_text = peer_tx.fetch_peer_note(rel)
                if r_text is not None:
                    self.fs.write_note(rel, r_text)
                    base_hashes[rel] = self._store_base_snapshot(r_text)
                    pulled += 1
                continue

            if r_sha == b_sha and l_sha is not None:
                l_text = self.fs.read_note(rel).content
                peer_tx.push_peer_note(rel, l_text, self._read_base_snapshot(b_sha), self.device_id)
                base_hashes[rel] = self._store_base_snapshot(l_text)
                pushed += 1
                continue

            # Concurrent modification on both local and peer
            l_text = self.fs.read_note(rel).content
            r_text = peer_tx.fetch_peer_note(rel) or ""
            b_text = self._read_base_snapshot(b_sha)
            outcome = three_way_merge(b_text, l_text, r_text)
            if outcome.clean and outcome.merged_text is not None:
                self.fs.write_note(rel, outcome.merged_text)
                peer_tx.push_peer_note(rel, outcome.merged_text, r_text, self.device_id)
                base_hashes[rel] = self._store_base_snapshot(outcome.merged_text)
                merged += 1
            else:
                conflict_doc = self.fs.save_conflict_copy(rel, l_text, device_tag=self.device_id)
                self.fs.write_note(rel, r_text)
                peer_tx.push_peer_note(conflict_doc.path, l_text, None, self.device_id)
                base_hashes[rel] = self._store_base_snapshot(r_text)
                base_hashes[conflict_doc.path] = self._store_base_snapshot(l_text)
                conflicts += 1

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        result = {
            "transport": "peer",
            "pushed": pushed,
            "pulled": pulled,
            "merged": merged,
            "conflicts": conflicts,
            "unchanged": unchanged,
            "encrypted": False,
            "synced_at": now_iso,
        }
        state["base_hashes"] = base_hashes
        state["last_sync_iso"] = now_iso
        state["last_result"] = result
        self._save_state(state)
        self.index.sync_vault()
        return result

    def sync_with_transport(
        self,
        transport: RemoteBlobTransport,
        passphrase: str | None = None,
        pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS,
    ) -> dict[str, Any]:
        self.fs._ensure_writable()
        with cross_process_lock(self._lock_file):
            return self._sync_with_transport_locked(transport, passphrase=passphrase, pbkdf2_iterations=pbkdf2_iterations)

    def _sync_with_transport_locked(
        self,
        transport: RemoteBlobTransport,
        passphrase: str | None = None,
        pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS,
    ) -> dict[str, Any]:
        encrypted = bool(passphrase and passphrase.strip())
        state = self._load_state()
        base_hashes: dict[str, str] = dict(state.get("base_hashes") or {})

        raw_manifest = transport.get_bytes("manifest.json")
        if raw_manifest is not None:
            if encrypted and raw_manifest.startswith(b"AIMENC1\x00"):
                raw_manifest = decrypt_bytes(raw_manifest, passphrase=passphrase)  # type: ignore[arg-type]
            remote_manifest = json.loads(raw_manifest.decode("utf-8"))
        else:
            remote_manifest = {"version": 1, "encrypted": encrypted, "files": {}}

        remote_files: dict[str, dict[str, Any]] = dict(remote_manifest.get("files") or {})
        local_manifest = self.get_local_manifest()

        def _blob_key(rel_p: str) -> str:
            return f"notes/{rel_p}{ENCRYPTED_EXTENSION}" if encrypted else f"notes/{rel_p}"

        def _push_note(rel_p: str, content_str: str) -> str:
            raw_utf8 = content_str.encode("utf-8")
            plain_sha = compute_etag(raw_utf8)
            wire_bytes = (
                encrypt_bytes(raw_utf8, passphrase=passphrase, iterations=pbkdf2_iterations)  # type: ignore[arg-type]
                if encrypted
                else raw_utf8
            )
            key = _blob_key(rel_p)
            transport.put_bytes(key, wire_bytes)
            remote_files[rel_p] = {"sha256": plain_sha, "remote_key": key}
            return plain_sha

        def _pull_note(rel_p: str) -> str:
            meta = remote_files[rel_p]
            key = str(meta.get("remote_key") or _blob_key(rel_p))
            wire = transport.get_bytes(key)
            if wire is None:
                raise RuntimeError(f"Missing remote object for {rel_p} ({key})")
            plain = (
                decrypt_bytes(wire, passphrase=passphrase)  # type: ignore[arg-type]
                if (encrypted or wire.startswith(b"AIMENC1\x00"))
                else wire
            )
            return plain.decode("utf-8", errors="replace")

        pushed = 0
        pulled = 0
        merged = 0
        conflicts = 0
        unchanged = 0

        all_paths = sorted(set(local_manifest.keys()) | set(remote_files.keys()))
        for rel in all_paths:
            if ".conflict-" in rel and rel in local_manifest and rel not in remote_files:
                l_text = self.fs.read_note(rel).content
                sha = _push_note(rel, l_text)
                base_hashes[rel] = self._store_base_snapshot(l_text)
                pushed += 1
                continue

            l_sha = local_manifest.get(rel)
            r_entry = remote_files.get(rel)
            r_sha = str(r_entry["sha256"]) if r_entry and not r_entry.get("deleted") else None
            b_sha = base_hashes.get(rel)

            if l_sha == r_sha and l_sha is not None:
                base_hashes[rel] = self._store_base_snapshot(self.fs.read_note(rel).content)
                unchanged += 1
                continue

            # New local note
            if r_sha is None and l_sha is not None and b_sha is None:
                l_text = self.fs.read_note(rel).content
                _push_note(rel, l_text)
                base_hashes[rel] = self._store_base_snapshot(l_text)
                pushed += 1
                continue

            # New remote note
            if l_sha is None and r_sha is not None and b_sha is None:
                r_text = _pull_note(rel)
                self.fs.write_note(rel, r_text)
                base_hashes[rel] = self._store_base_snapshot(r_text)
                pulled += 1
                continue

            # Deleted locally since last sync while remote unchanged
            if l_sha is None and b_sha is not None and r_sha == b_sha:
                if r_entry and r_entry.get("remote_key"):
                    transport.delete_key(str(r_entry["remote_key"]))
                remote_files[rel] = {"sha256": None, "deleted": True}
                base_hashes.pop(rel, None)
                pushed += 1
                continue

            # Deleted remotely since last sync while local unchanged
            if r_sha is None and b_sha is not None and l_sha == b_sha:
                self.fs.delete_note(rel)
                base_hashes.pop(rel, None)
                pulled += 1
                continue

            # Only remote modified
            if l_sha == b_sha and r_sha is not None:
                r_text = _pull_note(rel)
                self.fs.write_note(rel, r_text)
                base_hashes[rel] = self._store_base_snapshot(r_text)
                pulled += 1
                continue

            # Only local modified
            if r_sha == b_sha and l_sha is not None:
                l_text = self.fs.read_note(rel).content
                _push_note(rel, l_text)
                base_hashes[rel] = self._store_base_snapshot(l_text)
                pushed += 1
                continue

            # Both modified concurrently -> deterministic 3-way diff3 merge!
            if l_sha is not None and r_sha is not None:
                l_text = self.fs.read_note(rel).content
                r_text = _pull_note(rel)
                b_text = self._read_base_snapshot(b_sha)
                outcome = three_way_merge(b_text, l_text, r_text)
                if outcome.clean and outcome.merged_text is not None:
                    self.fs.write_note(rel, outcome.merged_text)
                    _push_note(rel, outcome.merged_text)
                    base_hashes[rel] = self._store_base_snapshot(outcome.merged_text)
                    merged += 1
                else:
                    conflict_doc = self.fs.save_conflict_copy(rel, l_text, device_tag=self.device_id)
                    self.fs.write_note(rel, r_text)
                    _push_note(conflict_doc.path, l_text)
                    base_hashes[rel] = self._store_base_snapshot(r_text)
                    base_hashes[conflict_doc.path] = self._store_base_snapshot(l_text)
                    conflicts += 1

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        manifest_bytes = json.dumps(
            {
                "version": 1,
                "updated_at": now_iso,
                "encrypted": encrypted,
                "files": remote_files,
            },
            indent=2,
        ).encode("utf-8")
        if encrypted:
            manifest_bytes = encrypt_bytes(
                manifest_bytes,
                passphrase=passphrase,  # type: ignore[arg-type]
                iterations=pbkdf2_iterations,
            )
        transport.put_bytes("manifest.json", manifest_bytes)

        result = {
            "pushed": pushed,
            "pulled": pulled,
            "merged": merged,
            "conflicts": conflicts,
            "unchanged": unchanged,
            "encrypted": encrypted,
            "synced_at": now_iso,
        }
        state["base_hashes"] = base_hashes
        state["last_sync_iso"] = now_iso
        state["last_result"] = result
        self._save_state(state)
        self.index.sync_vault()
        return result
