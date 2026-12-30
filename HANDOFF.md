# A.I.M. MD (`aim-md`) — Engineering Handoff

> **Updated:** 2026-12-30T08:09:00-05:00
> **Updated by:** Antigravity (`fbdd15ff-0bf3-49fc-9490-699e37f43ce9` — sealed via `/aim-handoff`)
> **Priority Mission:** Clean post-**Issue `#19`** standby on `main` (`19/19` GitHub Issues closed, `109/109` automated tests passing: `76` `pytest` + `28` `vitest` + `5` `cargo test`, `frontend/dist` rebuilt, multi-OS CI `5/5` green) — recompile `aim-md-desktop.exe` once current open desktop window closes or await Operator Brian's next directive
> **Operator:** Brian (`@BrianV1981`)

---

## 0. COMPLETED WORK (DO NOT REVISIT)
| Session | Work | Status |
|---------|------|--------|
| `0b42fcf7` | Performed live empirical market scan of `obsidianmd/obsidian-releases` (`12,353` plugins analyzed across `40M+` combined top-category downloads) and locked product differentiation (100% `.md` vault fidelity + top demand clusters baked natively into core; zero unsandboxed JS plugins; kept separate from `aim-mobile-backup`) | ✅ RESOLVED |
| `088e159f` | Scaffolded `<repo-root>` with clean non-contributor J.O.S.H.U.A. OS (`v1.8.0` shared MCP engine), Apache-2.0 `LICENSE` + `NOTICE`, `.gitignore`, `README.md`, personalized `AGENTS.md` (5 hard invariants), seeded `memory-wiki/` (`index.md`, `log.md`, `pages/architecture_and_master_plan.md`, `pages/obsidian_plugin_demand_matrix.md`), verified `.\aim.ps1 doctor`, indexed LanceDB (`.\aim.ps1 index`), registered `aim-md` in A-Mail (`agy-desktop-sidecar`), and created clean initial `main` commit | ✅ RESOLVED |
| `fbdd15ff` | Published public Apache-2.0 repo `BrianV1981/aim-md`, shipped **Phase 1 (`v0.1.0`, Issue `#1`)** via GitOps worktree: FastAPI multi-vault engine (`19/19` `pytest` tests: `vault_registry.py`, `vault_fs.py` with `realpath`/NTFS junction guard & SHA-256 ETag `409` concurrency, `markdown_index.py` UTF-8 BOM-safe YAML/wikilinks/tags/tasks + SQLite FTS5, `calendar_engine.py`, `semantic_search.py` LanceDB RRF hybrid search, `aim-md` CLI) + React/Vite/CodeMirror 6 6-Theme Emerald Matrix PWA (`4/4` `vitest` tests + live browser visual verification) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Phase 2 (`v0.2.0`, Issue `#2`, `20b00ec`)** via GitOps worktree: `query_engine.py` (`aim-query` YAML + `dataview` DQL), `kanban_engine.py` (`## Column` / `- [ ] Card` atomic Kanban), `media_bridge.py` (`aim-recorder` Schema v2.1 `.props` bookmarks/photos/provenance/geotags + HTTP `206` byte-range audio streaming + MMS strips), `aim-md query` & `aim-md tasks` CLI (`24/24` `pytest` tests), frontend `QueryBlockCard`/`MediaEmbedCard`/`KanbanBoard`/`TasksModal` (`6/6` `vitest` tests + live browser QA), and `desktop/src-tauri/` Tauri v2 native desktop shell (`2/2` Cargo unit tests) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Phase 3 (`v0.3.0`, Issue `#3`, `dfdfa36`)** via GitOps worktree: `crypto_aimenc1.py` (`AIMENC1\0` 41-byte AAD header + `PBKDF2-HMAC-SHA256` 210k + `AES-256-GCM`), `merge_engine.py` (`diff3` 3-way merge + conflict-copy fallback), `sigv4.py` (AWS SigV4), `sync_engine.py` (LAN/Tailscale Peer, WebDAV, S3/R2, Git + `aim-md sync` & `aim-md encrypt/decrypt` CLI, `34/34` `pytest` tests), and frontend IndexedDB `offlineQueue.ts` + `SyncModal.tsx` (`8/8` `vitest` tests + live two-daemon peer sync browser QA) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Phase 4 (`v0.4.0`, Issue `#4`, `c416675`)** via GitOps worktree: `mcp_server.py` (`aim-md-mcp` FastMCP stdio JSON-RPC 2.0 server with 8 containment-guarded vault tools + `--read-only`), `ai_assistant.py` (`SecretBroker` for `AIM_VAULT_LEASE`/Keyring/Ollama with zero `.env` reads + RAG Q&A, note summary, task extraction, and orphan `[[wikilink]]` auto-linking), `publish_engine.py` (`$0` 6-theme static HTML site exporter + `aim-md publish`, `39/39` `pytest` tests), and frontend `AiAssistantTab.tsx` + `PublishModal.tsx` (`10/10` `vitest` tests + live browser QA) | ✅ RESOLVED |
| `fbdd15ff` | Executed 4-slice isolated Elephant-Goldfish Model (`egm`) audit (`74` raw findings → `36` consolidated items) and validated via A-Mail with `aim-auditor` (`thr_4006f7c6d4ea`: `36/36` confirmed, `0` false positives, added `MD-037` public-repo hygiene = `37` findings `MD-001`–`MD-037`, Pass 1 Grade `D+`, holding `v0.4.0` tag, opened dependency-ordered GitHub Issues `#5`–`#15` `[1/11]`–`[11/11]`) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Audit Remediation Wave 1 (`[1/11]`–`[3/11]`: Issues `#5`, `#6`, `#7` CLOSED on `origin/main`, `53/53` `pytest` + `10/10` `vitest` + `2/2` `cargo test` + multi-OS GitHub Actions CI green)**: `#5` (`7cc5e4b`, `26ebea0`: `backend/app/` → `backend/aim_md/`, `backend/README.md` PEP 517 wheel install, synced `requirements.txt`, `.venv` launchers, untracked local exoskeleton files, Ubuntu+Windows `.github/workflows/ci.yml`); `#6` (`6781782`: per-daemon Bearer auth across `/api/*` & `/ws/*` with loopback SPA bootstrap, strict loopback/Tauri CORS & `Origin` guards, fail-closed `AIM_MD_PEER_TOKEN`, `validate_outbound_http_url` SSRF + `allow_redirects=False`, `PublishEngine` output containment); `#7` (`67b6f56`: `VaultFS` `.md`/`.obsidian`/ADS/reserved-stem containment, thread + OS advisory file locks, read-only external cache relocation to `~/.aim/cache/aim-md/<sha256>`, non-mutating `--vault` resolution, global `--read-only` MCP/daemon enforcement, `DELETE` `If-Match` & Watchdog directory move/delete sync) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Audit Remediation Wave 2 (`[4/11]`–`[8/11]`: Issues `#8`, `#9`, `#10`, `#11`, `#12` CLOSED on `origin/main`, `67/67` `pytest` + `13/13` `vitest` + `2/2` `cargo test` + multi-OS GitHub Actions CI green)**: `#8` (`be7b8a3`: per-target `repo_uuid` sync state stopping empty-remote local vault wipe, single-encoded S3 SigV4 `%20`/`%2B`, `AIMENC1` peer wire E2EE + tombstones + binary media/`.props` sync, fail-closed `git --encrypt`, SHA-256 blob integrity & `<=600k` PBKDF2 cap, `diff3` trailing-newline & CRLF preservation, `GitSyncTransport` read-only/UTF-8 `-z`); `#9` (`3648d4f`: single-flight per-note save queue with note/vault/side-channel dirty flush, cross-note delayed-PUT isolation, `ApiHttpError` `4xx`/`5xx` separation, continuous multi-paragraph offline IndexedDB updates preserving `baseEtag`/`baseContent`, `[activeVaultId]` WS backoff & CodeMirror cursor diff); `#10` (`9f4c911`: LanceDB deleted-note pruning & 32-chunk batched `OllamaEmbedder`, `QueryEngine` `HTTP 400`/bool/quote-safe DQL/`None`-last `SORT`, CommonMark fence rules across Indexer/Kanban/`toggle_task`, Kanban sub-bullet & CRLF preservation, portable `strftime`, URL-encoded 64 KB chunked `/media/raw` + `416`); `#11` (`5bfc6f7`: DOM-XSS-free `aim-publish.js` + strict CSP, `publish: true/false` opt-in & `.aim-publish-manifest.json` stale pruning, `/media/raw` SVG `sandbox` CSP + `nosniff`, Tauri v2 CSP, inline-code/URL-safe tokenization & `![[media]]` embed export); `#12` (`0542d88`: `SecretBroker` local Ollama vs `AIM_VAULT_LEASE` precedence, span-safe `suggest_wikilinks`/`apply_wikilinks`, token-scrubbed `fallback_reason`) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Audit Remediation Wave 3 (`[9/11]`–`[11/11]`: Issues `#13`, `#14`, `#15` CLOSED) + `aim-auditor` Pass 2 Grade `A` Clearance + `MD-038` Polish (`02b6063`)**: `#13` (`5a03d28`: self-hosted `Inter` & `JetBrains Mono` `.woff2` subsets with `0` Google CDN pings, `sw.js` `v0.4.0` skipping `/media/raw` & `Range` + caching only HTTP `200` + `DELETE` eviction + network-first HTML, `MarkdownPreview` list/callout embeds & `![[Note]]` transclusion without bogus `<media>.md`, CodeMirror `visibleRanges` + YAML frontmatter metadata styling + touch/RO wikilink tap, `GraphView` bounded layout + `themeKey` repaint, delete/unmount confirmations, `SyncModal` secret scrubbing, exact `#tag` & Daily Note matching, isolated `MatrixPulseDispatchContext`); `#14` (`03cb985`: Tauri v2 embedded `frontendDist` init script + `stderr` ring-buffer diagnostic UI, `HTTP/1.0` `"service": "aim-md"` handshake, PyInstaller `build_sidecar.py` + bundled `backend/aim_md` resources, Win32 Job Object + `taskkill /F /T` & Unix `-pgid` child-tree teardown, `@tauri-apps/cli`, `beforeBuildCommand`, multi-res `icon.ico` + `icon.icns`); `#15` (`6edc1e8`: `aim-md write`, `aim-md vaults remove`, `--config`, all 21 `AIM_*` env vars & wire specs in `README.md`, converged `TOOLS.md` & `memory-wiki/`); verified **Pass 2 Grade `D+ → A`** via A-Mail (`thr_37c6cbefaac3`, `aim-auditor@87de32d`: `37/37` `MD-001`–`MD-037` closed, `93/93` tests + `5/5` multi-OS CI green, **`v0.4.0` tag hold CLEARED**) and resolved non-blocking LOW `MD-038` (`02b6063`: `69/69` `pytest` `0` warnings, `20/20` `vitest`, `4/4` `cargo test`) | ✅ RESOLVED |
| `fbdd15ff` | Published GitHub Release **`v0.4.0`**, hardened Tauri v2 desktop launch on Windows 11 + WSL2 (`2a8d6a4`, `89b3dfa`, `e6b0f71`: `custom-protocol` embedded `frontendDist`, `TcpStream::connect_timeout` WSL2 port collision skip `:8765 → :18765`, `locate_repo_root` `backend/pyproject.toml` anchor, and multi-ancestor `.venv` lookup with hermetic CI test `5/5` `cargo test`), and shipped **Issue `#16` (`ae36faf` CLOSED)** — Effortless 1-Click E2EE Sync Pairing (`aimpair1:` + zero-dependency ISO/IEC 18004 SVG `QrCodeSvg.tsx`), OS Keyring secret persistence (`SyncCredentialStore` + `AIM_MD_KEYRING_BACKEND` test isolation, zero plaintext secrets on disk), SHA-256 hashed peer invite tokens (`PeerPairingStore`), background post-save & periodic Auto-Sync (`SYNC · AUTO`), `⚡ EASY PAIR` + `🛠️ POWER USER` dual-tab `SyncModal.tsx`, and CLI `aim-md sync pair-init|pair-join|pair-revoke|forget-keys` (`98/98` tests passing: `71` `pytest` + `22` `vitest` + `5` `cargo test`) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Issue `#17` (`51de6fb` CLOSED)** & recompiled both `frontend/dist` and `aim-md-desktop.exe`: published **Competitor & Open-Source Comparison Matrix** (`README.md` + `memory-wiki/`), built **Native JSON Canvas 1.0 (`.canvas`) Visual Boards** (`canvas_engine.py` + `CanvasBoard.tsx` + `aim-md canvas` CLI + `vault_canvas_list|read|write` MCP + `.canvas` E2EE sync), built **Visual GFM Table Grid Editor, Sorter & Zero-`eval()` Spreadsheet Formulas** (`table_engine.py` + `InteractiveTableBlock.tsx` + `aim-md table` CLI supporting `=SUM`/`=AVG`/`=MIN`/`=MAX`/`=COUNT`/`=ROUND`/`=B1*C1`), and built **ISO-8601 Weekly (`YYYY-Www.md`) & Monthly (`YYYY-MM.md`) Periodic Notes & Idempotent Rollups** (`calendar_engine.py` + `CalendarWidget.tsx` `Wxx` week gutter + `REFRESH ROLLUP` + `aim-md periodic` CLI + `vault_periodic_rollup` MCP; `104/104` tests passing: `74` `pytest` + `25` `vitest` + `5` `cargo test`) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Issue `#18` (`78f85d9` CLOSED)** & rebuilt production `frontend/dist`: authored **`USER_GUIDE.md`** + searchable offline in-app `USER GUIDE` tab, replaced verbose topbar `"EMERALD MATRIX"` button with compact Settings gear + HUD Edit/Lock + User Guide icons opening 4-tab **`SettingsModal.tsx`** (`Appearance & Editor`, `HUD & Layout`, `Vault & Tools`, `User Guide`), and built the **Game-Style HUD Layout Edit & Lock System** (`hudLayout.ts`, `aim-md-hud-layout-v1`: presets `Balanced Cockpit` / `Zen Writer` / `Architect Wide` / `Southpaw Mirrored`, draggable dock resize splitters, Left/Right dock swap, Explorer module ordering & hiding, Topbar action streamlining, font size/prose width/density controls; `106/106` tests passing: `74` `pytest` + `27` `vitest` + `5` `cargo test`) | ✅ RESOLVED |
| `fbdd15ff` | Shipped **Issue `#19` (`1d406a6` CLOSED)** & rebuilt production `frontend/dist`: built security-guarded cross-OS directory browser (`backend/aim_md/fs_browser.py` + `GET /api/fs/browse` & `POST /api/fs/mkdir` behind Bearer auth + `_require_dynamic_vault_mutation_allowed()`) and interactive **`FolderNavigator.tsx`** inside **Mount Local Vault** & **Static Site Publisher** (quick-jump OS drives/locations, clickable breadcrumbs, `+ NEW FOLDER`, `OBSIDIAN VAULT`/`.md` count badges, auto-filled display name, and direct path `GO`; `109/109` tests passing: `76` `pytest` + `28` `vitest` + `5` `cargo test`) | ✅ RESOLVED |

