"""Harness-agnostic plain-text CLI for A.I.M. MD (`aim-md`)."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import click
import uvicorn

from aim_md import __version__
from aim_md.calendar_engine import CalendarEngine
from aim_md.canvas_engine import CanvasEngine
from aim_md.crypto_aimenc1 import decrypt_file, encrypt_file
from aim_md.main import create_app
from aim_md.markdown_index import MarkdownIndex
from aim_md.mcp_server import build_mcp_server
from aim_md.publish_engine import PublishEngine
from aim_md.query_engine import QueryEngine
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.table_engine import GfmTableEngine
from aim_md.sync_engine import (
    GitSyncTransport,
    LanPeerSyncTransport,
    S3SyncTransport,
    SyncEngine,
    WebDavSyncTransport,
    validate_outbound_http_url,
)
from aim_md.sync_pairing import detect_local_network_endpoints, parse_pairing_code
from aim_md.vault_fs import ConcurrencyConflictError, NoteNotFoundError, VaultFS
from aim_md.vault_registry import VaultConfig, VaultRegistry


def _active_config_path(explicit_config: str | None = None) -> Path | None:
    if explicit_config and explicit_config.strip():
        return Path(explicit_config.strip()).expanduser()
    ctx = click.get_current_context(silent=True)
    while ctx is not None:
        if isinstance(ctx.obj, dict) and ctx.obj.get("config_path"):
            return Path(str(ctx.obj["config_path"])).expanduser()
        ctx = ctx.parent
    return None


def _open_registry(explicit_config: str | None = None) -> VaultRegistry:
    return VaultRegistry(config_path=_active_config_path(explicit_config))


def _resolve_vault_context(
    vault_arg: str | None,
    read_only_override: bool = False,
    config_path: str | None = None,
) -> tuple[VaultRegistry, VaultConfig]:
    reg = _open_registry(config_path)
    if vault_arg:
        try:
            vc = reg.resolve_ephemeral_or_registered(vault_arg, read_only_override=read_only_override)
            return reg, vc
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc

    active = reg.get_active_vault()
    if active is None:
        raise click.ClickException(
            "No active vault registered. Pass --vault <dir> or run `aim-md vaults add <name> <dir>`."
        )
    if read_only_override and not active.read_only:
        active = replace(active, read_only=True)
    return reg, active


@click.group()
@click.version_option(version=__version__, prog_name="aim-md")
@click.option(
    "--config",
    "config_path",
    default=None,
    help="Path to aim-md.yaml vault registry (overrides AIM_MD_CONFIG / ~/.aim/aim-md.yaml).",
)
@click.pass_context
def cli(ctx: click.Context, config_path: str | None) -> None:
    """A.I.M. MD — Sovereign Markdown, Calendar & AI-Native Knowledge OS."""
    ctx.ensure_object(dict)
    if config_path:
        ctx.obj["config_path"] = config_path


@cli.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True, help="Bind host (non-loopback requires AIM_MD_API_TOKEN).")
@click.option("--port", default=8765, show_default=True, type=int, help="HTTP port.")
@click.option("--vault", "vault_path", default=None, help="Optional vault path to register & activate on startup.")
@click.option("--read-only", is_flag=True, default=False, help="Mount --vault in strict read-only mode.")
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
def serve_cmd(
    host: str,
    port: int,
    vault_path: str | None,
    read_only: bool,
    config_path: str | None,
) -> None:
    """Start the local FastAPI vault daemon and Emerald Matrix PWA server."""
    is_loopback = host.strip().lower() in ("127.0.0.1", "localhost", "::1", "[::1]")
    env_token = os.environ.get("AIM_MD_API_TOKEN", "").strip()
    if not is_loopback and len(env_token) < 16:
        raise click.ClickException(
            "Binding aim-md serve to a non-loopback host requires AIM_MD_API_TOKEN (>= 16 characters) in the environment."
        )
    app = create_app(
        config_path=_active_config_path(config_path),
        default_vault_path=vault_path,
        default_vault_read_only=read_only,
        bind_host=host,
    )
    click.echo(f"[A.I.M. MD v{__version__}] Listening on http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")


@cli.group("vaults")
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.pass_context
def vaults_group(ctx: click.Context, config_path: str | None) -> None:
    """Inspect and manage registered Markdown vaults."""
    ctx.ensure_object(dict)
    if config_path:
        ctx.obj["config_path"] = config_path


@vaults_group.command("list")
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def vaults_list(config_path: str | None, as_json: bool) -> None:
    reg = _open_registry(config_path)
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
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def vaults_add(
    name: str,
    path: str,
    daily_folder: str | None,
    read_only: bool,
    activate: bool,
    config_path: str | None,
    as_json: bool,
) -> None:
    reg = _open_registry(config_path)
    try:
        vc = reg.register_vault(
            name=name,
            path=path,
            daily_folder=daily_folder,
            read_only=read_only,
            activate=activate,
        )
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        active = reg.get_active_vault()
        click.echo(
            json.dumps(
                {"vault": vc.to_dict(), "active_vault_id": active.id if active else None},
                indent=2,
            )
        )
    else:
        click.echo(f"Registered vault '{vc.id}' -> {vc.path}")


@vaults_group.command("use")
@click.argument("vault_id")
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
def vaults_use(vault_id: str, config_path: str | None) -> None:
    reg = _open_registry(config_path)
    try:
        vc = reg.set_active_vault(vault_id)
    except KeyError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Active vault: {vc.id} ({vc.path})")


@vaults_group.command("remove")
@click.argument("vault_id")
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def vaults_remove(vault_id: str, config_path: str | None, as_json: bool) -> None:
    """Unregister a vault from aim-md.yaml without modifying files on disk."""
    reg = _open_registry(config_path)
    try:
        reg.unregister_vault(vault_id)
    except KeyError as exc:
        raise click.ClickException(str(exc)) from exc
    active = reg.get_active_vault()
    active_id = active.id if active else None
    if as_json:
        click.echo(json.dumps({"removed": vault_id, "active_vault_id": active_id}, indent=2))
    else:
        click.echo(f"Removed vault '{vault_id}' (active_vault_id={active_id or 'none'})")


@cli.command("index")
@click.option("--vault", "vault_arg", default=None, help="Vault id or folder path.")
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--rebuild", is_flag=True, default=False, help="Force full SQLite FTS5 rebuild.")
@click.option("--semantic", is_flag=True, default=False, help="Also build LanceDB semantic vectors.")
@click.option("--json", "as_json", is_flag=True, default=False)
def index_cmd(
    vault_arg: str | None,
    config_path: str | None,
    rebuild: bool,
    semantic: bool,
    as_json: bool,
) -> None:
    """Incrementally index Markdown files into SQLite FTS5 and optional LanceDB."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    stats = idx.rebuild() if rebuild else idx.sync_vault()
    semantic_chunks = 0
    if semantic:
        sem = SemanticSearchEngine(vc.path, idx, read_only=vc.read_only, meta_dir=fs.meta_dir)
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
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--limit", default=20, show_default=True, type=int)
@click.option("--semantic/--no-semantic", default=True, show_default=True)
@click.option("--json", "as_json", is_flag=True, default=False)
def search_cmd(
    query: str,
    vault_arg: str | None,
    config_path: str | None,
    limit: int,
    semantic: bool,
    as_json: bool,
) -> None:
    """Hybrid LanceDB semantic + SQLite FTS5 search across a vault."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    idx.sync_vault()
    sem = SemanticSearchEngine(vc.path, idx, read_only=vc.read_only, meta_dir=fs.meta_dir)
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
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def read_cmd(rel_path: str, vault_arg: str | None, config_path: str | None, as_json: bool) -> None:
    """Read a Markdown note from disk with strict path containment."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    try:
        doc = fs.read_note(rel_path)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(doc.to_dict(), indent=2))
    else:
        click.echo(doc.content, nl=False)


