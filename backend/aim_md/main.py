"""FastAPI local vault daemon + WebSocket live-reload + SPA PWA host."""

from __future__ import annotations

import asyncio
import base64
from dataclasses import replace
import hmac
import html
import logging
import os
import re
import secrets
import threading
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from aim_md import __version__
from aim_md.ai_assistant import AiVaultAssistant
from aim_md.calendar_engine import CalendarEngine
from aim_md.canvas_engine import CanvasEngine
from aim_md.crypto_aimenc1 import AIMENC1Error, MAX_UNTRUSTED_PBKDF2_ITERATIONS, decrypt_bytes, encrypt_bytes
from aim_md.fs_browser import browse_host_directory, create_host_subdirectory
from aim_md.kanban_engine import KanbanEngine
from aim_md.markdown_index import MarkdownIndex, compute_fenced_line_numbers
from aim_md.media_bridge import STREAM_CHUNK_BYTES, MediaBridge
from aim_md.publish_engine import PublishEngine
from aim_md.query_engine import QueryEngine
from aim_md.semantic_search import EmbedFn, SemanticSearchEngine
from aim_md.table_engine import GfmTableEngine, TableAlignment
from aim_md.sync_engine import (
    GitSyncTransport,
    LanPeerSyncTransport,
    S3SyncTransport,
    SyncEngine,
    WebDavSyncTransport,
    validate_outbound_http_url,
)
from aim_md.sync_pairing import detect_local_network_endpoints, parse_pairing_code
from aim_md.vault_fs import (
    ConcurrencyConflictError,
    NoteNotFoundError,
    PathContainmentError,
    ReadOnlyVaultError,
    VaultFS,
    VaultWatcher,
    compute_etag,
)
from aim_md.vault_registry import VaultConfig, VaultRegistry


TASK_TOGGLE_RE = re.compile(r"^([ \t]*[-*+][ \t]+\[)([ xX/\-])(\].*)$")
logger = logging.getLogger("aim_md.daemon")


class RegisterVaultRequest(BaseModel):
    name: str
    path: str
    daily_folder: str | None = None
    templates_folder: str = "Templates"
    read_only: bool = False
    activate: bool = True


class CreateHostFolderRequest(BaseModel):
    parent_path: str
    name: str


class WriteNoteRequest(BaseModel):
    path: str
    content: str
    expected_etag: str | None = None
    create_only: bool = False


class ConflictCopyRequest(BaseModel):
    path: str
    content: str
    device_tag: str = "web"


class ToggleTaskRequest(BaseModel):
    path: str
    line_number: int = Field(ge=1)
    expected_etag: str | None = None


class ExpandTemplateRequest(BaseModel):
    template: str
    date: str | None = None
    title: str | None = None


class ExecuteQueryRequest(BaseModel):
    query: str
    syntax: str = "aim-query"


class KanbanMoveRequest(BaseModel):
    path: str
    card_line_number: int = Field(ge=1)
    target_column_index: int = Field(ge=0)
    target_position: int | None = None
    expected_etag: str | None = None


class KanbanAddCardRequest(BaseModel):
    path: str
    column_index: int = Field(ge=0)
    text: str
    checked: bool = False
    expected_etag: str | None = None


class KanbanAddColumnRequest(BaseModel):
    path: str
    title: str
    expected_etag: str | None = None


class MergeDraftRequest(BaseModel):
    path: str
    draft_content: str
    base_etag: str | None = None
    base_content: str | None = None
    device_id: str | None = None


class PeerPushNoteRequest(BaseModel):
    path: str
    content: str | None = None
    base_content: str | None = None
    encrypted: bool = False
    aimenc1_b64: str | None = None
    base_aimenc1_b64: str | None = None
    device_id: str = "peer"


class PeerPushAttachmentRequest(BaseModel):
    path: str
    encrypted: bool = False
    data_b64: str | None = None
    aimenc1_b64: str | None = None
    sha256: str | None = None
    device_id: str = "peer"


class SyncTargetConfigRequest(BaseModel):
    transport: str = "peer"
    endpoint: str = ""
    peer_vault_id: str = ""
    bucket: str = ""
    prefix: str = "aim-md"
    region: str = "auto"
    git_remote: str = "origin"
    git_branch: str = "main"
    encrypt_aimenc1: bool = False
    auto_sync_enabled: bool = False
    auto_sync_interval_sec: int = Field(default=120, ge=30, le=3600)
    device_id: str = ""


class SyncRunRequest(BaseModel):
    transport: str | None = None
    endpoint: str | None = None
    peer_vault_id: str | None = None
    bucket: str | None = None
    prefix: str | None = None
    region: str | None = None
    git_remote: str | None = None
    git_branch: str | None = None
    encrypt_aimenc1: bool | None = None
    auto_sync_enabled: bool | None = None
    auto_sync_interval_sec: int | None = None
    remember_secrets: bool = False
    passphrase: str | None = None
    auth_token: str | None = None
    username: str | None = None
    password: str | None = None
    access_key_id: str | None = None
    secret_access_key: str | None = None


class CreatePairingInviteRequest(BaseModel):
    endpoint: str
    encrypt_aimenc1: bool = True
    passphrase: str | None = None
    remember_secrets: bool = True


class ApplyPairingCodeRequest(BaseModel):
    pairing_code: str
    passphrase: str | None = None
    remember_secrets: bool = True
    auto_sync_enabled: bool = True
    auto_sync_interval_sec: int = Field(default=120, ge=30, le=3600)


class SaveSyncCredentialsRequest(BaseModel):
    passphrase: str | None = None
    auth_token: str | None = None
    username: str | None = None
    password: str | None = None
    access_key_id: str | None = None
    secret_access_key: str | None = None


class AiConfigRequest(BaseModel):
    provider: str = "ollama"
    base_url: str = "http://127.0.0.1:11434"
    model: str = "llama3.2"
    keyring_key: str = "openai-api-key"


class AiNoteActionRequest(BaseModel):
    path: str
    ephemeral_token: str | None = None


class AiApplyLinksRequest(BaseModel):
    path: str
    target_paths: list[str]
    expected_etag: str | None = None


class AiAskRequest(BaseModel):
    question: str
    limit: int = Field(default=5, ge=1, le=20)
    ephemeral_token: str | None = None


class PublishSiteRequest(BaseModel):
    output_dir: str
    site_title: str = "A.I.M. MD Knowledge Base"
    filter_tag: str | None = None
    filter_folder: str | None = None
    default_theme: str = "emerald"
    publish_all: bool = False


class WriteCanvasRequest(BaseModel):
    path: str
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)
    expected_etag: str | None = None
    create_only: bool = False


class UpdateTableRequest(BaseModel):
    path: str
    table_index: int = Field(default=0, ge=0)
    headers: list[str] | None = None
    alignments: list[TableAlignment] | None = None
    rows: list[list[str]] | None = None
    sort_column: int | None = None
    sort_desc: bool = False
    evaluate_formulas: bool = True
    expected_etag: str | None = None


class FormatTablesRequest(BaseModel):
    path: str
    evaluate_formulas: bool = True
    expected_etag: str | None = None