---

## 1. PROJECT IDENTITY
**A.I.M. MD** (`aim-md`, Apache-2.0 License + `NOTICE`) is a **100% open-source, paywall-free, local-first Markdown, Calendar & AI-Native Knowledge OS** built to replace closed-source Obsidian across Windows, Linux, Android, and iOS.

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

## 2. YOUR MISSION: POST-`#19` STANDBY, DESKTOP BINARY REFRESH & OPTIONAL `v0.5.0` RELEASE

> **RELEASE & TEST STATUS:** Public GitHub Release **`v0.4.0`** is live, and post-`v0.4.0` expansions **Issue `#16`** (`ae36faf`, Easy Pair QR + OS Keyring + Auto-Sync), **Issue `#17`** (`51de6fb`, Competitor Matrix + JSON `.canvas` Visual Boards + Visual GFM Table Formulas + Weekly/Monthly Periodic Rollups), **Issue `#18`** (`78f85d9`, Settings Gear Hub + Game-Style HUD Edit/Lock Mode + `USER_GUIDE.md`), and **Issue `#19`** (`1d406a6`, Cross-OS `FolderNavigator` Directory Picker for Vault Mount & Static Publish) are merged to `origin/main` (`19/19` GitHub Issues `#1`–`#19` CLOSED, `109/109` automated tests green: `76/76` `pytest`, `28/28` `vitest`, `5/5` `cargo test`, multi-OS CI `5/5` green). Root `frontend/dist` is freshly built; because `aim-md-desktop.exe` was actively open during `#18` and `#19` promotion, closing the desktop window and running `cargo build --release --manifest-path desktop\src-tauri\Cargo.toml` once embeds `#18` (Settings Gear + HUD Edit Mode) and `#19` (`FolderNavigator`) into the native `.exe` in ~8s.

