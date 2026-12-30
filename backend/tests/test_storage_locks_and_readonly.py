"""Regression test suite for Issue #7: VaultFS .md/.obsidian/ADS guards, 16-thread contention locks, read-only cache relocation & Registry/MCP/Watchdog consistency."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
import stat
import time
from pathlib import Path
import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from aim_md.cli import cli
from aim_md.main import create_app
from aim_md.mcp_server import build_mcp_server
from aim_md.vault_fs import ConcurrencyConflictError, PathContainmentError, ReadOnlyVaultError, VaultFS
from aim_md.vault_registry import VaultRegistry


def test_vault_fs_blocks_obsidian_plugins_non_md_extensions_ads_and_reserved_stems(tmp_path: Path) -> None:
    vault = tmp_path / "hardened_vault"
    vault.mkdir()
    fs = VaultFS(vault)

    for bad_note in (
        ".obsidian/plugins/evil/main.js",
        ".obsidian/workspace.json",
        ".trash/Deleted.md",
        "script.js",
        "payload.exe",
        "raw.txt",
        "Note.md:hidden_ads",
        "CON.md",
        "Notes/NUL.md",
        "COM1.md",
        ".git./config.md",
        "Folder /Note.md",
    ):
        with pytest.raises(PathContainmentError):
            fs.write_note(bad_note, "# Blocked\n")

    # Valid .md and .markdown notes succeed
    d1 = fs.write_note("Valid.md", "# Valid\n")
    d2 = fs.write_note("Alt.markdown", "# Markdown\n")
    assert d1.path == "Valid.md"
    assert d2.path == "Alt.markdown"


def test_16_thread_contention_zero_lost_updates_and_unique_conflict_copies(tmp_path: Path) -> None:
    vault = tmp_path / "concurrent_vault"
    vault.mkdir()
    fs = VaultFS(vault)
    seed = fs.write_note("Shared.md", "line-0\n")

    # 1. 16 threads racing with the SAME initial ETag: exactly 1 succeeds, 15 raise ConcurrencyConflictError
    def _race_stale(idx: int) -> str:
        try:
            fs.write_note("Shared.md", f"winner-{idx}\n", expected_etag=seed.etag)
            return "won"
        except ConcurrencyConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=16) as pool:
        outcomes = list(pool.map(_race_stale, range(16)))
    assert outcomes.count("won") == 1
    assert outcomes.count("conflict") == 15

    # 2. 16 threads racing `save_conflict_copy` simultaneously: all 16 create distinct files with zero overwrites
    def _save_copy(idx: int) -> str:
        doc = fs.save_conflict_copy("Shared.md", f"conflict-payload-{idx}\n", device_tag="peer")
        return doc.path

    with ThreadPoolExecutor(max_workers=16) as pool:
        copy_paths = list(pool.map(_save_copy, range(16)))

    assert len(set(copy_paths)) == 16
    recovered_bodies = {fs.read_note(p).content.strip() for p in copy_paths}
    assert recovered_bodies == {f"conflict-payload-{i}" for i in range(16)}

    # 3. 16 serialized lock-guarded read-modify-write appends lose ZERO lines
    fs.write_note("Ledger.md", "")

    def _locked_append(idx: int) -> None:
        with fs.write_lock():
            cur = fs.read_note("Ledger.md")
            fs.write_note("Ledger.md", f"{cur.content}entry-{idx}\n", expected_etag=cur.etag)

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(_locked_append, range(16)))

    final_lines = set(fs.read_note("Ledger.md").content.splitlines())
    assert final_lines == {f"entry-{i}" for i in range(16)}


def test_read_only_cache_relocation_publish_yaml_preservation_and_mcp_global_readonly(
    tmp_path: Path, monkeypatch
) -> None:
    cache_dir = tmp_path / "external_cache"
    cfg_path = tmp_path / "aim-md.yaml"
    monkeypatch.setenv("AIM_MD_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("AIM_MD_CONFIG", str(cfg_path))

    writable_vault = tmp_path / "my_writable_vault"
    ro_vault = tmp_path / "strict_ro_vault"
    writable_vault.mkdir()
    ro_vault.mkdir()
    (writable_vault / "Alpha.md").write_text("---\ntags: [work]\n---\n# Alpha\n- [ ] Task A\n", encoding="utf-8")
    (ro_vault / "ReadOnlyDoc.md").write_text("# Immutable\nSovereign read-only content.\n", encoding="utf-8")

    # Register writable_vault in aim-md.yaml
    reg = VaultRegistry(config_path=cfg_path)
    va = reg.register_vault(name="Writable Vault", path=writable_vault, read_only=False, activate=True)
    assert va.read_only is False

    # 1. Running `aim-md publish --vault <writable_vault>` MUST NOT flip `read_only` to True in aim-md.yaml!
    runner = CliRunner()
    out_site = tmp_path / "exported_site"
    res_pub = runner.invoke(
        cli,
        ["publish", str(out_site), "--vault", str(writable_vault), "--json"],
        env={"AIM_MD_CONFIG": str(cfg_path), "AIM_MD_CACHE_DIR": str(cache_dir)},
    )
    assert res_pub.exit_code == 0, res_pub.output
    assert VaultRegistry(config_path=cfg_path).get_vault(va.id).read_only is False

    # 2. Mounting `ro_vault` in read-only mode writes ZERO `.aim-md` files inside `ro_vault` (even under OS chmod 0555)
    try:
        os.chmod(ro_vault, stat.S_IRUSR | stat.S_IXUSR)
        _, mcp_ro = build_mcp_server(
            config_path=cfg_path,
            default_vault_path=ro_vault,
            default_vault_read_only=True,
        )
        hits = mcp_ro.vault_search("Immutable", semantic=False)
        assert hits["results"][0]["path"] == "ReadOnlyDoc.md"
        assert not (ro_vault / ".aim-md").exists()

        # Multi-vault bypass attempt: trying to write to `va.id` (writable in aim-md.yaml!) via `--read-only` MCP MUST fail!
        with pytest.raises(ReadOnlyVaultError):
            mcp_ro.vault_write("Pwned.md", "# Nope\n", vault_id=va.id)
        with pytest.raises(ReadOnlyVaultError):
            mcp_ro.vault_daily_append("Nope", vault_id=va.id)
    finally:
        os.chmod(ro_vault, stat.S_IRWXU)

    # 3. `aim-md-mcp --read-only` WITHOUT `--vault` also enforces read-only on active vault in aim-md.yaml!
    _, mcp_global_ro = build_mcp_server(config_path=cfg_path, default_vault_path=None, default_vault_read_only=True)
    with pytest.raises(ReadOnlyVaultError):
        mcp_global_ro.vault_write("Blocked.md", "# Nope\n")

    # 4. Invalid status in `vault_query_tasks` raises ValueError
    with pytest.raises(ValueError, match="Invalid task status"):
        mcp_global_ro.vault_query_tasks(status="bogus")  # type: ignore[arg-type]


def test_delete_if_match_canonical_case_registry_autoreload_and_watchdog_folder_rename(tmp_path: Path) -> None:
    cfg_path = tmp_path / "aim-md.yaml"
    vault = tmp_path / "live_vault"
    (vault / "Projects").mkdir(parents=True)
    (vault / "Projects" / "Spec.md").write_text("# Spec\nInitial content.\n", encoding="utf-8")
    (vault / "FolderMove").mkdir()
    (vault / "FolderMove" / "MovedNote.md").write_text("# Moving Soon\nUniqueFolderMoveToken\n", encoding="utf-8")

    app = create_app(config_path=cfg_path, default_vault_path=vault, api_token="tok-issue7-test-123456")
    auth = {"Authorization": "Bearer tok-issue7-test-123456"}

    with TestClient(app, headers=auth) as client:
        vid = client.get("/api/health").json()["active_vault_id"]
        note = client.get(f"/api/vaults/{vid}/notes", params={"path": "Projects/Spec.md"}).json()

        # Stale `If-Match` header on DELETE returns 409 Conflict without deleting file!
        bad_del = client.delete(
            f"/api/vaults/{vid}/notes",
            params={"path": "Projects/Spec.md"},
            headers={"If-Match": f'"{"0" * 64}"'},
        )
        assert bad_del.status_code == 409
        assert (vault / "Projects" / "Spec.md").is_file()

        # Valid `If-Match` (even with non-canonical `./Projects/Spec.md`) deletes file AND removes SQLite FTS row!
        ok_del = client.delete(
            f"/api/vaults/{vid}/notes",
            params={"path": "./Projects/Spec.md"},
            headers={"If-Match": f'"{note["etag"]}"'},
        )
        assert ok_del.status_code == 200
        assert ok_del.json()["deleted"] == "Projects/Spec.md"
        search_after_del = client.get(f"/api/vaults/{vid}/search", params={"q": "Spec", "semantic": "false"}).json()
        assert all(r["path"] != "Projects/Spec.md" for r in search_after_del["results"])

        # Out-of-process CLI vault registration is visible immediately in running daemon via mtime auto-reload!
        vault_2 = tmp_path / "cli_added_vault"
        vault_2.mkdir()
        ext_reg = VaultRegistry(config_path=cfg_path)
        v2 = ext_reg.register_vault(name="CLI Added", path=vault_2, activate=False)
        listed_ids = [v["id"] for v in client.get("/api/vaults").json()["vaults"]]
        assert v2.id in listed_ids

        # Watchdog directory rename (`FolderMove` -> `FolderArchived`) removes old SQLite rows & indexes new folder!
        (vault / "FolderMove").rename(vault / "FolderArchived")
        deadline = time.monotonic() + 4.0
        new_paths: list[str] = []
        while time.monotonic() < deadline:
            hits = client.get(
                f"/api/vaults/{vid}/search",
                params={"q": "UniqueFolderMoveToken", "semantic": "false"},
            ).json()["results"]
            new_paths = [h["path"] for h in hits]
            if new_paths == ["FolderArchived/MovedNote.md"]:
                break
            time.sleep(0.08)
        assert new_paths == ["FolderArchived/MovedNote.md"]
