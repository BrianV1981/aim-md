# A.I.M. MD (`aim-md`) — Architecture & Bulletproof Master Plan (`v0.1.0 → v0.4.0`)

> **Created:** 2026-12-28 | **Status:** Blueprint Locked by Operator Brian (`@BrianV1981`)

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
│   ├── app/
│   │   ├── main.py              # FastAPI app + SPA static serving + WebSocket live-reload
│   │   ├── config.py            # Multi-vault registry (~/.aim/aim-md.yaml)
│   │   ├── vault_fs.py          # Containment-guarded atomic read/write + watchdog watcher
│   │   ├── markdown_index.py    # Incremental YAML frontmatter, [[wikilinks]], #tags, - [ ] tasks, SQLite FTS5
│   │   ├── semantic_search.py   # LanceDB hybrid vector + FTS search (nomic-embed-text)
│   │   ├── calendar_engine.py   # YYYY-MM-DD.md daily/weekly notes + dynamic template expansion
│   │   ├── query_engine.py      # Native Dataview replacement (YAML frontmatter table/card/task queries)
│   │   ├── media_bridge.py      # Native aim-recorder v2.1 (.m4a/.ogg/.flac + bookmarks/photos) & MMS viewer
│   │   ├── sync_engine.py       # Phase 3: LAN/Tailscale, WebDAV, S3/R2, Git + AIMENC1 + 3-way merge
│   │   └── cli.py / mcp_server.py # Harness-agnostic CLI & thin stdio MCP wrapper
│   └── tests/                   # 100% TDD pytest suite
├── frontend/                    # React + TypeScript + Vite + CodeMirror 6 + 6-theme Emerald Matrix PWA
├── desktop/                     # Phase 1.5/2: Tauri v2 thin native wrapper (Windows/Linux)
├── memory-wiki/                 # Persistent knowledge base
├── AGENTS.md / HANDOFF.md / README.md / LICENSE
```

---

## 4. Phased Delivery Roadmap (`v0.1.0 → v0.4.0`)

### Phase 1 (`v0.1.0`) — Sovereign Vault, CodeMirror 6 Editor, Calendar & Hybrid Search (MVP Daily Driver)
- **Backend (TDD first):**
  1. Multi-vault registry (`vault_registry.py`) supporting simultaneous switching between `aim-calendar` Daily Notes, any repo `memory-wiki/`, and personal vaults.
  2. Containment-hardened atomic `vault_fs.py` with SHA-256 ETag optimistic locking + `watchdog` live filesystem change stream over WebSocket.
  3. Incremental `markdown_index.py` indexing YAML frontmatter, `[[wikilinks]]` / backlinks, `#tags`, headings, and SQLite FTS5.
  4. Native Calendar Daily Notes API (`YYYY-MM-DD.md` date tree, auto-create from customizable Markdown templates with `{{date}}`, `{{time}}`, `{{weekday}}`, `{{title}}`).
  5. Optional LanceDB hybrid semantic search (`semantic_search.py`) with automatic graceful fallback to SQLite FTS5 when embeddings are offline.
  6. Plain-text CLI (`aim-md search`, `aim-md read`, `aim-md daily`, `aim-md backlinks`, `aim-md index`).
- **Frontend (Emerald Matrix 6-Theme PWA):**
  1. Unified 6-theme `aim-grammar` token system (`Emerald`, `OLED`, `Light`, `Navy`, `Cyber`, `Amber`), offline Inter + JetBrains Mono fonts, Matrix scramble controls, `"Own your stack. Don't rent a seat."` hero + Buy Me a Coffee footer.
  2. File tree + Vault Switcher + **Calendar Month/Day Sidebar** highlighting days with notes.
  3. **CodeMirror 6 Live-Preview Markdown Editor** (headings, bold/italic, code fences, clickable `[[wikilinks]]`, callout blocks, interactive `- [ ]` checkboxes, YAML frontmatter bar).
  4. Right inspector pane: **Backlinks**, **Outgoing Links**, **Outline**, and **Interactive Local/Global Graph View**.
  5. `Ctrl+K` / `Cmd+K` **Quick Switcher + Instant Hybrid Search** (fuzzy filename + full-text + semantic).
  6. PWA manifest + Service Worker for 1-tap install on Windows, Android, and iPhone/iPad over Tailscale.

### Phase 2 (`v0.2.0`) — Native Dataview Queries, Global Tasks, Kanban & A.I.M. Ecosystem Media
- **Native Frontmatter Query Blocks (` ```aim-query ` & Dataview-compatible views):** Render live Markdown tables, bullet lists, and stat cards filtered/sorted by folder, `#tag`, and YAML fields — zero JS plugin required.
- **Global Task Rollup & Markdown Kanban Boards:** Aggregate all `- [ ]` tasks across a vault (filter by due date, `#tag`, folder, priority) and toggle checkboxes directly back to source `.md` files atomically; render Kanban boards from standard `## Column` / `- [ ] Card` Markdown files.
- **Native A.I.M. Ecosystem Media Bridge:**
  - Detect and render inline audio players for `aim-recorder` `.m4a` / `.ogg` / `.flac` recordings embedded or linked in `aim-calendar` Daily Notes.
  - Read Schema v2.1 `.props/<stem>.json` sidecars to display **clickable timestamp bookmarks**, **inline bookmark photos** (`.props/media/<stem>_<offset_ms>.jpg`), and **geotag location pills**.
  - Render `aim-mobile-backup` MMS photo strips directly inside Daily Notes.
- **Tauri v2 Native Desktop Wrapper (`desktop/`):** Package the frontend into a crisp native Windows/Linux executable.

### Phase 3 (`v0.3.0`) — Zero-Paywall Multi-Device Sync Engine (`$0` Forever)
- **Pluggable Free Sync Transports:**
  1. **LAN / Tailscale Direct Peer Sync** (HTTP/WebSocket delta manifest sync — fast local-first default).
  2. **WebDAV** (Nextcloud, Synology NAS, OwnCloud).
  3. **S3-Compatible** (Cloudflare R2, Backblaze B2, MinIO, AWS S3 via SigV4).
  4. **Git** (`git pull --rebase` / automated commit & push to private GitHub/Gitea).
- **Conflict-Safe Offline Editing:** IndexedDB offline draft queue in the mobile PWA + deterministic 3-way line merge (`diff3`) on reconnect + automatic `.conflict-<device>-<ts>.md` fallback so edits are never lost.
- **Optional `AIMENC1` End-to-End Encryption:** Exact wire-format parity with `aim-mobile-backup`'s `BundleEncryptor` (`PBKDF2-HMAC-SHA256` 210k + `AES-256-GCM`) for untrusted cloud buckets.

### Phase 4 (`v0.4.0`) — AI-Native Shared Brain & `aim-vault` Zero-Trust Integration
- **Stdio MCP Server (`aim-md-mcp`):** Exposes safe, containment-guarded vault tools (`vault_search`, `vault_read`, `vault_daily_append`, `vault_query_tasks`, `vault_backlinks`) to any MCP-compatible agent harness.
- **Optional Local AI Vault Sidebar:** Connects to `aim-connect` / local Ollama / configured LLM endpoints (credentials brokered via `aim-vault` leases — never plaintext `.env`) to summarize Daily Notes, extract action items from call transcripts, and auto-link orphan notes.
- **Optional Read-Only Static Site Export (`aim-md publish`):** Free static HTML export (replaces `$8/mo` Obsidian Publish) deployable to Cloudflare Pages, GitHub Pages, or local LAN.