### Execution Queue (Awaiting Operator Directive)

#### 1️⃣ Cut `v0.5.0` Annotated Release Tag & Standalone Installer Bundle (When Commanded by Operator Brian)
- **Context:** Confirm with Operator Brian before bumping `0.4.0 → 0.5.0` or pushing a new public release tag bundling Issues `#16` (1-click QR E2EE pairing + OS Keyring + Auto-Sync), `#17` (`.canvas` Visual Boards + GFM Table Formulas + Weekly/Monthly Periodic Rollups), `#18` (Settings Gear Hub + Game-Style HUD Edit/Lock Mode + `USER_GUIDE.md`), and `#19` (Cross-OS `FolderNavigator` Picker).

#### 2️⃣ Optional Future Targets (Only If Requested by Operator)
- Optional native Android / iOS Tauri v2 mobile target packaging (`tauri android init` / `tauri ios init`) atop the offline-capable PWA.

---

## 3. DETAILED ANALYSIS / BREAKDOWN (WAVE 1 CONTRACTS ALREADY IN PLACE)
- **Package & Build Contract (`#5`):** Python package lives at `backend/aim_md/` (entry points `aim_md.cli:main` and `aim_md.mcp_server:main`). `backend/README.md` must remain inside `backend/` so `pip install ./backend` (PEP 517 isolated wheel builds) succeeds without escaping `backend/`.
- **Daemon Auth, Peer Pairing & Keyring Contract (`#6`, `#16`):** Every `/api/*` request (except `/api/health` and `/api/vaults/{id}/sync/peer/*`) requires `Authorization: Bearer <token>` (or `X-Aim-Md-Token`; `/media/raw` `GET`/`HEAD` also accepts `?token=` or `aim_md_session` cookie). Loopback `GET /` injects `<meta name="aim-md-token">` into served `index.html`; tests instantiating `create_app(...)` pass `headers={"Authorization": f"Bearer {app.state.api_token}"}` on `TestClient` and `?token={app.state.api_token}` on WebSockets. `/sync/peer/*` fails closed (`403`) unless either `AIM_MD_PEER_TOKEN` is set OR an active `PeerPairingStore` SHA-256 token digest exists in `<meta_dir>/sync/peer_pairing.json`. `backend/tests/conftest.py` sets `AIM_MD_KEYRING_BACKEND=memory` automatically so `pytest` never touches the host OS Keyring.
- **Storage, Lock & Read-Only Contract (`#7`):**
  - `VaultFS` enforces `.md`/`.markdown` extensions on note CRUD, blocks `.git`, `.aim-md`, `.obsidian`, `.trash`, `:` (NTFS ADS), trailing dots/spaces, and Windows reserved stems (`CON`, `NUL`, `COM1`..`9`, `LPT1`..`9`). (Non-note attachments/audio in `#8`/`#10`/`#11` must use dedicated attachment/media helpers on `VaultFS.resolve_safe_path`, NOT `read_note`/`write_note`.)
  - Use `with fs.write_lock():` (`cross_process_lock` backed by `threading.RLock` + `msvcrt.locking`/`fcntl.flock`) and `atomic_write_bytes` for all multi-step read-modify-write note or metadata mutations.
  - Read-only or unwritable vaults relocate `.aim-md` derived state (`index.db`, `lance/`, `sync/`, `ai/`) to `self.fs.meta_dir` (`AIM_MD_CACHE_DIR` or `~/.aim/cache/aim-md/<sha256_20>`). Always use `index.meta_dir` / `fs.meta_dir`, never hardcoded `root / ".aim-md"`.