@cli.command("write")
@click.argument("rel_path")
@click.option("--content", "content_arg", default=None, help="UTF-8 Markdown content to write or append.")
@click.option("--stdin", "from_stdin", is_flag=True, default=False, help="Read Markdown content from standard input.")
@click.option("--append", "append_mode", is_flag=True, default=False, help="Atomically append content to an existing (or new) note.")
@click.option("--expected-etag", default=None, help="Optimistic concurrency SHA-256 ETag guard (exits non-zero on 409 mismatch).")
@click.option("--create-only", is_flag=True, default=False, help="Fail if target note already exists on disk.")
@click.option("--vault", "vault_arg", default=None, help="Vault id or folder path.")
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def write_cmd(
    rel_path: str,
    content_arg: str | None,
    from_stdin: bool,
    append_mode: bool,
    expected_etag: str | None,
    create_only: bool,
    vault_arg: str | None,
    config_path: str | None,
    as_json: bool,
) -> None:
    """Atomically create, update (with SHA-256 ETag guard), or append to a vault Markdown note."""
    if content_arg is not None and from_stdin:
        raise click.ClickException("Specify either --content or --stdin, not both.")
    if content_arg is None and not from_stdin:
        raise click.ClickException("Provide note content via --content <text> or --stdin.")
    if append_mode and create_only:
        raise click.ClickException("Cannot combine --append with --create-only.")

    payload_text = sys.stdin.read() if from_stdin else (content_arg or "")
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)

    try:
        with fs.write_lock():
            if append_mode:
                try:
                    existing = fs.read_note(rel_path)
                    guard_etag = expected_etag if expected_etag is not None else existing.etag
                    sep = (
                        "\n"
                        if (existing.content and not existing.content.endswith("\n") and not payload_text.startswith("\n"))
                        else ""
                    )
                    combined = f"{existing.content}{sep}{payload_text}"
                    doc = fs.write_note(rel_path, combined, expected_etag=guard_etag)
                except NoteNotFoundError as exc:
                    if expected_etag is not None:
                        raise ConcurrencyConflictError(
                            f"Expected ETag {expected_etag!r}, but {rel_path!r} does not exist.",
                            current_etag="",
                            current_content="",
                        ) from exc
                    doc = fs.write_note(rel_path, payload_text, create_only=True)
            else:
                doc = fs.write_note(
                    rel_path,
                    payload_text,
                    expected_etag=expected_etag,
                    create_only=create_only,
                )
            idx.index_file(doc.path)
    except ConcurrencyConflictError as exc:
        raise click.ClickException(f"409 Conflict: {exc} (current_etag={exc.current_etag})") from exc
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps(doc.to_dict(), indent=2))
    else:
        click.echo(f"[{vc.id}] wrote {doc.path} (etag={doc.etag[:12]}… bytes={doc.size_bytes})")


