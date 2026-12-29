"""Harness-agnostic plain-text CLI for A.I.M. MD (`aim-md`)."""

from __future__ import annotations

import json
from pathlib import Path
import click
import uvicorn

from app import __version__
from app.calendar_engine import CalendarEngine
from app.main import create_app
from app.markdown_index import MarkdownIndex
from app.query_engine import QueryEngine
from app.semantic_search import SemanticSearchEngine
from app.vault_fs import VaultFS
from app.vault_registry import VaultConfig, VaultRegistry


def _resolve_vault_context(vault_arg: str | None, read_only_override: bool = False) -> tuple[VaultRegistry, VaultConfig]:
    reg = VaultRegistry()
    if vault_arg:
        by_id = reg.get_vault(vault_arg)
        if by_id is not None:
            return reg, by_id
        candidate_dir = Path(vault_arg).expanduser()
        if candidate_dir.exists() and candidate_dir.is_dir():
            vc = reg.register_vault(
                name=candidate_dir.resolve().name,
                path=candidate_dir,
                read_only=read_only_override,
            )
            return reg, vc
        raise click.ClickException(f"Vault '{vault_arg}' is neither a registered id nor an existing directory.")

    active = reg.get_active_vault()
    if active is None:
        raise click.ClickException(
            "No active vault registered. Pass --vault <dir> or run `aim-md vaults add <name> <dir>`."
        )
    return reg, active


@click.group()
@click.version_option(version=__version__, prog_name="aim-md")
def cli() -> None:
    """A.I.M. MD — Sovereign Markdown, Calendar & AI-Native Knowledge OS."""


@cli.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True, help="Bind host (use 0.0.0.0 or Tailscale IP for LAN/mobile PWA).")
@click.option("--port", default=8765, show_default=True, type=int, help="HTTP port.")
@click.option("--vault", "vault_path", default=None, help="Optional vault path to register & activate on startup.")
@click.option("--read-only", is_flag=True, default=False, help="Mount --vault in strict read-only mode.")
def serve_cmd(host: str, port: int, vault_path: str | None, read_only: bool) -> None:
    """Start the local FastAPI vault daemon and Emerald Matrix PWA server."""
    app = create_app(default_vault_path=vault_path, default_vault_read_only=read_only)
    click.echo(f"[A.I.M. MD v{__version__}] Listening on http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")


@cli.group("vaults")
def vaults_group() -> None:
    """Inspect and manage registered Markdown vaults."""


@vaults_group.command("list")
@click.option("--json", "as_json", is_flag=True, default=False)
def vaults_list(as_json: bool) -> None:
    reg = VaultRegistry()
    active = reg.get_active_vault()
    active_id = active.id if active else None
    items = [v.to_dict() for v in reg.list_vaults()]
    if as_json:
        click.echo(json.dumps({"active_vault_id": active_id, "vaults": items}, indent=2))
        return
    if not items:
        click.echo("No vaults registered.")
        return
    for item in items:
        marker = "*" if item["id"] == active_id else " "
        ro = " [READ-ONLY]" if item["read_only"] else ""
        click.echo(f"{marker} {item['id']}: {item['name']} -> {item['path']}{ro}")


@vaults_group.command("add")
@click.argument("name")
@click.argument("path")
@click.option("--daily-folder", default=None, help="Relative folder for YYYY-MM-DD.md notes.")
@click.option("--read-only", is_flag=True, default=False)
@click.option("--activate/--no-activate", default=True)
def vaults_add(name: str, path: str, daily_folder: str | None, read_only: bool, activate: bool) -> None:
    reg = VaultRegistry()
    try:
        vc = reg.register_vault(name=name, path=path, daily_folder=daily_folder, read_only=read_only, activate=activate)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Registered vault '{vc.id}' -> {vc.path}")


@vaults_group.command("use")
@click.argument("vault_id")
def vaults_use(vault_id: str) -> None:
    reg = VaultRegistry()
    try:
        vc = reg.set_active_vault(vault_id)
    except KeyError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Active vault: {vc.id} ({vc.path})")


@cli.command("index")
@click.option("--vault", "vault_arg", default=None, help="Vault id or folder path.")
@click.option("--rebuild", is_flag=True, default=False, help="Force full SQLite FTS5 rebuild.")
@click.option("--semantic", is_flag=True, default=False, help="Also build LanceDB semantic vectors.")
@click.option("--json", "as_json", is_flag=True, default=False)
def index_cmd(vault_arg: str | None, rebuild: bool, semantic: bool, as_json: bool) -> None:
    """Incrementally index Markdown files into SQLite FTS5 and optional LanceDB."""
    _, vc = _resolve_vault_context(vault_arg)
    idx = MarkdownIndex(vc.path)
    stats = idx.rebuild() if rebuild else idx.sync_vault()
    semantic_chunks = 0
    if semantic:
        sem = SemanticSearchEngine(vc.path, idx)
        semantic_chunks = sem.index_vault()
    out = {**stats, "vault_id": vc.id, "semantic_chunks": semantic_chunks}
    if as_json:
        click.echo(json.dumps(out))
    else:
        click.echo(
            f"[{vc.id}] indexed={out['indexed']} unchanged={out['unchanged']} "
            f"deleted={out['deleted']} semantic_chunks={semantic_chunks}"
        )


