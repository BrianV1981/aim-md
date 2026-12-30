"""Multi-vault YAML configuration registry (~/.aim/aim-md.yaml)."""

from __future__ import annotations

import os
import re
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Iterator

import yaml

from aim_md.vault_fs import atomic_write_bytes, cross_process_lock


def _default_config_path() -> Path:
    override = os.environ.get("AIM_MD_CONFIG")
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".aim" / "aim-md.yaml").resolve()


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "vault"


def _detect_default_daily_folder(canonical_root: Path, daily_folder: str | None) -> str:
    if daily_folder is not None:
        return daily_folder
    daily_dir = canonical_root / "Daily Notes"
    if daily_dir.is_dir():
        return "Daily Notes"
    if any(re.match(r"^\d{4}-\d{2}-\d{2}\.md$", p.name) for p in canonical_root.glob("*.md")):
        return ""
    return "Daily Notes"


@dataclass(slots=True)
class VaultConfig:
    id: str
    name: str
    path: str
    daily_folder: str = "Daily Notes"
    templates_folder: str = "Templates"
    read_only: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def root_path(self) -> Path:
        return Path(self.path)


class VaultRegistry:
    """Thread/process-safe atomic YAML registry for multiple Markdown vaults."""

    def __init__(self, config_path: Path | str | None = None) -> None:
        self.config_path = (
            Path(config_path).expanduser().resolve()
            if config_path is not None
            else _default_config_path()
        )
        self._lock_file = self.config_path.parent / f".{self.config_path.name}.lock"
        self._vaults: dict[str, VaultConfig] = {}
        self._active_vault_id: str | None = None
        self._loaded_mtime_ns: int | None = None
        self.reload()

    @contextmanager
    def _registry_lock(self) -> Iterator[None]:
        with cross_process_lock(self._lock_file):
            yield

    def _current_disk_mtime_ns(self) -> int | None:
        try:
            return self.config_path.stat().st_mtime_ns
        except OSError:
            return None

    def _reload_if_changed_unlocked(self) -> None:
        disk_mtime = self._current_disk_mtime_ns()
        if disk_mtime != self._loaded_mtime_ns:
            self._reload_unlocked()

    def _reload_unlocked(self) -> None:
        self._vaults.clear()
        self._active_vault_id = None
        if not self.config_path.exists():
            self._loaded_mtime_ns = None
            return
        self._loaded_mtime_ns = self._current_disk_mtime_ns()
        raw = yaml.safe_load(self.config_path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            return
        for item in raw.get("vaults", []) or []:
            if not isinstance(item, dict) or not item.get("id") or not item.get("path"):
                continue
            vc = VaultConfig(
                id=str(item["id"]),
                name=str(item.get("name") or item["id"]),
                path=str(Path(os.path.realpath(str(item["path"])))),
                daily_folder=str(item.get("daily_folder", "Daily Notes")),
                templates_folder=str(item.get("templates_folder", "Templates")),
                read_only=bool(item.get("read_only", False)),
            )
            self._vaults[vc.id] = vc
        active = raw.get("active_vault_id")
        if isinstance(active, str) and active in self._vaults:
            self._active_vault_id = active
        elif self._vaults:
            self._active_vault_id = next(iter(self._vaults.keys()))

    def reload(self) -> None:
        with self._registry_lock():
            self._reload_unlocked()

    def _save_unlocked(self) -> None:
        payload = {
            "version": 1,
            "active_vault_id": self._active_vault_id,
            "vaults": [v.to_dict() for v in self._vaults.values()],
        }
        serialized = yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)
        atomic_write_bytes(self.config_path, serialized.encode("utf-8"))
        self._loaded_mtime_ns = self._current_disk_mtime_ns()

    def save(self) -> None:
        with self._registry_lock():
            self._save_unlocked()

    def list_vaults(self) -> list[VaultConfig]:
        with self._registry_lock():
            self._reload_if_changed_unlocked()
            return [replace(v) for v in self._vaults.values()]

    def get_vault(self, vault_id: str) -> VaultConfig | None:
        with self._registry_lock():
            self._reload_if_changed_unlocked()
            vc = self._vaults.get(vault_id)
            return replace(vc) if vc is not None else None

    def find_by_path(self, path: Path | str) -> VaultConfig | None:
        raw_path = Path(path).expanduser()
        if not raw_path.exists():
            return None
        canonical_str = str(Path(os.path.realpath(str(raw_path))))
        with self._registry_lock():
            self._reload_if_changed_unlocked()
            for existing in self._vaults.values():
                if os.path.normcase(existing.path) == os.path.normcase(canonical_str):
                    return replace(existing)
        return None

    def resolve_ephemeral_or_registered(
        self,
        vault_id_or_path: str,
        read_only_override: bool = False,
    ) -> VaultConfig:
        """Resolves a vault ID or folder path for one-off CLI/MCP invocations WITHOUT mutating `aim-md.yaml`."""
        by_id = self.get_vault(vault_id_or_path)
        if by_id is not None:
            return replace(by_id, read_only=by_id.read_only or read_only_override)

        candidate_dir = Path(vault_id_or_path).expanduser()
        if candidate_dir.exists() and candidate_dir.is_dir():
            by_path = self.find_by_path(candidate_dir)
            if by_path is not None:
                return replace(by_path, read_only=by_path.read_only or read_only_override)
            canonical = Path(os.path.realpath(str(candidate_dir)))
            return VaultConfig(
                id=_slugify(canonical.name),
                name=canonical.name,
                path=str(canonical),
                daily_folder=_detect_default_daily_folder(canonical, None),
                templates_folder="Templates",
                read_only=read_only_override,
            )

        raise ValueError(f"Vault '{vault_id_or_path}' is neither a registered id nor an existing directory.")

    def get_active_vault(self) -> VaultConfig | None:
        with self._registry_lock():
            self._reload_if_changed_unlocked()
            if self._active_vault_id and self._active_vault_id in self._vaults:
                return replace(self._vaults[self._active_vault_id])
            return None

    def set_active_vault(self, vault_id: str) -> VaultConfig:
        with self._registry_lock():
            self._reload_if_changed_unlocked()
            if vault_id not in self._vaults:
                raise KeyError(f"Unknown vault id: {vault_id}")
            self._active_vault_id = vault_id
            self._save_unlocked()
            return replace(self._vaults[vault_id])

    def register_vault(
        self,
        name: str,
        path: Path | str,
        daily_folder: str | None = None,
        templates_folder: str = "Templates",
        read_only: bool = False,
        activate: bool = False,
    ) -> VaultConfig:
        raw_path = Path(path).expanduser()
        if not raw_path.exists() or not raw_path.is_dir():
            raise ValueError(f"Vault directory does not exist: {raw_path}")
        canonical_path = Path(os.path.realpath(str(raw_path)))
        canonical_str = str(canonical_path)
        resolved_daily = _detect_default_daily_folder(canonical_path, daily_folder)

        with self._registry_lock():
            self._reload_if_changed_unlocked()
            for existing in self._vaults.values():
                if os.path.normcase(existing.path) == os.path.normcase(canonical_str):
                    existing.name = name.strip() or existing.name
                    if daily_folder is not None:
                        existing.daily_folder = daily_folder
                    existing.templates_folder = templates_folder
                    existing.read_only = read_only
                    if activate or self._active_vault_id is None:
                        self._active_vault_id = existing.id
                    self._save_unlocked()
                    return replace(existing)

            base_slug = _slugify(name or canonical_path.name)
            slug = base_slug
            counter = 2
            while slug in self._vaults:
                slug = f"{base_slug}-{counter}"
                counter += 1

            vc = VaultConfig(
                id=slug,
                name=name.strip() or canonical_path.name,
                path=canonical_str,
                daily_folder=resolved_daily,
                templates_folder=templates_folder,
                read_only=read_only,
            )
            self._vaults[vc.id] = vc
            if activate or self._active_vault_id is None:
                self._active_vault_id = vc.id
            self._save_unlocked()
            return replace(vc)

    def unregister_vault(self, vault_id: str) -> None:
        with self._registry_lock():
            self._reload_if_changed_unlocked()
            if vault_id not in self._vaults:
                raise KeyError(f"Unknown vault id: {vault_id}")
            del self._vaults[vault_id]
            if self._active_vault_id == vault_id:
                self._active_vault_id = next(iter(self._vaults.keys()), None)
            self._save_unlocked()
