"""Multi-vault YAML configuration registry (~/.aim/aim-md.yaml)."""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
import yaml


def _default_config_path() -> Path:
    env_override = os.environ.get("AIM_MD_CONFIG", "").strip()
    if env_override:
        return Path(env_override).expanduser().resolve()
    return (Path.home() / ".aim" / "aim-md.yaml").resolve()


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "vault"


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
        self._vaults: dict[str, VaultConfig] = {}
        self._active_vault_id: str | None = None
        self.reload()

    def reload(self) -> None:
        self._vaults.clear()
        self._active_vault_id = None
        if not self.config_path.exists():
            return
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

    def save(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "active_vault_id": self._active_vault_id,
            "vaults": [v.to_dict() for v in self._vaults.values()],
        }
        serialized = yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)
        tmp_path = self.config_path.parent / f".{self.config_path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
        try:
            with open(tmp_path, "wb") as fh:
                fh.write(serialized.encode("utf-8"))
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, self.config_path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def list_vaults(self) -> list[VaultConfig]:
        return list(self._vaults.values())

    def get_vault(self, vault_id: str) -> VaultConfig | None:
        return self._vaults.get(vault_id)

    def get_active_vault(self) -> VaultConfig | None:
        if self._active_vault_id and self._active_vault_id in self._vaults:
            return self._vaults[self._active_vault_id]
        return None

    def set_active_vault(self, vault_id: str) -> VaultConfig:
        if vault_id not in self._vaults:
            raise KeyError(f"Unknown vault id: {vault_id}")
        self._active_vault_id = vault_id
        self.save()
        return self._vaults[vault_id]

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
        canonical_str = str(Path(os.path.realpath(str(raw_path))))

        # Auto-detect flat aim-calendar layout if daily_folder omitted
        resolved_daily = daily_folder
        if resolved_daily is None:
            daily_dir = Path(canonical_str) / "Daily Notes"
            if daily_dir.is_dir():
                resolved_daily = "Daily Notes"
            elif any(re.match(r"^\d{4}-\d{2}-\d{2}\.md$", p.name) for p in Path(canonical_str).glob("*.md")):
                resolved_daily = ""
            else:
                resolved_daily = "Daily Notes"

        for existing in self._vaults.values():
            if os.path.normcase(existing.path) == os.path.normcase(canonical_str):
                existing.name = name.strip() or existing.name
                if daily_folder is not None:
                    existing.daily_folder = daily_folder
                existing.templates_folder = templates_folder
                existing.read_only = read_only
                if activate or self._active_vault_id is None:
                    self._active_vault_id = existing.id
                self.save()
                return existing

        base_slug = _slugify(name or Path(canonical_str).name)
        slug = base_slug
        counter = 2
        while slug in self._vaults:
            slug = f"{base_slug}-{counter}"
            counter += 1

        vc = VaultConfig(
            id=slug,
            name=name.strip() or Path(canonical_str).name,
            path=canonical_str,
            daily_folder=resolved_daily,
            templates_folder=templates_folder,
            read_only=read_only,
        )
        self._vaults[vc.id] = vc
        if activate or self._active_vault_id is None:
            self._active_vault_id = vc.id
        self.save()
        return vc

    def unregister_vault(self, vault_id: str) -> None:
        if vault_id not in self._vaults:
            raise KeyError(f"Unknown vault id: {vault_id}")
        del self._vaults[vault_id]
        if self._active_vault_id == vault_id:
            self._active_vault_id = next(iter(self._vaults.keys()), None)
        self.save()