@cli.command("backlinks")
@click.argument("rel_path")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def backlinks_cmd(rel_path: str, vault_arg: str | None, config_path: str | None, as_json: bool) -> None:
    """List incoming [[wikilinks]], outgoing links, and unlinked mentions."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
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
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--create/--no-create", default=True)
@click.option("--append", "append_text", default=None, help="Atomically append a line/task to the Daily Note.")
@click.option("--json", "as_json", is_flag=True, default=False)
def daily_cmd(
    date_str: str,
    vault_arg: str | None,
    config_path: str | None,
    create: bool,
    append_text: str | None,
    as_json: bool,
) -> None:
    """Open, create from template, or append to a YYYY-MM-DD.md Daily Note."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    cal = CalendarEngine(fs, idx, daily_folder=vc.daily_folder, templates_folder=vc.templates_folder)
    try:
        target_date = cal.parse_date(date_str)
        with fs.write_lock():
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
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--status", type=click.Choice(["open", "done", "all"]), default="open", show_default=True)
@click.option("--tag", default=None, help="Filter tasks by #tag.")
@click.option("--folder", default=None, help="Filter tasks by folder prefix.")
@click.option("--json", "as_json", is_flag=True, default=False)
def tasks_cmd(
    vault_arg: str | None,
    config_path: str | None,
    status: str,
    tag: str | None,
    folder: str | None,
    as_json: bool,
) -> None:
    """List `- [ ]` / `- [x]` Markdown tasks rolled up across a vault."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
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
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--syntax", type=click.Choice(["aim-query", "dataview"]), default="aim-query")
@click.option("--json", "as_json", is_flag=True, default=False)
def query_cmd(
    expression: str,
    vault_arg: str | None,
    config_path: str | None,
    syntax: str,
    as_json: bool,
) -> None:
    """Run a zero-JS `aim-query` YAML or Obsidian `dataview` DQL query across a vault."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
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


@cli.group("sync")
def sync_group() -> None:
    """Zero-paywall multi-device sync (`peer`, `webdav`, `s3`, `git`) with optional AIMENC1 E2EE."""


@sync_group.command("status")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def sync_status_cmd(vault_arg: str | None, config_path: str | None, as_json: bool) -> None:
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    engine = SyncEngine(fs, idx)
    status = engine.get_sync_status()
    if as_json:
        click.echo(json.dumps(status, indent=2))
    else:
        click.echo(
            f"[{vc.id}] device={status['device_id']} tracked={status['tracked_files']} "
            f"last_sync={status['last_sync_iso'] or 'never'}"
        )


