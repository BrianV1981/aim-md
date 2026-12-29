# A.I.M. MD (`aim-md`) — Engineering Handoff

> **Updated:** 2026-12-29T16:10:00-05:00
> **Updated by:** Antigravity (`fbdd15ff-0bf3-49fc-9490-699e37f43ce9`)
> **Priority Mission:** All 4 Roadmap Phases (`v0.1.0 → v0.4.0`) **SHIPPED & VERIFIED ON `origin/main`** — Ready for live daily-driver operation (`.\aim-md.ps1 serve`), desktop packaging (`cargo tauri build`), or future Operator feature directives
> **Operator:** Brian (`@BrianV1981`)

---

## 0. COMPLETED WORK (DO NOT REVISIT)
| Session | Work | Status |
|---------|------|--------|
| `0b42fcf7` | Performed live empirical market scan of `obsidianmd/obsidian-releases` (`12,353` plugins analyzed across `40M+` combined top-category downloads) and locked product differentiation (100% `.md` vault fidelity + top demand clusters baked natively into core; zero unsandboxed JS plugins; kept separate from `aim-mobile-backup`) | ✅ RESOLVED |
| `088e159f` | Scaffolded `C:\Users\kingb\aim-md` with clean non-contributor J.O.S.H.U.A. OS (`v1.8.0` shared MCP engine), Apache-2.0 `LICENSE` + `NOTICE`, `.gitignore`, `README.md`, personalized `AGENTS.md` (5 hard invariants), seeded `memory-wiki/` (`index.md`, `log.md`, `pages/architecture_and_master_plan.md`, `pages/obsidian_plugin_demand_matrix.md`), verified `.\aim.ps1 doctor`, indexed LanceDB (`.\aim.ps1 index`), registered `aim-md` in A-Mail (`agy-desktop-sidecar`), and created clean initial `main` commit | ✅ RESOLVED |
| `fbdd15ff` | Published public Apache-2.0 repo `BrianV1981/aim-md`, shipped **Phase 1 (`v0.1.0`, Issue `#1`)** via GitOps worktree: FastAPI multi-vault engine (`19/19` `pytest` tests: `vault_registry.py`, `vault_fs.py` with `realpath`/NTFS junction guard & SHA-256 ETag `409` concurrency, `markdown_index.py` UTF-8 BOM-safe YAML/wikilinks/tags/tasks + SQLite FTS5, `calendar_engine.py`, `semantic_search.py` LanceDB RRF hybrid search, `aim-md` CLI) + React/Vite/CodeMirror 6 6-Theme Emerald Matrix PWA (`4/4` `vitest` tests + live browser visual verification) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Phase 2 (`v0.2.0`, Issue `#2`, `20b00ec`)** via GitOps worktree: `query_engine.py` (`aim-query` YAML + `dataview` DQL), `kanban_engine.py` (`## Column` / `- [ ] Card` atomic Kanban), `media_bridge.py` (`aim-recorder` Schema v2.1 `.props` bookmarks/photos/provenance/geotags + HTTP `206` byte-range audio streaming + MMS strips), `aim-md query` & `aim-md tasks` CLI (`24/24` `pytest` tests), frontend `QueryBlockCard`/`MediaEmbedCard`/`KanbanBoard`/`TasksModal` (`6/6` `vitest` tests + live browser QA), and `desktop/src-tauri/` Tauri v2 native desktop shell (`2/2` Cargo unit tests) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Phase 3 (`v0.3.0`, Issue `#3`, `dfdfa36`)** via GitOps worktree: `crypto_aimenc1.py` (`AIMENC1\0` 41-byte AAD header + `PBKDF2-HMAC-SHA256` 210k + `AES-256-GCM`), `merge_engine.py` (`diff3` 3-way merge + conflict-copy fallback), `sigv4.py` (AWS SigV4), `sync_engine.py` (LAN/Tailscale Peer, WebDAV, S3/R2, Git + `aim-md sync` & `aim-md encrypt/decrypt` CLI, `34/34` `pytest` tests), and frontend IndexedDB `offlineQueue.ts` + `SyncModal.tsx` (`8/8` `vitest` tests + live two-daemon peer sync browser QA) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Phase 4 (`v0.4.0`, Issue `#4`, `c416675`)** via GitOps worktree: `mcp_server.py` (`aim-md-mcp` FastMCP stdio JSON-RPC 2.0 server with 8 containment-guarded vault tools + `--read-only`), `ai_assistant.py` (`SecretBroker` for `AIM_VAULT_LEASE`/Keyring/Ollama with zero `.env` reads + RAG Q&A, note summary, task extraction, and orphan `[[wikilink]]` auto-linking), `publish_engine.py` (`$0` 6-theme static HTML site exporter + `aim-md publish`, `39/39` `pytest` tests), and frontend `AiAssistantTab.tsx` + `PublishModal.tsx` (`10/10` `vitest` tests + live browser QA) | ✅ RESOLVED |

