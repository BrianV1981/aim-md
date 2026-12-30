"""TDD test suite for containment-guarded atomic VaultFS & watchdog events."""

from __future__ import annotations

import os
import time
from pathlib import Path
import pytest

from aim_md.vault_fs import (
    ConcurrencyConflictError,
    NoteNotFoundError,
    PathContainmentError,
    ReadOnlyVaultError,
    VaultFS,
    VaultWatcher,
)


def test_strict_path_containment_blocks_traversal_and_internal_dirs(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    outside = tmp_path / "secret.md"
    outside.write_text("TOP SECRET", encoding="utf-8")

    fs = VaultFS(vault)

    for bad_path in [
        "../secret.md",
        "..\\secret.md",
        "sub/../../secret.md",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
        ".git/config",
        ".GIT/HEAD",
        ".aim-md/index.db",
        "nested/.aim-md/cache.md",
    ]:
        with pytest.raises(PathContainmentError):
            fs.resolve_safe_path(bad_path, allow_missing=True)


def test_symlink_escaping_vault_root_is_blocked(tmp_path: Path) -> None:
    import subprocess

    vault = tmp_path / "vault"
    vault.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    (outside_dir / "leak.md").write_text("leaked", encoding="utf-8")

    escape_link = vault / "escape"
    created_link = False
    try:
        os.symlink(outside_dir, escape_link, target_is_directory=True)
        created_link = True
    except (OSError, NotImplementedError):
        if os.name == "nt":
            res = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(escape_link), str(outside_dir)],
                capture_output=True,
                text=True,
            )
            created_link = res.returncode == 0
    if not created_link:
        pytest.skip("Unable to create symlink or NTFS junction on host")

    fs = VaultFS(vault)
    with pytest.raises(PathContainmentError):
        fs.read_note("escape/leak.md")


def test_atomic_write_read_and_etag_optimistic_concurrency(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    fs = VaultFS(vault)

    created = fs.write_note("Projects/Alpha.md", "# Alpha\nInitial body\n")
    assert created.path == "Projects/Alpha.md"
    assert len(created.etag) == 64

    loaded = fs.read_note("Projects/Alpha.md")
    assert loaded.content == "# Alpha\nInitial body\n"
    assert loaded.etag == created.etag

    # Valid ETag update succeeds
    updated = fs.write_note(
        "Projects/Alpha.md",
        "# Alpha\nUpdated body\n",
        expected_etag=loaded.etag,
    )
    assert updated.etag != loaded.etag

    # Stale ETag update raises 409 ConcurrencyConflictError without overwriting bytes!
    with pytest.raises(ConcurrencyConflictError) as exc_info:
        fs.write_note(
            "Projects/Alpha.md",
            "# Alpha\nConflicting stale edit\n",
            expected_etag=loaded.etag,
        )
    assert exc_info.value.current_etag == updated.etag
    assert exc_info.value.current_content == "# Alpha\nUpdated body\n"
    assert fs.read_note("Projects/Alpha.md").content == "# Alpha\nUpdated body\n"

    # Conflict-copy helper preserves concurrent edits safely
    conflict_doc = fs.save_conflict_copy(
        "Projects/Alpha.md",
        "# Alpha\nConflicting stale edit\n",
        device_tag="laptop",
    )
    assert conflict_doc.path.startswith("Projects/Alpha.conflict-laptop-")
    assert conflict_doc.path.endswith(".md")
    assert fs.read_note(conflict_doc.path).content == "# Alpha\nConflicting stale edit\n"


def test_read_only_vault_rejects_mutations(tmp_path: Path) -> None:
    vault = tmp_path / "ro_vault"
    vault.mkdir()
    (vault / "Existing.md").write_text("# Read Only\n", encoding="utf-8")

    fs = VaultFS(vault, read_only=True)
    doc = fs.read_note("Existing.md")
    assert "Read Only" in doc.content

    with pytest.raises(ReadOnlyVaultError):
        fs.write_note("Existing.md", "# Mutated\n")

    with pytest.raises(ReadOnlyVaultError):
        fs.delete_note("Existing.md")


def test_list_tree_excludes_hidden_internals_and_missing_raises(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / ".aim-md").mkdir()
    (vault / ".aim-md" / "index.db").write_text("binary", encoding="utf-8")
    (vault / ".git").mkdir()
    (vault / ".git" / "HEAD").write_text("ref: refs/heads/main", encoding="utf-8")
    (vault / "Daily Notes").mkdir()
    (vault / "Daily Notes" / "2026-12-28.md").write_text("# Today", encoding="utf-8")
    (vault / "Home.md").write_text("# Home", encoding="utf-8")

    fs = VaultFS(vault)
    flat = fs.list_markdown_files()
    assert sorted(flat) == ["Daily Notes/2026-12-28.md", "Home.md"]

    with pytest.raises(NoteNotFoundError):
        fs.read_note("Missing.md")


def test_watchdog_emits_change_events_ignoring_internal_and_tmp(tmp_path: Path) -> None:
    vault = tmp_path / "watched_vault"
    vault.mkdir()
    (vault / ".aim-md").mkdir()

    events: list[tuple[str, str]] = []
    watcher = VaultWatcher(vault, on_change=lambda ev_type, rel: events.append((ev_type, rel)))
    watcher.start()
    try:
        fs = VaultFS(vault)
        fs.write_note("LiveNote.md", "# Live\n")
        (vault / ".aim-md" / "ignored.db").write_text("ignore", encoding="utf-8")

        deadline = time.monotonic() + 3.5
        while time.monotonic() < deadline:
            if any(rel == "LiveNote.md" for _, rel in events):
                break
            time.sleep(0.05)

        observed_paths = [rel for _, rel in events]
        assert "LiveNote.md" in observed_paths
        assert not any(".aim-md" in rel or rel.endswith(".tmp") for rel in observed_paths)
    finally:
        watcher.stop()
