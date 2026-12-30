"""Containment-guarded atomic filesystem engine + SHA-256 ETag concurrency + watchdog."""

from __future__ import annotations

import hashlib
import os
import re
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer


BLOCKED_DIR_SEGMENTS = frozenset({".git", ".aim-md"})
HIDDEN_SKIP_DIRS = frozenset({".git", ".aim-md", ".obsidian", ".trash", "node_modules", "__pycache__"})


class VaultError(Exception):
    """Base vault filesystem error."""


class PathContainmentError(VaultError):
    """Raised when a relative path escapes vault root or touches protected internal dirs."""


class ReadOnlyVaultError(VaultError):
    """Raised when attempting a write/delete against a read-only vault."""


class NoteNotFoundError(VaultError):
    """Raised when a requested note does not exist on disk."""


class ConcurrencyConflictError(VaultError):
    """Raised on SHA-256 ETag mismatch (HTTP 409 Conflict)."""

    def __init__(self, message: str, current_etag: str | None, current_content: str | None) -> None:
        super().__init__(message)
        self.current_etag = current_etag
        self.current_content = current_content


def compute_etag(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def normalize_etag(etag: str | None) -> str | None:
    if etag is None:
        return None
    cleaned = etag.strip()
    if cleaned.startswith("W/"):
        cleaned = cleaned[2:].strip()
    if cleaned.startswith('"') and cleaned.endswith('"') and len(cleaned) >= 2:
        cleaned = cleaned[1:-1]
    if cleaned.startswith("sha256:"):
        cleaned = cleaned[7:]
    return cleaned


@dataclass(slots=True)
class NoteDocument:
    path: str
    content: str
    etag: str
    mtime_ms: int
    size_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class VaultFS:
    """Strict path-contained, atomic temp-file-and-rename vault storage."""

    def __init__(self, root: Path | str, read_only: bool = False) -> None:
        self.root = Path(os.path.realpath(str(Path(root).expanduser())))
        if not self.root.exists() or not self.root.is_dir():
            raise ValueError(f"Vault root does not exist: {self.root}")
        self.read_only = read_only

    def _ensure_writable(self) -> None:
        if self.read_only:
            raise ReadOnlyVaultError(f"Vault at {self.root} is mounted read-only.")

    def resolve_safe_path(self, rel_path: str, allow_missing: bool = False) -> Path:
        if not isinstance(rel_path, str):
            raise PathContainmentError("Path must be a string.")
        cleaned = rel_path.strip()
        if not cleaned or "\x00" in cleaned:
            raise PathContainmentError("Empty or null-byte path rejected.")
        if cleaned.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", cleaned):
            raise PathContainmentError(f"Absolute path rejected: {rel_path}")

        normalized = cleaned.replace("\\", "/")
        raw_parts = [p for p in normalized.split("/") if p and p != "."]
        if not raw_parts:
            raise PathContainmentError("Vault root cannot be addressed as a file.")

        for part in raw_parts:
            if part == "..":
                raise PathContainmentError(f"Parent traversal rejected: {rel_path}")
            if part.lower() in BLOCKED_DIR_SEGMENTS:
                raise PathContainmentError(f"Protected internal directory rejected: {rel_path}")

        joined = self.root.joinpath(*raw_parts)
        resolved = Path(os.path.realpath(str(joined)))

        try:
            rel_after = resolved.relative_to(self.root)
        except ValueError as exc:
            raise PathContainmentError(f"Path escapes vault root: {rel_path}") from exc

        if not rel_after.parts:
            raise PathContainmentError("Resolved path points to vault root.")

        for part in rel_after.parts:
            if part.lower() in BLOCKED_DIR_SEGMENTS:
                raise PathContainmentError(f"Symlink into protected directory rejected: {rel_path}")

        if not allow_missing and not resolved.exists():
            raise NoteNotFoundError(f"Note not found: {self.to_rel_posix(resolved)}")

        return resolved

    def to_rel_posix(self, abs_path: Path) -> str:
        return abs_path.relative_to(self.root).as_posix()

    def read_note(self, rel_path: str) -> NoteDocument:
        target = self.resolve_safe_path(rel_path, allow_missing=False)
        if not target.is_file():
            raise NoteNotFoundError(f"Not a file: {rel_path}")
        raw = target.read_bytes()
        stat = target.stat()
        return NoteDocument(
            path=self.to_rel_posix(target),
            content=raw.decode("utf-8", errors="replace"),
            etag=compute_etag(raw),
            mtime_ms=int(stat.st_mtime * 1000),
            size_bytes=len(raw),
        )

    def write_note(
        self,
        rel_path: str,
        content: str,
        expected_etag: str | None = None,
        create_only: bool = False,
    ) -> NoteDocument:
        self._ensure_writable()
        target = self.resolve_safe_path(rel_path, allow_missing=True)
        norm_expected = normalize_etag(expected_etag)

        exists = target.exists()
        if exists and target.is_dir():
            raise PathContainmentError(f"Cannot overwrite directory with file: {rel_path}")

        if create_only and exists:
            existing_bytes = target.read_bytes()
            raise ConcurrencyConflictError(
                f"Note already exists: {rel_path}",
                current_etag=compute_etag(existing_bytes),
                current_content=existing_bytes.decode("utf-8", errors="replace"),
            )

        if norm_expected is not None:
            if exists:
                existing_bytes = target.read_bytes()
                current_etag = compute_etag(existing_bytes)
                if current_etag != norm_expected:
                    raise ConcurrencyConflictError(
                        f"ETag mismatch on {rel_path}",
                        current_etag=current_etag,
                        current_content=existing_bytes.decode("utf-8", errors="replace"),
                    )
            elif norm_expected != "":
                raise ConcurrencyConflictError(
                    f"Expected existing ETag on missing file {rel_path}",
                    current_etag=None,
                    current_content=None,
                )

        target.parent.mkdir(parents=True, exist_ok=True)
        payload = content.encode("utf-8")
        tmp_path = target.parent / f".{target.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"

        try:
            with open(tmp_path, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())

            last_err: OSError | None = None
            for attempt in range(4):
                try:
                    os.replace(tmp_path, target)
                    last_err = None
                    break
                except PermissionError as err:
                    last_err = err
                    time.sleep(0.02 * (attempt + 1))
            if last_err is not None:
                raise last_err
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

        stat = target.stat()
        return NoteDocument(
            path=self.to_rel_posix(target),
            content=content,
            etag=compute_etag(payload),
            mtime_ms=int(stat.st_mtime * 1000),
            size_bytes=len(payload),
        )

    def save_conflict_copy(
        self,
        rel_path: str,
        incoming_content: str,
        device_tag: str = "local",
    ) -> NoteDocument:
        self._ensure_writable()
        target = self.resolve_safe_path(rel_path, allow_missing=True)
        safe_tag = re.sub(r"[^a-zA-Z0-9_-]+", "", device_tag) or "local"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        stem = target.stem
        suffix = target.suffix or ".md"
        conflict_name = f"{stem}.conflict-{safe_tag}-{stamp}{suffix}"
        conflict_rel = (
            f"{target.parent.relative_to(self.root).as_posix()}/{conflict_name}"
            if target.parent != self.root
            else conflict_name
        )
        return self.write_note(conflict_rel, incoming_content)

    def delete_note(self, rel_path: str, expected_etag: str | None = None) -> None:
        self._ensure_writable()
        target = self.resolve_safe_path(rel_path, allow_missing=False)
        norm_expected = normalize_etag(expected_etag)
        if norm_expected is not None:
            existing_bytes = target.read_bytes()
            current_etag = compute_etag(existing_bytes)
            if current_etag != norm_expected:
                raise ConcurrencyConflictError(
                    f"ETag mismatch before delete on {rel_path}",
                    current_etag=current_etag,
                    current_content=existing_bytes.decode("utf-8", errors="replace"),
                )
        target.unlink()

    def list_markdown_files(self) -> list[str]:
        results: list[str] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(
                d for d in dirnames if d.lower() not in HIDDEN_SKIP_DIRS and not d.startswith(".")
            )
            current_dir = Path(dirpath)
            for fname in sorted(filenames):
                if fname.startswith(".") or fname.endswith(".tmp"):
                    continue
                if fname.lower().endswith(".md"):
                    full = Path(os.path.realpath(str(current_dir / fname)))
                    try:
                        rel = full.relative_to(self.root).as_posix()
                    except ValueError:
                        continue
                    results.append(rel)
        return sorted(results)

    def build_tree(self) -> dict[str, Any]:
        files = self.list_markdown_files()
        root_node: dict[str, Any] = {"name": self.root.name, "path": "", "type": "folder", "children": []}
        folder_map: dict[str, dict[str, Any]] = {"": root_node}

        for rel in files:
            parts = rel.split("/")
            parent_path = ""
            for folder_part in parts[:-1]:
                curr_path = f"{parent_path}/{folder_part}" if parent_path else folder_part
                if curr_path not in folder_map:
                    node = {
                        "name": folder_part,
                        "path": curr_path,
                        "type": "folder",
                        "children": [],
                    }
                    folder_map[parent_path]["children"].append(node)
                    folder_map[curr_path] = node
                parent_path = curr_path
            folder_map[parent_path]["children"].append(
                {
                    "name": parts[-1],
                    "path": rel,
                    "type": "file",
                }
            )
        return {"tree": root_node["children"], "files": files}


class _VaultWatchdogHandler(FileSystemEventHandler):
    def __init__(self, root: Path, callback: Callable[[str, str], None]) -> None:
        super().__init__()
        self.root = root
        self.callback = callback

    def _dispatch_path(self, event_type: str, raw_path: str | bytes) -> None:
        path_str = os.fsdecode(raw_path)
        name = os.path.basename(path_str)
        if name.startswith(".") or name.endswith(".tmp") or name.endswith("~"):
            return
        try:
            real = Path(os.path.realpath(path_str))
            rel = real.relative_to(self.root)
        except ValueError:
            return
        if any(part.lower() in HIDDEN_SKIP_DIRS or part.startswith(".") for part in rel.parts):
            return
        if rel.suffix.lower() != ".md":
            return
        self.callback(event_type, rel.as_posix())

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._dispatch_path("created", event.src_path)

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._dispatch_path("modified", event.src_path)

    def on_deleted(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._dispatch_path("deleted", event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._dispatch_path("deleted", event.src_path)
            dest = getattr(event, "dest_path", None)
            if dest:
                self._dispatch_path("created", dest)


class VaultWatcher:
    """Live filesystem change monitor backed by watchdog."""

    def __init__(self, root: Path | str, on_change: Callable[[str, str], None]) -> None:
        self.root = Path(os.path.realpath(str(Path(root).expanduser())))
        self.on_change = on_change
        self._observer: Observer | None = None

    def start(self) -> None:
        if self._observer is not None:
            return
        observer = Observer()
        handler = _VaultWatchdogHandler(self.root, self.on_change)
        observer.schedule(handler, str(self.root), recursive=True)
        observer.daemon = True
        observer.start()
        self._observer = observer

    def stop(self) -> None:
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=3.0)
            self._observer = None
