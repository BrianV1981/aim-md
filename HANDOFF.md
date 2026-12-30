# A.I.M. MD (`aim-md`) — Engineering Handoff

> **Updated:** 2026-12-29T22:10:00-05:00
> **Updated by:** Antigravity (`fbdd15ff-0bf3-49fc-9490-699e37f43ce9`)
> **Priority Mission:** Execute **Audit Remediation Wave 2 (`[4/11]`–`[8/11]`: Issues `#8`, `#9`, `#10`, `#11`, `#12`)** via strict GitOps worktrees, then run mandatory **`/aim-handoff`**, followed by **Wave 3 (`[9/11]`–`[11/11]`: Issues `#13`, `#14`, `#15` + `aim-auditor` Pass 2 Delta Re-Audit)** before tagging `v0.4.0`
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

## 2. YOUR MISSION: EGM + `aim-auditor` REMEDIATION QUEUE (`#8 → #15`)

> **MANDATORY OPERATOR RULE:** Execute a full **`/aim-handoff`** (`memory-wiki/` delta + `.\aim.ps1 index` + surgical `0–9` `HANDOFF.md` update + `.\aim.ps1 agy-blackbox` + direct push to `origin/main`) **after EVERY remediation phase** (after Wave 2 `#8`–`#12`, and after Wave 3 `#13`–`#15` + Pass 2 `aim-auditor` re-audit). Hold the `v0.4.0` git tag until `aim-auditor` Pass 2 clears all `MD-001`–`MD-037` items.

### Execution Queue (Strict Dependency Order)

#### 1️⃣ Wave 2 (`[4/11]`–`[8/11]`) — Sync/Crypto/`diff3`, Editor Offline Queue, Data Plane & AppSec (PRIORITY MISSION)
1. **Issue `#8` (`[4/11]`, `.\aim.ps1 fix 8`) — Sync Safety, SigV4, Peer E2EE, Tombstones & `diff3` (`MD-001`, `MD-005`, `MD-009`, `MD-015`..`MD-019`, `MD-032`):**
   - **Problem:** Switching sync target/bucket to an empty remote treats pre-synced local notes as "deleted remotely" and wipes local `.md` files (`MD-001`); `sigv4.py` double-encodes `%20` → `%2520` breaking S3/R2 paths with spaces (`MD-005`); `LanPeerSyncTransport` silently ignores `encrypt_aimenc1=True` (`MD-009`); tombstones, `diff3` missing-trailing-newline concatenation, attachment/media sync, and Git sync edge cases need hardening (`MD-015`..`MD-019`).
   - **Key files:** `backend/aim_md/sync_engine.py`, `backend/aim_md/sigv4.py`, `backend/aim_md/merge_engine.py`, `backend/aim_md/crypto_aimenc1.py`, `backend/aim_md/main.py`.
2. **Issue `#9` (`[5/11]`, `.\aim.ps1 fix 9`) — Editor Note-Switch Dirty Flush, Stale-Save Race & Continuous Offline Queue (`MD-003`, `MD-004`, `MD-025`):**
   - **Problem:** Switching notes inside the autosave debounce window discards unsaved edits or lands an in-flight save response onto the newly opened note (`MD-003`); `offlineQueue.ts` only enqueues on failed network saves rather than persisting live keystrokes/drafts and can clobber side-channel Kanban/task mutations (`MD-004`, `MD-025`).
   - **Key files:** `frontend/src/App.tsx`, `frontend/src/components/CodeMirrorEditor.tsx`, `frontend/src/utils/offlineQueue.ts`.
3. **Issue `#10` (`[6/11]`, `.\aim.ps1 fix 10`) — LanceDB Ghost-Note Pruning, QueryEngine 400/Sort, Fence Nesting, Windows `strftime` & Chunked Media (`MD-013`, `MD-014`, `MD-029`, `MD-036`):**
   - **Problem:** `SemanticSearchEngine` never prunes deleted notes from LanceDB (`MD-014`); malformed YAML/type comparisons in `QueryEngine` raise `500` instead of `400` and `DESC` sort places `None` first (`MD-029`); nested 3-backtick/tilde fences inside 4-backtick blocks prematurely exit `in_fence` in `KanbanEngine`/`MarkdownIndex` and Kanban splits indented sub-bullets/strips CRLF (`MD-013`); Windows `strftime` `%-d` format tokens and full-file memory reads on HTTP `206` media streaming need hardening (`MD-036`).
   - **Key files:** `backend/aim_md/semantic_search.py`, `backend/aim_md/query_engine.py`, `backend/aim_md/kanban_engine.py`, `backend/aim_md/markdown_index.py`, `backend/aim_md/calendar_engine.py`, `backend/aim_md/media_bridge.py`.
