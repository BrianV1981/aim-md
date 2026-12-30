"""Zero-Paywall Multi-Device Sync Engine (`$0` Forever).

Supports:
  1. LAN / Tailscale Direct Peer Sync (`LanPeerSyncTransport`, optional `AIMENC1` wire E2EE)
  2. WebDAV (`WebDavSyncTransport`)
  3. S3 / Cloudflare R2 / Backblaze B2 / MinIO (`S3SyncTransport` via pure-Python SigV4)
  4. Git (`GitSyncTransport` with strict `.aim-md/` exclusion, UTF-8 `-z`, and chunked staging)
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
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol
from urllib.parse import quote, urlsplit

import requests

from aim_md.crypto_aimenc1 import (
    DEFAULT_PBKDF2_ITERATIONS,
    ENCRYPTED_EXTENSION,
    MAGIC,
    MAX_UNTRUSTED_PBKDF2_ITERATIONS,
    decrypt_bytes,
    encrypt_bytes,
)
from aim_md.markdown_index import MarkdownIndex
from aim_md.merge_engine import three_way_merge
from aim_md.sigv4 import EMPTY_PAYLOAD_SHA256, sign_s3_request
from aim_md.sync_pairing import PeerPairingStore, SyncCredentialStore, parse_pairing_code
from aim_md.vault_fs import (
    NoteNotFoundError,
    ReadOnlyVaultError,
    VaultFS,
    atomic_write_bytes,
    compute_etag,
    cross_process_lock,
)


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


def validate_remote_key(key: str, required_prefix: str | None = None) -> str:
    if not isinstance(key, str):
        raise ValueError("Remote key must be a string.")
    cleaned = key.strip()
    if not cleaned or "\x00" in cleaned or "\\" in cleaned or cleaned.startswith("/"):
        raise ValueError(f"Unsafe remote key rejected: {key!r}")
    parts = cleaned.split("/")
    if any(seg in ("", ".", "..") for seg in parts):
        raise ValueError(f"Traversal or empty segment in remote key rejected: {key!r}")
    if required_prefix and not cleaned.startswith(required_prefix):
        raise ValueError(f"Remote key {key!r} does not start with expected prefix {required_prefix!r}")
    return cleaned


def _hash_fingerprint(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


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
        self._instance_id = uuid.uuid4().hex

    @property
    def target_fingerprint(self) -> str:
        return _hash_fingerprint(f"inmemory|{self._instance_id}")

    def get_bytes(self, key: str) -> bytes | None:
        clean = validate_remote_key(key)
        return self.objects.get(clean)

    def put_bytes(self, key: str, data: bytes) -> None:
        clean = validate_remote_key(key)
        self.objects[clean] = bytes(data)

    def delete_key(self, key: str) -> None:
        clean = validate_remote_key(key)
        self.objects.pop(clean, None)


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

    @property
    def target_fingerprint(self) -> str:
        return _hash_fingerprint(f"webdav|{self.base_url.lower()}")

    def _auth_headers(self) -> dict[str, str]:
        if self.bearer_token:
            return {"Authorization": f"Bearer {self.bearer_token.strip()}"}
        if self.username is not None and self.password is not None:
            raw = f"{self.username}:{self.password}".encode("utf-8")
            return {"Authorization": f"Basic {base64.b64encode(raw).decode('ascii')}"}
        return {}

    def _url_for(self, key: str) -> str:
        clean = validate_remote_key(key)
        encoded = "/".join(quote(seg, safe="") for seg in clean.split("/"))
        return f"{self.base_url}/{encoded}"

    def _ensure_parent_dirs(self, key: str) -> None:
        clean = validate_remote_key(key)
        parts = clean.split("/")[:-1]
        acc = ""
        for p in parts:
            acc = f"{acc}/{p}" if acc else p
            if acc not in self._ensured_dirs:
                code, _ = self.http_fn("MKCOL", self._url_for(acc), self._auth_headers(), None)
                # 201 Created or 405 Method Not Allowed (collection already exists on standard WebDAV servers)
                if code not in (200, 201, 204, 301, 302, 405):
                    raise RuntimeError(f"WebDAV MKCOL {acc} failed with HTTP {code}")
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
        if not self.bucket or "/" in self.bucket or self.bucket in (".", ".."):
            raise ValueError(f"Invalid S3 bucket name: {bucket!r}")
        raw_prefix = prefix.strip("/")
        if raw_prefix:
            validate_remote_key(raw_prefix)
        self.prefix = raw_prefix
        self.region = region or "auto"
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.http_fn = http_fn or _default_http_fn

    @property
    def target_fingerprint(self) -> str:
        return _hash_fingerprint(f"s3|{self.endpoint_url.lower()}|{self.bucket}|{self.prefix}")

    def _url_for(self, key: str) -> str:
        clean_key = validate_remote_key(key)
        full_key = f"{self.prefix}/{clean_key}" if self.prefix else clean_key
        encoded_key = "/".join(quote(seg, safe="-_.~") for seg in full_key.split("/"))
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

    @property
    def target_fingerprint(self) -> str:
        return _hash_fingerprint(f"peer|{self.peer_url.lower()}|{self.peer_vault_id}")

    def _headers(self, encrypted: bool = False) -> dict[str, str]:
        hdrs: dict[str, str] = {}
        if self.auth_token:
            hdrs["Authorization"] = f"Bearer {self.auth_token.strip()}"
        if encrypted:
            hdrs["X-Aim-Peer-Encrypted"] = "1"
        return hdrs

    def fetch_peer_manifest_bundle(self, encrypted: bool = False) -> dict[str, Any]:
        url = f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id, safe='')}/sync/peer/manifest"
        code, body = self.http_fn("GET", url, self._headers(encrypted=encrypted), None)
        if code >= 400:
            detail = body.decode("utf-8", errors="replace")
            raise RuntimeError(f"Peer manifest GET failed with HTTP {code}: {detail}")
        parsed = json.loads(body.decode("utf-8"))
        return {
            "repo_uuid": parsed.get("repo_uuid") or "",
            "files": dict(parsed.get("files") or {}),
            "tombstones": dict(parsed.get("tombstones") or {}),
            "attachments": dict(parsed.get("attachments") or {}),
            "attachment_tombstones": dict(parsed.get("attachment_tombstones") or {}),
        }

    def fetch_peer_manifest(self) -> dict[str, str]:
        return self.fetch_peer_manifest_bundle()["files"]

    def fetch_peer_note(
        self,
        rel_path: str,
        passphrase: str | None = None,
        expected_sha256: str | None = None,
    ) -> str | None:
        encrypted = bool(passphrase and passphrase.strip())
        url = (
            f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id, safe='')}/sync/peer/note"
            f"?path={quote(rel_path, safe='')}"
        )
        code, body = self.http_fn("GET", url, self._headers(encrypted=encrypted), None)
        if code == 404:
            return None
        if code >= 400:
            raise RuntimeError(f"Peer note GET {rel_path} failed with HTTP {code}")
        payload = json.loads(body.decode("utf-8"))
        if encrypted:
            if not payload.get("encrypted") or not payload.get("aimenc1_b64"):
                raise RuntimeError("Peer daemon returned unencrypted note payload while AIMENC1 E2EE is required.")
            envelope = base64.b64decode(payload["aimenc1_b64"])
            plain_bytes = decrypt_bytes(
                envelope,
                passphrase=passphrase,  # type: ignore[arg-type]
                max_iterations=MAX_UNTRUSTED_PBKDF2_ITERATIONS,
            )
        else:
            plain_bytes = str(payload["content"]).encode("utf-8")

        if expected_sha256 and compute_etag(plain_bytes) != expected_sha256.lower():
            raise RuntimeError(f"Peer note SHA-256 mismatch on {rel_path}")
        return plain_bytes.decode("utf-8", errors="replace")

    def push_peer_note(
        self,
        rel_path: str,
        content: str,
        base_content: str | None,
        device_id: str,
        passphrase: str | None = None,
        pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS,
    ) -> dict[str, Any]:
        encrypted = bool(passphrase and passphrase.strip())
        url = f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id, safe='')}/sync/peer/note"
        if encrypted:
            enc_content = base64.b64encode(
                encrypt_bytes(content.encode("utf-8"), passphrase=passphrase, iterations=pbkdf2_iterations)  # type: ignore[arg-type]
            ).decode("ascii")
            enc_base = (
                base64.b64encode(
                    encrypt_bytes(base_content.encode("utf-8"), passphrase=passphrase, iterations=pbkdf2_iterations)  # type: ignore[arg-type]
                ).decode("ascii")
                if base_content is not None
                else None
            )
            body_dict: dict[str, Any] = {
                "path": rel_path,
                "content": None,
                "base_content": None,
                "encrypted": True,
                "aimenc1_b64": enc_content,
                "base_aimenc1_b64": enc_base,
                "device_id": device_id,
            }
        else:
            body_dict = {
                "path": rel_path,
                "content": content,
                "base_content": base_content,
                "encrypted": False,
                "device_id": device_id,
            }
        payload = json.dumps(body_dict).encode("utf-8")
        headers = {**self._headers(encrypted=encrypted), "Content-Type": "application/json"}
        code, body = self.http_fn("PUT", url, headers, payload)
        if code >= 400:
            raise RuntimeError(f"Peer note PUT {rel_path} failed with HTTP {code}: {body.decode('utf-8', 'replace')}")
        return json.loads(body.decode("utf-8"))

    def delete_peer_note(self, rel_path: str, expected_etag: str | None = None) -> None:
        q = f"path={quote(rel_path, safe='')}"
        if expected_etag:
            q += f"&expected_etag={quote(expected_etag, safe='')}"
        url = f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id, safe='')}/sync/peer/note?{q}"
        code, body = self.http_fn("DELETE", url, self._headers(), None)
        if code not in (200, 204, 404):
            raise RuntimeError(f"Peer note DELETE {rel_path} failed with HTTP {code}: {body.decode('utf-8', 'replace')}")

    def fetch_peer_attachment(
        self,
        rel_path: str,
        passphrase: str | None = None,
        expected_sha256: str | None = None,
    ) -> bytes | None:
        encrypted = bool(passphrase and passphrase.strip())
        url = (
            f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id, safe='')}/sync/peer/attachment"
            f"?path={quote(rel_path, safe='')}"
        )
        code, body = self.http_fn("GET", url, self._headers(encrypted=encrypted), None)
        if code == 404:
            return None
        if code >= 400:
            raise RuntimeError(f"Peer attachment GET {rel_path} failed with HTTP {code}")
        payload = json.loads(body.decode("utf-8"))
        if encrypted:
            if not payload.get("encrypted") or not payload.get("aimenc1_b64"):
                raise RuntimeError("Peer daemon returned unencrypted attachment while AIMENC1 E2EE is required.")
            raw = decrypt_bytes(
                base64.b64decode(payload["aimenc1_b64"]),
                passphrase=passphrase,  # type: ignore[arg-type]
                max_iterations=MAX_UNTRUSTED_PBKDF2_ITERATIONS,
            )
        else:
            raw = base64.b64decode(payload["data_b64"])
        if expected_sha256 and compute_etag(raw) != expected_sha256.lower():
            raise RuntimeError(f"Peer attachment SHA-256 mismatch on {rel_path}")
        return raw

    def push_peer_attachment(
        self,
        rel_path: str,
        data: bytes,
        device_id: str,
        passphrase: str | None = None,
        pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS,
    ) -> dict[str, Any]:
        encrypted = bool(passphrase and passphrase.strip())
        url = f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id, safe='')}/sync/peer/attachment"
        if encrypted:
            enc_b64 = base64.b64encode(
                encrypt_bytes(data, passphrase=passphrase, iterations=pbkdf2_iterations)  # type: ignore[arg-type]
            ).decode("ascii")
            body_dict: dict[str, Any] = {
                "path": rel_path,
                "encrypted": True,
                "aimenc1_b64": enc_b64,
                "sha256": compute_etag(data),
                "device_id": device_id,
            }
        else:
            body_dict = {
                "path": rel_path,
                "encrypted": False,
                "data_b64": base64.b64encode(data).decode("ascii"),
                "sha256": compute_etag(data),
                "device_id": device_id,
            }
        headers = {**self._headers(encrypted=encrypted), "Content-Type": "application/json"}
        code, body = self.http_fn("PUT", url, headers, json.dumps(body_dict).encode("utf-8"))
        if code >= 400:
            raise RuntimeError(f"Peer attachment PUT {rel_path} failed with HTTP {code}")
        return json.loads(body.decode("utf-8"))

    def delete_peer_attachment(self, rel_path: str, expected_sha256: str | None = None) -> None:
        q = f"path={quote(rel_path, safe='')}"
        if expected_sha256:
            q += f"&expected_sha256={quote(expected_sha256, safe='')}"
        url = f"{self.peer_url}/api/vaults/{quote(self.peer_vault_id, safe='')}/sync/peer/attachment?{q}"
        code, body = self.http_fn("DELETE", url, self._headers(), None)
        if code not in (200, 204, 404):
            raise RuntimeError(f"Peer attachment DELETE {rel_path} failed with HTTP {code}")


class GitSyncTransport:
    """Git vault sync transport with surgical UTF-8 `-z` staging and strict `.aim-md/` exclusion."""

    STAGE_BATCH_SIZE = 100

    def __init__(
        self,
        vault_root: Path | str,
        remote: str = "origin",
        branch: str = "main",
        read_only: bool = False,
    ) -> None:
        self.root = Path(os.path.realpath(str(Path(vault_root).expanduser())))
        self.remote = remote
        self.branch = branch
        self.read_only = read_only

    def _run_git(self, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
        git_env = {
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
            "GCM_INTERACTIVE": "never",
        }
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60.0,
            env=git_env,
            check=check,
        )

    def _ensure_internal_exclude(self) -> None:
        exclude_file = self.root / ".git" / "info" / "exclude"
        if exclude_file.parent.is_dir():
            existing = exclude_file.read_text(encoding="utf-8") if exclude_file.exists() else ""
            if ".aim-md/" not in existing:
                sep = "" if (not existing or existing.endswith("\n")) else "\n"
                exclude_file.write_text(f"{existing}{sep}.aim-md/\n*.tmp\n", encoding="utf-8")

    @staticmethod
    def _is_excluded_git_path(norm: str) -> bool:
        low = norm.lower()
        return (
            not norm
            or low == ".aim-md"
            or low.startswith(".aim-md/")
            or low == ".obsidian"
            or low.startswith(".obsidian/")
            or low == ".trash"
            or low.startswith(".trash/")
            or low.endswith(".tmp")
        )

    def sync(self, device_id: str = "local") -> dict[str, Any]:
        if self.read_only:
            raise ReadOnlyVaultError(f"Vault at {self.root} is mounted read-only; Git sync is forbidden.")
        if not (self.root / ".git").exists():
            raise ValueError(f"Vault at {self.root} is not initialized as a Git repository.")

        self._ensure_internal_exclude()

        # Parse NUL-delimited porcelain v1 output so Unicode/spaces/quotes never break on Windows or POSIX
        status = self._run_git(["-c", "core.quotepath=false", "status", "--porcelain=v1", "-z", "-uall"])
        tokens = status.stdout.split("\x00")
        paths_to_stage: list[str] = []
        seen_paths: set[str] = set()
        idx = 0
        while idx < len(tokens):
            entry = tokens[idx]
            idx += 1
            if len(entry) < 4:
                continue
            xy = entry[:2]
            rel_a = entry[3:].replace("\\", "/")
            candidates = [rel_a]
            if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
                if idx < len(tokens) and tokens[idx]:
                    candidates.append(tokens[idx].replace("\\", "/"))
                    idx += 1
            for cand in candidates:
                if not self._is_excluded_git_path(cand) and cand not in seen_paths:
                    seen_paths.add(cand)
                    paths_to_stage.append(cand)

        committed = False
        if paths_to_stage:
            for offset in range(0, len(paths_to_stage), self.STAGE_BATCH_SIZE):
                batch = paths_to_stage[offset : offset + self.STAGE_BATCH_SIZE]
                self._run_git(["add", "-A", "--", *batch])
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
    """Coordinates 3-way merge, per-target state, tombstones, attachments, and AIMENC1 E2EE."""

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

        vault_scope = hashlib.sha256(
            os.path.normcase(str(self.fs.root)).encode("utf-8")
        ).hexdigest()[:20]
        self.credentials = SyncCredentialStore(vault_scope)
        self.pairing = PeerPairingStore(self.sync_dir / "peer_pairing.json")

        default_dev = re.sub(r"[^a-zA-Z0-9_-]+", "", device_id or platform.node() or "local").lower() or "local"
        self.device_id = default_dev[:32]

    def _empty_state(self) -> dict[str, Any]:
        return {
            "device_id": self.device_id,
            "repo_uuid": uuid.uuid4().hex,
            "base_hashes": {},
            "targets": {},
            "known_local_notes": {},
            "local_tombstones": {},
            "known_local_attachments": {},
            "local_attachment_tombstones": {},
            "last_sync_iso": None,
            "last_result": None,
        }

    def _load_state(self) -> dict[str, Any]:
        base = self._empty_state()
        if not self.state_path.is_file():
            return base
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                merged = {**base, **data}
                if not merged.get("repo_uuid"):
                    merged["repo_uuid"] = uuid.uuid4().hex
                if not isinstance(merged.get("targets"), dict):
                    merged["targets"] = {}
                return merged
        except Exception:
            pass
        return base

    def _gc_unreferenced_snapshots(self, state: dict[str, Any]) -> None:
        if not self.base_dir.is_dir():
            return
        referenced: set[str] = set()
        for sha in (state.get("base_hashes") or {}).values():
            if isinstance(sha, str) and sha:
                referenced.add(sha)
        for t_entry in (state.get("targets") or {}).values():
            if isinstance(t_entry, dict):
                for sha in (t_entry.get("base_hashes") or {}).values():
                    if isinstance(sha, str) and sha:
                        referenced.add(sha)
        for snap in self.base_dir.glob("*.txt"):
            if snap.stem not in referenced:
                try:
                    snap.unlink()
                except OSError:
                    pass

    def _save_state(self, state: dict[str, Any]) -> None:
        atomic_write_bytes(self.state_path, json.dumps(state, indent=2).encode("utf-8"))
        self._gc_unreferenced_snapshots(state)

    @staticmethod
    def _transport_fingerprint(transport: Any) -> str:
        fp = getattr(transport, "target_fingerprint", None)
        if isinstance(fp, str) and fp:
            return fp
        raw = "|".join([
            type(transport).__qualname__,
            str(getattr(transport, "base_url", "")),
            str(getattr(transport, "endpoint_url", "")),
            str(getattr(transport, "bucket", "")),
            str(getattr(transport, "prefix", "")),
            str(getattr(transport, "peer_url", "")),
            str(getattr(transport, "peer_vault_id", "")),
        ])
        return _hash_fingerprint(raw)

    def get_sync_status(self) -> dict[str, Any]:
        st = self._load_state()
        cfg = self.load_target_config()
        return {
            "device_id": st.get("device_id") or self.device_id,
            "repo_uuid": st.get("repo_uuid"),
            "last_sync_iso": st.get("last_sync_iso"),
            "last_result": st.get("last_result"),
            "tracked_files": len(st.get("base_hashes") or {}),
            "target_config": cfg,
            "stored_secrets": self.credentials.presence_summary(),
            "host_pairing": self.pairing.status(),
        }

    def save_target_config(self, config: dict[str, Any]) -> dict[str, Any]:
        """Stores non-secret sync target configuration (never persists passphrases or secret keys)."""
        transport = str(config.get("transport") or "peer").strip().lower()
        encrypt_flag = bool(config.get("encrypt_aimenc1", False))
        if transport == "git" and encrypt_flag:
            raise ValueError(
                "AIMENC1 transport encryption is not supported with Git sync; use S3, WebDAV, or Peer sync."
            )
        raw_interval = config.get("auto_sync_interval_sec")
        try:
            interval_sec = int(raw_interval) if raw_interval is not None else 120
        except (TypeError, ValueError):
            interval_sec = 120
        interval_sec = max(30, min(3600, interval_sec))

        safe_cfg = {
            "transport": transport,
            "endpoint": str(config.get("endpoint") or ""),
            "peer_vault_id": str(config.get("peer_vault_id") or ""),
            "bucket": str(config.get("bucket") or ""),
            "prefix": str(config.get("prefix") or "aim-md"),
            "region": str(config.get("region") or "auto"),
            "git_remote": str(config.get("git_remote") or "origin"),
            "git_branch": str(config.get("git_branch") or "main"),
            "encrypt_aimenc1": encrypt_flag,
            "auto_sync_enabled": bool(config.get("auto_sync_enabled", False)),
            "auto_sync_interval_sec": interval_sec,
            "device_id": str(config.get("device_id") or self.device_id),
        }
        self.fs._ensure_writable()
        with cross_process_lock(self._lock_file):
            atomic_write_bytes(self.config_path, json.dumps(safe_cfg, indent=2).encode("utf-8"))
        self.device_id = re.sub(r"[^a-zA-Z0-9_-]+", "", safe_cfg["device_id"]).lower() or self.device_id
        return safe_cfg

    def load_target_config(self) -> dict[str, Any]:
        defaults = {
            "transport": "peer",
            "endpoint": "",
            "peer_vault_id": "",
            "bucket": "",
            "prefix": "aim-md",
            "region": "auto",
            "git_remote": "origin",
            "git_branch": "main",
            "encrypt_aimenc1": False,
            "auto_sync_enabled": False,
            "auto_sync_interval_sec": 120,
            "device_id": self.device_id,
        }
        if not self.config_path.is_file():
            return defaults
        try:
            loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                return {**defaults, **loaded}
            return defaults
        except Exception:
            return defaults

    def apply_pairing_code(
        self,
        raw_code: str,
        passphrase: str | None = None,
        remember_secrets: bool = True,
        auto_sync_enabled: bool = True,
        auto_sync_interval_sec: int = 120,
    ) -> dict[str, Any]:
        parsed = parse_pairing_code(raw_code, validate_url_fn=validate_outbound_http_url)
        existing_cfg = self.load_target_config()
        saved_cfg = self.save_target_config({
            **existing_cfg,
            "transport": "peer",
            "endpoint": parsed["endpoint"],
            "peer_vault_id": parsed["peer_vault_id"],
            "encrypt_aimenc1": parsed["encrypt_aimenc1"],
            "auto_sync_enabled": bool(auto_sync_enabled),
            "auto_sync_interval_sec": auto_sync_interval_sec,
        })
        if remember_secrets:
            self.credentials.save_provided_secrets({
                "peer_token": parsed["auth_token"],
                "passphrase": passphrase,
            })
        return {
            "config": saved_cfg,
            "paired_vault_name": parsed["vault_name"],
            "stored_secrets": self.credentials.presence_summary(),
        }

    def _store_base_snapshot(self, content: str) -> str:
        raw = content.encode("utf-8")
        sha = compute_etag(raw)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        snap = self.base_dir / f"{sha}.txt"
        if not snap.exists():
            atomic_write_bytes(snap, raw)
        return sha

    def _read_base_snapshot(self, sha: str | None) -> str | None:
        if not sha:
            return None
        snap = self.base_dir / f"{sha}.txt"
        if snap.is_file():
            return snap.read_bytes().decode("utf-8", errors="replace")
        return None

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
        with self.fs.write_lock():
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
            if ancestor is not None:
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

    def get_local_attachment_manifest(self) -> dict[str, str]:
        manifest: dict[str, str] = {}
        for rel in self.fs.list_syncable_attachments():
            manifest[rel] = compute_etag(self.fs.read_attachment_bytes(rel))
        return manifest

    def get_peer_manifest_bundle(self) -> dict[str, Any]:
        """Returns current notes + attachments + local deletion tombstones for `/sync/peer/manifest`."""
        notes = self.get_local_manifest()
        attachments = self.get_local_attachment_manifest()
        if self.fs.read_only:
            return {
                "repo_uuid": _hash_fingerprint(str(self.fs.root)),
                "files": notes,
                "tombstones": {},
                "attachments": attachments,
                "attachment_tombstones": {},
            }

        with cross_process_lock(self._lock_file):
            state = self._load_state()
            known_notes: dict[str, str] = dict(state.get("known_local_notes") or {})
            tombstones: dict[str, str] = dict(state.get("local_tombstones") or {})
            known_att: dict[str, str] = dict(state.get("known_local_attachments") or {})
            att_tombstones: dict[str, str] = dict(state.get("local_attachment_tombstones") or {})
            changed = False

            for prev_rel, prev_sha in list(known_notes.items()):
                if prev_rel not in notes:
                    tombstones[prev_rel] = prev_sha
                    known_notes.pop(prev_rel, None)
                    changed = True
            for cur_rel, cur_sha in notes.items():
                if cur_rel in tombstones:
                    tombstones.pop(cur_rel, None)
                    changed = True
                if known_notes.get(cur_rel) != cur_sha:
                    known_notes[cur_rel] = cur_sha
                    changed = True

            for prev_rel, prev_sha in list(known_att.items()):
                if prev_rel not in attachments:
                    att_tombstones[prev_rel] = prev_sha
                    known_att.pop(prev_rel, None)
                    changed = True
            for cur_rel, cur_sha in attachments.items():
                if cur_rel in att_tombstones:
                    att_tombstones.pop(cur_rel, None)
                    changed = True
                if known_att.get(cur_rel) != cur_sha:
                    known_att[cur_rel] = cur_sha
                    changed = True

            if changed or not self.state_path.is_file():
                state["known_local_notes"] = known_notes
                state["local_tombstones"] = tombstones
                state["known_local_attachments"] = known_att
                state["local_attachment_tombstones"] = att_tombstones
                self._save_state(state)

            return {
                "repo_uuid": state["repo_uuid"],
                "files": notes,
                "tombstones": tombstones,
                "attachments": attachments,
                "attachment_tombstones": att_tombstones,
            }

    def record_peer_note_deleted(self, rel_path: str, expected_etag: str | None = None) -> str:
        self.fs._ensure_writable()
        with cross_process_lock(self._lock_file):
            doc = self.fs.read_note(rel_path)
            deleted_rel = self.fs.delete_note(rel_path, expected_etag=expected_etag)
            self.index.remove_file(deleted_rel)
            state = self._load_state()
            tombstones = dict(state.get("local_tombstones") or {})
            known = dict(state.get("known_local_notes") or {})
            tombstones[deleted_rel] = doc.etag
            known.pop(deleted_rel, None)
            state["local_tombstones"] = tombstones
            state["known_local_notes"] = known
            self._save_state(state)
            return deleted_rel

    def record_peer_attachment_deleted(self, rel_path: str, expected_sha256: str | None = None) -> str:
        self.fs._ensure_writable()
        with cross_process_lock(self._lock_file):
            raw = self.fs.read_attachment_bytes(rel_path)
            sha = compute_etag(raw)
            deleted_rel = self.fs.delete_attachment(rel_path, expected_sha256=expected_sha256)
            state = self._load_state()
            tombstones = dict(state.get("local_attachment_tombstones") or {})
            known = dict(state.get("known_local_attachments") or {})
            tombstones[deleted_rel] = sha
            known.pop(deleted_rel, None)
            state["local_attachment_tombstones"] = tombstones
            state["known_local_attachments"] = known
            self._save_state(state)
            return deleted_rel

    def sync_with_peer(
        self,
        peer_tx: LanPeerSyncTransport,
        passphrase: str | None = None,
        pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS,
    ) -> dict[str, Any]:
        self.fs._ensure_writable()
        with cross_process_lock(self._lock_file):
            return self._sync_with_peer_locked(
                peer_tx,
                passphrase=passphrase,
                pbkdf2_iterations=pbkdf2_iterations,
            )

    def _sync_with_peer_locked(
        self,
        peer_tx: LanPeerSyncTransport,
        passphrase: str | None = None,
        pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS,
    ) -> dict[str, Any]:
        encrypted = bool(passphrase and passphrase.strip())
        state = self._load_state()
        target_fp = self._transport_fingerprint(peer_tx)
        peer_bundle = peer_tx.fetch_peer_manifest_bundle(encrypted=encrypted)
        peer_repo_uuid = str(peer_bundle.get("repo_uuid") or "")
        peer_files: dict[str, str] = dict(peer_bundle.get("files") or {})
        peer_tombstones: dict[str, str] = dict(peer_bundle.get("tombstones") or {})
        peer_attachments: dict[str, str] = dict(peer_bundle.get("attachments") or {})
        peer_att_tombstones: dict[str, str] = dict(peer_bundle.get("attachment_tombstones") or {})

        targets_map: dict[str, Any] = dict(state.get("targets") or {})
        prev_target = targets_map.get(target_fp) if isinstance(targets_map.get(target_fp), dict) else None
        same_remote = bool(
            prev_target
            and (not peer_repo_uuid or not prev_target.get("repo_uuid") or prev_target.get("repo_uuid") == peer_repo_uuid)
        )
        # Never reuse base_hashes when connecting to an empty/new peer vault!
        if same_remote and (peer_files or peer_tombstones or peer_attachments or peer_att_tombstones):
            base_hashes: dict[str, str] = dict(prev_target.get("base_hashes") or {})  # type: ignore[union-attr]
            att_base_hashes: dict[str, str] = dict(prev_target.get("attachment_hashes") or {})  # type: ignore[union-attr]
        else:
            base_hashes = {}
            att_base_hashes = {}

        local_files = self.get_local_manifest()
        local_attachments = self.get_local_attachment_manifest()
        local_tombstones: dict[str, str] = dict(state.get("local_tombstones") or {})
        local_att_tombstones: dict[str, str] = dict(state.get("local_attachment_tombstones") or {})

        pushed = 0
        pulled = 0
        merged = 0
        conflicts = 0
        unchanged = 0

        all_paths = sorted(set(local_files.keys()) | set(peer_files.keys()) | set(base_hashes.keys()))
        for rel in all_paths:
            l_sha = local_files.get(rel)
            r_sha = peer_files.get(rel)
            b_sha = base_hashes.get(rel)
            r_deleted = (r_sha is None) and (rel in peer_tombstones) and (b_sha is not None)

            if l_sha is None and r_sha is None:
                base_hashes.pop(rel, None)
                continue

            if l_sha == r_sha and l_sha is not None:
                base_hashes[rel] = self._store_base_snapshot(self.fs.read_note(rel).content)
                unchanged += 1
                continue

            # Local deleted since last sync while peer unchanged -> delete on peer!
            if l_sha is None and b_sha is not None and r_sha == b_sha:
                peer_tx.delete_peer_note(rel, expected_etag=r_sha)
                local_tombstones[rel] = b_sha
                base_hashes.pop(rel, None)
                pushed += 1
                continue

            # Local deleted while peer modified -> preserve peer's edits as conflict copy!
            if l_sha is None and b_sha is not None and r_sha is not None and r_sha != b_sha:
                r_text = peer_tx.fetch_peer_note(rel, passphrase=passphrase, expected_sha256=r_sha)
                if r_text is not None:
                    conflict_doc = self.fs.save_conflict_copy(rel, r_text, device_tag="peer")
                    peer_tx.push_peer_note(
                        conflict_doc.path,
                        r_text,
                        None,
                        self.device_id,
                        passphrase=passphrase,
                        pbkdf2_iterations=pbkdf2_iterations,
                    )
                    peer_tx.delete_peer_note(rel, expected_etag=r_sha)
                    base_hashes.pop(rel, None)
                    base_hashes[conflict_doc.path] = self._store_base_snapshot(r_text)
                    conflicts += 1
                continue

            # Peer deleted since last sync while local unchanged -> delete locally!
            if r_deleted and l_sha == b_sha:
                self.fs.delete_note(rel, expected_etag=l_sha)
                local_tombstones[rel] = b_sha  # type: ignore[assignment]
                base_hashes.pop(rel, None)
                pulled += 1
                continue

            # Peer deleted while local modified -> preserve local edits as conflict copy!
            if r_deleted and l_sha is not None and l_sha != b_sha:
                l_text = self.fs.read_note(rel).content
                conflict_doc = self.fs.save_conflict_copy(rel, l_text, device_tag=self.device_id)
                peer_tx.push_peer_note(
                    conflict_doc.path,
                    l_text,
                    None,
                    self.device_id,
                    passphrase=passphrase,
                    pbkdf2_iterations=pbkdf2_iterations,
                )
                self.fs.delete_note(rel, expected_etag=l_sha)
                base_hashes.pop(rel, None)
                base_hashes[conflict_doc.path] = self._store_base_snapshot(l_text)
                conflicts += 1
                continue

            # Brand-new local note (or peer lacks it without tombstone)
            if r_sha is None and l_sha is not None:
                l_text = self.fs.read_note(rel).content
                peer_tx.push_peer_note(
                    rel,
                    l_text,
                    None,
                    self.device_id,
                    passphrase=passphrase,
                    pbkdf2_iterations=pbkdf2_iterations,
                )
                base_hashes[rel] = self._store_base_snapshot(l_text)
                local_tombstones.pop(rel, None)
                pushed += 1
                continue

            # Brand-new peer note
            if l_sha is None and r_sha is not None:
                r_text = peer_tx.fetch_peer_note(rel, passphrase=passphrase, expected_sha256=r_sha)
                if r_text is not None:
                    self.fs.write_note(rel, r_text)
                    base_hashes[rel] = self._store_base_snapshot(r_text)
                    local_tombstones.pop(rel, None)
                    pulled += 1
                continue

            # Only peer modified
            if l_sha == b_sha and r_sha is not None:
                r_text = peer_tx.fetch_peer_note(rel, passphrase=passphrase, expected_sha256=r_sha)
                if r_text is not None:
                    self.fs.write_note(rel, r_text)
                    base_hashes[rel] = self._store_base_snapshot(r_text)
                    pulled += 1
                continue

            # Only local modified
            if r_sha == b_sha and l_sha is not None:
                l_text = self.fs.read_note(rel).content
                peer_tx.push_peer_note(
                    rel,
                    l_text,
                    self._read_base_snapshot(b_sha),
                    self.device_id,
                    passphrase=passphrase,
                    pbkdf2_iterations=pbkdf2_iterations,
                )
                base_hashes[rel] = self._store_base_snapshot(l_text)
                pushed += 1
                continue

            # Concurrent modification on both local and peer
            l_text = self.fs.read_note(rel).content
            r_text = peer_tx.fetch_peer_note(rel, passphrase=passphrase, expected_sha256=r_sha) or ""
            b_text = self._read_base_snapshot(b_sha) or ""
            outcome = three_way_merge(b_text, l_text, r_text)
            if outcome.clean and outcome.merged_text is not None:
                self.fs.write_note(rel, outcome.merged_text)
                peer_tx.push_peer_note(
                    rel,
                    outcome.merged_text,
                    r_text,
                    self.device_id,
                    passphrase=passphrase,
                    pbkdf2_iterations=pbkdf2_iterations,
                )
                base_hashes[rel] = self._store_base_snapshot(outcome.merged_text)
                merged += 1
            else:
                conflict_doc = self.fs.save_conflict_copy(rel, l_text, device_tag=self.device_id)
                self.fs.write_note(rel, r_text)
                peer_tx.push_peer_note(
                    conflict_doc.path,
                    l_text,
                    None,
                    self.device_id,
                    passphrase=passphrase,
                    pbkdf2_iterations=pbkdf2_iterations,
                )
                base_hashes[rel] = self._store_base_snapshot(r_text)
                base_hashes[conflict_doc.path] = self._store_base_snapshot(l_text)
                conflicts += 1

        # Sync binary attachments & `.props/` sidecars across Peer transport
        all_att_paths = sorted(set(local_attachments.keys()) | set(peer_attachments.keys()) | set(att_base_hashes.keys()))
        for rel_att in all_att_paths:
            la_sha = local_attachments.get(rel_att)
            ra_sha = peer_attachments.get(rel_att)
            ba_sha = att_base_hashes.get(rel_att)
            ra_deleted = (ra_sha is None) and (rel_att in peer_att_tombstones) and (ba_sha is not None)

            if la_sha is None and ra_sha is None:
                att_base_hashes.pop(rel_att, None)
                continue
            if la_sha == ra_sha and la_sha is not None:
                att_base_hashes[rel_att] = la_sha
                unchanged += 1
                continue
            if la_sha is None and ba_sha is not None and ra_sha == ba_sha:
                peer_tx.delete_peer_attachment(rel_att, expected_sha256=ra_sha)
                local_att_tombstones[rel_att] = ba_sha
                att_base_hashes.pop(rel_att, None)
                pushed += 1
                continue
            if ra_deleted and la_sha == ba_sha:
                self.fs.delete_attachment(rel_att, expected_sha256=la_sha)
                local_att_tombstones[rel_att] = ba_sha  # type: ignore[assignment]
                att_base_hashes.pop(rel_att, None)
                pulled += 1
                continue
            if ra_sha is None and la_sha is not None:
                raw_local = self.fs.read_attachment_bytes(rel_att)
                peer_tx.push_peer_attachment(
                    rel_att,
                    raw_local,
                    self.device_id,
                    passphrase=passphrase,
                    pbkdf2_iterations=pbkdf2_iterations,
                )
                att_base_hashes[rel_att] = la_sha
                local_att_tombstones.pop(rel_att, None)
                pushed += 1
                continue
            if (la_sha is None or la_sha == ba_sha) and ra_sha is not None:
                raw_remote = peer_tx.fetch_peer_attachment(rel_att, passphrase=passphrase, expected_sha256=ra_sha)
                if raw_remote is not None:
                    self.fs.write_attachment_bytes(rel_att, raw_remote)
                    att_base_hashes[rel_att] = ra_sha
                    local_att_tombstones.pop(rel_att, None)
                    pulled += 1
                continue
            if ra_sha == ba_sha and la_sha is not None:
                raw_local = self.fs.read_attachment_bytes(rel_att)
                peer_tx.push_peer_attachment(
                    rel_att,
                    raw_local,
                    self.device_id,
                    passphrase=passphrase,
                    pbkdf2_iterations=pbkdf2_iterations,
                )
                att_base_hashes[rel_att] = la_sha
                pushed += 1
                continue
            if la_sha is not None and ra_sha is not None:
                raw_local = self.fs.read_attachment_bytes(rel_att)
                raw_remote = peer_tx.fetch_peer_attachment(rel_att, passphrase=passphrase, expected_sha256=ra_sha)
                if raw_remote is not None:
                    c_rel = self.fs.save_attachment_conflict_copy(rel_att, raw_local, device_tag=self.device_id)
                    self.fs.write_attachment_bytes(rel_att, raw_remote)
                    peer_tx.push_peer_attachment(
                        c_rel,
                        raw_local,
                        self.device_id,
                        passphrase=passphrase,
                        pbkdf2_iterations=pbkdf2_iterations,
                    )
                    att_base_hashes[rel_att] = ra_sha
                    att_base_hashes[c_rel] = la_sha
                    conflicts += 1

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        result = {
            "transport": "peer",
            "pushed": pushed,
            "pulled": pulled,
            "merged": merged,
            "conflicts": conflicts,
            "unchanged": unchanged,
            "encrypted": encrypted,
            "synced_at": now_iso,
        }
        targets_map[target_fp] = {
            "repo_uuid": peer_repo_uuid,
            "base_hashes": base_hashes,
            "attachment_hashes": att_base_hashes,
            "last_sync_iso": now_iso,
            "last_result": result,
        }
        state["targets"] = targets_map
        state["base_hashes"] = base_hashes
        state["known_local_notes"] = self.get_local_manifest()
        state["local_tombstones"] = local_tombstones
        state["known_local_attachments"] = self.get_local_attachment_manifest()
        state["local_attachment_tombstones"] = local_att_tombstones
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
            return self._sync_with_transport_locked(
                transport,
                passphrase=passphrase,
                pbkdf2_iterations=pbkdf2_iterations,
            )

    def _sync_with_transport_locked(
        self,
        transport: RemoteBlobTransport,
        passphrase: str | None = None,
        pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS,
    ) -> dict[str, Any]:
        encrypted = bool(passphrase and passphrase.strip())
        state = self._load_state()
        target_fp = self._transport_fingerprint(transport)
        targets_map: dict[str, Any] = dict(state.get("targets") or {})
        prev_target = targets_map.get(target_fp) if isinstance(targets_map.get(target_fp), dict) else None

        raw_manifest = transport.get_bytes("manifest.json")
        is_empty_remote = raw_manifest is None
        if raw_manifest is not None:
            if encrypted:
                if not raw_manifest.startswith(MAGIC):
                    raise RuntimeError("Encrypted sync requested, but remote manifest.json is unencrypted plaintext.")
                raw_manifest = decrypt_bytes(
                    raw_manifest,
                    passphrase=passphrase,  # type: ignore[arg-type]
                    max_iterations=MAX_UNTRUSTED_PBKDF2_ITERATIONS,
                )
            elif raw_manifest.startswith(MAGIC):
                raise RuntimeError("Remote manifest.json is AIMENC1-encrypted; provide passphrase / --encrypt.")
            remote_manifest = json.loads(raw_manifest.decode("utf-8"))
        else:
            remote_manifest = {
                "version": 1,
                "repo_uuid": uuid.uuid4().hex,
                "encrypted": encrypted,
                "files": {},
                "attachments": {},
            }

        remote_repo_uuid = str(remote_manifest.get("repo_uuid") or "") or uuid.uuid4().hex
        same_remote_lineage = bool(
            not is_empty_remote
            and prev_target is not None
            and prev_target.get("repo_uuid")
            and prev_target.get("repo_uuid") == remote_repo_uuid
        )
        # CRITICAL (MD-001): Never carry over `base_hashes` onto an empty or different `repo_uuid` remote!
        if same_remote_lineage:
            base_hashes: dict[str, str] = dict(prev_target.get("base_hashes") or {})  # type: ignore[union-attr]
            att_base_hashes: dict[str, str] = dict(prev_target.get("attachment_hashes") or {})  # type: ignore[union-attr]
        else:
            base_hashes = {}
            att_base_hashes = {}

        remote_files: dict[str, dict[str, Any]] = dict(remote_manifest.get("files") or {})
        remote_attachments: dict[str, dict[str, Any]] = dict(remote_manifest.get("attachments") or {})
        local_manifest = self.get_local_manifest()
        local_attachments = self.get_local_attachment_manifest()

        def _note_blob_key(rel_p: str) -> str:
            clean_rel = validate_remote_key(rel_p)
            return f"notes/{clean_rel}{ENCRYPTED_EXTENSION}" if encrypted else f"notes/{clean_rel}"

        def _att_blob_key(rel_p: str) -> str:
            clean_rel = validate_remote_key(rel_p)
            return f"attachments/{clean_rel}{ENCRYPTED_EXTENSION}" if encrypted else f"attachments/{clean_rel}"

        def _push_note(rel_p: str, content_str: str) -> str:
            raw_utf8 = content_str.encode("utf-8")
            plain_sha = compute_etag(raw_utf8)
            wire_bytes = (
                encrypt_bytes(raw_utf8, passphrase=passphrase, iterations=pbkdf2_iterations)  # type: ignore[arg-type]
                if encrypted
                else raw_utf8
            )
            key = _note_blob_key(rel_p)
            transport.put_bytes(key, wire_bytes)
            remote_files[rel_p] = {"sha256": plain_sha, "remote_key": key}
            return plain_sha

        def _pull_note(rel_p: str) -> str:
            meta = remote_files[rel_p]
            key = validate_remote_key(str(meta.get("remote_key") or _note_blob_key(rel_p)), required_prefix="notes/")
            expected_sha = str(meta.get("sha256") or "").strip().lower()
            if not expected_sha:
                raise RuntimeError(f"Missing expected sha256 in remote manifest for note {rel_p}")
            wire = transport.get_bytes(key)
            if wire is None:
                raise RuntimeError(f"Missing remote object for {rel_p} ({key})")
            if encrypted:
                if not wire.startswith(MAGIC):
                    raise RuntimeError(f"Expected AIMENC1 ciphertext for {rel_p}, got plaintext")
                plain = decrypt_bytes(
                    wire,
                    passphrase=passphrase,  # type: ignore[arg-type]
                    max_iterations=MAX_UNTRUSTED_PBKDF2_ITERATIONS,
                )
            elif wire.startswith(MAGIC):
                raise RuntimeError(f"Remote note {rel_p} is AIMENC1-encrypted; passphrase required")
            else:
                plain = wire
            actual_sha = compute_etag(plain)
            if actual_sha != expected_sha:
                raise RuntimeError(
                    f"Remote blob SHA-256 integrity mismatch for {rel_p}: expected {expected_sha}, got {actual_sha}"
                )
            return plain.decode("utf-8", errors="replace")

        def _push_attachment(rel_p: str, raw_bytes: bytes) -> str:
            plain_sha = compute_etag(raw_bytes)
            wire_bytes = (
                encrypt_bytes(raw_bytes, passphrase=passphrase, iterations=pbkdf2_iterations)  # type: ignore[arg-type]
                if encrypted
                else raw_bytes
            )
            key = _att_blob_key(rel_p)
            transport.put_bytes(key, wire_bytes)
            remote_attachments[rel_p] = {
                "sha256": plain_sha,
                "remote_key": key,
                "size_bytes": len(raw_bytes),
            }
            return plain_sha

        def _pull_attachment(rel_p: str) -> bytes:
            meta = remote_attachments[rel_p]
            key = validate_remote_key(
                str(meta.get("remote_key") or _att_blob_key(rel_p)),
                required_prefix="attachments/",
            )
            expected_sha = str(meta.get("sha256") or "").strip().lower()
            if not expected_sha:
                raise RuntimeError(f"Missing expected sha256 in remote manifest for attachment {rel_p}")
            wire = transport.get_bytes(key)
            if wire is None:
                raise RuntimeError(f"Missing remote attachment object for {rel_p} ({key})")
            if encrypted:
                if not wire.startswith(MAGIC):
                    raise RuntimeError(f"Expected AIMENC1 ciphertext for attachment {rel_p}, got plaintext")
                plain = decrypt_bytes(
                    wire,
                    passphrase=passphrase,  # type: ignore[arg-type]
                    max_iterations=MAX_UNTRUSTED_PBKDF2_ITERATIONS,
                )
            elif wire.startswith(MAGIC):
                raise RuntimeError(f"Remote attachment {rel_p} is AIMENC1-encrypted; passphrase required")
            else:
                plain = wire
            actual_sha = compute_etag(plain)
            if actual_sha != expected_sha:
                raise RuntimeError(
                    f"Remote attachment SHA-256 mismatch for {rel_p}: expected {expected_sha}, got {actual_sha}"
                )
            return plain

        pushed = 0
        pulled = 0
        merged = 0
        conflicts = 0
        unchanged = 0

        # 1. Reconcile Markdown Notes
        all_paths = sorted(set(local_manifest.keys()) | set(remote_files.keys()) | set(base_hashes.keys()))
        for rel in all_paths:
            if ".conflict-" in rel and rel in local_manifest and rel not in remote_files:
                l_text = self.fs.read_note(rel).content
                _push_note(rel, l_text)
                base_hashes[rel] = self._store_base_snapshot(l_text)
                pushed += 1
                continue

            l_sha = local_manifest.get(rel)
            r_entry = remote_files.get(rel)
            r_deleted = bool(r_entry is not None and r_entry.get("deleted") is True)
            r_sha = str(r_entry["sha256"]) if (r_entry and not r_deleted and r_entry.get("sha256")) else None
            b_sha = base_hashes.get(rel)

            if l_sha is None and r_sha is None:
                base_hashes.pop(rel, None)
                continue

            if l_sha == r_sha and l_sha is not None:
                base_hashes[rel] = self._store_base_snapshot(self.fs.read_note(rel).content)
                unchanged += 1
                continue

            # Explicit remote tombstone while local unchanged -> safe delete
            if r_deleted and b_sha is not None and l_sha == b_sha:
                self.fs.delete_note(rel, expected_etag=l_sha)
                base_hashes.pop(rel, None)
                pulled += 1
                continue

            # Explicit remote tombstone while local was modified -> save conflict copy & push!
            if r_deleted and l_sha is not None and b_sha is not None and l_sha != b_sha:
                l_text = self.fs.read_note(rel).content
                conflict_doc = self.fs.save_conflict_copy(rel, l_text, device_tag=self.device_id)
                _push_note(conflict_doc.path, l_text)
                self.fs.delete_note(rel, expected_etag=l_sha)
                base_hashes.pop(rel, None)
                base_hashes[conflict_doc.path] = self._store_base_snapshot(l_text)
                conflicts += 1
                continue

            # Deleted locally since last sync while remote unchanged -> emit remote tombstone
            if l_sha is None and b_sha is not None and r_sha == b_sha:
                if r_entry and r_entry.get("remote_key"):
                    transport.delete_key(validate_remote_key(str(r_entry["remote_key"]), required_prefix="notes/"))
                remote_files[rel] = {"sha256": None, "deleted": True}
                base_hashes.pop(rel, None)
                pushed += 1
                continue

            # Deleted locally while remote was modified -> preserve remote edit as conflict copy!
            if l_sha is None and b_sha is not None and r_sha is not None and r_sha != b_sha:
                r_text = _pull_note(rel)
                conflict_doc = self.fs.save_conflict_copy(rel, r_text, device_tag="remote")
                _push_note(conflict_doc.path, r_text)
                if r_entry and r_entry.get("remote_key"):
                    transport.delete_key(validate_remote_key(str(r_entry["remote_key"]), required_prefix="notes/"))
                remote_files[rel] = {"sha256": None, "deleted": True}
                base_hashes.pop(rel, None)
                base_hashes[conflict_doc.path] = self._store_base_snapshot(r_text)
                conflicts += 1
                continue

            # New local note (or remote entry missing without explicit tombstone — NEVER delete local!)
            if r_sha is None and l_sha is not None:
                l_text = self.fs.read_note(rel).content
                _push_note(rel, l_text)
                base_hashes[rel] = self._store_base_snapshot(l_text)
                pushed += 1
                continue

            # New remote note
            if l_sha is None and r_sha is not None:
                r_text = _pull_note(rel)
                self.fs.write_note(rel, r_text)
                base_hashes[rel] = self._store_base_snapshot(r_text)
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
                b_text = self._read_base_snapshot(b_sha) or ""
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

        # 2. Reconcile Binary Media Attachments & `.props/` Sidecars
        all_att = sorted(set(local_attachments.keys()) | set(remote_attachments.keys()) | set(att_base_hashes.keys()))
        for rel_att in all_att:
            la_sha = local_attachments.get(rel_att)
            ra_entry = remote_attachments.get(rel_att)
            ra_deleted = bool(ra_entry is not None and ra_entry.get("deleted") is True)
            ra_sha = str(ra_entry["sha256"]) if (ra_entry and not ra_deleted and ra_entry.get("sha256")) else None
            ba_sha = att_base_hashes.get(rel_att)

            if la_sha is None and ra_sha is None:
                att_base_hashes.pop(rel_att, None)
                continue
            if la_sha == ra_sha and la_sha is not None:
                att_base_hashes[rel_att] = la_sha
                unchanged += 1
                continue
            if ra_deleted and ba_sha is not None and la_sha == ba_sha:
                self.fs.delete_attachment(rel_att, expected_sha256=la_sha)
                att_base_hashes.pop(rel_att, None)
                pulled += 1
                continue
            if ra_deleted and la_sha is not None and ba_sha is not None and la_sha != ba_sha:
                raw_local = self.fs.read_attachment_bytes(rel_att)
                c_rel = self.fs.save_attachment_conflict_copy(rel_att, raw_local, device_tag=self.device_id)
                _push_attachment(c_rel, raw_local)
                self.fs.delete_attachment(rel_att, expected_sha256=la_sha)
                att_base_hashes.pop(rel_att, None)
                att_base_hashes[c_rel] = la_sha
                conflicts += 1
                continue
            if la_sha is None and ba_sha is not None and ra_sha == ba_sha:
                if ra_entry and ra_entry.get("remote_key"):
                    transport.delete_key(
                        validate_remote_key(str(ra_entry["remote_key"]), required_prefix="attachments/")
                    )
                remote_attachments[rel_att] = {"sha256": None, "deleted": True}
                att_base_hashes.pop(rel_att, None)
                pushed += 1
                continue
            if la_sha is None and ba_sha is not None and ra_sha is not None and ra_sha != ba_sha:
                raw_remote = _pull_attachment(rel_att)
                c_rel = self.fs.save_attachment_conflict_copy(rel_att, raw_remote, device_tag="remote")
                _push_attachment(c_rel, raw_remote)
                if ra_entry and ra_entry.get("remote_key"):
                    transport.delete_key(
                        validate_remote_key(str(ra_entry["remote_key"]), required_prefix="attachments/")
                    )
                remote_attachments[rel_att] = {"sha256": None, "deleted": True}
                att_base_hashes.pop(rel_att, None)
                att_base_hashes[c_rel] = ra_sha
                conflicts += 1
                continue
            if ra_sha is None and la_sha is not None:
                raw_local = self.fs.read_attachment_bytes(rel_att)
                _push_attachment(rel_att, raw_local)
                att_base_hashes[rel_att] = la_sha
                pushed += 1
                continue
            if (la_sha is None or la_sha == ba_sha) and ra_sha is not None:
                raw_remote = _pull_attachment(rel_att)
                self.fs.write_attachment_bytes(rel_att, raw_remote)
                att_base_hashes[rel_att] = ra_sha
                pulled += 1
                continue
            if ra_sha == ba_sha and la_sha is not None:
                raw_local = self.fs.read_attachment_bytes(rel_att)
                _push_attachment(rel_att, raw_local)
                att_base_hashes[rel_att] = la_sha
                pushed += 1
                continue
            if la_sha is not None and ra_sha is not None:
                raw_local = self.fs.read_attachment_bytes(rel_att)
                raw_remote = _pull_attachment(rel_att)
                c_rel = self.fs.save_attachment_conflict_copy(rel_att, raw_local, device_tag=self.device_id)
                self.fs.write_attachment_bytes(rel_att, raw_remote)
                _push_attachment(c_rel, raw_local)
                att_base_hashes[rel_att] = ra_sha
                att_base_hashes[c_rel] = la_sha
                conflicts += 1

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        manifest_payload: dict[str, Any] = {
            "version": 1,
            "repo_uuid": remote_repo_uuid,
            "updated_at": now_iso,
            "encrypted": encrypted,
            "files": remote_files,
            "attachments": remote_attachments,
        }
        manifest_bytes = json.dumps(manifest_payload, indent=2).encode("utf-8")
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
        targets_map[target_fp] = {
            "repo_uuid": remote_repo_uuid,
            "base_hashes": base_hashes,
            "attachment_hashes": att_base_hashes,
            "last_sync_iso": now_iso,
            "last_result": result,
        }
        state["targets"] = targets_map
        state["base_hashes"] = base_hashes
        state["last_sync_iso"] = now_iso
        state["last_result"] = result
        self._save_state(state)
        self.index.sync_vault()
        return result