@sync_group.command("pair-init")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--endpoint", default=None, help="Reachable peer URL (auto-detects Tailscale/LAN IP if omitted).")
@click.option("--port", default=8765, show_default=True, type=int, help="Port used when auto-detecting endpoint.")
@click.option("--encrypt/--no-encrypt", default=True, show_default=True, help="Require AIMENC1 AES-256-GCM wire E2EE.")
@click.option("--save-keyring/--no-save-keyring", default=True, show_default=True, help="Store AIM_MD_SYNC_PASSPHRASE in OS Keyring if set.")
@click.option("--json", "as_json", is_flag=True, default=False)
def sync_pair_init_cmd(
    vault_arg: str | None,
    config_path: str | None,
    endpoint: str | None,
    port: int,
    encrypt: bool,
    save_keyring: bool,
    as_json: bool,
) -> None:
    """Generate a 1-click `aimpair1:` pairing invite code for this vault (headless-friendly)."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    engine = SyncEngine(fs, idx)

    resolved_ep = endpoint
    if not resolved_ep:
        detected = detect_local_network_endpoints(port=port)
        resolved_ep = detected[0]["url"]

    try:
        fs._ensure_writable()
        invite = engine.pairing.create_invite(
            endpoint=resolved_ep,
            vault_id=vc.id,
            vault_name=vc.name,
            encrypt_aimenc1=encrypt,
            validate_url_fn=validate_outbound_http_url,
        )
        env_pw = os.environ.get("AIM_MD_SYNC_PASSPHRASE", "").strip()
        if save_keyring and env_pw:
            engine.credentials.set_secret("passphrase", env_pw)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps(invite, indent=2))
    else:
        click.echo(invite["pairing_code"])


@sync_group.command("pair-join")
@click.argument("pairing_code")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--save-keyring/--no-save-keyring", default=True, show_default=True)
@click.option("--auto-sync/--no-auto-sync", default=True, show_default=True)
@click.option("--json", "as_json", is_flag=True, default=False)
def sync_pair_join_cmd(
    pairing_code: str,
    vault_arg: str | None,
    config_path: str | None,
    save_keyring: bool,
    auto_sync: bool,
    as_json: bool,
) -> None:
    """Pair this vault to a remote device using an `aimpair1:` invite code."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    engine = SyncEngine(fs, idx)
    env_pw = os.environ.get("AIM_MD_SYNC_PASSPHRASE", "").strip() or None
    try:
        parsed = parse_pairing_code(pairing_code, validate_url_fn=validate_outbound_http_url)
        applied = engine.apply_pairing_code(
            raw_code=pairing_code,
            passphrase=env_pw,
            remember_secrets=save_keyring,
            auto_sync_enabled=auto_sync,
        )
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps(applied, indent=2))
    else:
        click.echo(
            f"[{vc.id}] paired -> {parsed['endpoint']} (peer_vault_id={parsed['peer_vault_id']}, e2ee={parsed['encrypt_aimenc1']})"
        )


@sync_group.command("pair-revoke")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
def sync_pair_revoke_cmd(vault_arg: str | None, config_path: str | None) -> None:
    """Revoke any active `aimpair1:` host pairing token for this vault."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    engine = SyncEngine(fs, idx)
    engine.pairing.revoke()
    click.echo(f"[{vc.id}] revoked active host pairing token.")


@sync_group.command("forget-keys")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
def sync_forget_keys_cmd(vault_arg: str | None, config_path: str | None) -> None:
    """Remove all OS Keyring sync credentials stored for this vault."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    engine = SyncEngine(fs, idx)
    engine.credentials.clear_all()
    click.echo(f"[{vc.id}] cleared stored OS Keyring sync credentials.")