---

## 4. IMPLEMENTATION STRATEGY
1. **Inspect Exact Issue Acceptance Criteria First:** Before spawning each worktree, run `gh issue view <N>` so every sub-finding (`MD-xxx`) and checklist item in the auditor-opened issue is addressed in one atomic PR/merge.
2. **Isolated GitOps Worktree Per Issue:** Run `.\aim.ps1 fix <N>` from `<repo-root>`, perform all edits and TDD inside `workspace/issue-<N>`, and set `$env:PYTHONPATH = "<repo-root>\workspace\issue-<N>\backend"` when running `pytest` so tests import the worktree's `aim_md` rather than root.
3. **Frontend Worktree Testing Trap:** When running `vitest` inside `workspace/issue-<N>/frontend`, run `npm ci --prefer-offline --no-audit` (~6s) rather than creating an NTFS junction to root `node_modules` (junctions cause duplicate `@vitest/runner` resolution and `No test suite found`).
4. **Promote, Prune Remote Archive Branch & Watch CI:** Commit with `(Closes #<N>)`, run `& "..\..\aim.ps1" promote --yes`, immediately delete the pushed `origin/archive-fix/issue-<N>-*` backup branch (`git push origin --delete archive-fix/...`) so `origin/main` stays the sole remote branch (`MD-037`), and verify `gh run list --branch main --limit 1` passes all 5 CI jobs.

