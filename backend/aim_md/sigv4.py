"""Pure-Python AWS Signature Version 4 (AWS4-HMAC-SHA256) signer for S3 / R2 / B2 / MinIO."""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime, timezone
from urllib.parse import quote, unquote, urlsplit


EMPTY_PAYLOAD_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SERVICE = "s3"
ALGORITHM = "AWS4-HMAC-SHA256"


def rfc3986_encode(value: str, safe: str = "-_.~") -> str:
    return quote(value.encode("utf-8"), safe=safe)


def _canonicalize_uri_path(raw_path: str) -> str:
    if not raw_path:
        return "/"
    # Unquote once first so pre-encoded URLs (`Daily%20Notes`, `%2B`) are never double-encoded (`%2520`)
    encoded_segments = [rfc3986_encode(unquote(seg)) for seg in raw_path.split("/")]
    canonical_uri = "/".join(encoded_segments) or "/"
    if not canonical_uri.startswith("/"):
        canonical_uri = f"/{canonical_uri}"
    return canonical_uri


def _canonicalize_query_string(raw_query: str) -> str:
    if not raw_query:
        return ""
    pairs: list[tuple[str, str]] = []
    for token in raw_query.split("&"):
        if token == "":
            continue
        k_raw, _, v_raw = token.partition("=")
        # `unquote` preserves literal `+` (unlike `parse_qsl`/`unquote_plus`), then `rfc3986_encode` encodes `+` -> `%2B`
        pairs.append((rfc3986_encode(unquote(k_raw)), rfc3986_encode(unquote(v_raw))))
    pairs.sort()
    return "&".join(f"{k}={v}" for k, v in pairs)


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _derive_signing_key(secret_key: str, date_stamp: str, region: str) -> bytes:
    k_date = _hmac_sha256(f"AWS4{secret_key}".encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, SERVICE)
    return _hmac_sha256(k_service, "aws4_request")


def sign_s3_request(
    method: str,
    url: str,
    region: str,
    access_key_id: str,
    secret_access_key: str,
    payload_sha256: str = EMPTY_PAYLOAD_SHA256,
    timestamp_ms: int | None = None,
) -> dict[str, str]:
    clean_region = (region or "").strip() or "auto"
    norm_sha = payload_sha256.strip().lower()
    epoch_sec = (timestamp_ms / 1000.0) if timestamp_ms is not None else time.time()
    dt = datetime.fromtimestamp(epoch_sec, tz=timezone.utc)
    amz_date = dt.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = dt.strftime("%Y%m%d")

    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port
    default_port = (parts.scheme == "http" and port in (None, 80)) or (
        parts.scheme == "https" and port in (None, 443)
    )
    host_header = host if default_port else f"{host}:{port}"

    canonical_uri = _canonicalize_uri_path(parts.path or "/")
    canonical_query = _canonicalize_query_string(parts.query)

    canonical_headers = (
        f"host:{host_header}\n"
        f"x-amz-content-sha256:{norm_sha}\n"
        f"x-amz-date:{amz_date}\n"
    )
    signed_headers = "host;x-amz-content-sha256;x-amz-date"

    canonical_request = "\n".join([
        method.strip().upper(),
        canonical_uri,
        canonical_query,
        canonical_headers,
        signed_headers,
        norm_sha,
    ])

    credential_scope = f"{date_stamp}/{clean_region}/{SERVICE}/aws4_request"
    string_to_sign = "\n".join([
        ALGORITHM,
        amz_date,
        credential_scope,
        hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
    ])

    signing_key = _derive_signing_key(secret_access_key.strip(), date_stamp, clean_region)
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    authorization = (
        f"{ALGORITHM} Credential={access_key_id.strip()}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )

    return {
        "Host": host_header,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": norm_sha,
        "Authorization": authorization,
    }