@sync_group.command("run")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--transport", type=click.Choice(["peer", "webdav", "s3", "git"]), default=None, help="Transport (defaults to saved vault sync target).")
@click.option("--endpoint", default=None, help="Peer base URL, WebDAV URL, or S3/R2 endpoint.")
@click.option("--peer-vault-id", default=None, help="Target vault ID on LAN/Tailscale peer.")
@click.option("--bucket", default=None, help="S3/R2 bucket name.")
@click.option("--prefix", default=None, help="S3/R2 object prefix.")
@click.option("--region", default=None, help="S3/R2 region.")
@click.option("--remote", "git_remote", default=None)
@click.option("--branch", "git_branch", default=None)
@click.option("--encrypt/--no-encrypt", default=None, help="Enable AIMENC1 AES-256-GCM encryption (defaults to saved target config).")
@click.option("--json", "as_json", is_flag=True, default=False)
def sync_run_cmd(
    vault_arg: str | None,
    config_path: str | None,
    transport: str | None,
    endpoint: str | None,
    peer_vault_id: str | None,
    bucket: str | None,
    prefix: str | None,
    region: str | None,
    git_remote: str | None,
    git_branch: str | None,
    encrypt: bool | None,
    as_json: bool,
) -> None:
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    engine = SyncEngine(fs, idx)
    saved_cfg = engine.load_target_config()

    resolved_transport = (transport or saved_cfg.get("transport") or "peer").strip().lower()
    resolved_endpoint = (endpoint if endpoint is not None else (saved_cfg.get("endpoint") or "")).strip()
    resolved_peer_vid = (peer_vault_id if peer_vault_id is not None else (saved_cfg.get("peer_vault_id") or "")).strip()
    resolved_bucket = (bucket if bucket is not None else (saved_cfg.get("bucket") or "")).strip()
    resolved_prefix = prefix if prefix is not None else (saved_cfg.get("prefix") or "aim-md")
    resolved_region = region if region is not None else (saved_cfg.get("region") or "auto")
    resolved_git_remote = git_remote or saved_cfg.get("git_remote") or "origin"
    resolved_git_branch = git_branch or saved_cfg.get("git_branch") or "main"
    resolved_encrypt = bool(encrypt) if encrypt is not None else bool(saved_cfg.get("encrypt_aimenc1", False))

    if resolved_transport == "git" and resolved_encrypt:
        raise click.ClickException(
            "AIMENC1 transport encryption is not supported with Git sync; use S3, WebDAV, or Peer sync with --encrypt."
        )
    cred = engine.credentials
    passphrase = (
        (os.environ.get("AIM_MD_SYNC_PASSPHRASE") or cred.get_secret("passphrase"))
        if resolved_encrypt
        else None
    )
    if resolved_encrypt and not passphrase:
        raise click.ClickException(
            "AIMENC1 encryption requires AIM_MD_SYNC_PASSPHRASE or a passphrase saved in OS Keyring."
        )

    try:
        if resolved_transport == "git":
            res = GitSyncTransport(
                fs.root,
                remote=resolved_git_remote,
                branch=resolved_git_branch,
                read_only=fs.read_only,
            ).sync(engine.device_id)
            idx.sync_vault()
        elif resolved_transport == "peer":
            if not resolved_endpoint or not resolved_peer_vid:
                raise click.ClickException("--endpoint and --peer-vault-id (or a paired target) are required for peer sync.")
            peer_tok = os.environ.get("AIM_MD_PEER_TOKEN") or cred.get_secret("peer_token")
            tx = LanPeerSyncTransport(resolved_endpoint, resolved_peer_vid, auth_token=peer_tok)
            res = engine.sync_with_peer(tx, passphrase=passphrase)
        elif resolved_transport == "webdav":
            if not resolved_endpoint:
                raise click.ClickException("--endpoint is required for WebDAV sync.")
            tx_dav = WebDavSyncTransport(
                resolved_endpoint,
                username=os.environ.get("AIM_MD_WEBDAV_USER") or cred.get_secret("webdav_user"),
                password=os.environ.get("AIM_MD_WEBDAV_PASS") or cred.get_secret("webdav_pass"),
                bearer_token=os.environ.get("AIM_MD_WEBDAV_TOKEN") or cred.get_secret("webdav_token"),
            )
            res = {"transport": "webdav", **engine.sync_with_transport(tx_dav, passphrase=passphrase)}
        else:
            ak = os.environ.get("AIM_MD_S3_ACCESS_KEY") or cred.get_secret("s3_access_key") or ""
            sk = os.environ.get("AIM_MD_S3_SECRET_KEY") or cred.get_secret("s3_secret_key") or ""
            if not resolved_endpoint or not resolved_bucket or not ak or not sk:
                raise click.ClickException(
                    "S3 sync requires --endpoint, --bucket, and S3 credentials (via OS Keyring or AIM_MD_S3_ACCESS_KEY / AIM_MD_S3_SECRET_KEY)."
                )
            tx_s3 = S3SyncTransport(
                resolved_endpoint,
                resolved_bucket,
                ak,
                sk,
                prefix=resolved_prefix,
                region=resolved_region,
            )
            res = {"transport": "s3", **engine.sync_with_transport(tx_s3, passphrase=passphrase)}
    except click.ClickException:
        raise
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps(res, indent=2))
    else:
        click.echo(json.dumps(res))


@cli.command("encrypt")
@click.argument("input_file")
@click.argument("output_file")
@click.option("--passphrase-env", default="AIM_MD_SYNC_PASSPHRASE", show_default=True)
@click.option("--json", "as_json", is_flag=True, default=False)
def encrypt_cmd(input_file: str, output_file: str, passphrase_env: str, as_json: bool) -> None:
    """Encrypt a file into an AIMENC1 AES-256-GCM envelope (aim-mobile-backup wire compatible)."""
    pw = os.environ.get(passphrase_env, "")
    if not pw:
        raise click.ClickException(f"Environment variable {passphrase_env} is empty or unset.")
    try:
        meta = encrypt_file(input_file, output_file, passphrase=pw)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(meta, indent=2))
    else:
        click.echo(f"Encrypted -> {meta['path']} (sha256={meta['sha256'][:16]}…)")


