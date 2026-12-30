"""Cross-platform host directory navigator for local vault mounting & static site export.

Security boundaries:
1. Only invoked behind daemon Bearer authentication AND `_require_dynamic_vault_mutation_allowed()`
   (loopback-only unless `AIM_MD_ALLOW_DYNAMIC_VAULTS=1`, and blocked in `--read-only` daemon mode).
2. Exposes directory names and lightweight vault-hint flags ONLY — never reads or returns file contents.
3. `create_host_subdirectory` enforces single-segment safe directory names (blocking `..`, `/`, `\\`,
   `:`, null bytes, trailing dots/spaces, and Windows reserved device names).
"""

from __future__ import annotations

import os
from pathlib import Path
import string
from typing import Any

from aim_md.vault_fs import WINDOWS_RESERVED_STEMS


SYSTEM_SKIP_DIR_NAMES = frozenset({
    "$recycle.bin",
    "system volume information",
    "$winreagent",
    "recovery",
})
MAX_LISTED_SUBDIRS = 500
MAX_VAULT_PEEK_ENTRIES = 140


def _list_windows_drives() -> list[str]:
    drives: list[str] = []
    if os.name != "nt":
        return drives
    try:
        import ctypes

        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for idx, letter in enumerate(string.ascii_uppercase):
            if bitmask & (1 << idx):
                root = f"{letter}:\\"
                if os.path.isdir(root):
                    drives.append(root)
        if drives:
            return drives
    except Exception:
        pass

    for letter in string.ascii_uppercase:
        root = f"{letter}:\\"
        if os.path.isdir(root):
            drives.append(root)
    return drives


def discover_quick_roots() -> list[dict[str, str]]:
    """Returns cross-OS quick-jump directory roots (`Home`, `Documents`, `Desktop`, Drives / `/`)."""
    roots: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(label: str, kind: str, candidate: Path) -> None:
        try:
            if not candidate.exists() or not candidate.is_dir():
                return
            resolved = str(Path(os.path.realpath(str(candidate))))
        except OSError:
            return
        norm = os.path.normcase(resolved)
        if norm in seen:
            return
        seen.add(norm)
        roots.append({"label": label, "kind": kind, "path": resolved})

    home = Path.home()
    _add("Home", "home", home)
    _add("Documents", "documents", home / "Documents")
    _add("Desktop", "desktop", home / "Desktop")

    if os.name == "nt":
        for drv in _list_windows_drives():
            _add(drv.rstrip("\\"), "drive", Path(drv))
    else:
        _add("/", "root", Path("/"))
        _add("/mnt", "mount", Path("/mnt"))
        _add("/Volumes", "mount", Path("/Volumes"))

    return roots


def _inspect_vault_hint(dir_path: Path) -> dict[str, Any]:
    """Fast O(1) bounded top-level check identifying existing Obsidian or Markdown vaults."""
    has_obsidian = False
    has_aim_md = False
    has_daily_notes = False
    md_count = 0

    try:
        with os.scandir(dir_path) as it:
            for idx, entry in enumerate(it):
                if idx >= MAX_VAULT_PEEK_ENTRIES:
                    break
                name_low = entry.name.lower()
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if name_low == ".obsidian":
                            has_obsidian = True
                        elif name_low == ".aim-md":
                            has_aim_md = True
                        elif name_low == "daily notes":
                            has_daily_notes = True
                    elif entry.is_file(follow_symlinks=False):
                        if name_low.endswith((".md", ".markdown", ".canvas")):
                            md_count += 1
                except OSError:
                    continue
    except OSError:
        pass

    return {
        "has_obsidian": has_obsidian,
        "has_aim_md": has_aim_md,
        "has_daily_notes": has_daily_notes,
        "md_count": md_count,
        "is_vault_candidate": bool(has_obsidian or has_aim_md or has_daily_notes or md_count > 0),
    }


def build_breadcrumbs(target: Path) -> list[dict[str, str]]:
    parts = target.parts
    if not parts:
        return [{"label": str(target), "path": str(target)}]

    crumbs: list[dict[str, str]] = []
    acc = Path(parts[0])
    first_label = parts[0].rstrip("\\/") or "/"
    crumbs.append({"label": first_label, "path": str(acc)})
    for seg in parts[1:]:
        acc = acc / seg
        crumbs.append({"label": seg, "path": str(acc)})
    return crumbs


