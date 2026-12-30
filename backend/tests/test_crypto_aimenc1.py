"""TDD test suite for AIMENC1 binary envelope wire parity with aim-mobile-backup."""

from __future__ import annotations

import struct
from pathlib import Path
import pytest

from aim_md.crypto_aimenc1 import (
    AIMENC1Error,
    HEADER_LEN,
    MAGIC,
    decrypt_bytes,
    decrypt_file,
    encrypt_bytes,
    encrypt_file,
)


def test_aimenc1_wire_header_layout_and_roundtrip(tmp_path: Path) -> None:
    plaintext = "# Sovereign Vault Secret\nZero cloud trust — AES-256-GCM.\n".encode("utf-8")
    # Use 12_000 iterations (>= 10_000 minimum in BundleEncryptor.kt) for fast unit test execution
    envelope = encrypt_bytes(plaintext, passphrase="correct-horse-battery-staple", iterations=12_000)

    assert len(envelope) == HEADER_LEN + len(plaintext) + 16
    magic, version, iters, salt, iv = struct.unpack(">8sBI16s12s", envelope[:HEADER_LEN])
    assert magic == MAGIC == b"AIMENC1\x00"
    assert version == 1
    assert iters == 12_000
    assert len(salt) == 16
    assert len(iv) == 12

    recovered = decrypt_bytes(envelope, passphrase="correct-horse-battery-staple")
    assert recovered == plaintext


def test_aimenc1_aad_header_tamper_and_wrong_passphrase_fail_closed(tmp_path: Path) -> None:
    plaintext = b"Confidential daily note payload"
    envelope = bytearray(encrypt_bytes(plaintext, passphrase="alpha-secret", iterations=10_000))

    # Wrong passphrase fails authentication
    with pytest.raises(AIMENC1Error):
        decrypt_bytes(bytes(envelope), passphrase="wrong-passphrase")

    # Tampering with AAD header byte (e.g. salt byte 15) MUST fail GCM tag check
    tampered_header = bytearray(envelope)
    tampered_header[15] ^= 0xFF
    with pytest.raises(AIMENC1Error):
        decrypt_bytes(bytes(tampered_header), passphrase="alpha-secret")

    # Tampering with ciphertext byte MUST fail GCM tag check
    tampered_ct = bytearray(envelope)
    tampered_ct[HEADER_LEN + 2] ^= 0x01
    with pytest.raises(AIMENC1Error):
        decrypt_bytes(bytes(tampered_ct), passphrase="alpha-secret")

    # File-level encrypt/decrypt cleans up output file on authentication failure
    src = tmp_path / "Note.md"
    enc = tmp_path / "Note.md.aimenc"
    out = tmp_path / "Decrypted.md"
    src.write_bytes(plaintext)

    meta = encrypt_file(src, enc, passphrase="file-pass", iterations=10_000)
    assert enc.exists()
    assert len(meta["sha256"]) == 64

    with pytest.raises(AIMENC1Error):
        decrypt_file(enc, out, passphrase="bad-pass")
    assert not out.exists()

    decrypt_file(enc, out, passphrase="file-pass")
    assert out.read_bytes() == plaintext