@cli.command("decrypt")
@click.argument("encrypted_file")
@click.argument("output_file")
@click.option("--passphrase-env", default="AIM_MD_SYNC_PASSPHRASE", show_default=True)
def decrypt_cmd(encrypted_file: str, output_file: str, passphrase_env: str) -> None:
    """Decrypt an AIMENC1 AES-256-GCM envelope."""
    pw = os.environ.get(passphrase_env, "")
    if not pw:
        raise click.ClickException(f"Environment variable {passphrase_env} is empty or unset.")
    try:
        out = decrypt_file(encrypted_file, output_file, passphrase=pw)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Decrypted -> {out}")


@cli.command("publish")
@click.argument("output_dir")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--title", "site_title", default="A.I.M. MD Knowledge Base", show_default=True)
@click.option("--tag", "filter_tag", default=None, help="Only publish notes carrying this #tag.")
@click.option("--folder", "filter_folder", default=None, help="Only publish notes under this folder.")
@click.option(
    "--theme",
    "default_theme",
    type=click.Choice(["emerald", "oled", "light", "navy", "cyber", "amber"]),
    default="emerald",
    show_default=True,
)
@click.option(
    "--all",
    "publish_all",
    is_flag=True,
    default=False,
    help="Export all notes except those marked `publish: false` (default exports only `publish: true` notes when no --tag/--folder is set).",
)
@click.option("--json", "as_json", is_flag=True, default=False)
def publish_cmd(
    output_dir: str,
    vault_arg: str | None,
    config_path: str | None,
    site_title: str,
    filter_tag: str | None,
    filter_folder: str | None,
    default_theme: str,
    publish_all: bool,
    as_json: bool,
) -> None:
    """Export a vault into a zero-paywall 6-theme static HTML site ($0 Obsidian Publish replacement)."""
    reg, vc = _resolve_vault_context(vault_arg, read_only_override=True, config_path=config_path)
    fs = VaultFS(vc.path, read_only=True)
    idx = MarkdownIndex(vc.path, read_only=True, meta_dir=fs.meta_dir)
    publisher = PublishEngine(fs, idx)
    other_roots = [v.root_path for v in reg.list_vaults() if os.path.normcase(v.path) != os.path.normcase(vc.path)]
    try:
        res = publisher.export_site(
            output_dir=output_dir,
            site_title=site_title,
            filter_tag=filter_tag,
            filter_folder=filter_folder,
            default_theme=default_theme,
            publish_all=publish_all,
            protected_roots=other_roots,
        )
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps(res, indent=2))
    else:
        click.echo(
            f"[publish] Exported {res['exported_notes']} notes -> {res['index_html']}"
        )


@cli.group("periodic")
def periodic_group() -> None:
    """Manage Weekly (`YYYY-Www.md`) and Monthly (`YYYY-MM.md`) Periodic Notes & automated rollups."""


@periodic_group.command("weekly")
@click.argument("period_spec", default="this-week")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--refresh-rollup", is_flag=True, default=False, help="Refresh automated rollup block in-place.")
@click.option("--append", "append_text", default=None, help="Atomically append a line or task to the weekly note.")
@click.option("--no-create", is_flag=True, default=False)
@click.option("--json", "as_json", is_flag=True, default=False)
def periodic_weekly_cmd(
    period_spec: str,
    vault_arg: str | None,
    config_path: str | None,
    refresh_rollup: bool,
    append_text: str | None,
    no_create: bool,
    as_json: bool,
) -> None:
    """Open, create, or refresh an ISO-8601 Weekly (`YYYY-Www.md`) Periodic Note."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    idx.sync_vault()
    cal = CalendarEngine(fs, idx, daily_folder=vc.daily_folder, templates_folder=vc.templates_folder)
    try:
        doc, created, rollup = cal.get_or_create_weekly_note(
            period_spec,
            create_if_missing=not no_create,
            refresh_rollup=refresh_rollup,
        )
        if append_text:
            clean_append = append_text.rstrip("\r\n")
            sep = "" if doc.content.endswith("\n") else "\n"
            doc = fs.write_note(doc.path, f"{doc.content}{sep}{clean_append}\n", expected_etag=doc.etag)
            idx.index_file(doc.path)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps({"created": created, "rollup": rollup, **doc.to_dict()}, indent=2))
    else:
        sys.stdout.write(doc.content)


@periodic_group.command("monthly")
@click.argument("period_spec", default="this-month")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--refresh-rollup", is_flag=True, default=False, help="Refresh automated rollup block in-place.")
@click.option("--append", "append_text", default=None, help="Atomically append a line or task to the monthly note.")
@click.option("--no-create", is_flag=True, default=False)
@click.option("--json", "as_json", is_flag=True, default=False)
def periodic_monthly_cmd(
    period_spec: str,
    vault_arg: str | None,
    config_path: str | None,
    refresh_rollup: bool,
    append_text: str | None,
    no_create: bool,
    as_json: bool,
) -> None:
    """Open, create, or refresh a Monthly (`YYYY-MM.md`) Periodic Note."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    idx.sync_vault()
    cal = CalendarEngine(fs, idx, daily_folder=vc.daily_folder, templates_folder=vc.templates_folder)
    try:
        doc, created, rollup = cal.get_or_create_monthly_note(
            period_spec,
            create_if_missing=not no_create,
            refresh_rollup=refresh_rollup,
        )
        if append_text:
            clean_append = append_text.rstrip("\r\n")
            sep = "" if doc.content.endswith("\n") else "\n"
            doc = fs.write_note(doc.path, f"{doc.content}{sep}{clean_append}\n", expected_etag=doc.etag)
            idx.index_file(doc.path)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        click.echo(json.dumps({"created": created, "rollup": rollup, **doc.to_dict()}, indent=2))
    else:
        sys.stdout.write(doc.content)


