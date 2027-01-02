# A.I.M. MD (`aim-md`) — Architecture & Bulletproof Master Plan (`v0.1.0 → v0.5.0`)

> **Created:** 2026-12-28 | **Status:** Blueprint Phases 1–4 (`#1`–`#4`), EGM + `aim-auditor` Hardening Waves 1–3 (`#5`–`#15` + `MD-038`, Pass 2 Grade **`A`**, `v0.4.0` Released), Tauri WSL2/Venv Hardening (`2a8d6a4`, `89b3dfa`, `e6b0f71`), Effortless `aimpair1:` + QR + OS Keyring E2EE Sync (**Issue `#16`**, `ae36faf`), Native JSON `.canvas` Boards, GFM Visual Table Formulas & Weekly/Monthly Periodic Rollups (**Issue `#17`**, `51de6fb`), Settings Gear Hub + Game-Style HUD Edit Mode + `USER_GUIDE.md` (**Issue `#18`**, `78f85d9`), Cross-OS `FolderNavigator` Picker (**Issue `#19`**, `1d406a6`), and **`v0.5.0` Public GitHub Release** (**Issue `#20`**, `bfb78ea`, `110/110` tests passing) Shipped on `main`

---

## 1. Architectural Decision Record (ADR-001): Runtime Stack & Platform Topology

