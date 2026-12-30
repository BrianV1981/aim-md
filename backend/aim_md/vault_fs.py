"""Containment-guarded atomic filesystem engine + SHA-256 ETag concurrency + watchdog."""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer


BLOCKED_DIR_SEGMENTS = frozenset({".git", ".aim-md", ".obsidian", ".trash"})
HIDDEN_SKIP_DIRS = frozenset({".git", ".aim-md", ".obsidian", ".trash", "node_modules", "__pycache__"})
ALLOWED_NOTE_EXTENSIONS = frozenset({".md", ".markdown"})
ALLOWED_SYNC_ATTACHMENT_EXTENSIONS = frozenset({
    ".canvas",
    ".m4a",
    ".mp3",
    ".wav",
    ".ogg",
    ".opus",
    ".flac",
    ".aac",
    ".webm",
    ".mp4",
    ".mov",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".bmp",
    ".avif",
    ".pdf",
})
WINDOWS_RESERVED_STEMS = frozenset({
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
})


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


def atomic_write_bytes(dst_path: Path, payload: bytes) -> None:
    """Atomically writes `payload` via a sibling `.tmp` file + `os.fsync` + `os.replace`."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.parent / f".{dst_path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp_path, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())

        last_err: OSError | None = None
        for attempt in range(5):
            try:
                os.replace(tmp_path, dst_path)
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


class _ReentrantProcessFileLock:
    """Combines an in-process reentrant `threading.RLock` with an outermost-depth OS advisory file lock."""

    def __init__(self, lock_path: Path) -> None:
        self.lock_path = lock_path
        self._rlock = threading.RLock()
        self._depth = 0

    @contextmanager
    def acquire(self, timeout_sec: float = 15.0) -> Iterator[None]:
        with self._rlock:
            self._depth += 1
            fh = None
            locked_os = False
            try:
                if self._depth == 1:
                    self.lock_path.parent.mkdir(parents=True, exist_ok=True)
                    fh = open(self.lock_path, "a+b")
                    fh.seek(0, os.SEEK_END)
                    if fh.tell() == 0:
                        fh.write(b"0")
                        fh.flush()
                    fh.seek(0)
                    deadline = time.monotonic() + timeout_sec
                    if os.name == "nt":
                        import msvcrt

                        while True:
                            try:
                                fh.seek(0)
                                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                                locked_os = True
                                break
                            except OSError:
                                if time.monotonic() >= deadline:
                                    raise TimeoutError(f"Timed out acquiring file lock: {self.lock_path}")
                                time.sleep(0.01)
                    else:
                        import fcntl

                        while True:
                            try:
                                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                                locked_os = True
                                break
                            except BlockingIOError:
                                if time.monotonic() >= deadline:
                                    raise TimeoutError(f"Timed out acquiring file lock: {self.lock_path}")
                                time.sleep(0.01)
                yield
            finally:
                try:
                    if locked_os and fh is not None:
                        try:
                            if os.name == "nt":
                                import msvcrt

                                fh.seek(0)
                                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                            else:
                                import fcntl

                                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                        except OSError:
                            pass
                    if fh is not None:
                        try:
                            fh.close()
                        except OSError:
                            pass
                finally:
                    self._depth -= 1


_LOCK_TABLE_GUARD = threading.Lock()
_LOCK_TABLE: dict[str, _ReentrantProcessFileLock] = {}


@contextmanager
def cross_process_lock(lock_file: Path, timeout_sec: float = 15.0) -> Iterator[None]:
    key = os.path.normcase(str(Path(os.path.realpath(str(lock_file)))))
    with _LOCK_TABLE_GUARD:
        lock_obj = _LOCK_TABLE.get(key)
        if lock_obj is None:
            lock_obj = _ReentrantProcessFileLock(Path(lock_file))
            _LOCK_TABLE[key] = lock_obj
    with lock_obj.acquire(timeout_sec=timeout_sec):
        yield


def _external_cache_dir_for_vault(canonical_root: Path) -> Path:
    base_env = os.environ.get("AIM_MD_CACHE_DIR", "").strip()
    cache_base = Path(base_env).expanduser() if base_env else (Path.home() / ".aim" / "cache" / "aim-md")
    digest = hashlib.sha256(os.path.normcase(str(canonical_root)).encode("utf-8")).hexdigest()[:20]
    target = cache_base / digest
    target.mkdir(parents=True, exist_ok=True)
    return target


def resolve_vault_meta_dir(vault_root: Path | str, read_only: bool = False) -> Path:
    """Resolves `<vault>/.aim-md` for writable vaults, relocating to `~/.aim/cache/aim-md/<hash>` when read-only or unwritable."""
    canonical = Path(os.path.realpath(str(Path(vault_root).expanduser())))
    if read_only:
        return _external_cache_dir_for_vault(canonical)

    in_vault = canonical / ".aim-md"
    probe = in_vault / f".write_probe_{os.getpid()}_{uuid.uuid4().hex[:6]}.tmp"
    try:
        in_vault.mkdir(parents=True, exist_ok=True)
        probe.write_bytes(b"")
        probe.unlink()
        return in_vault
    except OSError:
        if probe.exists():
            try:
                probe.unlink()
            except OSError:
                pass
        return _external_cache_dir_for_vault(canonical)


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
        self.meta_dir = resolve_vault_meta_dir(self.root, read_only=read_only)
        self._lock_file = self.meta_dir / ".vault_write.lock"
        self._recent_guard = threading.Lock()
        self._recent_writes: dict[str, tuple[str, float]] = {}

    def _ensure_writable(self) -> None:
        if self.read_only:
            raise ReadOnlyVaultError(f"Vault at {self.root} is mounted read-only.")

    @contextmanager
    def write_lock(self) -> Iterator[None]:
        with cross_process_lock(self._lock_file):
            yield

    def is_recent_self_write(self, rel_posix: str) -> bool:
        now = time.monotonic()
        with self._recent_guard:
            expired = [k for k, (_, exp) in self._recent_writes.items() if exp < now]
            for k in expired:
                self._recent_writes.pop(k, None)
            entry = self._recent_writes.get(rel_posix)
            if entry is None:
                return False
            expected_etag, _ = entry
        try:
            target = self.resolve_safe_path(rel_posix, allow_missing=False)
            current_etag = compute_etag(target.read_bytes())
            return current_etag == expected_etag
        except Exception:
            return False

    def _record_self_write(self, rel_posix: str, etag: str) -> None:
        with self._recent_guard:
            self._recent_writes[rel_posix] = (etag, time.monotonic() + 2.0)

    def resolve_safe_path(self, rel_path: str, allow_missing: bool = False) -> Path:
        if not isinstance(rel_path, str):
            raise PathContainmentError("Path must be a string.")
        cleaned = rel_path.strip()
        if not cleaned or "\x00" in cleaned:
            raise PathContainmentError("Empty or null-byte path rejected.")
        if cleaned.startswith(("/", "\\")) or ":" in cleaned:
            raise PathContainmentError(f"Absolute path, drive prefix, or NTFS ADS colon rejected: {rel_path}")

        normalized = cleaned.replace("\\", "/")
        split_segments = [s for s in normalized.split("/") if s != ""]
        raw_parts: list[str] = []
        for raw_seg in split_segments:
            if raw_seg == ".":
                continue
            if raw_seg == "..":
                raise PathContainmentError(f"Parent traversal rejected: {rel_path}")
            if raw_seg.endswith(".") or raw_seg.endswith(" "):
                raise PathContainmentError(f"Trailing dot or space in path segment rejected: {rel_path}")
            if raw_seg.lower() in BLOCKED_DIR_SEGMENTS:
                raise PathContainmentError(f"Protected internal directory rejected: {rel_path}")
            stem_candidate = raw_seg.split(".", 1)[0].strip().lower()
            if stem_candidate in WINDOWS_RESERVED_STEMS:
                raise PathContainmentError(f"Reserved OS device name rejected: {rel_path}")
            raw_parts.append(raw_seg)

        if not raw_parts:
            raise PathContainmentError("Vault root cannot be addressed as a file.")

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
            stem_after = part.split(".", 1)[0].strip().lower()
            if stem_after in WINDOWS_RESERVED_STEMS:
                raise PathContainmentError(f"Resolved reserved OS device name rejected: {rel_path}")

        if not allow_missing and not resolved.exists():
            raise NoteNotFoundError(f"Note not found: {self.to_rel_posix(resolved)}")

        return resolved

    @staticmethod
    def _ensure_markdown_note_extension(rel_path: str, resolved: Path) -> None:
        if resolved.suffix.lower() not in ALLOWED_NOTE_EXTENSIONS:
            raise PathContainmentError(f"Note operations require a .md or .markdown extension: {rel_path}")

    def to_rel_posix(self, abs_path: Path) -> str:
        return abs_path.relative_to(self.root).as_posix()

    def read_note(self, rel_path: str) -> NoteDocument:
        target = self.resolve_safe_path(rel_path, allow_missing=False)
        self._ensure_markdown_note_extension(rel_path, target)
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
        self._ensure_markdown_note_extension(rel_path, target)
        norm_expected = normalize_etag(expected_etag)

        with self.write_lock():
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

            payload = content.encode("utf-8")
            atomic_write_bytes(target, payload)
            stat = target.stat()
            rel_posix = self.to_rel_posix(target)
            new_etag = compute_etag(payload)
            self._record_self_write(rel_posix, new_etag)

        return NoteDocument(
            path=rel_posix,
            content=content,
            etag=new_etag,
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
        self._ensure_markdown_note_extension(rel_path, target)
        safe_tag = re.sub(r"[^a-zA-Z0-9_-]+", "", device_tag) or "local"
        stem = target.stem
        suffix = target.suffix or ".md"
        parent_rel = target.parent.relative_to(self.root).as_posix() if target.parent != self.root else ""

        for _ in range(8):
            now_utc = datetime.now(timezone.utc)
            ms = now_utc.microsecond // 1000
            stamp = f"{now_utc.strftime('%Y%m%dT%H%M%S')}{ms:03d}Z-{uuid.uuid4().hex[:6]}"
            conflict_name = f"{stem}.conflict-{safe_tag}-{stamp}{suffix}"
            conflict_rel = f"{parent_rel}/{conflict_name}" if parent_rel else conflict_name
            try:
                return self.write_note(conflict_rel, incoming_content, create_only=True)
            except ConcurrencyConflictError:
                continue
        raise RuntimeError(f"Unable to allocate unique conflict copy path for {rel_path}")

    def delete_note(self, rel_path: str, expected_etag: str | None = None) -> str:
        self._ensure_writable()
        with self.write_lock():
            target = self.resolve_safe_path(rel_path, allow_missing=False)
            self._ensure_markdown_note_extension(rel_path, target)
            if not target.is_file():
                raise NoteNotFoundError(f"Not a file: {rel_path}")
            canonical_rel = self.to_rel_posix(target)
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
            return canonical_rel

    @staticmethod
    def _ensure_sync_attachment_allowed(rel_path: str, resolved: Path, root: Path) -> None:
        rel_parts = resolved.relative_to(root).parts
        for part in rel_parts[:-1]:
            if part.lower() in BLOCKED_DIR_SEGMENTS:
                raise PathContainmentError(f"Protected internal directory rejected: {rel_path}")
            if part.startswith(".") and part.lower() != ".props":
                raise PathContainmentError(f"Hidden dot-directory rejected for sync attachment: {rel_path}")
        fname = rel_parts[-1]
        if fname.startswith("."):
            raise PathContainmentError(f"Hidden dotfile rejected for sync attachment: {rel_path}")
        ext = resolved.suffix.lower()
        in_props_dir = any(p.lower() == ".props" for p in rel_parts[:-1])
        if ext in ALLOWED_SYNC_ATTACHMENT_EXTENSIONS:
            return
        if ext == ".json" and in_props_dir:
            return
        raise PathContainmentError(f"Unsupported or unsafe sync attachment extension ({ext}): {rel_path}")

    def list_syncable_attachments(self) -> list[str]:
        seen: set[str] = set()
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d.lower() not in HIDDEN_SKIP_DIRS and (not d.startswith(".") or d.lower() == ".props")
            )
            current_dir = Path(dirpath)
            for fname in sorted(filenames):
                if fname.startswith(".") or fname.endswith(".tmp") or fname.endswith("~"):
                    continue
                full = Path(os.path.realpath(str(current_dir / fname)))
                try:
                    rel_obj = full.relative_to(self.root)
                except ValueError:
                    continue
                if any(seg.lower() in BLOCKED_DIR_SEGMENTS for seg in rel_obj.parts):
                    continue
                ext = full.suffix.lower()
                in_props = any(seg.lower() == ".props" for seg in rel_obj.parts[:-1])
                if ext in ALLOWED_SYNC_ATTACHMENT_EXTENSIONS or (ext == ".json" and in_props):
                    seen.add(rel_obj.as_posix())
        return sorted(seen)

    def read_attachment_bytes(self, rel_path: str) -> bytes:
        target = self.resolve_safe_path(rel_path, allow_missing=False)
        self._ensure_sync_attachment_allowed(rel_path, target, self.root)
        if not target.is_file():
            raise NoteNotFoundError(f"Attachment not found: {rel_path}")
        return target.read_bytes()

    def write_attachment_bytes(self, rel_path: str, data: bytes) -> str:
        self._ensure_writable()
        target = self.resolve_safe_path(rel_path, allow_missing=True)
        self._ensure_sync_attachment_allowed(rel_path, target, self.root)
        with self.write_lock():
            if target.exists() and target.is_dir():
                raise PathContainmentError(f"Cannot overwrite directory with attachment: {rel_path}")
            atomic_write_bytes(target, data)
            return self.to_rel_posix(target)

    def save_attachment_conflict_copy(self, rel_path: str, data: bytes, device_tag: str = "local") -> str:
        self._ensure_writable()
        target = self.resolve_safe_path(rel_path, allow_missing=True)
        self._ensure_sync_attachment_allowed(rel_path, target, self.root)
        safe_tag = re.sub(r"[^a-zA-Z0-9_-]+", "", device_tag) or "local"
        stem = target.stem
        suffix = target.suffix
        parent_rel = target.parent.relative_to(self.root).as_posix() if target.parent != self.root else ""
        with self.write_lock():
            for _ in range(8):
                now_utc = datetime.now(timezone.utc)
                ms = now_utc.microsecond // 1000
                stamp = f"{now_utc.strftime('%Y%m%dT%H%M%S')}{ms:03d}Z-{uuid.uuid4().hex[:6]}"
                conflict_name = f"{stem}.conflict-{safe_tag}-{stamp}{suffix}"
                conflict_rel = f"{parent_rel}/{conflict_name}" if parent_rel else conflict_name
                conflict_target = self.resolve_safe_path(conflict_rel, allow_missing=True)
                if not conflict_target.exists():
                    atomic_write_bytes(conflict_target, data)
                    return self.to_rel_posix(conflict_target)
        raise RuntimeError(f"Unable to allocate unique attachment conflict copy path for {rel_path}")

    def delete_attachment(self, rel_path: str, expected_sha256: str | None = None) -> str:
        self._ensure_writable()
        with self.write_lock():
            target = self.resolve_safe_path(rel_path, allow_missing=False)
            self._ensure_sync_attachment_allowed(rel_path, target, self.root)
            if not target.is_file():
                raise NoteNotFoundError(f"Attachment not found: {rel_path}")
            canonical_rel = self.to_rel_posix(target)
            norm_expected = normalize_etag(expected_sha256)
            if norm_expected is not None:
                existing_bytes = target.read_bytes()
                current_etag = compute_etag(existing_bytes)
                if current_etag != norm_expected:
                    raise ConcurrencyConflictError(
                        f"ETag mismatch before attachment delete on {rel_path}",
                        current_etag=current_etag,
                        current_content=None,
                    )
            target.unlink()
            return canonical_rel

    def list_markdown_files(self) -> list[str]:
        seen: set[str] = set()
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(
                d for d in dirnames if d.lower() not in HIDDEN_SKIP_DIRS and not d.startswith(".")
            )
            current_dir = Path(dirpath)
            for fname in sorted(filenames):
                if fname.startswith(".") or fname.endswith(".tmp"):
                    continue
                if Path(fname).suffix.lower() in ALLOWED_NOTE_EXTENSIONS:
                    full = Path(os.path.realpath(str(current_dir / fname)))
                    try:
                        rel = full.relative_to(self.root).as_posix()
                    except ValueError:
                        continue
                    if any(seg.lower() in BLOCKED_DIR_SEGMENTS for seg in Path(rel).parts):
                        continue
                    seen.add(rel)
        return sorted(seen)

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

    def _is_hidden_rel(self, raw_path: str | bytes) -> bool:
        path_str = os.fsdecode(raw_path)
        try:
            rel = Path(os.path.abspath(path_str)).relative_to(self.root)
        except ValueError:
            return True
        return any(part.lower() in HIDDEN_SKIP_DIRS or part.startswith(".") for part in rel.parts)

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
        if rel.suffix.lower() not in ALLOWED_NOTE_EXTENSIONS:
            return
        self.callback(event_type, rel.as_posix())

    def on_created(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            if not self._is_hidden_rel(event.src_path):
                self.callback("dir_changed", "")
            return
        self._dispatch_path("created", event.src_path)

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._dispatch_path("modified", event.src_path)

    def on_deleted(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            if not self._is_hidden_rel(event.src_path):
                self.callback("dir_changed", "")
            return
        self._dispatch_path("deleted", event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        dest = getattr(event, "dest_path", None)
        if event.is_directory:
            if not self._is_hidden_rel(event.src_path) or (dest and not self._is_hidden_rel(dest)):
                self.callback("dir_changed", "")
            return
        self._dispatch_path("deleted", event.src_path)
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