@cli.group("canvas")
def canvas_group() -> None:
    """Create, inspect, and edit open JSON Canvas 1.0 (`.canvas`) visual boards."""


@canvas_group.command("list")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def canvas_list_cmd(vault_arg: str | None, config_path: str | None, as_json: bool) -> None:
    """List all `.canvas` visual boards in a vault."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    items = CanvasEngine(fs, idx).list_canvases()
    if as_json:
        click.echo(json.dumps({"canvases": items}, indent=2))
    else:
        for item in items:
            click.echo(f"{item['path']}  ({item['node_count']} nodes, {item['edge_count']} edges)")


@canvas_group.command("read")
@click.argument("canvas_path")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
def canvas_read_cmd(canvas_path: str, vault_arg: str | None, config_path: str | None) -> None:
    """Read a `.canvas` board as normalized JSON."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    try:
        board = CanvasEngine(fs, idx).read_canvas(canvas_path)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps(board, indent=2))


@canvas_group.command("create")
@click.argument("canvas_path")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def canvas_create_cmd(canvas_path: str, vault_arg: str | None, config_path: str | None, as_json: bool) -> None:
    """Create a new empty `.canvas` visual board."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    rel = canvas_path if canvas_path.lower().endswith(".canvas") else f"{canvas_path}.canvas"
    try:
        board = CanvasEngine(fs, idx).write_canvas(rel, {"nodes": [], "edges": []}, create_only=True)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(board, indent=2))
    else:
        click.echo(f"Created canvas -> {board['path']}")


@canvas_group.command("add-node")
@click.argument("canvas_path")
@click.option("--type", "node_type", type=click.Choice(["text", "file", "link", "group"]), default="text", show_default=True)
@click.option("--id", "node_id", default=None)
@click.option("--text", "text_val", default="")
@click.option("--file", "file_val", default=None)
@click.option("--url", "url_val", default=None)
@click.option("--label", "label_val", default=None)
@click.option("--x", "x_pos", type=int, default=0, show_default=True)
@click.option("--y", "y_pos", type=int, default=0, show_default=True)
@click.option("--width", type=int, default=260, show_default=True)
@click.option("--height", type=int, default=140, show_default=True)
@click.option("--color", default=None)
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def canvas_add_node_cmd(
    canvas_path: str,
    node_type: str,
    node_id: str | None,
    text_val: str,
    file_val: str | None,
    url_val: str | None,
    label_val: str | None,
    x_pos: int,
    y_pos: int,
    width: int,
    height: int,
    color: str | None,
    vault_arg: str | None,
    config_path: str | None,
    as_json: bool,
) -> None:
    """Add a `text`, `file`, `link`, or `group` node to a `.canvas` board (creating the board if missing)."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    rel = canvas_path if canvas_path.lower().endswith(".canvas") else f"{canvas_path}.canvas"
    spec: dict[str, object] = {
        "type": node_type,
        "x": x_pos,
        "y": y_pos,
        "width": width,
        "height": height,
    }
    if node_id:
        spec["id"] = node_id
    if color:
        spec["color"] = color
    if node_type == "text":
        spec["text"] = text_val
    elif node_type == "file":
        spec["file"] = file_val or ""
    elif node_type == "link":
        spec["url"] = url_val or ""
    elif node_type == "group":
        spec["label"] = label_val or ""
    try:
        board, created_id = CanvasEngine(fs, idx).add_node(rel, spec)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps({"node_id": created_id, "canvas": board}, indent=2))
    else:
        click.echo(created_id)