---

## 5. THE CRITICAL TRAPS & WARNINGS
> **⚠️ INVARIANTS & TRAPS**
> 1. **CI PUBLIC REDACTION GATE (`.github/workflows/ci.yml`):** Never stage `joshua_os/`, `aim`, `aim.cmd`, `aim.ps1`, `workspace/`, `archive/`, `artifacts/`, or `*.lance/`, and NEVER put developer workstation paths (`C:\Users\<name>\...`, `/mnt/c/Users/<name>/...`, `/home/<name>/aim-...`) in any tracked code, test, `HANDOFF.md`, or `memory-wiki/**` file — CI fails immediately on match!
> 2. **NEVER CORRUPT USER VAULTS:** All tests MUST run against temporary fixtures (`tmp_path`) — never mutate live `~/aim-calendar` Daily Notes during development!
> 3. **PLAIN `.md` IS KING:** Derived SQLite/LanceDB indexes live strictly under `fs.meta_dir` (`.aim-md/` or `~/.aim/cache/aim-md/<sha256_20>`) and must be 100% rebuildable from `.md` files alone.
> 4. **WINDOWS POWERSHELL 5.1 & WSL:** Never invoke bare `python3` on Windows (`rc=9009` Microsoft Store stub — use `.\aim.ps1` or `.\joshua_os\venv\Scripts\python.exe`), never chain commands with `&&` in PowerShell 5.1, and avoid `wsl -e bash -lc` login-shell hangs (use `aim-mail --wake` or `wsl.exe --exec`).
> 5. **SURGICAL STAGING & HANDOFF EDITS:** Never run `git add .` or `git commit -a`; never overwrite `HANDOFF.md` from scratch or delete historical rows in `§0`.