4. **Issue `#11` (`[7/11]`, `.\aim.ps1 fix 11`) — Static Publisher DOM XSS, `publish: true/false` Opt-In & SVG/CSP Hardening (`MD-006`, `MD-007`, `MD-022`, `MD-032`):**
   - **Problem:** Exported static HTML search/backlink widgets use unescaped `innerHTML` (`MD-006`); `PublishEngine` exports notes with `publish: false` when no filter is set (`MD-007`); SVG media responses and static/Tauri CSP headers require sandboxing (`MD-022`).
   - **Key files:** `backend/aim_md/publish_engine.py`, `backend/aim_md/media_bridge.py`, `desktop/src-tauri/tauri.conf.json`.
5. **Issue `#12` (`[8/11]`, `.\aim.ps1 fix 12`) — `SecretBroker` Precedence & Span-Safe `apply_wikilinks` (`MD-020`, `MD-021`, `MD-036`):**
   - **Problem:** `SecretBroker` routes local Ollama (`provider="ollama"`) through `AIM_VAULT_LEASE` when present in the shell environment (`MD-020`); `apply_wikilinks` can rewrite text inside YAML frontmatter, fenced code blocks, existing `[[wikilinks]]`, or Markdown URLs (`MD-021`).
   - **Key files:** `backend/aim_md/ai_assistant.py`, `backend/tests/test_ai_and_publish.py`.
6. **Mandatory Wave 2 Closeout:** Verify multi-OS GitHub Actions CI green on `origin/main` and execute **`/aim-handoff`**.

#### 2️⃣ Wave 3 (`[9/11]`–`[11/11]`) — Service Worker/Fonts/PWA UX, Tauri v2 Sidecar & CLI/Docs + Pass 2 Re-Audit
1. **Issue `#13` (`[9/11]`, `.\aim.ps1 fix 13`):** Fix `sw.js` HTTP `206` / `>=400` cache poisoning, self-host UI/mono fonts (`0` external Google Fonts CDN requests), and polish `MarkdownPreview`, `CodeMirrorEditor`, and `GraphView` (`MD-023`, `MD-024`, `MD-026`, `MD-033`, `MD-034`).
2. **Issue `#14` (`[10/11]`, `.\aim.ps1 fix 14`):** Bundle Tauri v2 backend sidecar, keep WebView on `frontendDist` (passing daemon port/token via IPC instead of `window.location.replace`), add Windows Job-Object child teardown, and ship multi-OS bundle icons/configs (`MD-011`, `MD-030`).
3. **Issue `#15` (`[11/11]`, `.\aim.ps1 fix 15`):** Ship `aim-md write` and `aim-md vaults remove` CLI commands, document all `14` `AIM_*` environment variables & wire specs in `README.md`, converge `memory-wiki/` & `HANDOFF.md`, dispatch `aim-auditor` over A-Mail for **Pass 2 Delta Re-Audit**, and run final **`/aim-handoff`** (`MD-027`, `MD-035`).

---