@canvas_group.command("connect")
@click.argument("canvas_path")
@click.option("--from", "from_node", required=True)
@click.option("--to", "to_node", required=True)
@click.option("--from-side", type=click.Choice(["top", "right", "bottom", "left"]), default="right")
@click.option("--to-side", type=click.Choice(["top", "right", "bottom", "left"]), default="left")
@click.option("--label", default=None)
@click.option("--color", default=None)
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def canvas_connect_cmd(
    canvas_path: str,
    from_node: str,
    to_node: str,
    from_side: str,
    to_side: str,
    label: str | None,
    color: str | None,
    vault_arg: str | None,
    config_path: str | None,
    as_json: bool,
) -> None:
    """Connect two nodes on a `.canvas` visual board with a directed edge."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    rel = canvas_path if canvas_path.lower().endswith(".canvas") else f"{canvas_path}.canvas"
    edge_spec: dict[str, object] = {
        "fromNode": from_node,
        "toNode": to_node,
        "fromSide": from_side,
        "toSide": to_side,
        "toEnd": "arrow",
    }
    if label:
        edge_spec["label"] = label
    if color:
        edge_spec["color"] = color
    try:
        board, edge_id = CanvasEngine(fs, idx).add_edge(rel, edge_spec)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps({"edge_id": edge_id, "canvas": board}, indent=2))
    else:
        click.echo(edge_id)


@cli.group("table")
def table_group() -> None:
    """Format, sort, and evaluate spreadsheet formulas on GFM Markdown tables."""


@table_group.command("list")
@click.argument("note_path")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def table_list_cmd(note_path: str, vault_arg: str | None, config_path: str | None, as_json: bool) -> None:
    """Inspect all GFM tables inside a Markdown note."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    try:
        info = GfmTableEngine(fs, idx).list_tables_in_note(note_path)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(info, indent=2))
    else:
        for t in info["tables"]:
            click.echo(
                f"[table #{t['table_index']}] lines {t['start_line']}-{t['end_line']}: "
                f"{len(t['headers'])} cols x {len(t['rows'])} rows ({', '.join(t['headers'])})"
            )


@table_group.command("format")
@click.argument("note_path")
@click.option("--no-eval", is_flag=True, default=False, help="Format pipe padding without recalculating cell formulas.")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def table_format_cmd(
    note_path: str,
    no_eval: bool,
    vault_arg: str | None,
    config_path: str | None,
    as_json: bool,
) -> None:
    """Auto-align GFM pipes and recalculate `=SUM`/`=AVG`/`=MIN`/`=MAX`/`=COUNT` formulas across a note."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    try:
        res = GfmTableEngine(fs, idx).format_all_tables_in_note(note_path, evaluate_formulas=not no_eval)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(res, indent=2))
    else:
        click.echo(f"[table] Formatted {res['tables_updated']} table(s) in {res['note']['path']}")


@table_group.command("sort")
@click.argument("note_path")
@click.option("--table", "table_index", type=int, default=0, show_default=True)
@click.option("--col", "col_index", type=int, required=True, help="0-indexed column to sort by.")
@click.option("--desc", is_flag=True, default=False)
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--json", "as_json", is_flag=True, default=False)
def table_sort_cmd(
    note_path: str,
    table_index: int,
    col_index: int,
    desc: bool,
    vault_arg: str | None,
    config_path: str | None,
    as_json: bool,
) -> None:
    """Sort a GFM table in-place by column index and recalculate any formulas."""
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    try:
        res = GfmTableEngine(fs, idx).update_table_in_note(
            note_path,
            table_index=table_index,
            sort_column=col_index,
            sort_desc=desc,
            evaluate_formulas=True,
        )
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(res, indent=2))
    else:
        click.echo(f"[table] Sorted table #{table_index} in {res['note']['path']} by col {col_index}")


@cli.command("mcp")
@click.option("--vault", "vault_path", default=None, help="Optional vault directory to activate.")
@click.option("--read-only", is_flag=True, default=False, help="Mount --vault read-only.")
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
def mcp_cmd(vault_path: str | None, read_only: bool, config_path: str | None) -> None:
    """Run the containment-guarded `aim-md-mcp` stdio MCP server for AI agents."""
    server, _ = build_mcp_server(
        config_path=_active_config_path(config_path),
        default_vault_path=vault_path,
        default_vault_read_only=read_only,
    )
    server.run(transport="stdio")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
