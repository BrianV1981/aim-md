"""AIMENC1 AES-256-GCM binary envelope encryptor — 100% wire parity with aim-mobile-backup.

Binary Envelope Specification (BundleEncryptor.kt):
  [0..7]   Magic bytes: b"AIMENC1\\x00" (8 bytes)
  [8]      Format version: 0x01 (1 byte)
  [9..12]  PBKDF2-HMAC-SHA256 iterations: big-endian uint32 (4 bytes, default 210,000)
  [13..28] Random salt (16 bytes)
  [29..40] Random GCM IV / nonce (12 bytes)
  [41..]   AES-256-GCM ciphertext + 16-byte (128-bit) GCM tag (with [0..40] bound as AAD)
"""

from __future__ import annotations

import hashlib
import os
import secrets
import struct
import uuid
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


MAGIC = b"AIMENC1\x00"
FORMAT_VERSION = 1
SALT_LEN = 16
IV_LEN = 12
KEY_LEN = 32
HEADER_STRUCT = struct.Struct(">8sBI16s12s")
HEADER_LEN = HEADER_STRUCT.size  # 41 bytes
DEFAULT_PBKDF2_ITERATIONS = 210_000
MIN_PBKDF2_ITERATIONS = 10_000
MAX_UNTRUSTED_PBKDF2_ITERATIONS = 600_000
MAX_PBKDF2_ITERATIONS = 600_000
ENCRYPTED_EXTENSION = ".aimenc"


class AIMENC1Error(ValueError):
    """Raised on invalid AIMENC1 header, unsupported parameters, or GCM authentication failure."""


def _derive_aes256_key(
    passphrase: str,
    salt: bytes,
    iterations: int,
    max_iterations: int = MAX_PBKDF2_ITERATIONS,
) -> bytes:
    if not passphrase or not passphrase.strip():
        raise AIMENC1Error("Passphrase must not be blank.")
    if iterations < MIN_PBKDF2_ITERATIONS or iterations > max_iterations:
        raise AIMENC1Error(f"PBKDF2 iterations out of bounds: {iterations}")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LEN,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def encrypt_bytes(
    plaintext: bytes,
    passphrase: str,
    iterations: int = DEFAULT_PBKDF2_ITERATIONS,
) -> bytes:
    salt = secrets.token_bytes(SALT_LEN)
    iv = secrets.token_bytes(IV_LEN)
    key = _derive_aes256_key(passphrase, salt, iterations)
    header = HEADER_STRUCT.pack(MAGIC, FORMAT_VERSION, iterations, salt, iv)
    ciphertext_and_tag = AESGCM(key).encrypt(iv, plaintext, header)
    return header + ciphertext_and_tag


def decrypt_bytes(
    envelope: bytes,
    passphrase: str,
    max_iterations: int = MAX_UNTRUSTED_PBKDF2_ITERATIONS,
) -> bytes:
    if len(envelope) < HEADER_LEN + 16:
        raise AIMENC1Error("AIMENC1 payload too short to contain header and GCM tag.")

    header = envelope[:HEADER_LEN]
    magic, version, iterations, salt, iv = HEADER_STRUCT.unpack(header)
    if magic != MAGIC:
        raise AIMENC1Error("Invalid AIMENC1 file magic header.")
    if version != FORMAT_VERSION:
        raise AIMENC1Error(f"Unsupported AIMENC format version: {version}")

    key = _derive_aes256_key(passphrase, salt, iterations, max_iterations=max_iterations)
    try:
        return AESGCM(key).decrypt(iv, envelope[HEADER_LEN:], header)
    except InvalidTag as exc:
        raise AIMENC1Error("AIMENC1 authentication failed (wrong passphrase or tampered ciphertext).") from exc


def encrypt_file(
    input_path: Path | str,
    output_path: Path | str,
    passphrase: str,
    iterations: int = DEFAULT_PBKDF2_ITERATIONS,
) -> dict[str, Any]:
    src = Path(input_path)
    dst = Path(output_path)
    if not src.is_file():
        raise FileNotFoundError(f"Input file does not exist: {src}")

    envelope = encrypt_bytes(src.read_bytes(), passphrase=passphrase, iterations=iterations)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / f".{dst.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(envelope)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

    return {
        "path": str(dst),
        "sha256": hashlib.sha256(envelope).hexdigest(),
        "size_bytes": len(envelope),
    }


def decrypt_file(
    encrypted_path: Path | str,
    output_path: Path | str,
    passphrase: str,
) -> Path:
    src = Path(encrypted_path)
    dst = Path(output_path)
    if not src.is_file():
        raise FileNotFoundError(f"Encrypted file does not exist: {src}")

    plaintext = decrypt_bytes(src.read_bytes(), passphrase=passphrase)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / f".{dst.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(plaintext)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return dst