class VaultRuntime:
    """Per-vault runtime bundle holding VaultFS, SQLite FTS5, Calendar, Canvas, Tables, LanceDB, and Watchdog."""

    def __init__(self, config: VaultConfig, loop: asyncio.AbstractEventLoop | None, embed_fn: EmbedFn | None = None) -> None:
        self.config = config
        self.fs = VaultFS(config.path, read_only=config.read_only)
        self.index = MarkdownIndex(config.path, read_only=config.read_only, meta_dir=self.fs.meta_dir)
        self.index.sync_vault()
        self.calendar = CalendarEngine(
            self.fs,
            self.index,
            daily_folder=config.daily_folder,
            templates_folder=config.templates_folder,
        )
        self.canvas = CanvasEngine(self.fs, self.index)
        self.tables = GfmTableEngine(self.fs, self.index)
        self.semantic = SemanticSearchEngine(
            config.path,
            self.index,
            embed_fn=embed_fn,
            read_only=config.read_only,
            meta_dir=self.fs.meta_dir,
        )
        self.query = QueryEngine(self.index)
        self.kanban = KanbanEngine(self.fs, self.index)
        self.media = MediaBridge(self.fs)
        self.sync = SyncEngine(self.fs, self.index)
        self.ai = AiVaultAssistant(self.fs, self.index, self.semantic)
        self.publisher = PublishEngine(self.fs, self.index)
        self.subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._loop = loop
        self.watcher = VaultWatcher(config.path, on_change=self._on_fs_event)

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self.watcher.start()

    def stop(self) -> None:
        self.watcher.stop()

    def _on_fs_event(self, event_type: str, rel_path: str) -> None:
        is_md = rel_path.lower().endswith((".md", ".markdown"))
        try:
            if event_type == "dir_changed":
                self.index.sync_vault()
            elif event_type == "deleted":
                if is_md:
                    self.index.remove_file(rel_path)
                    self.semantic.remove_note(rel_path)
            else:
                if is_md and not self.fs.is_recent_self_write(rel_path):
                    self.index.index_file(rel_path)
                    self.semantic.upsert_note(rel_path)
        except Exception as exc:
            logger.warning("Watchdog index sync failed for %s (%s): %s", rel_path, event_type, exc)

        if self._loop is not None and self.subscribers:
            payload = {"type": "vault_change", "event": event_type, "path": rel_path, "vault_id": self.config.id}
            for q in list(self.subscribers):
                self._loop.call_soon_threadsafe(self._push_queue_safe, q, payload)

    @staticmethod
    def _push_queue_safe(q: asyncio.Queue[dict[str, Any]], payload: dict[str, Any]) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass


def _translate_vault_error(exc: Exception) -> HTTPException:
    if isinstance(exc, PathContainmentError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ReadOnlyVaultError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, NoteNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ConcurrencyConflictError):
        return HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "current_etag": exc.current_etag,
                "current_content": exc.current_content,
            },
        )
    return HTTPException(status_code=400, detail=str(exc))


DEFAULT_ALLOWED_ORIGIN_RE = re.compile(
    r"^(https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?|tauri://localhost|https?://tauri\.localhost)$",
    re.IGNORECASE,
)