| Layer | Locked Choice | Why This Wins |
|---|---|---|
| **Local Vault Engine** | **Python 3.14 + FastAPI + Uvicorn** (`backend/`) | Instant reuse of `lancedb`, `nomic-embed-text`, `watchdog` filesystem watcher, `cryptography` (`AIMENC1`), and `aim-calendar`'s Daily Notes / Schema v2.1 `.props` conventions — zero FFI friction and sub-second TDD via `pytest`. |
| **Frontend & Live Editor** | **React + TypeScript + Vite + CodeMirror 6** (`frontend/`) | Obsidian itself runs on open-source **CodeMirror 6**. Gives immediate live-preview Markdown (`[[wikilinks]]`, callouts, frontmatter, checkboxes), offline-capable **PWA** (Windows, Linux, Android, **iOS/iPadOS** over Tailscale with zero App Store gatekeeping), and all **6 canonical `aim-grammar` themes** (`emerald`, `oled`, `light`, `navy`, `cyber`, `amber`) + tactile Matrix scramble. |
| **Native Desktop Shell** | **Tauri v2** (`desktop/`, Rust toolchain already installed on host) | Wraps the exact same `frontend/` bundle + spawns/connects to the local vault daemon for a lightweight native Windows/Linux desktop app (~10 MB vs Electron's 200+ MB RAM tax). |
| **Data & Search Plane** | **Plain `.md` Files on Disk + Derived SQLite FTS5 + LanceDB Index** | Plain UTF-8 `.md` files are the **sole source of truth**. Every index (`.aim-md/index.db`, `.aim-md/lance/`) is 100% rebuildable from disk in seconds and excluded from vault sync. |
| **Agent & Automation Plane** | **Plain-Text CLI (`aim-md`) + Optional Stdio MCP (`aim-md-mcp`)** | 100% harness-agnostic: Antigravity, Claude Code, Codex, OpenCode, Grok, DSH, and shell scripts all query and edit the exact same vaults with atomic concurrency guards and optional `aim-vault` lease enforcement. |

---

## 2. Hard Invariants (Non-Negotiable)

1. **100% Drop-In Obsidian Vault Compatibility:** Point `aim-md` at any existing Obsidian vault, `aim-calendar/Daily Notes/`, or repo `memory-wiki/` with zero file conversion. Preserves YAML frontmatter, `[[wikilinks]]`, `[[Note#Heading|Alias]]`, `![[embeds]]`, `#nested/tags`, `> [!CALLOUT]` blocks, and `- [ ]` task syntax.
2. **Atomic, Conflict-Safe File Writes:** Every save computes the file's SHA-256 ETag, verifies `If-Match` against disk, writes to `.filename.tmp`, fsyncs, and atomically replaces the target. If an external editor, agent, or sync peer modified the file concurrently, `aim-md` preserves both versions via 3-way merge or explicit conflict copy (`Note.conflict-<device>-<ts>.md`) — **zero silent byte loss**.
3. **Path-Containment Security:** Every API/CLI/MCP path resolves via `os.path.realpath()` and fails closed (`HTTP 403`) if it escapes the registered vault root or touches hidden `.git/` / `.aim-md/` internals.
4. **Zero Unsandboxed Community JS Plugins:** Never run arbitrary untrusted third-party JS bundles with Node.js access. Native core features replace the top 90% of plugin demand; future extensibility uses strictly sandboxed CLI/MCP hooks.
5. **Cross-Ecosystem Wire Reuse:** Sync encryption reuses `aim-mobile-backup`'s open **`AIMENC1`** (`PBKDF2-HMAC-SHA256` 210k + `AES-256-GCM`) envelope format; audio bookmark rendering consumes `aim-recorder` Schema v2.1 (`.props/<stem>.json` + `.props/media/<stem>_<offset_ms>.jpg` + `.m4a`/`.ogg`/`.flac`).

---

## 3. Target Repository Layout

```text
aim-md/
├── backend/
│   ├── aim_md/
│   │   ├── main.py              # FastAPI app + SPA static serving + WebSocket live-reload
│   │   ├── vault_registry.py    # Multi-vault registry (~/.aim/aim-md.yaml)
│   │   ├── vault_fs.py          # Containment-guarded atomic read/write + watchdog watcher
│   │   ├── markdown_index.py    # Incremental YAML frontmatter, [[wikilinks]], #tags, - [ ] tasks, SQLite FTS5
│   │   ├── semantic_search.py   # LanceDB hybrid vector + FTS search (nomic-embed-text)
│   │   ├── calendar_engine.py   # Daily (YYYY-MM-DD), Weekly (YYYY-Www), Monthly (YYYY-MM) rollups & templates
│   │   ├── canvas_engine.py     # Open JSON Canvas 1.0 (.canvas) containment, validation & ETag CRUD
│   │   ├── table_engine.py      # Zero-eval() GFM table formatter, sorter & spreadsheet formula engine
│   │   ├── query_engine.py      # Native Dataview replacement (YAML frontmatter & DQL queries)
│   │   ├── kanban_engine.py     # Markdown Kanban board parser & atomic card mutations
│   │   ├── media_bridge.py      # Native aim-recorder v2.1 (.m4a/.ogg/.flac + bookmarks/photos) & MMS viewer
│   │   ├── crypto_aimenc1.py    # AIMENC1 41-byte AAD header + PBKDF2-HMAC-SHA256 + AES-256-GCM
│   │   ├── merge_engine.py      # Deterministic pure-Python diff3 3-way line merge
│   │   ├── sigv4.py             # Pure-Python AWS Signature Version 4 signer
│   │   ├── sync_pairing.py      # OS Keyring secret broker, SHA-256 hashed peer invites & aimpair1: codes
│   │   ├── sync_engine.py       # LAN/Tailscale, WebDAV, S3/R2, Git + AIMENC1 + diff3 3-way merge & Auto-Sync
│   │   ├── mcp_server.py        # FastMCP stdio JSON-RPC 2.0 server (8 containment-guarded vault tools)
│   │   ├── ai_assistant.py      # Zero-trust aim-vault / Keyring / Ollama RAG & auto-link copilot
│   │   ├── publish_engine.py    # $0 6-theme standalone static HTML site exporter (aim-md publish)
│   │   └── cli.py               # Harness-agnostic aim-md CLI
│   └── tests/                   # 100% TDD pytest suite
├── frontend/                    # React + TypeScript + Vite + CodeMirror 6 + 6-theme Emerald Matrix PWA
├── desktop/                     # Phase 1.5/2: Tauri v2 thin native wrapper (Windows/Linux)
├── memory-wiki/                 # Persistent knowledge base
├── AGENTS.md / HANDOFF.md / README.md / LICENSE
```

---

## 4. Phased Delivery Roadmap (`v0.1.0 → v0.4.0`)

### Phase 1 (`v0.1.0`) — Sovereign Vault, CodeMirror 6 Editor, Calendar & Hybrid Search (✅ SHIPPED)
- **Backend (`backend/aim_md/`, `19/19` `pytest` tests passing):**
  1. Multi-vault atomic YAML registry (`vault_registry.py`, `~/.aim/aim-md.yaml` with `AIM_MD_CONFIG` / `--config` override and flat `aim-calendar` vs `Daily Notes/` auto-detection).
  2. Containment-hardened atomic `vault_fs.py` enforcing `os.path.realpath()` (tested against `..`, absolute paths, protected `.git`/`.aim-md`, and Windows NTFS directory junctions), SHA-256 ETag optimistic concurrency (`409 Conflict` + `save_conflict_copy`), read-only vault guards, and `watchdog` live WebSocket change streams.
  3. Incremental `markdown_index.py` (`<vault>/.aim-md/index.db`) with UTF-8 BOM-tolerant YAML frontmatter parsing, line-preserving code-fence masking, Obsidian-style shortest-stem `[[wikilink]]` / backlink resolution, unlinked mentions, `#nested/tags`, headings, `- [ ]` tasks, and underscore-normalized stem + SQLite FTS5 BM25 ranking.
  4. Native Calendar Daily Notes engine (`calendar_engine.py`, `YYYY-MM-DD.md` month heatmap + `{{date}}`, `{{time}}`, `{{weekday}}`, `{{year}}`, `{{month}}`, `{{day}}`, `{{title}}`, `{{date:FMT}}` templates).
  5. Optional LanceDB hybrid vector+FTS search (`semantic_search.py`, Reciprocal Rank Fusion over `nomic-embed-text` with 30s offline circuit-breaker and instant FTS5 fallback).
  6. Harness-agnostic `aim-md` CLI (`cli.py` + `aim-md.ps1` / `aim-md.cmd` / `aim-md` wrappers: `serve`, `vaults` (`list`/`add`/`use`/`remove`), `index`, `search`, `read`, `write` (`--content`/`--stdin`/`--append`/`--expected-etag`/`--create-only`), `backlinks`, `daily`, `--config`).
- **Frontend (`frontend/`, `4/4` `vitest` tests + production PWA bundle):**
  1. All 6 canonical `aim-grammar` themes (`emerald`, `oled`, `light`, `navy`, `cyber`, `amber`), 40px architectural grid + aurora wash, deterministic `AimMatrixScramble` (`01ABCDEF/>_#$%&*+=?AIM`) with global wordmark pulse, `"Own your stack. Don't rent a seat."` Sovereign Hero, and Buy Me a Coffee (`buymeacoffee.com/brianv1981`) support card.
  2. 3-pane responsive cockpit: Vault Switcher + Interactive Calendar Widget + Tag Pills + Collapsible File Tree | CodeMirror 6 Live-Preview / Split / Read Editor (live headings, clickable `[[wikilinks]]`, callouts, interactive checkboxes, YAML frontmatter bar, ETag conflict banner) | Backlinks / Outline & Tasks / HTML5 Canvas Force-Directed Graph Inspector.
  3. `Ctrl+K` / `Cmd+K` Quick Switcher & Hybrid Omnisearch modal + offline-capable PWA manifest & Service Worker.

### Phase 2 (`v0.2.0`) — Native Dataview Queries, Global Tasks, Kanban, A.I.M. Media & Tauri v2 Desktop (✅ SHIPPED)
- **Native Frontmatter Query Engine (`query_engine.py` + `QueryBlockCard.tsx` + `aim-md query`):** Zero-`eval()` declarative `aim-query` YAML (`table`, `cards`, `list`, `tasks`) and Obsidian `dataview` DQL (`TABLE`, `LIST`, `TASK` with `FROM`, `WHERE`, `SORT`, `LIMIT`) executed natively against SQLite metadata.
- **Global Task Rollup & Markdown Kanban (`kanban_engine.py` + `KanbanBoard.tsx` + `TasksModal.tsx` + `aim-md tasks`):** Vault-wide task rollup with `#tag`, folder, status, and keyword filters + atomic ETag-guarded `## Column` / `- [ ] Card` Kanban board mutations preserving YAML frontmatter and `%% kanban:settings %%` blocks.
- **Native A.I.M. Ecosystem Media Bridge (`media_bridge.py` + `MediaEmbedCard.tsx`):** Exact `SidecarMetadataModels.kt` Schema v2.1 `.props/<stem>.json` + legacy TalkerACR parser with SHA-256 integrity & provenance chain verification, GPS geotag pills, clickable timestamp bookmarks with `.props/media/<stem>_<offset_ms>.*` evidence thumbnails, HTTP `206 Partial Content` byte-range streaming for instant `<audio>` seek, and `aim-mobile-backup` MMS photo strips.
- **Tauri v2 Native Desktop Wrapper (`desktop/src-tauri/`):** Rust/WebView2 native executable (`2/2` Cargo unit tests passing, `.cargo/config.toml` `incompatible-rust-versions = "fallback"` MSRV lock) auto-attaching to or spawning the local Python FastAPI daemon with `CREATE_NO_WINDOW` and graceful exit teardown.

### Phase 3 (`v0.3.0`) — Zero-Paywall Multi-Device Sync Engine (`$0` Forever — ✅ SHIPPED)
- **Pluggable Free Sync Transports (`sync_engine.py` + `sigv4.py` + `SyncModal.tsx` + `aim-md sync`):**
  1. **LAN / Tailscale Direct Peer Sync (`LanPeerSyncTransport`):** Fast HTTP delta manifest sync directly between `aim-md` daemons (`/sync/peer/manifest` & `/sync/peer/note`) with optional `AIM_MD_PEER_TOKEN` Bearer auth.
  2. **WebDAV (`WebDavSyncTransport`):** Standard `MKCOL`/`GET`/`PUT`/`DELETE` for Nextcloud, Synology NAS, and OwnCloud.
  3. **S3-Compatible (`S3SyncTransport` + `sigv4.py`):** Pure-Python stdlib AWS Signature Version 4 (`AWS4-HMAC-SHA256`) matching `aim-mobile-backup`'s `AwsSigV4Signer.kt` for Cloudflare R2, Backblaze B2, MinIO, and AWS S3 with zero `boto3` bloat.
  4. **Git (`GitSyncTransport`):** Surgical `git add -- <paths>`, automatic `.git/info/exclude` protection of `.aim-md/`, and `git pull --rebase --autostash` with clean abort recovery.
- **Conflict-Safe Offline Editing (`merge_engine.py` + `offlineQueue.ts`):** Browser IndexedDB offline draft queue in the PWA (`aim-md-offline-v1`) preserving `base_etag` & `base_content` + deterministic pure-Python `diff3` 3-way line merge on reconnect + automatic `.conflict-<device>-<ts>.md` fallback so zero concurrent bytes are ever lost.
- **Optional `AIMENC1` End-to-End Encryption (`crypto_aimenc1.py` + `aim-md encrypt/decrypt`):** Byte-for-byte wire parity with `aim-mobile-backup`'s `BundleEncryptor.kt` (`b"AIMENC1\x00"` 41-byte AAD-bound header + `PBKDF2-HMAC-SHA256` 210k + `AES-256-GCM`) with in-memory-only passphrase handling.

### Phase 4 (`v0.4.0`) — AI-Native Shared Brain & `aim-vault` Zero-Trust Integration (✅ SHIPPED)
- **Stdio MCP Server (`mcp_server.py` + `aim-md-mcp` / `aim-md-mcp.ps1` / `aim-md-mcp.cmd` + `aim-md mcp`):** FastMCP stdio JSON-RPC 2.0 server exposing 8 containment-guarded tools (`vault_list`, `vault_search`, `vault_read`, `vault_write`, `vault_daily_append`, `vault_query`, `vault_query_tasks`, `vault_backlinks`) with ETag optimistic concurrency and `--read-only` enforcement across Antigravity, Claude Code, Codex, OpenCode, Grok, and DSH.
- **Zero-Trust AI Vault Assistant (`ai_assistant.py` + `AiAssistantTab.tsx`):** `SecretBroker` resolves `AIM_VAULT_LEASE` (`AIM_VAULT_PROXY_URL`), ephemeral per-request headers, zero-auth local Ollama (`127.0.0.1:11434`), or OS Keyring (`aim-system` / `aim-md`) with **zero plaintext `.env` reads**. Provides note summarization, `- [ ]` action-item extraction, orphan `[[wikilink]]` suggestion & ETag-guarded write-back, and grounded multi-note RAG Q&A with deterministic air-gapped extractive fallback.
- **Free 6-Theme Static Site Publisher (`publish_engine.py` + `PublishModal.tsx` + `aim-md publish`):** Replaces `$8/mo` Obsidian Publish with standalone XSS-escaped static HTML export supporting all 6 canonical `aim-grammar` themes, client-side `search-index.json` instant search, `graph.json`, published-only backlinks, `publish: true` opt-in filtering, and active-vault root safety guards.

---

## 5. Post-Blueprint EGM & `aim-auditor` Hardening Wave (`Issues #5–#15`)

Following Phase 4 (`c416675`), a 4-slice isolated Elephant-Goldfish Model (`egm`) review + independent `aim-auditor` Pass 1 validation (`MD-001`–`MD-037`, `0` false positives) established 11 dependency-ordered hardening issues (`#5`–`#15`) required before cutting the `v0.4.0` release tag:

- **Wave 1 — Foundation, Daemon Security & Storage Concurrency (`[1/11]`–`[3/11]` — ✅ SHIPPED on `main`):**
  1. **Issue `#5` (`7cc5e4b`, `26ebea0`):** Renamed `backend/app/` → `backend/aim_md/`, added `backend/README.md` for PEP 517 wheel builds (`pip install ./backend`), synced `backend/requirements.txt`, added `.venv` launcher resolution, untracked local J.O.S.H.U.A. exoskeleton files, and enabled multi-OS GitHub Actions CI (`.github/workflows/ci.yml` on Ubuntu + Windows).
  2. **Issue `#6` (`6781782`):** Enforced per-daemon cryptographic Bearer auth (`AIM_MD_API_TOKEN` or 256-bit random token, mandatory `>=16` chars on non-loopback `--host`) across HTTP `/api/*` and WebSocket `/ws/vaults/*` with loopback SPA bootstrap (`<meta name="aim-md-token">` + `HttpOnly; SameSite=Strict` cookie), strict loopback/Tauri CORS & `Origin` policy, fail-closed `/sync/peer/*` (`AIM_MD_PEER_TOKEN`), `validate_outbound_http_url` SSRF + `allow_redirects=False` guards, and `PublishEngine` output directory containment.
  3. **Issue `#7` (`67b6f56`):** Hardened `VaultFS` against `.obsidian`/`.trash`, non-`.md`/`.markdown` note CRUD, NTFS ADS `:`, trailing dots/spaces, and Windows reserved device stems; added re-entrant thread + OS file locks (`msvcrt.locking` / `fcntl.flock`) across `VaultFS`, `KanbanEngine`, `toggle_task`, `VaultRegistry` (`st_mtime_ns` auto-reload), and atomic `SyncEngine` state writes; relocated SQLite/LanceDB caches to `AIM_MD_CACHE_DIR` / `~/.aim/cache/aim-md/<sha256_20>` for read-only or OS `0555` mounts without mutating `aim-md.yaml`; enforced process-wide `--read-only` in `aim-md-mcp` and `aim-md serve`; and added `DELETE` `If-Match` + Watchdog directory move/delete sync (`53/53` `pytest` passing).
- **Wave 2 — Sync/Crypto/`diff3`, Editor Offline Queue, Data Plane & AppSec (`[4/11]`–`[8/11]` — ✅ SHIPPED on `main`):**
  1. **Issue `#8` (`be7b8a3`):** Per-target `repo_uuid`-scoped sync state + explicit `"deleted": True` tombstones (zero local wipe on empty-remote target switch), modify-vs-delete conflict copies, `sync/base/*.txt` GC, single-encoded S3 SigV4 `%20` & `%2B`, `AIMENC1` wire E2EE + tombstones + binary media/`.props` sync across Peer/S3/WebDAV, fail-closed `git --encrypt`, remote SHA-256 blob verification, `<=600k` untrusted PBKDF2 cap, `decrypt_file` `dst` preservation, `three_way_merge` trailing-newline & CRLF preservation, and `GitSyncTransport` read-only + UTF-8 `-z` chunked staging.
  2. **Issue `#9` (`3648d4f`):** Single-flight per-note save queue with note/vault/Kanban/task/AI dirty flush, cross-note delayed-PUT isolation, `ApiHttpError` (`4xx`/`5xx` error banner vs network offline queueing), continuous multi-paragraph offline IndexedDB updates preserving original `baseEtag`/`baseContent`, `[activeVaultId]`-scoped WebSocket backoff + external reload, and minimal-diff CodeMirror cursor preservation (`13/13` `vitest`).
  3. **Issue `#10` (`9f4c911`):** LanceDB active `(path, sha256)` filtering & per-note prune/upsert, 32-chunk batched `OllamaEmbedder`, lossless single-newline chunking, `QueryEngine` `HTTP 400` YAML/limit validation + `bool` guard + quote-safe DQL + `None`-last total-order `SORT`, CommonMark fence matching across `MarkdownIndex` / `KanbanEngine` (preserving card sub-bullets & CRLF) / `toggle_task`, duplicate-stem backlink isolation, portable `strftime`, and 64 KB chunked `/media/raw` streaming with `416` on malformed `Range`.
  4. **Issue `#11` (`5bfc6f7`):** DOM-XSS-free `aim-publish.js` (`createElement('a')` + `textContent` + `\u003c` JSON escaping + strict `script-src 'self'` CSP), `publish: false` hard exclusion + default `publish: true` opt-in (`--all` / `publish_all` override), `/media/raw` SVG `Content-Security-Policy: ... sandbox` + `nosniff`, `MarkdownPreview` `//` & `/api/` href blocking, explicit Tauri v2 CSP, inline-code/URL-safe tokenization, `![[media]]` embed export, `<h1..h6 id="slug">` anchors, and `.aim-publish-manifest.json` stale HTML pruning.
  5. **Issue `#12` (`0542d88`):** `SecretBroker` precedence (`ephemeral_token` → local `ollama` → `aim-vault-proxy` → `os-keyring` → `AIM_VAULT_LEASE`, never hijacking local Ollama), unified CommonMark fence + protected span masking across `suggest_wikilinks` and locked `apply_wikilinks`, and token-scrubbed `fallback_reason` diagnostics (`67/67` `pytest`).
- **Wave 3 — Service Worker/Fonts/PWA UX, Tauri v2 Sidecar & CLI/Docs (`[9/11]`–`[11/11]` — ✅ SHIPPED on `main`):**
  1. **Issue `#13` (`5a03d28`):** Self-hosted `Inter` + `JetBrains Mono` `.woff2` variable subsets (`0` Google CDN pings), hardened `sw.js` (`aim-md-pwa-v0.4.0`, skips `/media/raw` & `Range`, caches only HTTP `200`, evicts deleted notes, network-first HTML navigation), `MarkdownPreview` embeds across lists/callouts/tables + `![[Note]]` transclusion without creating `<media>.md`, `CodeMirrorEditor` `visibleRanges` decoration pass + YAML frontmatter styling + touch/read-only wikilink tap, `GraphView` bounded layout + `themeKey` canvas repaint, delete/unmount confirmations, exact `#tag` & Daily Note matching, `SyncModal` secret scrubbing, and isolated `MatrixPulseDispatchContext`.
  2. **Issue `#14` (`03cb985`):** Tauri v2 embedded `frontendDist` boot (`__AIM_MD_DAEMON_URL__`, `__AIM_MD_TOKEN__`, `__AIM_MD_DAEMON_STATUS__` init script + `stderr` ring-buffer diagnostic UI), `HTTP/1.0` `"service": "aim-md"` health identity handshake, 3-tier daemon launch (`aim-md-daemon` PyInstaller sidecar / bundled `backend/aim_md` resources / dev checkout), Win32 Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) + `taskkill /F /T` & Unix `-pgid` child-tree teardown, `@tauri-apps/cli`, `beforeBuildCommand`, and multi-resolution `icon.ico` (`16/32/48/256`) + `icon.icns`.
  3. **Issue `#15` (`6edc1e8`) + `MD-038` Polish (`02b6063`) + `aim-auditor` Pass 2 Grade `A` (`87de32d`):** Added `aim-md write` (`--content`/`--stdin`/`--append`/`--expected-etag`/`--create-only`), `aim-md vaults remove`, and global/command `--config` CLI parity (`AGENTS.md` Hard Invariant #5), documented all 21 `AIM_*` environment variables and wire/query schemas (`aim-query` YAML + `dataview` DQL, `AIMENC1` 41-byte header, `aim-recorder` Schema v2.1 `.props`), converged `TOOLS.md` + `memory-wiki/`, resolved `MD-038` (`backend/app/*.py` check, Click 9.0 `sys.stdin`, and Peer `AIMENC1` toggle in `SyncModal.tsx`), and achieved **`aim-auditor` Pass 2 Grade `A`** (`D+ → A`, `37/37` Pass 1 findings `MD-001`–`MD-037` closed, `93/93` automated tests + `5/5` multi-OS CI green, `v0.4.0` release tag hold cleared).

---

## 6. Post-`v0.4.0` UX & Desktop Hardening (`2a8d6a4`, `89b3dfa`, `e6b0f71`, Issue `#16` `ae36faf`)

- **Tauri v2 Desktop Launch & WSL2 Port Coexistence (`2a8d6a4`, `89b3dfa`, `e6b0f71`, `5/5` `cargo test`):**
  1. Enabled `default = ["custom-protocol"]` in `desktop/src-tauri/Cargo.toml` and removed `devUrl` so standalone `cargo run --release` / `aim-md-desktop` binaries always load embedded `frontendDist`.
  2. Added `TcpStream::connect_timeout` active-listener probing in `is_local_port_free()` so Tauri detects Windows `wslrelay`-forwarded ports (e.g., WSL2 services bound to `:8765`) and auto-selects `:18765`.
  3. Anchored `locate_repo_root` on `backend/pyproject.toml` (skipping `target/release/backend/aim_md` resource copies) and walked all `.ancestors()` in `resolve_python_executable` so running `target/release/aim-md-desktop.exe` 4 levels deep resolves the root `.venv` / workspace venv interpreter.
- **Effortless 1-Click E2EE Sync Pairing, OS Keyring & Background Auto-Sync (**Issue `#16`**, `ae36faf`, `71/71` `pytest` + `22/22` `vitest`):**
  1. **Zero-Plaintext OS Keyring Broker (`sync_pairing.py::SyncCredentialStore`):** Persists `passphrase`, `peer_token`, `webdav_*`, and `s3_*` exclusively in the OS Keyring (Windows Credential Manager DPAPI, Linux SecretService/KWallet, macOS Keychain; `AIM_MD_KEYRING_BACKEND=memory` in `backend/tests/conftest.py`), exposing boolean-only `presence_summary()` flags over HTTP while keeping RAM-only session mode (`remember_secrets=false`), 1-click `FORGET SAVED KEYS`, and `AIM_MD_*` env overrides for power users.
  2. **1-Click `aimpair1:` Invites & Zero-Dependency SVG QR (`PeerPairingStore` + `QrCodeSvg.tsx`):** Generates 256-bit `secrets.token_urlsafe(32)` tokens storing only their SHA-256 hex digest in `.aim-md/sync/peer_pairing.json` (`hmac.compare_digest` verification, instant 1-click revocation), auto-discovers Tailscale (`100.64.0.0/10`) and LAN IPs, renders an inline air-gapped ISO/IEC 18004 SVG QR code, and enforces strict two-factor separation (the user's `AIMENC1` AES-256-GCM passphrase is never embedded inside the QR/invite code).
  3. **Hands-Free Background Auto-Sync & CLI Parity (`App.tsx`, `SyncModal.tsx`, `cli.py`):** Runs debounced 5s post-save and configurable periodic (`30s`–`3600s`) `POST /sync/run` `{}` passes with a topbar `SYNC · AUTO` indicator, alongside headless `aim-md sync pair-init`, `pair-join`, `pair-revoke`, `forget-keys`, and saved-profile `aim-md sync run`.
- **Full Moat Completion — JSON `.canvas` Boards, Visual GFM Table Formulas & Weekly/Monthly Periodic Rollups (**Issue `#17`**, `51de6fb`, `74/74` `pytest` + `25/25` `vitest` + `5/5` `cargo test`):**
  1. **Native JSON Canvas 1.0 (`.canvas`) Visual Boards (`canvas_engine.py` + `CanvasBoard.tsx` + `aim-md canvas` + `vault_canvas_*` MCP):** Full `jsoncanvas.org` v1.0 schema (`text`, `file`, `link`, `group` nodes + directed labeled Bezier `edges` + 6 canonical colors), strict `.canvas` containment, `http/https/mailto` URL & vault-relative `file` validation, SHA-256 ETag `409` concurrency, live note excerpts, `![[Board.canvas]]` embed cards, and automatic `.canvas` inclusion in `ALLOWED_SYNC_ATTACHMENT_EXTENSIONS` for multi-device E2EE sync.
  2. **Visual GFM Table Grid Editor, Column Sorter & Zero-`eval()` Spreadsheet Formulas (`table_engine.py` + `InteractiveTableBlock.tsx` + `aim-md table`):** Escaped-pipe (`\|`) and CommonMark-fence-aware GFM parser, pipe padding aligner, smart numeric/currency/percentage/text column sorting, and recursive-descent formula evaluator (`=SUM`, `=AVG`, `=MIN`, `=MAX`, `=COUNT`, `=ROUND`, and `+ - * /` cell arithmetic with `#CYCLE!` and `#DIV/0!` guards) persisted cleanly as `<!-- =FORMULA --> value`.
  3. **ISO-8601 Weekly (`YYYY-Www.md`) & Monthly (`YYYY-MM.md`) Periodic Notes & Idempotent Rollups (`calendar_engine.py` + `CalendarWidget.tsx` + `aim-md periodic` + `vault_periodic_rollup` MCP):** Aggregates Daily Note `[[wikilinks]]`, carry-forward open tasks, completed wins, completion percentages, and top `#tags` inside idempotent `<!-- aim-rollup:start/end -->` markers so 1-click **`REFRESH ROLLUP`** updates telemetry in-place without touching human reflections.
- **Streamlined Settings Gear Hub, Game-Style HUD Layout Edit/Lock Mode & User Guide (**Issue `#18`**, `78f85d9`, `106/106` total tests):**
  1. **End-User Guide (`USER_GUIDE.md` + In-App Settings Reader):** Standalone `USER_GUIDE.md` manual plus searchable offline `📖 USER GUIDE` tab inside `SettingsModal.tsx`.
  2. **Streamlined Topbar & Multi-Tab `SettingsModal.tsx`:** Replaced the wide topbar theme-name button with compact User Guide, HUD Edit/Lock, and Settings gear icon buttons; consolidated all 6 `aim-grammar` themes, editor font size (`12px–20px`), prose column width (`800px` vs `100%`), UI density (`Comfortable`/`Compact`), default editor view mode, and vault/sync/tasks/publish launchers.
  3. **Game-Style HUD Layout Engine (`frontend/src/layout/hudLayout.ts`):** Persistent `aim-md-hud-layout-v1` engine supporting live `🔓 EDIT HUD` -> `🔒 LOCK HUD` workflow, 4 layout presets (`Balanced Cockpit`, `Zen Writer`, `Architect Wide`, `Southpaw Mirrored`), live draggable dock resize splitters, Left/Right dock swap, Explorer module ordering/hiding (`Calendar`, `Tags`, `Canvases`, `Notes`), and Topbar quick-action streamlining.
- **Cross-OS Interactive Folder Navigator & Vault Picker (**Issue `#19`**, `1d406a6`, `109/109` total tests):**
  1. **Security-Guarded Host Directory Browser (`backend/aim_md/fs_browser.py`):** `GET /api/fs/browse` and `POST /api/fs/mkdir` gated behind Bearer auth + `_require_dynamic_vault_mutation_allowed()`, returning quick-jump OS roots (`Home`, `Documents`, `Desktop`, Windows logical drives, POSIX `/`), breadcrumbs, bounded vault-detection badges (`OBSIDIAN VAULT`, `A.I.M. VAULT`, `.md` counts), and single-segment safe directory creation with zero file-content disclosure.
  2. **Visual `FolderNavigator.tsx` in Vault Mount & Static Publish:** Embedded inside **Mount Local Vault** (auto-filling `Vault Display Name` on selection alongside direct path paste + `GO`) and **Static Site Publisher** (`BROWSE…`).
- **Public `v0.5.0` Release, Desktop Installers & Cross-Manifest Parity Guard (**Issue `#20`**, `bfb78ea`, `110/110` total tests):**
  1. **Cross-Manifest Version Synchronization Guard (`test_packaging_and_hygiene.py`):** Programmatically locks `aim_md.__version__` (`0.5.0`) in sync across `backend/pyproject.toml`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/public/sw.js` (`aim-md-pwa-v0.5.0`), `MatrixControls.tsx`, `desktop/package.json`, `desktop/src-tauri/Cargo.toml`, `desktop/src-tauri/tauri.conf.json`, and `README.md`.
  2. **Verified Release Packaging (`v0.5.0`):** Published via `gh release create v0.5.0 --notes-file` (eliminating PowerShell escape corruption) with Windows NSIS (`-setup.exe`), MSI (`.msi`), and portable Tauri v2 (`aim-md-desktop-0.5.0-windows-x86_64.exe`) binaries, universal Python wheel (`.whl`) and sdist (`.tar.gz`), BOM-free LF `SHA256SUMS.txt`, and multi-OS/Tauri/`aim-md-mcp` installation guides.