@cli.command("search")
@click.argument("query")
@click.option("--vault", "vault_arg", default=None, help="Vault id or folder path.")
@click.option("--limit", default=20, show_default=True, type=int)
@click.option("--semantic/--no-semantic", default=True, show_default=True)
@click.option("--json", "as_json", is_flag=True, default=False)
def search_cmd(query: str, vault_arg: str | None, limit: int, semantic: bool, as_json: bool) -> None:
    """Hybrid LanceDB semantic + SQLite FTS5 search across a vault."""
    _, vc = _resolve_vault_context(vault_arg)
    idx = MarkdownIndex(vc.path)
    idx.sync_vault()
    sem = SemanticSearchEngine(vc.path, idx)
    res = sem.search(query, limit=limit, allow_semantic=semantic)
    if as_json:
        click.echo(json.dumps(res, indent=2))
        return
    click.echo(f"[{vc.id}] mode={res['mode']} hits={len(res['results'])}")
    for hit in res["results"]:
        click.echo(f"  - {hit['path']} ({hit['title']})")
        if hit.get("snippet"):
            click.echo(f"      {hit['snippet']}")


@cli.command("read")
@click.argument("rel_path")
@click.option("--vault", "vault_arg", default=None)
@click.option("--json", "as_json", is_flag=True, default=False)
def read_cmd(rel_path: str, vault_arg: str | None, as_json: bool) -> None:
    """Read a Markdown note from disk with strict path containment."""
    _, vc = _resolve_vault_context(vault_arg)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    try:
        doc = fs.read_note(rel_path)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(doc.to_dict(), indent=2))
    else:
        click.echo(doc.content, nl=False)


@cli.command("backlinks")
@click.argument("rel_path")
@click.option("--vault", "vault_arg", default=None)
@click.option("--json", "as_json", is_flag=True, default=False)
def backlinks_cmd(rel_path: str, vault_arg: str | None, as_json: bool) -> None:
    """List incoming [[wikilinks]], outgoing links, and unlinked mentions."""
    _, vc = _resolve_vault_context(vault_arg)
    idx = MarkdownIndex(vc.path)
    idx.sync_vault()
    payload = idx.get_backlinks(rel_path)
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    click.echo(f"Backlinks for {payload['path']} ({len(payload['backlinks'])}):")
    for bl in payload["backlinks"]:
        click.echo(f"  <- {bl['source_path']}:{bl['line_number']}  {bl['context']}")


@cli.command("daily")
@click.argument("date_str", default="today")
@click.option("--vault", "vault_arg", default=None)
@click.option("--create/--no-create", default=True)
@click.option("--append", "append_text", default=None, help="Atomically append a line/task to the Daily Note.")
@click.option("--json", "as_json", is_flag=True, default=False)
def daily_cmd(
    date_str: str,
    vault_arg: str | None,
    create: bool,
    append_text: str | None,
    as_json: bool,
) -> None:
    """Open, create from template, or append to a YYYY-MM-DD.md Daily Note."""
    _, vc = _resolve_vault_context(vault_arg)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path)
    cal = CalendarEngine(fs, idx, daily_folder=vc.daily_folder, templates_folder=vc.templates_folder)
    try:
        target_date = cal.parse_date(date_str)
        doc, created = cal.get_or_create_daily_note(target_date, create_if_missing=create)
        if append_text:
            sep = "" if doc.content.endswith("\n") else "\n"
            doc = fs.write_note(doc.path, f"{doc.content}{sep}{append_text}\n", expected_etag=doc.etag)
            idx.index_file(doc.path)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps({"created": created, **doc.to_dict()}, indent=2))
    else:
        click.echo(doc.content, nl=False)


@cli.command("tasks")
@click.option("--vault", "vault_arg", default=None)
@click.option("--status", type=click.Choice(["open", "done", "all"]), default="open", show_default=True)
@click.option("--tag", default=None, help="Filter tasks by #tag.")
@click.option("--folder", default=None, help="Filter tasks by folder prefix.")
@click.option("--json", "as_json", is_flag=True, default=False)
def tasks_cmd(
    vault_arg: str | None,
    status: str,
    tag: str | None,
    folder: str | None,
    as_json: bool,
) -> None:
    """List `- [ ]` / `- [x]` Markdown tasks rolled up across a vault."""
    _, vc = _resolve_vault_context(vault_arg)
    idx = MarkdownIndex(vc.path)
    idx.sync_vault()
    checked = False if status == "open" else (True if status == "done" else None)
    tasks = idx.list_tasks(checked=checked, tag=tag, folder=folder)
    if as_json:
        click.echo(json.dumps({"vault_id": vc.id, "count": len(tasks), "tasks": tasks}, indent=2))
        return
    click.echo(f"[{vc.id}] tasks ({status})={len(tasks)}")
    for t in tasks:
        mark = "x" if t["checked"] else " "
        click.echo(f"  - [{mark}] {t['path']}:{t['line_number']}  {t['text']}")


@cli.command("query")
@click.argument("expression")
@click.option("--vault", "vault_arg", default=None)
@click.option("--syntax", type=click.Choice(["aim-query", "dataview"]), default="aim-query")
@click.option("--json", "as_json", is_flag=True, default=False)
def query_cmd(expression: str, vault_arg: str | None, syntax: str, as_json: bool) -> None:
    """Run a zero-JS `aim-query` YAML or Obsidian `dataview` DQL query across a vault."""
    _, vc = _resolve_vault_context(vault_arg)
    idx = MarkdownIndex(vc.path)
    idx.sync_vault()
    engine = QueryEngine(idx)
    try:
        res = engine.execute(expression, syntax=syntax)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps(res, indent=2))
        return

    if res["view"] == "tasks":
        for t in res["tasks"]:
            mark = "x" if t["checked"] else " "
            click.echo(f"- [{mark}] {t['path']}:{t['line_number']} {t['text']}")
        return

    cols = res.get("columns", ["title", "path"])
    click.echo(" | ".join(cols))
    click.echo("-" * max(24, len(" | ".join(cols))))
    for r in res.get("rows", []):
        click.echo(" | ".join(str(r.get(c, "")) for c in cols))


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