## 3. DETAILED ANALYSIS / BREAKDOWN (WAVE 1 CONTRACTS ALREADY IN PLACE)
- **Package & Build Contract (`#5`):** Python package lives at `backend/aim_md/` (entry points `aim_md.cli:main` and `aim_md.mcp_server:main`). `backend/README.md` must remain inside `backend/` so `pip install ./backend` (PEP 517 isolated wheel builds) succeeds without escaping `backend/`.
- **Daemon Auth & Origin Contract (`#6`):** Every `/api/*` request (except `/api/health` and `/api/vaults/{id}/sync/peer/*`) requires `Authorization: Bearer <token>` (or `X-Aim-Md-Token`; `/media/raw` `GET`/`HEAD` also accepts `?token=` or `aim_md_session` cookie). Loopback `GET /` injects `<meta name="aim-md-token">` into served `index.html`; tests instantiating `create_app(...)` pass `headers={"Authorization": f"Bearer {app.state.api_token}"}` on `TestClient` and `?token={app.state.api_token}` on WebSockets. `/sync/peer/*` fails closed (`403`) unless `AIM_MD_PEER_TOKEN` is set.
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
- **Backend Package (`aim_md`):** `.\backend\aim_md\` (`main.py`, `vault_fs.py`, `vault_registry.py`, `markdown_index.py`, `semantic_search.py`, `sync_engine.py`, `sigv4.py`, `merge_engine.py`, `crypto_aimenc1.py`, `query_engine.py`, `kanban_engine.py`, `media_bridge.py`, `publish_engine.py`, `ai_assistant.py`, `mcp_server.py`, `cli.py`)
- **Backend Pytest Suite (`53` tests):** `.\backend\tests\`
- **Frontend PWA (`10` Vitest suites):** `.\frontend\src\` (`App.tsx`, `api/client.ts`, `utils/offlineQueue.ts`, `components/`) & `.\frontend\public\sw.js`
- **Tauri v2 Desktop Wrapper (`2` Cargo tests):** `.\desktop\src-tauri\` (`src/daemon.rs`, `src/lib.rs`, `tauri.conf.json`)
- **Memory Wiki:** `.\memory-wiki\index.md`, `.\memory-wiki\log.md`, `.\memory-wiki\pages\architecture_and_master_plan.md`, `.\memory-wiki\pages\obsidian_plugin_demand_matrix.md`

---

## 7. THE FULL PICTURE / WHAT COMES AFTER
- **Wave 1 (`#5`–`#7`):** ✅ COMPLETE (`3/11` issues closed; foundation, multi-OS CI, daemon auth/CORS/SSRF, and storage containment/locks/read-only cache hardened).
- **Wave 2 (`#8`–`#12`):** ⏳ NEXT (`5/11` issues: Sync/SigV4/E2EE/`diff3` → Editor/OfflineQueue → LanceDB/Query/Kanban/Media → Static Publisher XSS/`publish: true`/CSP → AI `SecretBroker`/`apply_wikilinks`) → **Mandatory `/aim-handoff`**.
- **Wave 3 (`#13`–`#15`):** ⏳ FINAL (`3/11` issues: Service Worker/Self-Hosted Fonts/PWA UX → Tauri v2 Bundled Sidecar/Job-Object/Icons → `aim-md write` CLI & `14` `AIM_*` Env Docs) → **Dispatch `aim-auditor` via A-Mail for Pass 2 Delta Re-Audit** → **Cut `v0.4.0` Release Tag** → **Final `/aim-handoff`**.

---

## 8. OPERATOR PREFERENCES
- **Direct, concise, zero fluff.** Cap visible numbered lists at 5 items, link referenced files via clickable `file:///` links, and end every response with the mandatory plain-English `🔊` Spoken Summary block (`AGENTS.md` §1).
- **Mandatory Per-Phase `/aim-handoff`:** Operator Brian explicitly directed: *"proceed, and after every phase, please perform a `/aim-handoff`"*. Run the complete `/aim-handoff` pipeline (auto-wiki delta + `.\aim.ps1 index` + surgical `0–9` `HANDOFF.md` edit + `.\aim.ps1 agy-blackbox` + direct push to `origin/main`) after Wave 2 and after Wave 3.
- **YOLO Restraint Mandate:** Answer Inquiries and STOP; never mutate code unprompted.
- **Strict GitOps Worktrees (`.\aim.ps1 fix <id>` → TDD → `..\..\aim.ps1 promote --yes` → delete `origin/archive-fix/*`)** with surgical `git add <file>` staging (`memory-wiki/` and `HANDOFF.md` commit directly to `main`).

---

## 9. IMMEDIATE NEXT STEPS
1. Run `.\aim.ps1 doctor`, `git status -sb`, `aim-mail inbox aim-md --state active`, and `gh issue view 8`.
2. Spawn `.\aim.ps1 fix 8` and begin **Wave 2 (`[4/11]`–`[8/11]`: Issues `#8`, `#9`, `#10`, `#11`, `#12`)**, starting with `sync_engine.py` empty-remote wipe protection, `sigv4.py` `%20` canonicalization, fail-closed peer `AIMENC1`, tombstones, and `diff3` trailing-newline hardening.
3. Promote `#8` → `#9` → `#10` → `#11` → `#12` in order, verify all 5 GitHub Actions CI jobs pass on `origin/main`, and execute the mandatory Wave 2 **`/aim-handoff`**.