def _const_eq(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def _same_http_origin(url_a: str | None, url_b: str | None) -> bool:
    if not url_a or not url_b:
        return False
    pa = urlsplit(url_a.strip())
    pb = urlsplit(url_b.strip())
    if not pa.scheme or not pb.scheme or not pa.hostname or not pb.hostname:
        return False
    port_a = pa.port or (443 if pa.scheme.lower() == "https" else 80)
    port_b = pb.port or (443 if pb.scheme.lower() == "https" else 80)
    return pa.scheme.lower() == pb.scheme.lower() and pa.hostname.lower() == pb.hostname.lower() and port_a == port_b


def create_app(
    config_path: Path | str | None = None,
    default_vault_path: Path | str | None = None,
    default_vault_read_only: bool = False,
    embed_fn: EmbedFn | None = None,
    frontend_dist: Path | None = None,
    api_token: str | None = None,
    bind_host: str = "127.0.0.1",
) -> FastAPI:
    env_api_token = os.environ.get("AIM_MD_API_TOKEN", "").strip()
    resolved_api_token = (api_token.strip() if api_token and api_token.strip() else env_api_token) or secrets.token_urlsafe(32)
    is_loopback_bind = bind_host.strip().lower() in ("127.0.0.1", "localhost", "::1", "[::1]")
    extra_origins = [
        o.strip().rstrip("/")
        for o in os.environ.get("AIM_MD_ALLOWED_ORIGINS", "").split(",")
        if o.strip()
    ]

    def _is_allowed_origin(origin: str | None) -> bool:
        if not origin:
            return True
        clean = origin.strip().rstrip("/")
        if DEFAULT_ALLOWED_ORIGIN_RE.match(clean):
            return True
        return any(clean.lower() == eo.lower() for eo in extra_origins)

    def _extract_bearer(authorization: str | None) -> str | None:
        if not authorization:
            return None
        parts = authorization.strip().split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
        return None
    registry = VaultRegistry(config_path=config_path)
    ephemeral_overrides: dict[str, VaultConfig] = {}
    ephemeral_active_id: list[str | None] = [None]
    force_daemon_read_only = bool(default_vault_read_only)

    if default_vault_path is not None:
        vp = Path(default_vault_path).expanduser().resolve()
        if force_daemon_read_only:
            evc = registry.resolve_ephemeral_or_registered(str(vp), read_only_override=True)
            ephemeral_overrides[evc.id] = evc
            ephemeral_active_id[0] = evc.id
        else:
            registry.register_vault(
                name=vp.name,
                path=vp,
                read_only=False,
                activate=True,
            )

    def _apply_ro(vc: VaultConfig) -> VaultConfig:
        if force_daemon_read_only and not vc.read_only:
            return replace(vc, read_only=True)
        return vc

    def _effective_get_vault(vault_id: str) -> VaultConfig | None:
        if vault_id in ephemeral_overrides:
            return _apply_ro(ephemeral_overrides[vault_id])
        vc = registry.get_vault(vault_id)
        return _apply_ro(vc) if vc is not None else None

    def _effective_list_vaults() -> list[VaultConfig]:
        items = [_apply_ro(ephemeral_overrides.get(v.id, v)) for v in registry.list_vaults()]
        seen_ids = {v.id for v in items}
        for eid, ev in ephemeral_overrides.items():
            if eid not in seen_ids:
                items.append(_apply_ro(ev))
        return items

    def _effective_active_vault() -> VaultConfig | None:
        if ephemeral_active_id[0] and ephemeral_active_id[0] in ephemeral_overrides:
            return _apply_ro(ephemeral_overrides[ephemeral_active_id[0]])
        act = registry.get_active_vault()
        if act is None:
            return None
        if act.id in ephemeral_overrides:
            return _apply_ro(ephemeral_overrides[act.id])
        return _apply_ro(act)

    runtimes: dict[str, VaultRuntime] = {}
    runtimes_lock = threading.RLock()
    loop_holder: dict[str, asyncio.AbstractEventLoop | None] = {"loop": None}

    def get_runtime(vault_id: str) -> VaultRuntime:
        vc = _effective_get_vault(vault_id)
        if vc is None:
            raise HTTPException(status_code=404, detail=f"Unknown vault: {vault_id}")
        if not vc.root_path.exists():
            raise HTTPException(status_code=503, detail=f"Vault root directory is unavailable: {vc.path}")
        with runtimes_lock:
            rt = runtimes.get(vault_id)
            if rt is None or rt.config.read_only != vc.read_only or rt.config.path != vc.path:
                if rt is not None:
                    rt.stop()
                rt = VaultRuntime(vc, loop=loop_holder["loop"], embed_fn=embed_fn)
                if loop_holder["loop"] is not None:
                    rt.start(loop_holder["loop"])
                runtimes[vault_id] = rt
            return rt

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        loop = asyncio.get_running_loop()
        loop_holder["loop"] = loop
        with runtimes_lock:
            for vc in _effective_list_vaults():
                if vc.root_path.exists():
                    rt = VaultRuntime(vc, loop=loop, embed_fn=embed_fn)
                    rt.start(loop)
                    runtimes[vc.id] = rt
        try:
            yield
        finally:
            with runtimes_lock:
                for rt in list(runtimes.values()):
                    rt.stop()
                runtimes.clear()

    app = FastAPI(
        title="A.I.M. MD Local Vault Daemon",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.api_token = resolved_api_token

    @app.middleware("http")
    async def enforce_origin_and_daemon_auth(request: Request, call_next):
        path = request.url.path
        origin = request.headers.get("origin")

        if path.startswith("/api/"):
            if origin and not _is_allowed_origin(origin):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Cross-origin request rejected by A.I.M. MD origin policy."},
                )
            if request.method == "OPTIONS" or path == "/api/health" or "/sync/peer/" in path:
                return await call_next(request)

            candidate = _extract_bearer(request.headers.get("authorization")) or request.headers.get("x-aim-md-token")
            if not candidate and request.method in ("GET", "HEAD") and path.endswith("/media/raw"):
                candidate = request.query_params.get("token") or request.cookies.get("aim_md_session")

            if not _const_eq(candidate, resolved_api_token):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Missing or invalid A.I.M. MD daemon Bearer token."},
                    headers={"WWW-Authenticate": "Bearer"},
                )

        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=extra_origins,
        allow_origin_regex=DEFAULT_ALLOWED_ORIGIN_RE.pattern,
        allow_credentials=True,
        allow_methods=["GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "If-Match",
            "Range",
            "X-Aim-Md-Token",
            "X-Aim-Ephemeral-Token",
            "X-Aim-Peer-Encrypted",
        ],
        expose_headers=["ETag", "Content-Range", "Accept-Ranges"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        active = _effective_active_vault()
        return {
            "status": "ok",
            "service": "aim-md",
            "version": __version__,
            "active_vault_id": active.id if active else None,
            "vault_count": len(_effective_list_vaults()),
        }

    @app.get("/api/vaults")
    def list_vaults() -> dict[str, Any]:
        active = _effective_active_vault()
        return {
            "active_vault_id": active.id if active else None,
            "vaults": [v.to_dict() for v in _effective_list_vaults()],
        }

    def _require_dynamic_vault_mutation_allowed() -> None:
        if force_daemon_read_only:
            raise HTTPException(
                status_code=403,
                detail="Vault registry mutation is disabled while daemon is running in --read-only mode.",
            )
        allow_dyn = os.environ.get("AIM_MD_ALLOW_DYNAMIC_VAULTS", "").strip().lower() in ("1", "true", "yes")
        if not is_loopback_bind and not allow_dyn:
            raise HTTPException(
                status_code=403,
                detail="Dynamic vault mounting over non-loopback HTTP is disabled unless AIM_MD_ALLOW_DYNAMIC_VAULTS=1.",
            )

    @app.get("/api/fs/browse")
    def browse_filesystem(
        path: str | None = Query(default=None),
        show_hidden: bool = Query(default=False),
    ) -> dict[str, Any]:
        _require_dynamic_vault_mutation_allowed()
        try:
            return browse_host_directory(raw_path=path, show_hidden=show_hidden)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/fs/mkdir")
    def make_filesystem_folder(req: CreateHostFolderRequest) -> dict[str, Any]:
        _require_dynamic_vault_mutation_allowed()
        try:
            return create_host_subdirectory(req.parent_path, req.name)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/vaults")
    def register_vault(req: RegisterVaultRequest) -> dict[str, Any]:
        _require_dynamic_vault_mutation_allowed()
        try:
            vc = registry.register_vault(
                name=req.name,
                path=req.path,
                daily_folder=req.daily_folder,
                templates_folder=req.templates_folder,
                read_only=req.read_only,
                activate=req.activate,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        ephemeral_overrides.pop(vc.id, None)
        if req.activate:
            ephemeral_active_id[0] = None
        with runtimes_lock:
            if vc.id in runtimes:
                runtimes.pop(vc.id).stop()
        get_runtime(vc.id)
        active = _effective_active_vault()
        return {"vault": vc.to_dict(), "active_vault_id": active.id if active else None}

    @app.post("/api/vaults/{vault_id}/activate")
    def activate_vault(vault_id: str) -> dict[str, Any]:
        if vault_id in ephemeral_overrides and registry.get_vault(vault_id) is None:
            ephemeral_active_id[0] = vault_id
            evc = _apply_ro(ephemeral_overrides[vault_id])
            get_runtime(evc.id)
            return {"active_vault_id": evc.id, "vault": evc.to_dict()}
        try:
            vc = _apply_ro(registry.set_active_vault(vault_id))
            ephemeral_active_id[0] = None
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        get_runtime(vc.id)
        return {"active_vault_id": vc.id, "vault": vc.to_dict()}

    @app.delete("/api/vaults/{vault_id}")
    def remove_vault(vault_id: str) -> dict[str, Any]:
        _require_dynamic_vault_mutation_allowed()
        with runtimes_lock:
            if vault_id in runtimes:
                runtimes.pop(vault_id).stop()
        ephemeral_overrides.pop(vault_id, None)
        if ephemeral_active_id[0] == vault_id:
            ephemeral_active_id[0] = None
        try:
            registry.unregister_vault(vault_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        active = _effective_active_vault()
        return {"removed": vault_id, "active_vault_id": active.id if active else None}

    @app.get("/api/vaults/{vault_id}/tree")
    def vault_tree(vault_id: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return rt.fs.build_tree()

    @app.get("/api/vaults/{vault_id}/notes")
    def read_note(vault_id: str, response: Response, path: str = Query(...)) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            doc = rt.fs.read_note(path)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        meta = rt.index.get_note_metadata(doc.path)
        if meta is None:
            rt.index.index_file(doc.path)
            meta = rt.index.get_note_metadata(doc.path) or {"title": Path(doc.path).stem, "frontmatter": {}, "tags": []}
        outline = rt.index.get_outline(doc.path)
        response.headers["ETag"] = f'"{doc.etag}"'
        return {
            **doc.to_dict(),
            "title": meta["title"],
            "frontmatter": meta["frontmatter"],
            "tags": meta["tags"],
            "headings": outline["headings"],
            "tasks": outline["tasks"],
        }

    @app.put("/api/vaults/{vault_id}/notes")
    def write_note(
        vault_id: str,
        req: WriteNoteRequest,
        response: Response,
        if_match: str | None = Header(default=None, alias="If-Match"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        expected = req.expected_etag if req.expected_etag is not None else if_match
        try:
            doc = rt.fs.write_note(
                req.path,
                req.content,
                expected_etag=expected,
                create_only=req.create_only,
            )
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        rt.index.index_file(doc.path)
        rt.semantic.upsert_note(doc.path)
        meta = rt.index.get_note_metadata(doc.path) or {"title": Path(doc.path).stem, "frontmatter": {}, "tags": []}
        outline = rt.index.get_outline(doc.path)
        response.headers["ETag"] = f'"{doc.etag}"'
        return {
            **doc.to_dict(),
            "title": meta["title"],
            "frontmatter": meta["frontmatter"],
            "tags": meta["tags"],
            "headings": outline["headings"],
            "tasks": outline["tasks"],
        }

    @app.post("/api/vaults/{vault_id}/notes/conflict-copy")
    def create_conflict_copy(vault_id: str, req: ConflictCopyRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            doc = rt.fs.save_conflict_copy(req.path, req.content, device_tag=req.device_tag)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        rt.index.index_file(doc.path)
        return doc.to_dict()

    @app.delete("/api/vaults/{vault_id}/notes")
    def delete_note(
        vault_id: str,
        path: str = Query(...),
        expected_etag: str | None = Query(default=None),
        if_match: str | None = Header(default=None, alias="If-Match"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        effective_etag = expected_etag if expected_etag is not None else if_match
        try:
            canonical_deleted = rt.fs.delete_note(path, expected_etag=effective_etag)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        rt.index.remove_file(canonical_deleted)
        rt.semantic.remove_note(canonical_deleted)
        return {"deleted": canonical_deleted}

    @app.post("/api/vaults/{vault_id}/notes/toggle-task")
    def toggle_task(vault_id: str, req: ToggleTaskRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        with rt.fs.write_lock():
            try:
                doc = rt.fs.read_note(req.path)
            except Exception as exc:
                raise _translate_vault_error(exc) from exc

            expected = req.expected_etag if req.expected_etag is not None else doc.etag
            lines = doc.content.splitlines(keepends=True)
            idx_line = req.line_number - 1
            if idx_line < 0 or idx_line >= len(lines):
                raise HTTPException(status_code=400, detail=f"Line {req.line_number} out of range")
            if req.line_number in compute_fenced_line_numbers(doc.content):
                raise HTTPException(
                    status_code=400,
                    detail=f"Line {req.line_number} is inside a fenced code block and cannot be toggled",
                )

            raw_line = lines[idx_line]
            line_ending = "\r\n" if raw_line.endswith("\r\n") else ("\n" if raw_line.endswith("\n") else "")
            stripped = raw_line[:-len(line_ending)] if line_ending else raw_line
            m = TASK_TOGGLE_RE.match(stripped)
            if not m:
                raise HTTPException(status_code=400, detail=f"Line {req.line_number} is not a Markdown checkbox task")

            next_char = " " if m.group(2).lower() == "x" else "x"
            lines[idx_line] = f"{m.group(1)}{next_char}{m.group(3)}{line_ending}"
            new_content = "".join(lines)

            try:
                updated = rt.fs.write_note(doc.path, new_content, expected_etag=expected)
            except Exception as exc:
                raise _translate_vault_error(exc) from exc
            rt.index.index_file(updated.path)
            outline = rt.index.get_outline(updated.path)
            return {**updated.to_dict(), "tasks": outline["tasks"]}

    @app.get("/api/vaults/{vault_id}/backlinks")
    def note_backlinks(vault_id: str, path: str = Query(...)) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return rt.index.get_backlinks(path)

    @app.get("/api/vaults/{vault_id}/outline")
    def note_outline(vault_id: str, path: str = Query(...)) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return rt.index.get_outline(path)

    @app.get("/api/vaults/{vault_id}/graph")
    def vault_graph(
        vault_id: str,
        center: str | None = Query(default=None),
        depth: int = Query(default=2, ge=1, le=5),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return rt.index.get_graph(center_path=center, depth=depth)

    @app.get("/api/vaults/{vault_id}/tags")
    def vault_tags(vault_id: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return {"tags": rt.index.list_tags()}

    @app.get("/api/vaults/{vault_id}/tasks")
    def vault_tasks(
        vault_id: str,
        checked: bool | None = Query(default=None),
        tag: str | None = Query(default=None),
        folder: str | None = Query(default=None),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return {"tasks": rt.index.list_tasks(checked=checked, tag=tag, folder=folder)}

    @app.get("/api/vaults/{vault_id}/calendar")
    def calendar_month(
        vault_id: str,
        year: int | None = Query(default=None),
        month: int | None = Query(default=None),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        today = date.today()
        y = year if year is not None else today.year
        m = month if month is not None else today.month
        try:
            return rt.calendar.get_month_view(y, m)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/vaults/{vault_id}/calendar/daily/{date_str}")
    def read_daily_note(vault_id: str, date_str: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            target_date = rt.calendar.parse_date(date_str)
            doc, created = rt.calendar.get_or_create_daily_note(target_date, create_if_missing=False)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        return {"created": created, "date": target_date.isoformat(), "note": doc.to_dict()}

    @app.post("/api/vaults/{vault_id}/calendar/daily/{date_str}")
    def open_or_create_daily_note(vault_id: str, date_str: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            target_date = rt.calendar.parse_date(date_str)
            doc, created = rt.calendar.get_or_create_daily_note(target_date, create_if_missing=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        return {"created": created, "date": target_date.isoformat(), "note": doc.to_dict()}

    @app.get("/api/vaults/{vault_id}/calendar/weekly/{spec}")
    def read_weekly_note(vault_id: str, spec: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            doc, created, rollup = rt.calendar.get_or_create_weekly_note(spec, create_if_missing=False)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        return {"created": created, "period": rollup["period"], "rollup": rollup, "note": doc.to_dict()}

    @app.post("/api/vaults/{vault_id}/calendar/weekly/{spec}")
    def open_or_create_weekly_note(
        vault_id: str,
        spec: str,
        refresh_rollup: bool = Query(default=False),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            doc, created, rollup = rt.calendar.get_or_create_weekly_note(
                spec,
                create_if_missing=True,
                refresh_rollup=refresh_rollup,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        return {"created": created, "period": rollup["period"], "rollup": rollup, "note": doc.to_dict()}

    @app.get("/api/vaults/{vault_id}/calendar/monthly/{spec}")
    def read_monthly_note(vault_id: str, spec: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            doc, created, rollup = rt.calendar.get_or_create_monthly_note(spec, create_if_missing=False)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        return {"created": created, "period": rollup["period"], "rollup": rollup, "note": doc.to_dict()}

    @app.post("/api/vaults/{vault_id}/calendar/monthly/{spec}")
    def open_or_create_monthly_note(
        vault_id: str,
        spec: str,
        refresh_rollup: bool = Query(default=False),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            doc, created, rollup = rt.calendar.get_or_create_monthly_note(
                spec,
                create_if_missing=True,
                refresh_rollup=refresh_rollup,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        return {"created": created, "period": rollup["period"], "rollup": rollup, "note": doc.to_dict()}

    @app.get("/api/vaults/{vault_id}/canvases")
    def list_canvases(vault_id: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return {"canvases": rt.canvas.list_canvases()}

    @app.get("/api/vaults/{vault_id}/canvas")
    def read_canvas(vault_id: str, response: Response, path: str = Query(...)) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            board = rt.canvas.read_canvas(path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        response.headers["ETag"] = f'"{board["etag"]}"'
        return board

    @app.put("/api/vaults/{vault_id}/canvas")
    def write_canvas(
        vault_id: str,
        req: WriteCanvasRequest,
        response: Response,
        if_match: str | None = Header(default=None, alias="If-Match"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        expected = req.expected_etag if req.expected_etag is not None else if_match
        try:
            board = rt.canvas.write_canvas(
                req.path,
                {"nodes": req.nodes, "edges": req.edges},
                expected_etag=expected,
                create_only=req.create_only,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        response.headers["ETag"] = f'"{board["etag"]}"'
        return board

    @app.delete("/api/vaults/{vault_id}/canvas")
    def delete_canvas(
        vault_id: str,
        path: str = Query(...),
        expected_etag: str | None = Query(default=None),
        if_match: str | None = Header(default=None, alias="If-Match"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        effective_etag = expected_etag if expected_etag is not None else if_match
        try:
            deleted = rt.canvas.delete_canvas(path, expected_etag=effective_etag)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        return {"deleted": deleted}

    @app.get("/api/vaults/{vault_id}/tables")
    def list_note_tables(vault_id: str, path: str = Query(...)) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.tables.list_tables_in_note(path)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/tables/update")
    def update_note_table(vault_id: str, req: UpdateTableRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.tables.update_table_in_note(
                req.path,
                table_index=req.table_index,
                headers=req.headers,
                alignments=req.alignments,
                rows=req.rows,
                sort_column=req.sort_column,
                sort_desc=req.sort_desc,
                evaluate_formulas=req.evaluate_formulas,
                expected_etag=req.expected_etag,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/tables/format")
    def format_note_tables(vault_id: str, req: FormatTablesRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.tables.format_all_tables_in_note(
                req.path,
                evaluate_formulas=req.evaluate_formulas,
                expected_etag=req.expected_etag,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.get("/api/vaults/{vault_id}/templates")
    def list_templates(vault_id: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return {"templates": rt.calendar.list_templates()}

    @app.post("/api/vaults/{vault_id}/templates/expand")
    def expand_template(vault_id: str, req: ExpandTemplateRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            target_date = rt.calendar.parse_date(req.date) if req.date else date.today()
            rendered = rt.calendar.expand_template(req.template, target_date=target_date, title=req.title)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"rendered": rendered}

    @app.get("/api/vaults/{vault_id}/search")
    def search_vault(
        vault_id: str,
        q: str = Query(default=""),
        limit: int = Query(default=25, ge=1, le=100),
        semantic: bool = Query(default=True),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return rt.semantic.search(q, limit=limit, allow_semantic=semantic)

    @app.post("/api/vaults/{vault_id}/reindex")
    def reindex_vault(
        vault_id: str,
        rebuild: bool = Query(default=False),
        semantic: bool = Query(default=False),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        stats = rt.index.rebuild() if rebuild else rt.index.sync_vault()
        semantic_chunks = 0
        semantic_ok = False
        if semantic:
            try:
                semantic_chunks = rt.semantic.index_vault()
                semantic_ok = True
            except Exception:
                semantic_ok = False
        return {**stats, "semantic_indexed": semantic_ok, "semantic_chunks": semantic_chunks}

    @app.post("/api/vaults/{vault_id}/query")
    def execute_query(vault_id: str, req: ExecuteQueryRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.query.execute(req.query, syntax=req.syntax)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/vaults/{vault_id}/kanban")
    def read_kanban_board(vault_id: str, path: str = Query(...)) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.kanban.read_board(path)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/kanban/move")
    def move_kanban_card(vault_id: str, req: KanbanMoveRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.kanban.move_card(
                req.path,
                card_line_number=req.card_line_number,
                target_column_index=req.target_column_index,
                target_position=req.target_position,
                expected_etag=req.expected_etag,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/kanban/add-card")
    def add_kanban_card(vault_id: str, req: KanbanAddCardRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.kanban.add_card(
                req.path,
                column_index=req.column_index,
                text=req.text,
                checked=req.checked,
                expected_etag=req.expected_etag,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/kanban/add-column")
    def add_kanban_column(vault_id: str, req: KanbanAddColumnRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.kanban.add_column(
                req.path,
                title=req.title,
                expected_etag=req.expected_etag,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.get("/api/vaults/{vault_id}/media/inspect")
    def inspect_vault_media(
        vault_id: str,
        path: str = Query(...),
        source_note: str | None = Query(default=None),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            info = rt.media.inspect_media(path, source_note_path=source_note)
            encoded_vid = quote(vault_id, safe="")
            encoded_main_path = quote(str(info["path"]), safe="/")
            info["stream_url"] = f"/api/vaults/{encoded_vid}/media/raw?path={encoded_main_path}"
            if info.get("sidecar") and info["sidecar"].get("bookmarks"):
                for bm in info["sidecar"]["bookmarks"]:
                    if bm.get("photo_path"):
                        encoded_photo = quote(str(bm["photo_path"]), safe="/")
                        bm["photo_url"] = f"/api/vaults/{encoded_vid}/media/raw?path={encoded_photo}"
                    else:
                        bm["photo_url"] = None
            return info
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    def _iter_file_chunks(abs_path: Path, start: int, length: int) -> Iterator[bytes]:
        remaining = length
        with open(abs_path, "rb") as fh:
            fh.seek(start)
            while remaining > 0:
                block = fh.read(min(STREAM_CHUNK_BYTES, remaining))
                if not block:
                    break
                remaining -= len(block)
                yield block

    @app.get("/api/vaults/{vault_id}/media/raw")
    def stream_vault_media(
        vault_id: str,
        path: str = Query(...),
        source_note: str | None = Query(default=None),
        range_header: str | None = Header(default=None, alias="Range"),
    ) -> Response:
        rt = get_runtime(vault_id)
        try:
            abs_path = rt.media.resolve_media_path(path, source_note_path=source_note)
            mime_type, _ = rt.media.get_mime_and_kind(abs_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

        total_size = abs_path.stat().st_size
        base_headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, max-age=60",
            "Content-Security-Policy": (
                "default-src 'none'; img-src 'self' data:; media-src 'self'; "
                "style-src 'unsafe-inline'; sandbox"
            ),
            "X-Content-Type-Options": "nosniff",
        }

        if range_header is not None and range_header.strip() != "":
            cleaned_hdr = range_header.strip()
            if not cleaned_hdr.lower().startswith("bytes="):
                return Response(
                    status_code=416,
                    headers={**base_headers, "Content-Range": f"bytes */{total_size}"},
                )
            range_spec = cleaned_hdr[6:].split(",")[0].strip()
            if "-" not in range_spec:
                return Response(
                    status_code=416,
                    headers={**base_headers, "Content-Range": f"bytes */{total_size}"},
                )
            start_s, end_s = range_spec.split("-", 1)
            start_s = start_s.strip()
            end_s = end_s.strip()
            if start_s == "" and end_s == "":
                return Response(
                    status_code=416,
                    headers={**base_headers, "Content-Range": f"bytes */{total_size}"},
                )
            try:
                if start_s == "":
                    suffix_len = int(end_s)
                    if suffix_len <= 0:
                        raise ValueError("Invalid suffix length")
                    start = max(0, total_size - suffix_len)
                    end = total_size - 1
                else:
                    start = int(start_s)
                    end = int(end_s) if end_s != "" else total_size - 1
            except ValueError:
                return Response(
                    status_code=416,
                    headers={**base_headers, "Content-Range": f"bytes */{total_size}"},
                )

            if total_size == 0 or start >= total_size or start < 0 or end < start:
                return Response(
                    status_code=416,
                    headers={**base_headers, "Content-Range": f"bytes */{total_size}"},
                )
            end = min(end, total_size - 1)
            chunk_len = end - start + 1
            return StreamingResponse(
                _iter_file_chunks(abs_path, start, chunk_len),
                status_code=206,
                media_type=mime_type,
                headers={
                    **base_headers,
                    "Content-Range": f"bytes {start}-{end}/{total_size}",
                    "Content-Length": str(chunk_len),
                },
            )

        return StreamingResponse(
            _iter_file_chunks(abs_path, 0, total_size),
            status_code=200,
            media_type=mime_type,
            headers={**base_headers, "Content-Length": str(total_size)},
        )

    def _verify_peer_auth(rt: VaultRuntime, authorization: str | None) -> None:
        env_token = os.environ.get("AIM_MD_PEER_TOKEN", "").strip()
        pairing_active = bool(rt.sync.pairing.status().get("active"))
        if not env_token and not pairing_active:
            raise HTTPException(
                status_code=403,
                detail="Peer sync endpoints are disabled until a Pairing Invite is generated or AIM_MD_PEER_TOKEN is configured.",
            )
        provided = _extract_bearer(authorization)
        valid_env = bool(env_token and _const_eq(provided, env_token))
        valid_pairing = rt.sync.pairing.verify_incoming_token(provided)
        if not (valid_env or valid_pairing):
            raise HTTPException(status_code=401, detail="Invalid or missing peer Bearer token.")

    @app.get("/api/vaults/{vault_id}/sync/status")
    def sync_status(vault_id: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return rt.sync.get_sync_status()

    @app.get("/api/vaults/{vault_id}/sync/network-endpoints")
    def sync_network_endpoints(vault_id: str, request: Request) -> dict[str, Any]:
        get_runtime(vault_id)
        req_port = request.url.port or 8765
        return {
            "is_loopback_bind": is_loopback_bind,
            "bind_host": bind_host,
            "port": req_port,
            "endpoints": detect_local_network_endpoints(port=req_port),
        }

    @app.post("/api/vaults/{vault_id}/sync/pairing/create")
    def create_sync_pairing_invite(vault_id: str, req: CreatePairingInviteRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        rt.fs._ensure_writable()
        try:
            invite = rt.sync.pairing.create_invite(
                endpoint=req.endpoint,
                vault_id=rt.config.id,
                vault_name=rt.config.name,
                encrypt_aimenc1=req.encrypt_aimenc1,
                validate_url_fn=validate_outbound_http_url,
            )
            if req.remember_secrets and req.passphrase and req.passphrase.strip():
                rt.sync.credentials.set_secret("passphrase", req.passphrase)
            return {
                "invite": invite,
                "stored_secrets": rt.sync.credentials.presence_summary(),
                "is_loopback_bind": is_loopback_bind,
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.delete("/api/vaults/{vault_id}/sync/pairing")
    def revoke_sync_pairing_invite(vault_id: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        rt.fs._ensure_writable()
        rt.sync.pairing.revoke()
        return {"revoked": True, "host_pairing": rt.sync.pairing.status()}

    @app.post("/api/vaults/{vault_id}/sync/pairing/apply")
    def apply_sync_pairing_invite(vault_id: str, req: ApplyPairingCodeRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            parsed = parse_pairing_code(req.pairing_code, validate_url_fn=validate_outbound_http_url)
            applied = rt.sync.apply_pairing_code(
                raw_code=req.pairing_code,
                passphrase=req.passphrase,
                remember_secrets=req.remember_secrets,
                auto_sync_enabled=req.auto_sync_enabled,
                auto_sync_interval_sec=req.auto_sync_interval_sec,
            )
            return {
                **applied,
                "ephemeral_auth_token": None if req.remember_secrets else parsed["auth_token"],
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/sync/credentials")
    def save_sync_credentials(vault_id: str, req: SaveSyncCredentialsRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        rt.fs._ensure_writable()
        summary = rt.sync.credentials.save_provided_secrets({
            "passphrase": req.passphrase,
            "peer_token": req.auth_token,
            "webdav_user": req.username,
            "webdav_pass": req.password,
            "webdav_token": req.auth_token,
            "s3_access_key": req.access_key_id,
            "secret_access_key": req.secret_access_key,
        })
        return {"stored_secrets": summary}

    @app.delete("/api/vaults/{vault_id}/sync/credentials")
    def delete_sync_credentials(vault_id: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        summary = rt.sync.credentials.clear_all()
        return {"cleared": True, "stored_secrets": summary}

    @app.put("/api/vaults/{vault_id}/sync/config")
    def update_sync_config(vault_id: str, req: SyncTargetConfigRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            saved = rt.sync.save_target_config(req.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc
        return {"config": saved}

    @app.post("/api/vaults/{vault_id}/sync/merge-draft")
    def merge_offline_draft(vault_id: str, req: MergeDraftRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.sync.merge_offline_draft(
                rel_path=req.path,
                draft_content=req.draft_content,
                base_etag=req.base_etag,
                base_content=req.base_content,
                device_id=req.device_id,
            )
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    def _resolve_peer_e2ee_passphrase(rt: VaultRuntime, want_encrypted: bool) -> str | None:
        if not want_encrypted:
            return None
        pw = (
            rt.sync.credentials.get_secret("passphrase")
            or os.environ.get("AIM_MD_SYNC_PASSPHRASE", "").strip()
        )
        if not pw:
            raise HTTPException(
                status_code=400,
                detail="Peer daemon does not have an AIMENC1 passphrase saved in OS Keyring or AIM_MD_SYNC_PASSPHRASE.",
            )
        return pw

    @app.get("/api/vaults/{vault_id}/sync/peer/manifest")
    def peer_manifest(
        vault_id: str,
        authorization: str | None = Header(default=None, alias="Authorization"),
        peer_encrypted: str | None = Header(default=None, alias="X-Aim-Peer-Encrypted"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        _verify_peer_auth(rt, authorization)
        _resolve_peer_e2ee_passphrase(rt, peer_encrypted == "1")
        bundle = rt.sync.get_peer_manifest_bundle()
        return {"vault_id": vault_id, **bundle}

    @app.get("/api/vaults/{vault_id}/sync/peer/note")
    def peer_read_note(
        vault_id: str,
        path: str = Query(...),
        authorization: str | None = Header(default=None, alias="Authorization"),
        peer_encrypted: str | None = Header(default=None, alias="X-Aim-Peer-Encrypted"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        _verify_peer_auth(rt, authorization)
        pw = _resolve_peer_e2ee_passphrase(rt, peer_encrypted == "1")
        try:
            doc = rt.fs.read_note(path)
            if pw:
                enc_b64 = base64.b64encode(encrypt_bytes(doc.content.encode("utf-8"), passphrase=pw)).decode("ascii")
                return {
                    "path": doc.path,
                    "etag": doc.etag,
                    "mtime_ms": doc.mtime_ms,
                    "size_bytes": doc.size_bytes,
                    "encrypted": True,
                    "aimenc1_b64": enc_b64,
                }
            return doc.to_dict()
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.put("/api/vaults/{vault_id}/sync/peer/note")
    def peer_push_note(
        vault_id: str,
        req: PeerPushNoteRequest,
        authorization: str | None = Header(default=None, alias="Authorization"),
        peer_encrypted: str | None = Header(default=None, alias="X-Aim-Peer-Encrypted"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        _verify_peer_auth(rt, authorization)
        want_enc = bool(req.encrypted or peer_encrypted == "1")
        pw = _resolve_peer_e2ee_passphrase(rt, want_enc)
        try:
            if want_enc:
                if not req.aimenc1_b64 or req.content is not None:
                    raise HTTPException(
                        status_code=400,
                        detail="Encrypted peer push must supply aimenc1_b64 and omit plaintext content.",
                    )
                content_str = decrypt_bytes(
                    base64.b64decode(req.aimenc1_b64),
                    passphrase=pw,  # type: ignore[arg-type]
                    max_iterations=MAX_UNTRUSTED_PBKDF2_ITERATIONS,
                ).decode("utf-8", errors="replace")
                base_str = (
                    decrypt_bytes(
                        base64.b64decode(req.base_aimenc1_b64),
                        passphrase=pw,  # type: ignore[arg-type]
                        max_iterations=MAX_UNTRUSTED_PBKDF2_ITERATIONS,
                    ).decode("utf-8", errors="replace")
                    if req.base_aimenc1_b64
                    else None
                )
            else:
                if req.content is None:
                    raise HTTPException(status_code=400, detail="Missing note content.")
                content_str = req.content
                base_str = req.base_content

            return rt.sync.merge_offline_draft(
                rel_path=req.path,
                draft_content=content_str,
                base_content=base_str,
                device_id=req.device_id,
            )
        except HTTPException:
            raise
        except AIMENC1Error as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.delete("/api/vaults/{vault_id}/sync/peer/note")
    def peer_delete_note(
        vault_id: str,
        path: str = Query(...),
        expected_etag: str | None = Query(default=None),
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        _verify_peer_auth(rt, authorization)
        try:
            deleted = rt.sync.record_peer_note_deleted(path, expected_etag=expected_etag)
            return {"deleted": deleted}
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.get("/api/vaults/{vault_id}/sync/peer/attachment")
    def peer_read_attachment(
        vault_id: str,
        path: str = Query(...),
        authorization: str | None = Header(default=None, alias="Authorization"),
        peer_encrypted: str | None = Header(default=None, alias="X-Aim-Peer-Encrypted"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        _verify_peer_auth(rt, authorization)
        pw = _resolve_peer_e2ee_passphrase(rt, peer_encrypted == "1")
        try:
            raw = rt.fs.read_attachment_bytes(path)
            sha = compute_etag(raw)
            if pw:
                return {
                    "path": path,
                    "sha256": sha,
                    "encrypted": True,
                    "aimenc1_b64": base64.b64encode(encrypt_bytes(raw, passphrase=pw)).decode("ascii"),
                }
            return {
                "path": path,
                "sha256": sha,
                "encrypted": False,
                "data_b64": base64.b64encode(raw).decode("ascii"),
            }
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.put("/api/vaults/{vault_id}/sync/peer/attachment")
    def peer_push_attachment(
        vault_id: str,
        req: PeerPushAttachmentRequest,
        authorization: str | None = Header(default=None, alias="Authorization"),
        peer_encrypted: str | None = Header(default=None, alias="X-Aim-Peer-Encrypted"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        _verify_peer_auth(rt, authorization)
        want_enc = bool(req.encrypted or peer_encrypted == "1")
        pw = _resolve_peer_e2ee_passphrase(rt, want_enc)
        try:
            if want_enc:
                if not req.aimenc1_b64 or req.data_b64 is not None:
                    raise HTTPException(
                        status_code=400,
                        detail="Encrypted peer attachment push must supply aimenc1_b64 and omit data_b64.",
                    )
                raw = decrypt_bytes(
                    base64.b64decode(req.aimenc1_b64),
                    passphrase=pw,  # type: ignore[arg-type]
                    max_iterations=MAX_UNTRUSTED_PBKDF2_ITERATIONS,
                )
            else:
                if not req.data_b64:
                    raise HTTPException(status_code=400, detail="Missing attachment data_b64.")
                raw = base64.b64decode(req.data_b64)
            actual_sha = compute_etag(raw)
            if req.sha256 and actual_sha != req.sha256.strip().lower():
                raise HTTPException(status_code=400, detail="Attachment SHA-256 integrity mismatch.")
            written = rt.fs.write_attachment_bytes(req.path, raw)
            return {"path": written, "sha256": actual_sha}
        except HTTPException:
            raise
        except AIMENC1Error as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.delete("/api/vaults/{vault_id}/sync/peer/attachment")
    def peer_delete_attachment(
        vault_id: str,
        path: str = Query(...),
        expected_sha256: str | None = Query(default=None),
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        _verify_peer_auth(rt, authorization)
        try:
            deleted = rt.sync.record_peer_attachment_deleted(path, expected_sha256=expected_sha256)
            return {"deleted": deleted}
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/sync/run")
    def run_vault_sync(vault_id: str, req: SyncRunRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        cfg = rt.sync.load_target_config()
        transport_kind = (req.transport or cfg.get("transport") or "peer").strip().lower()
        saved_endpoint = (cfg.get("endpoint") or "").strip()
        endpoint = (req.endpoint if req.endpoint is not None else saved_endpoint).strip()
        allow_saved_creds = (not req.endpoint) or _same_http_origin(req.endpoint, saved_endpoint)
        encrypt_flag = req.encrypt_aimenc1 if req.encrypt_aimenc1 is not None else bool(cfg.get("encrypt_aimenc1"))
        if transport_kind == "git" and encrypt_flag:
            raise HTTPException(
                status_code=400,
                detail="AIMENC1 transport encryption is not supported with Git sync; use S3, WebDAV, or Peer sync.",
            )

        if req.remember_secrets and allow_saved_creds and not rt.fs.read_only:
            rt.sync.credentials.save_provided_secrets({
                "passphrase": req.passphrase,
                "peer_token": req.auth_token if transport_kind == "peer" else None,
                "webdav_user": req.username if transport_kind == "webdav" else None,
                "webdav_pass": req.password if transport_kind == "webdav" else None,
                "webdav_token": req.auth_token if transport_kind == "webdav" else None,
                "s3_access_key": req.access_key_id if transport_kind == "s3" else None,
                "secret_access_key": req.secret_access_key if transport_kind == "s3" else None,
            })

        cred = rt.sync.credentials
        passphrase = (
            req.passphrase
            or (cred.get_secret("passphrase") if allow_saved_creds else None)
            or (os.environ.get("AIM_MD_SYNC_PASSPHRASE") if allow_saved_creds else None)
            or None
        )
        if encrypt_flag and not passphrase:
            raise HTTPException(status_code=400, detail="AIMENC1 encryption enabled; passphrase required.")
        effective_passphrase = passphrase if encrypt_flag else None

        try:
            if transport_kind == "git":
                rt.fs._ensure_writable()
                git_tx = GitSyncTransport(
                    rt.fs.root,
                    remote=req.git_remote or cfg.get("git_remote") or "origin",
                    branch=req.git_branch or cfg.get("git_branch") or "main",
                    read_only=rt.fs.read_only,
                )
                res = git_tx.sync(device_id=rt.sync.device_id)
                rt.index.sync_vault()
                return res

            if transport_kind == "peer":
                peer_vid = (req.peer_vault_id or cfg.get("peer_vault_id") or "").strip()
                if not endpoint or not peer_vid:
                    raise ValueError("Peer sync requires both endpoint URL and peer_vault_id.")
                token = (
                    req.auth_token
                    or (cred.get_secret("peer_token") if allow_saved_creds else None)
                    or (os.environ.get("AIM_MD_PEER_TOKEN") if allow_saved_creds else None)
                    or None
                )
                peer_tx = LanPeerSyncTransport(peer_url=endpoint, peer_vault_id=peer_vid, auth_token=token)
                return rt.sync.sync_with_peer(peer_tx, passphrase=effective_passphrase)

            if transport_kind == "webdav":
                if not endpoint:
                    raise ValueError("WebDAV sync requires endpoint URL.")
                dav_tx = WebDavSyncTransport(
                    base_url=endpoint,
                    username=(
                        req.username
                        or (cred.get_secret("webdav_user") if allow_saved_creds else None)
                        or (os.environ.get("AIM_MD_WEBDAV_USER") if allow_saved_creds else None)
                    ),
                    password=(
                        req.password
                        or (cred.get_secret("webdav_pass") if allow_saved_creds else None)
                        or (os.environ.get("AIM_MD_WEBDAV_PASS") if allow_saved_creds else None)
                    ),
                    bearer_token=(
                        req.auth_token
                        or (cred.get_secret("webdav_token") if allow_saved_creds else None)
                        or (os.environ.get("AIM_MD_WEBDAV_TOKEN") if allow_saved_creds else None)
                    ),
                )
                return {
                    "transport": "webdav",
                    **rt.sync.sync_with_transport(dav_tx, passphrase=effective_passphrase),
                }

            if transport_kind == "s3":
                bucket = (req.bucket or cfg.get("bucket") or "").strip()
                ak = (
                    req.access_key_id
                    or (cred.get_secret("s3_access_key") if allow_saved_creds else None)
                    or (os.environ.get("AIM_MD_S3_ACCESS_KEY") if allow_saved_creds else None)
                    or ""
                )
                sk = (
                    req.secret_access_key
                    or (cred.get_secret("s3_secret_key") if allow_saved_creds else None)
                    or (os.environ.get("AIM_MD_S3_SECRET_KEY") if allow_saved_creds else None)
                    or ""
                )
                if not endpoint or not bucket or not ak or not sk:
                    raise ValueError("S3/R2 sync requires endpoint, bucket, access_key_id, and secret_access_key.")
                s3_tx = S3SyncTransport(
                    endpoint_url=endpoint,
                    bucket=bucket,
                    prefix=req.prefix if req.prefix is not None else (cfg.get("prefix") or "aim-md"),
                    region=req.region or cfg.get("region") or "auto",
                    access_key_id=ak,
                    secret_access_key=sk,
                )
                return {
                    "transport": "s3",
                    **rt.sync.sync_with_transport(s3_tx, passphrase=effective_passphrase),
                }

            raise ValueError(f"Unsupported sync transport: {transport_kind}")
        except ReadOnlyVaultError as exc:
            raise _translate_vault_error(exc) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/vaults/{vault_id}/ai/config")
    def get_ai_config(vault_id: str) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        cfg = rt.ai.load_config()
        creds = rt.ai.broker.resolve_llm_credentials(
            provider=cfg["provider"],
            keyring_key=cfg["keyring_key"],
        )
        return {"config": cfg, "auth_mode": creds["mode"]}

    @app.put("/api/vaults/{vault_id}/ai/config")
    def update_ai_config(vault_id: str, req: AiConfigRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            saved = rt.ai.save_config(req.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        creds = rt.ai.broker.resolve_llm_credentials(
            provider=saved["provider"],
            keyring_key=saved["keyring_key"],
        )
        return {"config": saved, "auth_mode": creds["mode"]}

    @app.post("/api/vaults/{vault_id}/ai/summarize")
    def ai_summarize_note(vault_id: str, req: AiNoteActionRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.ai.summarize_note(req.path, ephemeral_token=req.ephemeral_token)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/ai/extract-tasks")
    def ai_extract_tasks(vault_id: str, req: AiNoteActionRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.ai.extract_action_items(req.path, ephemeral_token=req.ephemeral_token)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.get("/api/vaults/{vault_id}/ai/suggest-links")
    def ai_suggest_links(vault_id: str, path: str = Query(...)) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.ai.suggest_wikilinks(path)
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/ai/apply-links")
    def ai_apply_links(vault_id: str, req: AiApplyLinksRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        try:
            return rt.ai.apply_wikilinks(
                req.path,
                target_paths=req.target_paths,
                expected_etag=req.expected_etag,
            )
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.post("/api/vaults/{vault_id}/ai/ask")
    def ai_ask_vault(vault_id: str, req: AiAskRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        return rt.ai.ask_vault(req.question, limit=req.limit, ephemeral_token=req.ephemeral_token)

    @app.post("/api/vaults/{vault_id}/publish")
    def publish_static_site(vault_id: str, req: PublishSiteRequest) -> dict[str, Any]:
        rt = get_runtime(vault_id)
        other_roots = [v.root_path for v in registry.list_vaults() if v.id != vault_id]
        try:
            return rt.publisher.export_site(
                output_dir=req.output_dir,
                site_title=req.site_title,
                filter_tag=req.filter_tag,
                filter_folder=req.filter_folder,
                default_theme=req.default_theme,
                publish_all=req.publish_all,
                protected_roots=other_roots,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise _translate_vault_error(exc) from exc

    @app.websocket("/ws/vaults/{vault_id}")
    async def vault_websocket(websocket: WebSocket, vault_id: str) -> None:
        ws_origin = websocket.headers.get("origin")
        if ws_origin and not _is_allowed_origin(ws_origin):
            await websocket.close(code=1008)
            return
        ws_token = (
            _extract_bearer(websocket.headers.get("authorization"))
            or websocket.headers.get("x-aim-md-token")
            or websocket.query_params.get("token")
            or websocket.cookies.get("aim_md_session")
        )
        if not _const_eq(ws_token, resolved_api_token):
            await websocket.close(code=1008)
            return
        try:
            rt = get_runtime(vault_id)
        except HTTPException:
            await websocket.close(code=1008)
            return
        await websocket.accept()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=128)
        rt.subscribers.add(queue)
        try:
            await websocket.send_json({"type": "connected", "vault_id": vault_id})
            while True:
                event = await queue.get()
                await websocket.send_json(event)
        except WebSocketDisconnect:
            pass
        finally:
            rt.subscribers.discard(queue)

    env_dist = os.environ.get("AIM_MD_FRONTEND_DIST", "").strip()
    pkg_static = Path(__file__).resolve().parent / "static"
    repo_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist is not None:
        dist_dir = Path(frontend_dist)
    elif env_dist:
        dist_dir = Path(env_dist).expanduser()
    elif (pkg_static / "index.html").is_file():
        dist_dir = pkg_static
    else:
        dist_dir = repo_dist
    if dist_dir.is_dir() and (dist_dir / "index.html").is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_pwa_spa(full_path: str, request: Request):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found")
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and dist_dir.resolve() in candidate.parents and candidate.name != "index.html":
                return FileResponse(str(candidate))
            raw_html = (dist_dir / "index.html").read_text(encoding="utf-8")
            supplied_tok = request.query_params.get("token") or request.cookies.get("aim_md_session")
            should_bootstrap = is_loopback_bind or _const_eq(supplied_tok, resolved_api_token)
            if should_bootstrap:
                escaped_tok = html.escape(resolved_api_token, quote=True)
                meta_tag = f'<meta name="aim-md-token" content="{escaped_tok}" />'
                if "</head>" in raw_html:
                    raw_html = raw_html.replace("</head>", f"    {meta_tag}\n  </head>", 1)
                else:
                    raw_html = f"{meta_tag}\n{raw_html}"
            resp = HTMLResponse(content=raw_html, headers={"Cache-Control": "no-store"})
            if should_bootstrap:
                resp.set_cookie(
                    key="aim_md_session",
                    value=resolved_api_token,
                    httponly=True,
                    samesite="strict",
                    path="/",
                )
            return resp

    return app