def browse_host_directory(
    raw_path: str | None = None,
    show_hidden: bool = False,
) -> dict[str, Any]:
    """Lists subdirectories and vault-detection hints for a host directory."""
    if raw_path is not None and "\x00" in raw_path:
        raise ValueError("Invalid null byte in path.")

    cleaned = (raw_path or "").strip()
    if not cleaned:
        candidate = Path.home()
    else:
        # Handle bare Windows drive letters like `C:` -> `C:\` so Path resolves drive root instead of CWD
        if os.name == "nt" and len(cleaned) == 2 and cleaned[1] == ":" and cleaned[0].isalpha():
            cleaned = f"{cleaned}\\"
        candidate = Path(cleaned).expanduser()

    if not candidate.exists():
        raise FileNotFoundError(f"Directory does not exist: {cleaned or str(candidate)}")
    if not candidate.is_dir():
        raise ValueError(f"Path is not a directory: {cleaned}")

    resolved = Path(os.path.realpath(str(candidate)))
    parent_path: str | None = None
    if resolved.parent != resolved:
        parent_path = str(resolved.parent)

    directories: list[dict[str, Any]] = []
    permission_denied = False
    truncated = False

    try:
        raw_dirs: list[tuple[str, Path]] = []
        with os.scandir(resolved) as it:
            for entry in it:
                name = entry.name
                name_low = name.lower()
                if name_low in SYSTEM_SKIP_DIR_NAMES:
                    continue
                if not show_hidden and name.startswith("."):
                    continue
                try:
                    if not entry.is_dir(follow_symlinks=True):
                        continue
                except OSError:
                    continue
                raw_dirs.append((name, Path(entry.path)))

        raw_dirs.sort(key=lambda pair: pair[0].lower())
        if len(raw_dirs) > MAX_LISTED_SUBDIRS:
            raw_dirs = raw_dirs[:MAX_LISTED_SUBDIRS]
            truncated = True

        for name, sub_path in raw_dirs:
            hint = _inspect_vault_hint(sub_path)
            directories.append(
                {
                    "name": name,
                    "path": str(sub_path),
                    **hint,
                }
            )
    except PermissionError:
        permission_denied = True

    current_name = resolved.name or resolved.drive or "/"
    return {
        "current_path": str(resolved),
        "current_name": current_name,
        "parent_path": parent_path,
        "breadcrumbs": build_breadcrumbs(resolved),
        "quick_roots": discover_quick_roots(),
        "current_hint": _inspect_vault_hint(resolved),
        "directories": directories,
        "permission_denied": permission_denied,
        "truncated": truncated,
    }


def create_host_subdirectory(parent_path: str, folder_name: str) -> dict[str, str]:
    """Creates a single safe child directory inside `parent_path`."""
    if "\x00" in (parent_path or "") or "\x00" in (folder_name or ""):
        raise ValueError("Invalid null byte in folder path.")

    raw_parent = (parent_path or "").strip()
    if not raw_parent:
        raise ValueError("Parent directory path is required.")
    if os.name == "nt" and len(raw_parent) == 2 and raw_parent[1] == ":" and raw_parent[0].isalpha():
        raw_parent = f"{raw_parent}\\"

    parent = Path(os.path.realpath(str(Path(raw_parent).expanduser())))
    if not parent.exists() or not parent.is_dir():
        raise FileNotFoundError(f"Parent directory does not exist: {parent_path}")

    clean_name = (folder_name or "").strip()
    if not clean_name or clean_name in (".", ".."):
        raise ValueError("A valid folder name is required.")
    if any(ch in clean_name for ch in ("/", "\\", ":", "*", "?", '"', "<", ">", "|")):
        raise ValueError("Folder name must be a single folder without slashes or special OS characters.")
    if clean_name.endswith(".") or clean_name.endswith(" "):
        raise ValueError("Folder name cannot end with a dot or space.")
    stem = clean_name.split(".", 1)[0].strip().lower()
    if stem in WINDOWS_RESERVED_STEMS:
        raise ValueError(f"Reserved OS device name rejected: {folder_name!r}")

    target = parent / clean_name
    if target.exists():
        raise FileExistsError(f"Folder already exists: {target}")
    target.mkdir(parents=False, exist_ok=False)
    resolved_target = Path(os.path.realpath(str(target)))
    return {
        "name": clean_name,
        "path": str(resolved_target),
    }