---

## 1. PROJECT IDENTITY
**A.I.M. MD** (`C:\Users\kingb\aim-md`, Apache-2.0 License + `NOTICE`) is a **100% open-source, paywall-free, local-first Markdown, Calendar & AI-Native Knowledge OS** built to replace closed-source Obsidian across Windows, Linux, Android, and iOS.

- **Locked Architecture (ADR-001):**
  - **Backend (`backend/`):** Python 3.14 **FastAPI** local vault daemon + `watchdog` live reload + SQLite FTS5 + **LanceDB hybrid semantic search** (`nomic-embed-text`) + plain-text CLI (`aim-md`).
  - **Frontend (`frontend/`):** **React + TypeScript + Vite + CodeMirror 6** live-preview Markdown editor styled with all **6 canonical `aim-grammar` themes** (`Emerald`, `OLED`, `Light`, `Navy`, `Cyber`, `Amber`) + Press-Any-Button Matrix scramble, installable as an offline-capable **PWA** across Windows, Android, and iOS over LAN/Tailscale.
  - **Desktop (`desktop/`):** Thin **Tauri v2** native desktop wrapper (Rust toolchain already installed on host).
- **100% Plain-`.md` Vault Fidelity:** Opens any Obsidian vault, `aim-calendar` `YYYY-MM-DD.md` Daily Notes folder, or repo `memory-wiki/` with zero migration.

### Your Knowledge Base
- `.\memory-wiki\index.md`
- `.\memory-wiki\pages\architecture_and_master_plan.md`
- `.\memory-wiki\pages\obsidian_plugin_demand_matrix.md`
- `.\AGENTS.md`

---

## 2. YOUR MISSION: PHASED EXECUTION QUEUE (`v0.1.0 → v0.4.0`)

### Execution Queue (in order — confirm GitHub repo creation vs local-only with Brian on Turn 1 if desired!)

#### 1️⃣ Phase 1 (`v0.1.0`) — Sovereign Vault Engine + CodeMirror 6 Calendar PWA — ✅ SHIPPED (`774fe5f`, Issue `#1`)
Inside `.\aim.ps1 fix phase-1` (or GitHub Issue `#1` if remote is created):
1. **Backend Core (100% TDD via `pytest`):**
   - `vault_registry.py`: Multi-vault configuration (`~/.aim/aim-md.yaml`), supporting multiple `.md` folders simultaneously (e.g., `aim-calendar` Daily Notes + project `memory-wiki/`).
   - `vault_fs.py`: Strict `realpath` containment guard (rejects `..`, symlinks escaping root, `.git`/`.aim-md` mutation), atomic temp-file-and-rename writes, SHA-256 ETag optimistic concurrency (`409 Conflict` with conflict-copy helper instead of silent overwrite), and `watchdog` WebSocket change events.
   - `markdown_index.py`: Incremental SQLite FTS5 + graph index parsing YAML frontmatter, `[[wikilinks]]` / backlinks, `#tags`, headings, and `- [ ]` tasks.
   - `calendar_engine.py`: First-class `YYYY-MM-DD.md` Daily Notes listing/creation + dynamic templates (`{{date}}`, `{{time}}`, `{{weekday}}`, `{{title}}`).
   - `semantic_search.py`: Optional LanceDB hybrid vector+FTS search (`nomic-embed-text`) with graceful FTS5 fallback when embeddings are offline.
   - `cli.py`: Harness-agnostic `aim-md` CLI (`serve`, `search`, `daily`, `read`, `backlinks`, `index`).