---

## 6. KEY PATHS
- **Project Root:** `.` (`aim-md`, remote `https://github.com/BrianV1981/aim-md`)
- **Constitution & CI Gate:** `.\AGENTS.md`, `.\.github\workflows\ci.yml`
- **Local Gitignored J.O.S.H.U.A. Launcher:** `.\aim.ps1` / `.\aim.cmd` (local disk only — never `git add`)
- **Backend Package (`aim_md`):** `.\backend\aim_md\` (`main.py`, `vault_fs.py`, `vault_registry.py`, `fs_browser.py`, `markdown_index.py`, `semantic_search.py`, `calendar_engine.py`, `canvas_engine.py`, `table_engine.py`, `sync_pairing.py`, `sync_engine.py`, `sigv4.py`, `merge_engine.py`, `crypto_aimenc1.py`, `query_engine.py`, `kanban_engine.py`, `media_bridge.py`, `publish_engine.py`, `ai_assistant.py`, `mcp_server.py`, `cli.py`)
- **Backend Pytest Suite (`76` tests, isolated via `conftest.py` `AIM_MD_KEYRING_BACKEND=memory`):** `.\backend\tests\`
- **Frontend PWA (`28` Vitest tests across 7 suites + `FolderNavigator.tsx` + `SettingsModal.tsx` + `hudLayout.ts` + `CanvasBoard.tsx` + `InteractiveTableBlock.tsx` + `QrCodeSvg.tsx` + self-hosted `.woff2` fonts):** `.\frontend\src\` (`App.tsx`, `api/client.ts`, `layout/hudLayout.ts`, `sync/offlineQueue.ts`, `components/`), `.\frontend\public\sw.js`, `.\frontend\public\fonts\`, & `.\USER_GUIDE.md`
- **Tauri v2 Desktop Wrapper (`5` Cargo tests + freshly compiled `aim-md-desktop.exe` + PyInstaller sidecar script):** `.\desktop\src-tauri\` (`src/daemon.rs`, `src/main.rs`, `tauri.conf.json`, `icons/`) & `.\desktop\scripts\build_sidecar.py`
- **Memory Wiki:** `.\memory-wiki\index.md`, `.\memory-wiki\log.md`, `.\memory-wiki\pages\architecture_and_master_plan.md`, `.\memory-wiki\pages\obsidian_plugin_demand_matrix.md`

---

## 7. THE FULL PICTURE / WHAT COMES AFTER
- **Blueprint Phases 1–4 (`#1`–`#4`):** ✅ COMPLETE (`v0.1.0 → v0.4.0` core stack shipped).
- **Hardening Waves 1–3 (`#5`–`#15` + `MD-038`):** ✅ COMPLETE (`11/11` audit issues closed across `6c4b29d..02b6063`; `93/93` automated tests + `5/5` multi-OS GitHub Actions CI jobs green).
- **Independent `aim-auditor` Pass 2 Delta Re-Audit & `v0.4.0` Release:** ✅ COMPLETE (**Grade `A`**, `38/38` `MD-001`–`MD-038` closed, GitHub Release `v0.4.0` published).
- **Effortless E2EE Sync UX & Desktop WSL2 Coexistence (`#16`, `ae36faf` + `e6b0f71`):** ✅ COMPLETE (`1-click aimpair1:` + SVG QR pairing, OS Keyring persistence, background Auto-Sync, and power-user CLI/manual parity; `98/98` automated tests passing).
- **Competitor Moat Matrix, Native JSON `.canvas` Boards, GFM Table Formulas & Weekly/Monthly Periodic Rollups (`#17`, `51de6fb`):** ✅ COMPLETE (all top Obsidian plugin-store demand clusters now native in core; `104/104` automated tests passing).
- **Streamlined Settings Gear Hub, Game-Style HUD Edit/Lock Mode & `USER_GUIDE.md` (`#18`, `78f85d9`):** ✅ COMPLETE (`106/106` automated tests passing).
- **Cross-OS Interactive Folder Navigator & Vault Directory Picker (`#19`, `1d406a6`):** ✅ COMPLETE (`109/109` automated tests passing).

