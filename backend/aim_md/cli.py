"""Harness-agnostic plain-text CLI for A.I.M. MD (`aim-md`)."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import click
import uvicorn

from aim_md import __version__
from aim_md.calendar_engine import CalendarEngine
from aim_md.crypto_aimenc1 import decrypt_file, encrypt_file
from aim_md.main import create_app
from aim_md.markdown_index import MarkdownIndex
from aim_md.mcp_server import build_mcp_server
from aim_md.publish_engine import PublishEngine
from aim_md.query_engine import QueryEngine
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.sync_engine import (
    GitSyncTransport,
    LanPeerSyncTransport,
    S3SyncTransport,
    SyncEngine,
    WebDavSyncTransport,
)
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

    payload_text = click.get_text_stream("stdin").read() if from_stdin else (content_arg or "")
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


@sync_group.command("run")
@click.option("--vault", "vault_arg", default=None)
@click.option("--config", "config_path", default=None, help="Path to aim-md.yaml vault registry.")
@click.option("--transport", type=click.Choice(["peer", "webdav", "s3", "git"]), required=True)
@click.option("--endpoint", default="", help="Peer base URL, WebDAV URL, or S3/R2 endpoint.")
@click.option("--peer-vault-id", default="", help="Target vault ID on LAN/Tailscale peer.")
@click.option("--bucket", default="", help="S3/R2 bucket name.")
@click.option("--prefix", default="aim-md", show_default=True, help="S3/R2 object prefix.")
@click.option("--region", default="auto", show_default=True, help="S3/R2 region.")
@click.option("--remote", "git_remote", default="origin", show_default=True)
@click.option("--branch", "git_branch", default="main", show_default=True)
@click.option("--encrypt/--no-encrypt", default=False, help="Enable AIMENC1 AES-256-GCM encryption.")
@click.option("--json", "as_json", is_flag=True, default=False)
def sync_run_cmd(
    vault_arg: str | None,
    config_path: str | None,
    transport: str,
    endpoint: str,
    peer_vault_id: str,
    bucket: str,
    prefix: str,
    region: str,
    git_remote: str,
    git_branch: str,
    encrypt: bool,
    as_json: bool,
) -> None:
    _, vc = _resolve_vault_context(vault_arg, config_path=config_path)
    fs = VaultFS(vc.path, read_only=vc.read_only)
    idx = MarkdownIndex(vc.path, read_only=vc.read_only, meta_dir=fs.meta_dir)
    engine = SyncEngine(fs, idx)
    if transport == "git" and encrypt:
        raise click.ClickException(
            "AIMENC1 transport encryption is not supported with Git sync; use S3, WebDAV, or Peer sync with --encrypt."
        )
    passphrase = os.environ.get("AIM_MD_SYNC_PASSPHRASE") if encrypt else None
    if encrypt and not passphrase:
        raise click.ClickException("Set AIM_MD_SYNC_PASSPHRASE environment variable when --encrypt is used.")

    try:
        if transport == "git":
            res = GitSyncTransport(
                fs.root,
                remote=git_remote,
                branch=git_branch,
                read_only=fs.read_only,
            ).sync(engine.device_id)
            idx.sync_vault()
        elif transport == "peer":
            if not endpoint or not peer_vault_id:
                raise click.ClickException("--endpoint and --peer-vault-id are required for peer sync.")
            tx = LanPeerSyncTransport(endpoint, peer_vault_id, auth_token=os.environ.get("AIM_MD_PEER_TOKEN"))
            res = engine.sync_with_peer(tx, passphrase=passphrase)
        elif transport == "webdav":
            if not endpoint:
                raise click.ClickException("--endpoint is required for WebDAV sync.")
            tx_dav = WebDavSyncTransport(
                endpoint,
                username=os.environ.get("AIM_MD_WEBDAV_USER"),
                password=os.environ.get("AIM_MD_WEBDAV_PASS"),
                bearer_token=os.environ.get("AIM_MD_WEBDAV_TOKEN"),
            )
            res = {"transport": "webdav", **engine.sync_with_transport(tx_dav, passphrase=passphrase)}
        else:
            ak = os.environ.get("AIM_MD_S3_ACCESS_KEY", "")
            sk = os.environ.get("AIM_MD_S3_SECRET_KEY", "")
            if not endpoint or not bucket or not ak or not sk:
                raise click.ClickException(
                    "S3 sync requires --endpoint, --bucket, AIM_MD_S3_ACCESS_KEY, and AIM_MD_S3_SECRET_KEY."
                )
            tx_s3 = S3SyncTransport(endpoint, bucket, ak, sk, prefix=prefix, region=region)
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
