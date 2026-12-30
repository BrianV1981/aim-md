"""Native A.I.M. Ecosystem Media Bridge (`aim-recorder` Schema v2.1 + `aim-mobile-backup` MMS)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from aim_md.vault_fs import HIDDEN_SKIP_DIRS, NoteNotFoundError, PathContainmentError, VaultFS


AUDIO_MIME_BY_EXT: dict[str, str] = {
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".amr": "audio/amr",
    ".aac": "audio/aac",
    ".webm": "audio/webm",
}

IMAGE_MIME_BY_EXT: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
}

ALL_MEDIA_MIMES: dict[str, str] = {**AUDIO_MIME_BY_EXT, **IMAGE_MIME_BY_EXT}
STREAM_CHUNK_BYTES = 65_536


def _sha256_file_chunked(path: Path, chunk_size: int = STREAM_CHUNK_BYTES) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def format_offset_timestamp(offset_ms: int) -> str:
    total_sec = max(0, int(round(offset_ms / 1000.0)))
    hours = total_sec // 3600
    minutes = (total_sec % 3600) // 60
    seconds = total_sec % 60
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


class MediaBridge:
    """Containment-guarded media resolver and `aim-recorder` Schema v2.1 `.props` sidecar parser."""

    def __init__(self, vault_fs: VaultFS) -> None:
        self.fs = vault_fs

    def resolve_media_path(self, target: str, source_note_path: str | None = None) -> Path:
        cleaned = target.strip().replace("\\", "/")
        if not cleaned:
            raise PathContainmentError("Empty media path rejected.")

        # Always run strict containment check first if path contains traversal or root prefix
        if cleaned.startswith("/") or ".." in cleaned.split("/") or ":" in cleaned:
            if source_note_path and ".." in cleaned.split("/") and not cleaned.startswith("/"):
                src_parent = Path(source_note_path.replace("\\", "/")).parent
                combined = (src_parent / cleaned).as_posix()
                # Normpath inside vault while still failing closed if it escapes root
                norm = os.path.normpath(str(self.fs.root / combined))
                real = Path(os.path.realpath(norm))
                try:
                    rel_after = real.relative_to(self.fs.root)
                except ValueError as exc:
                    raise PathContainmentError(f"Media path escapes vault root: {target}") from exc
                return self.fs.resolve_safe_path(rel_after.as_posix(), allow_missing=False)
            return self.fs.resolve_safe_path(cleaned, allow_missing=False)

        # 1. Direct vault-relative path (including Recordings/.props/media/foo.jpg)
        try:
            resolved = self.fs.resolve_safe_path(cleaned, allow_missing=False)
            if resolved.is_file():
                return resolved
        except NoteNotFoundError:
            pass

        # 2. Relative to source note folder
        if source_note_path and "/" in source_note_path.replace("\\", "/"):
            parent_rel = source_note_path.replace("\\", "/").rsplit("/", 1)[0]
            try:
                resolved = self.fs.resolve_safe_path(f"{parent_rel}/{cleaned}", allow_missing=False)
                if resolved.is_file():
                    return resolved
            except NoteNotFoundError:
                pass

        # 3. Obsidian-style bare filename scan across non-hidden vault folders
        basename_low = Path(cleaned).name.lower()
        matches: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(self.fs.root):
            dirnames[:] = sorted(
                d for d in dirnames if d.lower() not in HIDDEN_SKIP_DIRS and not d.startswith(".")
            )
            curr = Path(dirpath)
            for fname in filenames:
                if fname.lower() == basename_low:
                    real = Path(os.path.realpath(str(curr / fname)))
                    try:
                        real.relative_to(self.fs.root)
                        matches.append(real)
                    except ValueError:
                        continue

        if matches:
            matches.sort(key=lambda p: (len(p.relative_to(self.fs.root).parts), p.as_posix()))
            return matches[0]

        raise NoteNotFoundError(f"Media asset not found in vault: {target}")

    def get_mime_and_kind(self, abs_path: Path) -> tuple[str, str]:
        ext = abs_path.suffix.lower()
        if ext in AUDIO_MIME_BY_EXT:
            return AUDIO_MIME_BY_EXT[ext], "audio"
        if ext in IMAGE_MIME_BY_EXT:
            return IMAGE_MIME_BY_EXT[ext], "image"
        raise ValueError(f"Unsupported media file extension: {ext}")

    def inspect_media(self, target: str, source_note_path: str | None = None) -> dict[str, Any]:
        abs_path = self.resolve_media_path(target, source_note_path=source_note_path)
        mime_type, kind = self.get_mime_and_kind(abs_path)
        rel_posix = self.fs.to_rel_posix(abs_path)
        st = abs_path.stat()

        result: dict[str, Any] = {
            "kind": kind,
            "path": rel_posix,
            "filename": abs_path.name,
            "mime_type": mime_type,
            "size_bytes": st.st_size,
            "sidecar": None,
        }

        if kind == "audio":
            result["sidecar"] = self._load_audio_sidecar(abs_path)

        return result

    def _load_audio_sidecar(self, audio_abs_path: Path) -> dict[str, Any] | None:
        stem = audio_abs_path.stem
        props_dir = audio_abs_path.parent / ".props"
        sidecar_candidate = props_dir / f"{stem}.json"
        if not sidecar_candidate.is_file():
            return None

        # Verify containment on sidecar file
        try:
            rel_sc = Path(os.path.realpath(str(sidecar_candidate))).relative_to(self.fs.root).as_posix()
            safe_sc = self.fs.resolve_safe_path(rel_sc, allow_missing=False)
            raw = json.loads(safe_sc.read_text(encoding="utf-8"))
        except Exception:
            return None

        if not isinstance(raw, dict):
            return None

        expected_sha = str(raw.get("sha256") or "").strip().lower()
        integrity_verified: bool | None = None
        if len(expected_sha) == 64 and expected_sha != "0" * 64:
            actual_sha = _sha256_file_chunked(audio_abs_path)
            integrity_verified = actual_sha == expected_sha

        # Location pill (`RecordingLocation` in SidecarMetadataModels.kt)
        loc_out: dict[str, Any] | None = None
        raw_loc = raw.get("location")
        if isinstance(raw_loc, dict) and "lat" in raw_loc and "lon" in raw_loc:
            try:
                loc_out = {
                    "lat": float(raw_loc["lat"]),
                    "lon": float(raw_loc["lon"]),
                    "accuracy_m": float(raw_loc["accuracy_m"]) if raw_loc.get("accuracy_m") is not None else None,
                    "label": str(raw_loc["label"]) if raw_loc.get("label") else None,
                }
            except (ValueError, TypeError):
                loc_out = None

        # Provenance hash chain (`ProvenanceSeal`)
        prov_out: dict[str, Any] | None = None
        raw_prov = raw.get("provenance")
        if isinstance(raw_prov, dict) and "chain_seq" in raw_prov:
            prov_out = {
                "chain_seq": int(raw_prov.get("chain_seq") or 0),
                "prev_sha256": str(raw_prov.get("prev_sha256") or ""),
                "chain_hash": str(raw_prov.get("chain_hash") or ""),
            }

        # Bookmarks (`RecordingBookmark`: offset_ms, label, created_at_iso, attachment)
        bookmarks_out: list[dict[str, Any]] = []
        raw_bookmarks = raw.get("bookmarks")
        if isinstance(raw_bookmarks, list):
            for bm in raw_bookmarks:
                if not isinstance(bm, dict):
                    continue
                offset_ms = int(bm.get("offset_ms") or bm.get("offsetMs") or 0)
                label = str(bm.get("label") or f"Bookmark @ {format_offset_timestamp(offset_ms)}")
                attachment_rel = bm.get("attachment")
                photo_rel = self._resolve_bookmark_photo(audio_abs_path, stem, offset_ms, attachment_rel)
                bookmarks_out.append({
                    "offset_ms": offset_ms,
                    "timestamp": format_offset_timestamp(offset_ms),
                    "label": label,
                    "created_at_iso": bm.get("created_at_iso"),
                    "photo_path": photo_rel,
                })
            bookmarks_out.sort(key=lambda b: b["offset_ms"])

        direction = str(raw.get("direction") or "")
        if not direction and isinstance(raw.get("incoming"), bool):
            direction = "incoming" if raw["incoming"] else "outgoing"

        return {
            "schema_version": str(raw.get("schema_version") or "1.0-talker-compat"),
            "recorder": str(raw.get("recorder") or "aim-recorder"),
            "source_type": str(raw.get("source_type") or "audio"),
            "direction": direction or "memo",
            "phone_number": raw.get("phone_number") or raw.get("phone"),
            "contact_name": raw.get("contact_name") or raw.get("name"),
            "voip_app": raw.get("voip_app"),
            "started_at_iso": raw.get("started_at_iso"),
            "duration_ms": int(raw.get("duration_ms") or raw.get("duration") or 0),
            "codec": str(raw.get("codec") or ""),
            "sample_rate_hz": int(raw.get("sample_rate_hz") or 0),
            "bitrate_bps": int(raw.get("bitrate_bps") or 0),
            "sha256": expected_sha or None,
            "integrity_verified": integrity_verified,
            "location": loc_out,
            "provenance": prov_out,
            "bookmarks": bookmarks_out,
            "notes": str(raw.get("notes") or ""),
        }

    def _resolve_bookmark_photo(
        self,
        audio_abs_path: Path,
        stem: str,
        offset_ms: int,
        attachment_field: Any,
    ) -> str | None:
        parent = audio_abs_path.parent
        candidates: list[Path] = []
        if isinstance(attachment_field, str) and attachment_field.strip():
            norm = attachment_field.strip().replace("\\", "/").lstrip("/")
            if ".." not in norm.split("/"):
                candidates.append(parent / norm)

        media_dir = parent / ".props" / "media"
        for ext in ("jpg", "jpeg", "png", "webp"):
            candidates.append(media_dir / f"{stem}_{offset_ms}.{ext}")

        for cand in candidates:
            if not cand.is_file():
                continue
            try:
                real = Path(os.path.realpath(str(cand)))
                rel = real.relative_to(self.fs.root).as_posix()
                self.fs.resolve_safe_path(rel, allow_missing=False)
                return rel
            except Exception:
                continue
        return None
