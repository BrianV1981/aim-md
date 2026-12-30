"""Issue #15 TDD suite: `aim-md write` / `vaults remove` / `--config` CLI parity & canonical docs convergence."""

from __future__ import annotations

import json
from pathlib import Path
import re

from click.testing import CliRunner

from aim_md.cli import cli


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_cli_write_create_append_etag_conflict_stdin_and_readonly(tmp_path: Path) -> None:
    runner = CliRunner()
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    cfg_file = tmp_path / "custom-aim-md.yaml"

    # 1. Register vault using isolated `--config`
    add_res = runner.invoke(
        cli,
        ["--config", str(cfg_file), "vaults", "add", "Test Vault", str(vault_dir), "--json"],
    )
    assert add_res.exit_code == 0, add_res.output
    vault_id = json.loads(add_res.output)["vault"]["id"]

    # 2. `aim-md write` with `--create-only` creates note & indexes into SQLite FTS5
    create_res = runner.invoke(
        cli,
        [
            "--config",
            str(cfg_file),
            "write",
            "Notes/Alpha.md",
            "--content",
            "# Alpha\nInitial sovereign line.\n",
            "--create-only",
            "--json",
        ],
    )
    assert create_res.exit_code == 0, create_res.output
    doc1 = json.loads(create_res.output)
    assert doc1["path"] == "Notes/Alpha.md"
    assert len(doc1["etag"]) == 64

    # 3. `--create-only` fails non-zero when note already exists
    dup_res = runner.invoke(
        cli,
        [
            "write",
            "Notes/Alpha.md",
            "--config",
            str(cfg_file),
            "--content",
            "overwrite attempt",
            "--create-only",
        ],
    )
    assert dup_res.exit_code != 0

    # 4. `--stdin --append` appends atomically while preserving existing bytes
    append_res = runner.invoke(
        cli,
        ["write", "Notes/Alpha.md", "--config", str(cfg_file), "--stdin", "--append", "--json"],
        input="- [ ] Appended CLI task #cli\n",
    )
    assert append_res.exit_code == 0, append_res.output
    doc2 = json.loads(append_res.output)
    assert doc2["etag"] != doc1["etag"]
    assert "Initial sovereign line." in doc2["content"]
    assert "- [ ] Appended CLI task #cli" in doc2["content"]

    # Verify newly written task is immediately indexed in SQLite (`aim-md tasks`)
    tasks_res = runner.invoke(
        cli,
        ["tasks", "--config", str(cfg_file), "--tag", "cli", "--json"],
    )
    assert tasks_res.exit_code == 0, tasks_res.output
    assert json.loads(tasks_res.output)["count"] == 1

    # 5. `--expected-etag` rejects stale ETag with non-zero exit (409 Conflict) and zero byte loss
    stale_res = runner.invoke(
        cli,
        [
            "write",
            "Notes/Alpha.md",
            "--config",
            str(cfg_file),
            "--content",
            "Stale overwrite",
            "--expected-etag",
            doc1["etag"],
        ],
    )
    assert stale_res.exit_code != 0
    assert "409 Conflict" in stale_res.output
    assert "Appended CLI task" in (vault_dir / "Notes" / "Alpha.md").read_text(encoding="utf-8")

    # 6. `--expected-etag` succeeds when matching current ETag
    fresh_res = runner.invoke(
        cli,
        [
            "write",
            "Notes/Alpha.md",
            "--config",
            str(cfg_file),
            "--content",
            "# Alpha v3\nClean optimistic update.\n",
            "--expected-etag",
            doc2["etag"],
            "--json",
        ],
    )
    assert fresh_res.exit_code == 0, fresh_res.output
    assert "Clean optimistic update." in (vault_dir / "Notes" / "Alpha.md").read_text(encoding="utf-8")

    # 7. Read-only vault rejects `aim-md write` with non-zero exit
    ro_dir = tmp_path / "ro-vault"
    ro_dir.mkdir()
    ro_add = runner.invoke(
        cli,
        ["vaults", "add", "RO Vault", str(ro_dir), "--read-only", "--config", str(cfg_file), "--json"],
    )
    assert ro_add.exit_code == 0, ro_add.output
    ro_id = json.loads(ro_add.output)["vault"]["id"]

    ro_write = runner.invoke(
        cli,
        ["write", "Blocked.md", "--vault", ro_id, "--config", str(cfg_file), "--content", "nope"],
    )
    assert ro_write.exit_code != 0
    assert not (ro_dir / "Blocked.md").exists()

    # 8. `aim-md vaults remove` unregisters vault without deleting files on disk
    rm_res = runner.invoke(
        cli,
        ["vaults", "remove", vault_id, "--config", str(cfg_file), "--json"],
    )
    assert rm_res.exit_code == 0, rm_res.output
    rm_payload = json.loads(rm_res.output)
    assert rm_payload["removed"] == vault_id
    assert (vault_dir / "Notes" / "Alpha.md").is_file()

    # Unknown vault removal exits non-zero
    rm_missing = runner.invoke(
        cli,
        ["vaults", "remove", "nonexistent-vault", "--config", str(cfg_file)],
    )
    assert rm_missing.exit_code != 0


def test_every_backend_and_desktop_env_var_is_documented_in_readme() -> None:
    readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    py_env_re = re.compile(r'os\.environ(?:\.get)?\(\s*["\']([A-Z0-9_]+)["\']')
    py_default_env_re = re.compile(r'default=["\'](AIM_[A-Z0-9_]+)["\']')
    rs_env_re = re.compile(r'env::var\(\s*"([A-Z0-9_]+)"\s*\)')

    discovered_vars: set[str] = set()
    for py_file in (REPO_ROOT / "backend" / "aim_md").glob("*.py"):
        src = py_file.read_text(encoding="utf-8")
        discovered_vars.update(py_env_re.findall(src))
        discovered_vars.update(py_default_env_re.findall(src))

    for rs_file in (REPO_ROOT / "desktop" / "src-tauri" / "src").glob("*.rs"):
        src = rs_file.read_text(encoding="utf-8")
        discovered_vars.update(rs_env_re.findall(src))

    assert len(discovered_vars) >= 18
    undocumented = sorted(v for v in discovered_vars if f"`{v}`" not in readme_text)
    assert undocumented == [], f"Undocumented environment variables in README.md: {undocumented}"

    # Verify wire & grammar specifications are documented in README.md
    for required_section in (
        "AIMENC1",
        "41",
        "aim-query",
        "dataview",
        "schema_version",
        "aim-md write",
        "aim-md vaults remove",
    ):
        assert required_section in readme_text
