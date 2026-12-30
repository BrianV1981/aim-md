"""`aim-md-mcp` — Containment-guarded Stdio MCP Server for cross-harness AI agents."""

from __future__ import annotations

import argparse
import os
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

from fastmcp import FastMCP

from aim_md.calendar_engine import CalendarEngine
from aim_md.canvas_engine import CanvasEngine
from aim_md.markdown_index import MarkdownIndex
from aim_md.query_engine import QueryEngine
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.vault_fs import VaultFS
from aim_md.vault_registry import VaultConfig, VaultRegistry


VALID_TASK_STATUSES = frozenset({"open", "done", "all"})


class McpVaultService:
    """Thread-safe, containment-enforced service backing all `aim-md-mcp` tools."""

    def __init__(
        self,
        config_path: Path | str | None = None,
        default_vault_path: Path | str | None = None,
        default_vault_read_only: bool = False,
    ) -> None:
        self.registry = VaultRegistry(config_path=config_path)
        self.force_read_only = bool(default_vault_read_only)
        self._cache_lock = threading.RLock()
        self._bundle_cache: dict[tuple[str, bool], tuple[VaultFS, MarkdownIndex, float]] = {}
        self._ephemeral_default: VaultConfig | None = None
        if default_vault_path is not None:
            self._ephemeral_default = self.registry.resolve_ephemeral_or_registered(
                str(default_vault_path),
                read_only_override=self.force_read_only,
            )

    def _effective_vc(self, vc: VaultConfig) -> VaultConfig:
        if self.force_read_only and not vc.read_only:
            return replace(vc, read_only=True)
        return vc

    def _resolve_vault(self, vault_id: str | None = None) -> VaultConfig:
        if vault_id:
            if self._ephemeral_default is not None and self._ephemeral_default.id == vault_id:
                return self._effective_vc(self._ephemeral_default)
            vc = self.registry.get_vault(vault_id)
            if vc is None:
                raise ValueError(f"Unknown vault_id: {vault_id}")
            return self._effective_vc(vc)
        if self._ephemeral_default is not None:
            return self._effective_vc(self._ephemeral_default)
        active = self.registry.get_active_vault()
        if active is None:
            raise ValueError("No active vault configured. Register a vault via `aim-md vaults add`.")
        return self._effective_vc(active)

    def _bundle(self, vault_id: str | None = None, force_sync: bool = False) -> tuple[VaultConfig, VaultFS, MarkdownIndex]:
        vc = self._resolve_vault(vault_id)
        cache_key = (os.path.normcase(vc.path), vc.read_only)
        now = time.monotonic()
        with self._cache_lock:
            cached = self._bundle_cache.get(cache_key)
            if cached is None:
                fs = VaultFS(vc.path, read_only=vc.read_only)
                idx = MarkdownIndex(vc.path, read_only=vc.read_only)
                idx.sync_vault()
                self._bundle_cache[cache_key] = (fs, idx, now)
                return vc, fs, idx

            fs, idx, last_sync = cached
            if force_sync or (now - last_sync) >= 1.0:
                idx.sync_vault()
                self._bundle_cache[cache_key] = (fs, idx, time.monotonic())
            return vc, fs, idx

    def vault_list(self) -> dict[str, Any]:
        reg_vaults = [self._effective_vc(v) for v in self.registry.list_vaults()]
        if self._ephemeral_default is not None:
            eph = self._effective_vc(self._ephemeral_default)
            if not any(v.id == eph.id for v in reg_vaults):
                reg_vaults.insert(0, eph)
            active_id: str | None = eph.id
        else:
            active = self.registry.get_active_vault()
            active_id = active.id if active else None
        return {
            "active_vault_id": active_id,
            "vaults": [v.to_dict() for v in reg_vaults],
        }

    def vault_search(
        self,
        query: str,
        vault_id: str | None = None,
        limit: int = 15,
        semantic: bool = True,
    ) -> dict[str, Any]:
        vc, _, idx = self._bundle(vault_id)
        sem = SemanticSearchEngine(vc.path, idx, read_only=vc.read_only)
        res = sem.search(query, limit=max(1, min(50, limit)), allow_semantic=semantic)
        return {"vault_id": vc.id, **res}

    def vault_read(self, path: str, vault_id: str | None = None) -> dict[str, Any]:
        vc, fs, idx = self._bundle(vault_id)
        doc = fs.read_note(path)
        meta = idx.get_note_metadata(doc.path) or {"title": Path(doc.path).stem, "frontmatter": {}, "tags": []}
        outline = idx.get_outline(doc.path)
        return {
            "vault_id": vc.id,
            **doc.to_dict(),
            "title": meta["title"],
            "frontmatter": meta["frontmatter"],
            "tags": meta["tags"],
            "headings": outline["headings"],
            "tasks": outline["tasks"],
        }

    def vault_write(
        self,
        path: str,
        content: str,
        expected_etag: str | None = None,
        create_only: bool = False,
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        vc, fs, idx = self._bundle(vault_id)
        doc = fs.write_note(path, content, expected_etag=expected_etag, create_only=create_only)
        idx.index_file(doc.path)
        return {"vault_id": vc.id, **doc.to_dict()}

    def vault_daily_append(
        self,
        text: str,
        date_str: str = "today",
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        vc, fs, idx = self._bundle(vault_id)
        cal = CalendarEngine(fs, idx, daily_folder=vc.daily_folder, templates_folder=vc.templates_folder)
        target_date = cal.parse_date(date_str)
        with fs.write_lock():
            doc, created = cal.get_or_create_daily_note(target_date, create_if_missing=True)
            clean_append = text.rstrip("\r\n")
            if clean_append:
                sep = "" if doc.content.endswith("\n") else "\n"
                doc = fs.write_note(doc.path, f"{doc.content}{sep}{clean_append}\n", expected_etag=doc.etag)
                idx.index_file(doc.path)
        return {"vault_id": vc.id, "created": created, "date": target_date.isoformat(), **doc.to_dict()}

    def vault_query(
        self,
        expression: str,
        syntax: str = "aim-query",
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        vc, _, idx = self._bundle(vault_id)
        engine = QueryEngine(idx)
        return {"vault_id": vc.id, **engine.execute(expression, syntax=syntax)}

    def vault_query_tasks(
        self,
        status: str = "open",
        tag: str | None = None,
        folder: str | None = None,
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        norm_status = (status or "").strip().lower()
        if norm_status not in VALID_TASK_STATUSES:
            raise ValueError(f"Invalid task status {status!r}; expected one of 'open', 'done', or 'all'.")
        vc, _, idx = self._bundle(vault_id)
        checked = False if norm_status == "open" else (True if norm_status == "done" else None)
        tasks = idx.list_tasks(checked=checked, tag=tag, folder=folder)
        return {"vault_id": vc.id, "count": len(tasks), "tasks": tasks}

    def vault_backlinks(self, path: str, vault_id: str | None = None) -> dict[str, Any]:
        vc, _, idx = self._bundle(vault_id)
        return {"vault_id": vc.id, **idx.get_backlinks(path)}

    def vault_periodic_rollup(
        self,
        kind: str = "weekly",
        period: str = "current",
        refresh_rollup: bool = True,
        append_text: str | None = None,
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        vc, fs, idx = self._bundle(vault_id)
        cal = CalendarEngine(fs, idx, daily_folder=vc.daily_folder, templates_folder=vc.templates_folder)
        norm_kind = (kind or "").strip().lower()
        if norm_kind == "weekly":
            doc, created, rollup = cal.get_or_create_weekly_note(
                period,
                create_if_missing=True,
                refresh_rollup=refresh_rollup,
            )
        elif norm_kind == "monthly":
            doc, created, rollup = cal.get_or_create_monthly_note(
                period,
                create_if_missing=True,
                refresh_rollup=refresh_rollup,
            )
        else:
            raise ValueError(f"Unsupported periodic kind {kind!r}; expected 'weekly' or 'monthly'.")

        if append_text and append_text.strip():
            with fs.write_lock():
                clean_append = append_text.rstrip("\r\n")
                sep = "" if doc.content.endswith("\n") else "\n"
                doc = fs.write_note(doc.path, f"{doc.content}{sep}{clean_append}\n", expected_etag=doc.etag)
                idx.index_file(doc.path)

        return {"vault_id": vc.id, "created": created, "rollup": rollup, **doc.to_dict()}

    def vault_canvas_list(self, vault_id: str | None = None) -> dict[str, Any]:
        vc, fs, idx = self._bundle(vault_id)
        canvases = CanvasEngine(fs, idx).list_canvases()
        return {"vault_id": vc.id, "count": len(canvases), "canvases": canvases}

    def vault_canvas_read(self, path: str, vault_id: str | None = None) -> dict[str, Any]:
        vc, fs, idx = self._bundle(vault_id)
        return {"vault_id": vc.id, **CanvasEngine(fs, idx).read_canvas(path)}

    def vault_canvas_write(
        self,
        path: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]] | None = None,
        expected_etag: str | None = None,
        create_only: bool = False,
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        vc, fs, idx = self._bundle(vault_id)
        saved = CanvasEngine(fs, idx).write_canvas(
            path,
            {"nodes": nodes, "edges": edges or []},
            expected_etag=expected_etag,
            create_only=create_only,
        )
        return {"vault_id": vc.id, **saved}


def build_mcp_server(
    config_path: Path | str | None = None,
    default_vault_path: Path | str | None = None,
    default_vault_read_only: bool = False,
) -> tuple[FastMCP, McpVaultService]:
    service = McpVaultService(
        config_path=config_path,
        default_vault_path=default_vault_path,
        default_vault_read_only=default_vault_read_only,
    )
    mcp = FastMCP("A.I.M. MD Sovereign Vault Server")

    @mcp.tool()
    def vault_list() -> dict[str, Any]:
        """List all registered Markdown vaults and the active vault ID."""
        return service.vault_list()

    @mcp.tool()
    def vault_search(
        query: str,
        vault_id: str | None = None,
        limit: int = 15,
        semantic: bool = True,
    ) -> dict[str, Any]:
        """Hybrid LanceDB semantic + SQLite FTS5 full-text search across a Markdown vault."""
        return service.vault_search(query=query, vault_id=vault_id, limit=limit, semantic=semantic)

    @mcp.tool()
    def vault_read(path: str, vault_id: str | None = None) -> dict[str, Any]:
        """Read a Markdown note by vault-relative path, returning UTF-8 content, SHA-256 ETag, frontmatter, and outline."""
        return service.vault_read(path=path, vault_id=vault_id)

    @mcp.tool()
    def vault_write(
        path: str,
        content: str,
        expected_etag: str | None = None,
        create_only: bool = False,
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        """Atomically create or update a Markdown note with SHA-256 ETag optimistic concurrency guard."""
        return service.vault_write(
            path=path,
            content=content,
            expected_etag=expected_etag,
            create_only=create_only,
            vault_id=vault_id,
        )

    @mcp.tool()
    def vault_daily_append(
        text: str,
        date_str: str = "today",
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        """Create (from template if missing) and atomically append text/tasks to a YYYY-MM-DD.md Daily Note."""
        return service.vault_daily_append(text=text, date_str=date_str, vault_id=vault_id)

    @mcp.tool()
    def vault_query(
        expression: str,
        syntax: str = "aim-query",
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute a zero-JS `aim-query` YAML or Obsidian `dataview` (TABLE/LIST/TASK) query across frontmatter."""
        return service.vault_query(expression=expression, syntax=syntax, vault_id=vault_id)

    @mcp.tool()
    def vault_query_tasks(
        status: Literal["open", "done", "all"] = "open",
        tag: str | None = None,
        folder: str | None = None,
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        """Query `- [ ]` / `- [x]` Markdown tasks rolled up across a vault."""
        return service.vault_query_tasks(status=status, tag=tag, folder=folder, vault_id=vault_id)

    @mcp.tool()
    def vault_backlinks(path: str, vault_id: str | None = None) -> dict[str, Any]:
        """Retrieve incoming `[[wikilinks]]`, outgoing links, and unlinked mentions for a note."""
        return service.vault_backlinks(path=path, vault_id=vault_id)

    @mcp.tool()
    def vault_periodic_rollup(
        kind: Literal["weekly", "monthly"] = "weekly",
        period: str = "current",
        refresh_rollup: bool = True,
        append_text: str | None = None,
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        """Create or refresh a Weekly (`YYYY-Www.md`) or Monthly (`YYYY-MM.md`) Periodic Note with automated Daily Note rollups."""
        return service.vault_periodic_rollup(
            kind=kind,
            period=period,
            refresh_rollup=refresh_rollup,
            append_text=append_text,
            vault_id=vault_id,
        )

    @mcp.tool()
    def vault_canvas_list(vault_id: str | None = None) -> dict[str, Any]:
        """List all JSON Canvas 1.0 (`.canvas`) visual boards in a vault."""
        return service.vault_canvas_list(vault_id=vault_id)

    @mcp.tool()
    def vault_canvas_read(path: str, vault_id: str | None = None) -> dict[str, Any]:
        """Read a JSON Canvas 1.0 (`.canvas`) visual board, returning nodes, edges, ETag, and resolved note previews."""
        return service.vault_canvas_read(path=path, vault_id=vault_id)

    @mcp.tool()
    def vault_canvas_write(
        path: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]] | None = None,
        expected_etag: str | None = None,
        create_only: bool = False,
        vault_id: str | None = None,
    ) -> dict[str, Any]:
        """Atomically create or update a JSON Canvas 1.0 (`.canvas`) visual board with SHA-256 ETag concurrency."""
        return service.vault_canvas_write(
            path=path,
            nodes=nodes,
            edges=edges,
            expected_etag=expected_etag,
            create_only=create_only,
            vault_id=vault_id,
        )

    return mcp, service


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="A.I.M. MD Stdio MCP Server (aim-md-mcp)")
    parser.add_argument("--config", default=None, help="Path to aim-md.yaml registry.")
    parser.add_argument("--vault", default=None, help="Optional vault directory to register & activate.")
    parser.add_argument("--read-only", action="store_true", help="Mount --vault in strict read-only mode.")
    args = parser.parse_args(argv)

    server, _ = build_mcp_server(
        config_path=args.config,
        default_vault_path=args.vault,
        default_vault_read_only=args.read_only,
    )
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
