"""TDD test suite for multi-vault configuration registry (vault_registry.py)."""

from __future__ import annotations

from pathlib import Path
import pytest

from aim_md.vault_registry import VaultRegistry


def test_register_switch_and_persist_multiple_vaults(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config" / "aim-md.yaml"
    vault_a = tmp_path / "calendar_vault"
    vault_b = tmp_path / "project_wiki"
    vault_a.mkdir()
    vault_b.mkdir()

    reg = VaultRegistry(config_path=cfg_file)
    assert reg.list_vaults() == []
    assert reg.get_active_vault() is None

    va = reg.register_vault(name="AIM Calendar", path=vault_a, daily_folder="")
    vb = reg.register_vault(name="Memory Wiki", path=vault_b, read_only=True)

    assert va.id == "aim-calendar"
    assert vb.id == "memory-wiki"
    assert vb.read_only is True
    assert reg.get_active_vault() is not None
    assert reg.get_active_vault().id == "aim-calendar"

    reg.set_active_vault("memory-wiki")
    assert reg.get_active_vault().id == "memory-wiki"

    # Reload from disk to prove YAML persistence
    reloaded = VaultRegistry(config_path=cfg_file)
    assert [v.id for v in reloaded.list_vaults()] == ["aim-calendar", "memory-wiki"]
    assert reloaded.get_active_vault().id == "memory-wiki"
    assert reloaded.get_vault("memory-wiki").read_only is True


def test_register_duplicate_path_reuses_or_updates_entry(tmp_path: Path) -> None:
    cfg_file = tmp_path / "aim-md.yaml"
    vault_dir = tmp_path / "notes"
    vault_dir.mkdir()

    reg = VaultRegistry(config_path=cfg_file)
    first = reg.register_vault(name="My Notes", path=vault_dir)
    second = reg.register_vault(name="My Notes Updated", path=vault_dir, daily_folder="Daily Notes")

    assert first.id == second.id
    assert len(reg.list_vaults()) == 1
    assert reg.get_vault(first.id).name == "My Notes Updated"
    assert reg.get_vault(first.id).daily_folder == "Daily Notes"


def test_unregister_active_vault_promotes_next_available(tmp_path: Path) -> None:
    cfg_file = tmp_path / "aim-md.yaml"
    v1 = tmp_path / "v1"
    v2 = tmp_path / "v2"
    v1.mkdir()
    v2.mkdir()

    reg = VaultRegistry(config_path=cfg_file)
    reg.register_vault(name="V1", path=v1)
    reg.register_vault(name="V2", path=v2)
    assert reg.get_active_vault().id == "v1"

    reg.unregister_vault("v1")
    assert [v.id for v in reg.list_vaults()] == ["v2"]
    assert reg.get_active_vault().id == "v2"


def test_register_missing_directory_raises_value_error(tmp_path: Path) -> None:
    reg = VaultRegistry(config_path=tmp_path / "aim-md.yaml")
    with pytest.raises(ValueError, match="does not exist"):
        reg.register_vault(name="Ghost", path=tmp_path / "nonexistent")