2. **Frontend PWA (`frontend/`, Vitest + Playwright/browser visual verification):**
   - Scaffold Vite + React + TypeScript + **CodeMirror 6** live-preview Markdown editor.
   - Port all 6 canonical `aim-grammar` themes + Matrix scramble controls + `"Own your stack. Don't rent a seat."` hero + Buy Me a Coffee card (`buymeacoffee.com/brianv1981`).
   - Build 3-pane responsive layout: File Tree + Vault Switcher + **Calendar Sidebar** | **CodeMirror 6 Editor** | **Backlinks / Outline / Graph Inspector** + `Ctrl+K` Quick Switcher / Hybrid Search + PWA manifest.
3. Verify full `pytest` + frontend build + live browser walkthrough against a real `.md` vault (e.g. `aim-md/memory-wiki/` or `aim-calendar` Daily Notes in read-only test mode).

#### 2️⃣ Phase 2 (`v0.2.0`) — Native Dataview Queries, Tasks, Kanban, A.I.M. Media & Tauri Desktop — ✅ SHIPPED (`20b00ec`, Issue `#2`)
1. Native YAML frontmatter query blocks (`aim-query` tables/cards — replacing Dataview).
2. Global `- [ ]` task rollup panel (with atomic write-back toggle) + Markdown Kanban boards.
3. Native **A.I.M. Ecosystem Media Bridge**: inline audio player for `aim-recorder` `.m4a`/`.ogg`/`.flac` files parsing Schema v2.1 `.props/<stem>.json` clickable bookmarks, `.props/media/<stem>_<offset_ms>.jpg` photos, and geotags, plus `aim-mobile-backup` MMS photo strips.
4. Package **Tauri v2** native desktop app (`desktop/`) wrapping the exact `frontend/` bundle.

#### 3️⃣ Phase 3 (`v0.3.0`) — Zero-Paywall Multi-Device Sync (`$0` Forever) — ✅ SHIPPED (`dfdfa36`, Issue `#3`)
1. Pluggable sync backends: **LAN/Tailscale Direct Peer Sync**, **WebDAV**, **S3/R2 (SigV4)**, and **Git**.
2. Offline IndexedDB draft queue in mobile PWA + deterministic 3-way line merge (`diff3`) + `.conflict-<device>-<ts>.md` fallback.
3. Optional **`AIMENC1` AES-256-GCM** encryption matching `aim-mobile-backup`'s open binary envelope format.

#### 4️⃣ Phase 4 (`v0.4.0`) — AI-Native Shared Brain & `aim-vault` Zero-Trust Integration — ✅ SHIPPED (`c416675`, Issue `#4`)
1. Shipped `aim-md-mcp` (`mcp_server.py` + `aim-md-mcp.ps1` / `aim-md-mcp.cmd` / `aim-md-mcp`) thin FastMCP stdio MCP server exposing 8 containment-guarded tools for cross-harness agent recall/editing.
2. Shipped Zero-Trust AI Vault Sidebar (`ai_assistant.py` + `AiAssistantTab.tsx` via `aim-connect` / Ollama / `aim-vault`-brokered endpoints or deterministic air-gapped fallback) + `$0` 6-theme static site export (`publish_engine.py` + `PublishModal.tsx` + `aim-md publish`).

---

## 3. HOST ENVIRONMENT & VERIFIED TOOLCHAINS (`2026-12-28`)
- **OS:** Windows 11 + WSL2 Ubuntu (shared A-Mail mailbox at `C:\Users\kingb\.aim\mailbox` ↔ `/mnt/c/Users/kingb/.aim/mailbox`).
- **Pre-Installed Toolchains:**
  - **Python:** `3.14.3` (J.O.S.H.U.A. venv with `lancedb`, `fastmcp`, `cryptography`, `pytest`, `uvicorn`, `starlette`, `pydantic`, `watchfiles`) ✅ READY
  - **Node.js / npm:** `C:\Program Files\nodejs\node.exe` ✅ READY
  - **Rust / Cargo (for Tauri v2):** `C:\Users\kingb\.cargo\bin\cargo.exe` & `rustc.exe` ✅ READY
