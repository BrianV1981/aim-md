"""Zero-Trust Sync Credential Vault (OS Keyring) & 1-Click Device Pairing (`aimpair1:`).

Security invariants:
1. Passphrases, peer tokens, WebDAV passwords, and S3 keys are NEVER written in plaintext
   to `aim-md.yaml`, `config.json`, or `state.json`.
2. Persistent GUI credentials live exclusively in the OS Keyring (Windows Credential Manager
   DPAPI, Linux SecretService/KWallet, macOS Keychain), or in-memory test backends during pytest.
3. Host peer pairing tokens (`secrets.token_urlsafe(32)`) store ONLY their SHA-256 hex digest
   on disk (`peer_pairing.json`) and verify incoming Bearer tokens in constant time.
4. Pairing codes (`aimpair1:<base64url>`) NEVER embed the user's `AIMENC1` encryption passphrase
   (strict two-factor separation between transport pairing token and E2EE passphrase).
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import socket
from typing import Any

from aim_md.vault_fs import atomic_write_bytes


KEYRING_SERVICE_NAME = "aim-md-sync"
PAIRING_CODE_PREFIX = "aimpair1:"
SECRET_SLOTS = (
    "passphrase",
    "peer_token",
    "webdav_user",
    "webdav_pass",
    "webdav_token",
    "s3_access_key",
    "s3_secret_key",
)

# Process-local fallback map used ONLY when `AIM_MD_KEYRING_BACKEND=memory` (isolated tests).
_MEMORY_KEYRING: dict[tuple[str, str], str] = {}


def clear_memory_keyring_for_tests() -> None:
    _MEMORY_KEYRING.clear()


class SyncCredentialStore:
    """Per-vault OS Keyring credential broker with boolean-only status reporting."""

    def __init__(self, vault_scope: str) -> None:
        cleaned = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in (vault_scope or "default"))
        self.vault_scope = cleaned[:48] or "default"

    def _account_key(self, slot: str) -> str:
        if slot not in SECRET_SLOTS:
            raise ValueError(f"Unknown sync credential slot: {slot!r}")
        return f"{self.vault_scope}:{slot}"

    @staticmethod
    def _use_memory_backend() -> bool:
        return os.environ.get("AIM_MD_KEYRING_BACKEND", "").strip().lower() == "memory"

    def is_available(self) -> bool:
        if self._use_memory_backend():
            return True
        try:
            import keyring

            kr = keyring.get_keyring()
            mod_name = f"{type(kr).__module__}.{type(kr).__qualname__}".lower()
            if "fail" in mod_name or "null" in mod_name:
                return False
            return True
        except Exception:
            return False

    def get_secret(self, slot: str) -> str | None:
        acct = self._account_key(slot)
        if self._use_memory_backend():
            val = _MEMORY_KEYRING.get((KEYRING_SERVICE_NAME, acct))
            return val if val else None
        if not self.is_available():
            return None
        try:
            import keyring

            secret = keyring.get_password(KEYRING_SERVICE_NAME, acct)
            return secret.strip() if secret and secret.strip() else None
        except Exception:
            return None

    def set_secret(self, slot: str, value: str) -> bool:
        clean_val = (value or "").strip()
        if not clean_val:
            return False
        acct = self._account_key(slot)
        if self._use_memory_backend():
            _MEMORY_KEYRING[(KEYRING_SERVICE_NAME, acct)] = clean_val
            return True
        if not self.is_available():
            return False
        try:
            import keyring

            keyring.set_password(KEYRING_SERVICE_NAME, acct, clean_val)
            return True
        except Exception:
            return False

    def delete_secret(self, slot: str) -> None:
        acct = self._account_key(slot)
        if self._use_memory_backend():
            _MEMORY_KEYRING.pop((KEYRING_SERVICE_NAME, acct), None)
            return
        if not self.is_available():
            return
        try:
            import keyring

            keyring.delete_password(KEYRING_SERVICE_NAME, acct)
        except Exception:
            pass

    def save_provided_secrets(self, mapping: dict[str, str | None]) -> dict[str, Any]:
        """Persists any non-empty secrets provided in `mapping`, leaving omitted slots untouched."""
        for slot, raw_val in mapping.items():
            if slot in SECRET_SLOTS and raw_val is not None and raw_val.strip():
                self.set_secret(slot, raw_val)
        return self.presence_summary()

    def clear_all(self) -> dict[str, Any]:
        for slot in SECRET_SLOTS:
            self.delete_secret(slot)
        return self.presence_summary()

    def presence_summary(self) -> dict[str, Any]:
        avail = self.is_available()
        has_pw = bool(self.get_secret("passphrase")) if avail else False
        has_peer = bool(self.get_secret("peer_token")) if avail else False
        has_dav = (
            bool(self.get_secret("webdav_token"))
            or (bool(self.get_secret("webdav_user")) and bool(self.get_secret("webdav_pass")))
        ) if avail else False
        has_s3 = (
            bool(self.get_secret("s3_access_key")) and bool(self.get_secret("s3_secret_key"))
        ) if avail else False
        return {
            "keyring_available": avail,
            "has_passphrase": has_pw,
            "has_peer_token": has_peer,
            "has_webdav_creds": has_dav,
            "has_s3_creds": has_s3,
        }


class PeerPairingStore:
    """Stores ONLY the SHA-256 digest of a generated 256-bit peer invite token on disk."""

    def __init__(self, pairing_file: Path) -> None:
        self.pairing_file = pairing_file

    def _load_raw(self) -> dict[str, Any] | None:
        if not self.pairing_file.is_file():
            return None
        try:
            data = json.loads(self.pairing_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def status(self) -> dict[str, Any]:
        data = self._load_raw()
        if not data or not data.get("enabled") or not data.get("token_sha256"):
            return {
                "active": False,
                "token_hint": None,
                "endpoint": None,
                "encrypt_aimenc1": True,
                "created_at": None,
            }
        return {
            "active": True,
            "token_hint": data.get("token_hint"),
            "endpoint": data.get("endpoint"),
            "encrypt_aimenc1": bool(data.get("encrypt_aimenc1", True)),
            "created_at": data.get("created_at"),
        }

    def create_invite(
        self,
        endpoint: str,
        vault_id: str,
        vault_name: str,
        encrypt_aimenc1: bool = True,
        validate_url_fn: Any = None,
    ) -> dict[str, Any]:
        clean_ep = validate_url_fn(endpoint) if validate_url_fn else endpoint.strip().rstrip("/")
        clean_vid = (vault_id or "").strip()
        if not clean_vid:
            raise ValueError("vault_id is required to generate a pairing invite.")

        raw_token = secrets.token_urlsafe(32)
        token_sha256 = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        token_hint = f"{raw_token[:4]}…{raw_token[-4:]}"
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        record = {
            "enabled": True,
            "token_sha256": token_sha256,
            "token_hint": token_hint,
            "endpoint": clean_ep,
            "encrypt_aimenc1": bool(encrypt_aimenc1),
            "created_at": created_at,
        }
        self.pairing_file.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(self.pairing_file, json.dumps(record, indent=2).encode("utf-8"))
        if os.name != "nt":
            try:
                os.chmod(self.pairing_file, 0o600)
            except OSError:
                pass

        invite_payload = {
            "v": 1,
            "endpoint": clean_ep,
            "vault_id": clean_vid,
            "vault_name": (vault_name or clean_vid).strip()[:80],
            "token": raw_token,
            "e2ee": bool(encrypt_aimenc1),
        }
        encoded = (
            base64.urlsafe_b64encode(
                json.dumps(invite_payload, separators=(",", ":")).encode("utf-8")
            )
            .decode("ascii")
            .rstrip("=")
        )
        pairing_code = f"{PAIRING_CODE_PREFIX}{encoded}"
        return {
            "pairing_code": pairing_code,
            "endpoint": clean_ep,
            "vault_id": clean_vid,
            "vault_name": invite_payload["vault_name"],
            "encrypt_aimenc1": bool(encrypt_aimenc1),
            "token_hint": token_hint,
            "created_at": created_at,
        }

    def verify_incoming_token(self, candidate: str | None) -> bool:
        if not candidate or not candidate.strip():
            return False
        data = self._load_raw()
        if not data or not data.get("enabled"):
            return False
        expected_hex = str(data.get("token_sha256") or "").strip().lower()
        if len(expected_hex) != 64:
            return False
        actual_hex = hashlib.sha256(candidate.strip().encode("utf-8")).hexdigest().lower()
        return hmac.compare_digest(actual_hex.encode("ascii"), expected_hex.encode("ascii"))

    def revoke(self) -> None:
        try:
            if self.pairing_file.exists():
                self.pairing_file.unlink()
        except OSError:
            pass


def parse_pairing_code(raw_code: str, validate_url_fn: Any = None) -> dict[str, Any]:
    """Parses and validates an `aimpair1:<base64url>` device pairing invite code."""
    cleaned = (raw_code or "").strip().strip('"').strip("'")
    if not cleaned.startswith(PAIRING_CODE_PREFIX):
        raise ValueError(f"Invalid pairing code: must start with '{PAIRING_CODE_PREFIX}'.")
    b64_part = cleaned[len(PAIRING_CODE_PREFIX) :].strip()
    if not b64_part or len(b64_part) > 4096:
        raise ValueError("Invalid pairing code length.")
    padded = b64_part + ("=" * ((4 - len(b64_part) % 4) % 4))
    try:
        decoded_bytes = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(decoded_bytes.decode("utf-8"))
    except Exception as exc:
        raise ValueError("Malformed pairing code payload.") from exc

    if not isinstance(data, dict) or data.get("v") != 1:
        raise ValueError("Unsupported pairing code version.")

    raw_ep = str(data.get("endpoint") or "").strip()
    endpoint = validate_url_fn(raw_ep) if validate_url_fn else raw_ep.rstrip("/")
    vault_id = str(data.get("vault_id") or "").strip()
    vault_name = str(data.get("vault_name") or vault_id).strip()
    token = str(data.get("token") or "").strip()
    if not endpoint or not vault_id or len(token) < 16:
        raise ValueError("Pairing code is missing required endpoint, vault_id, or 16+ char token.")

    return {
        "transport": "peer",
        "endpoint": endpoint,
        "peer_vault_id": vault_id,
        "vault_name": vault_name,
        "auth_token": token,
        "encrypt_aimenc1": bool(data.get("e2ee", True)),
    }


def _classify_ipv4(ip: str) -> tuple[int, str] | None:
    parts = ip.split(".")
    if len(parts) != 4:
        return None
    try:
        a, b, _, _ = (int(x) for x in parts)
    except ValueError:
        return None
    if a == 127 or a == 0 or (a == 169 and b == 254):
        return None
    # Tailscale CGNAT range 100.64.0.0/10
    if a == 100 and 64 <= b <= 127:
        return (0, "Tailscale Mesh (Recommended)")
    if a == 192 and b == 168:
        return (1, "Local Wi-Fi / LAN")
    if a == 10:
        return (2, "Private LAN (10.x)")
    if a == 172 and 16 <= b <= 31:
        return (2, "Private LAN / WSL Bridge")
    return (3, "Network Interface")


def detect_local_network_endpoints(port: int = 8765) -> list[dict[str, str]]:
    """Discovers reachable Tailscale and LAN IPv4 endpoints without sending external traffic."""
    discovered: dict[str, tuple[int, str]] = {}

    # 1. OS routing table probe via unconnected/connected UDP socket (sends 0 packets)
    for probe_target in (("100.100.100.100", 80), ("192.0.2.1", 80)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(probe_target)
            ip = sock.getsockname()[0]
            cls = _classify_ipv4(ip)
            if cls is not None:
                discovered[ip] = cls
        except OSError:
            pass
        finally:
            sock.close()

    # 2. Hostname interface enumeration
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            cls = _classify_ipv4(ip)
            if cls is not None:
                discovered[ip] = cls
    except OSError:
        pass

    ordered = sorted(discovered.items(), key=lambda item: (item[1][0], item[0]))
    out = [
        {
            "ip": ip,
            "label": f"{label} — http://{ip}:{port}",
            "url": f"http://{ip}:{port}",
            "kind": "tailscale" if rank == 0 else "lan",
        }
        for ip, (rank, label) in ordered
    ]
    out.append(
        {
            "ip": "127.0.0.1",
            "label": f"This Machine Only (Loopback) — http://127.0.0.1:{port}",
            "url": f"http://127.0.0.1:{port}",
            "kind": "loopback",
        }
    )
    return out
