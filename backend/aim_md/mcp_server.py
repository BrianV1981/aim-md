"""`aim-md-mcp` — Containment-guarded Stdio MCP Server for cross-harness AI agents."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from aim_md.calendar_engine import CalendarEngine
from aim_md.markdown_index import MarkdownIndex
from aim_md.query_engine import QueryEngine
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.vault_fs import VaultFS
from aim_md.vault_registry import VaultConfig, VaultRegistry


class McpVaultService:
    """Thread-safe, containment-enforced service backing all `aim-md-mcp` tools."""

    def __init__(
        self,
        config_path: Path | str | None = None,
        default_vault_path: Path | str | None = None,
        default_vault_read_only: bool = False,
    ) -> None:
        self.registry = VaultRegistry(config_path=config_path)
        if default_vault_path is not None:
            vp = Path(default_vault_path).expanduser().resolve()
            self.registry.register_vault(
                name=vp.name,
                path=vp,
                read_only=default_vault_read_only,
                activate=True,
            )

    def _resolve_vault(self, vault_id: str | None = None) -> VaultConfig:
        if vault_id:
            vc = self.registry.get_vault(vault_id)
            if vc is None:
                raise ValueError(f"Unknown vault_id: {vault_id}")
            return vc
        active = self.registry.get_active_vault()
        if active is None:
            raise ValueError("No active vault configured. Register a vault via `aim-md vaults add`.")
        return active

    def _bundle(self, vault_id: str | None = None) -> tuple[VaultConfig, VaultFS, MarkdownIndex]:
        vc = self._resolve_vault(vault_id)
        fs = VaultFS(vc.path, read_only=vc.read_only)
        idx = MarkdownIndex(vc.path)
        idx.sync_vault()
        return vc, fs, idx

    def vault_list(self) -> dict[str, Any]:
        active = self.registry.get_active_vault()
        return {
            "active_vault_id": active.id if active else None,
            "vaults": [v.to_dict() for v in self.registry.list_vaults()],
        }

    def vault_search(
        self,
        query: str,
        vault_id: str | None = None,
        limit: int = 15,
        semantic: bool = True,
    ) -> dict[str, Any]:
        vc, _, idx = self._bundle(vault_id)
        sem = SemanticSearchEngine(vc.path, idx)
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
        vc, _, idx = self._bundle(vault_id)
        checked = False if status == "open" else (True if status == "done" else None)
        tasks = idx.list_tasks(checked=checked, tag=tag, folder=folder)
        return {"vault_id": vc.id, "count": len(tasks), "tasks": tasks}

    def vault_backlinks(self, path: str, vault_id: str | None = None) -> dict[str, Any]:
        vc, _, idx = self._bundle(vault_id)
        return {"vault_id": vc.id, **idx.get_backlinks(path)}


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
        status: str = "open",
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