- **Sibling Ecosystem Workspaces (Reference for Brand & Wire Parity):**
  - `C:\Users\kingb\aim-mobile-backup` (`AIMENC1` crypto spec + 6-theme Emerald Matrix tokens + `AimMatrixScramble`)
  - `C:\Users\kingb\aim-recorder` (Schema v2.1 `.props/<stem>.json` + `.props/media/*.jpg` + `.m4a`/`.ogg`/`.flac`)
  - `C:\Users\kingb\aim-vault` (Zero-trust harness-agnostic secret broker)
  - WSL2 `~/aim-calendar` (Live `YYYY-MM-DD.md` Daily Notes + audio diarization pipeline)
- **A-Mail Identity:** Registered as `aim-md` (`driver=agy-desktop-sidecar`, `--cwd C:\Users\kingb\aim-md`).

---

## 4. CRITICAL TRAPS & OPERATIONAL WARNINGS
> **⚠️ INVARIANTS & TRAPS**
> 1. **NEVER CORRUPT USER VAULTS:** All tests MUST run against temporary fixtures (`tmp_path`) — never mutate live `~/aim-calendar` Daily Notes during development!
> 2. **PLAIN `.md` IS KING:** Derived SQLite/LanceDB indexes live strictly under `.aim-md/` (gitignored & never synced as user notes) and must be 100% rebuildable from `.md` files alone.
> 3. **STRICT PATH CONTAINMENT:** Always canonicalize and verify paths stay inside the active vault root before any read/write/delete.
> 4. **WINDOWS POWERSHELL 5.1:** Never invoke bare `python3` on Windows (`rc=9009` Microsoft Store stub — use `.\aim.ps1` or `.\joshua_os\venv\Scripts\python.exe`), and never chain commands with `&&` in PowerShell 5.1.
> 5. **UNIFIED BRANDING:** Match the 6 canonical `aim-grammar` themes (`emerald`/`oled`/`light`/`navy`/`cyber`/`amber`), Press-Any-Button Matrix scramble, `"Own your stack. Don't rent a seat."` hero, and Buy Me a Coffee (`buymeacoffee.com/brianv1981`) card used across `aim-mobile-backup` and `aim-recorder`.

---

## 5. KEY PATHS
- **Project Root:** `C:\Users\kingb\aim-md`
- **Constitution:** `.\AGENTS.md`
- **J.O.S.H.U.A. CLI Launcher:** `.\aim.ps1` / `.\aim.cmd`
- **Memory Wiki:** `.\memory-wiki\index.md`, `.\memory-wiki\log.md`, `.\memory-wiki\pages\architecture_and_master_plan.md`, `.\memory-wiki\pages\obsidian_plugin_demand_matrix.md`

---

## 6. OPERATOR PREFERENCES
- **Direct, concise, zero fluff.** End every response with the mandatory `🔊` Spoken Summary block (`AGENTS.md` §1).
- **YOLO Restraint Mandate:** Answer Inquiries and STOP; never mutate code unprompted.
- **Strict GitOps Worktrees (`.\aim.ps1 fix <id>` → TDD → `..\..\aim.ps1 promote`)** with surgical `git add <file>` staging (`memory-wiki/` and `HANDOFF.md` commit directly to `main`).

---

## 7. IMMEDIATE NEXT STEPS
1. Run `.\aim.ps1 doctor`, `git status -sb`, and `aim-mail --mailbox-dir "C:\Users\kingb\.aim\mailbox" inbox aim-md --state active`.
2. All 4 blueprint phases (`v0.1.0 → v0.4.0`) are shipped and verified on `origin/main` (`39/39` `pytest`, `10/10` `vitest`, `2/2` Rust `cargo test`).
3. Await Operator Brian's next directive (e.g., pointing `.\aim-md.ps1 serve` at live vaults, packaging a signed Windows installer via `cargo tauri build`, or extending mobile/Tailscale workflows).