---

## 8. OPERATOR PREFERENCES
- **Direct, concise, zero fluff.** Cap visible numbered lists at 5 items, link referenced files via clickable `file:///` links, and end every response with the mandatory plain-English `🔊` Spoken Summary block (`AGENTS.md` §1).
- **Mandatory Per-Phase `/aim-handoff`:** Operator Brian explicitly directed: *"proceed, and after every phase, please perform a `/aim-handoff`"*. Always run the complete `/aim-handoff` pipeline (auto-wiki delta + `.\aim.ps1 index` + surgical `0–9` `HANDOFF.md` edit + `.\aim.ps1 agy-blackbox` + direct push to `origin/main`) after each completed phase/feature wave.
- **YOLO Restraint Mandate:** Answer Inquiries and STOP; never mutate code unprompted.
- **Strict GitOps Worktrees (`.\aim.ps1 fix <id>` → TDD → `..\..\aim.ps1 promote --yes` → delete `origin/archive-fix/*`)** with surgical `git add <file>` staging (`memory-wiki/` and `HANDOFF.md` commit directly to `main`; note any untracked personal notes under `memory-wiki/Daily Notes/` must never be staged into git).

---

## 9. IMMEDIATE NEXT STEPS
1. Run `.\aim.ps1 doctor`, `git status -sb`, `gh issue list --state open`, and `aim-mail inbox aim-md --state active` to confirm clean standby state (leave any untracked `memory-wiki/Daily Notes/` test notes untouched and unstaged).
2. Once no `aim-md-desktop` window is open (`Get-Process aim-md-desktop -ErrorAction SilentlyContinue`), run `cargo build --release --manifest-path desktop\src-tauri\Cargo.toml` so `desktop\src-tauri\target\release\aim-md-desktop.exe` embeds the freshly built `#18` and `#19` `frontend/dist` bundle.
3. Await Operator Brian's walkthrough feedback or command to cut a `v0.5.0` release tag bundling Issues `#16`–`#19`.
