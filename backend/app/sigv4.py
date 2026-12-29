"""Pure-Python AWS Signature Version 4 (AWS4-HMAC-SHA256) signer for S3 / R2 / B2 / MinIO."""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime, timezone
from urllib.parse import parse_qsl, quote, urlsplit


EMPTY_PAYLOAD_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SERVICE = "s3"
ALGORITHM = "AWS4-HMAC-SHA256"


def rfc3986_encode(value: str, safe: str = "-_.~") -> str:
    return quote(value.encode("utf-8"), safe=safe)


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

    raw_path = parts.path or "/"
    canonical_uri = "/".join(rfc3986_encode(seg) for seg in raw_path.split("/")) or "/"
    if not canonical_uri.startswith("/"):
        canonical_uri = f"/{canonical_uri}"

    query_pairs = sorted(
        (rfc3986_encode(k), rfc3986_encode(v))
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
    )
    canonical_query = "&".join(f"{k}={v}" for k, v in query_pairs)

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
