# A.I.M. MD (`aim-md`) — Engineering Handoff

> **Updated:** 2026-12-30T03:40:00-05:00
> **Updated by:** Antigravity (`fbdd15ff-0bf3-49fc-9490-699e37f43ce9`)
> **Priority Mission:** Release-ready **`v0.4.0` (`aim-auditor` Pass 2 Grade `A`, `38/38` `MD-001`–`MD-038` closed, `15/15` GitHub Issues closed, multi-OS CI `5/5` green)** — cut annotated `v0.4.0` release tag / GitHub Release on Operator Brian's command or stand by for next roadmap directive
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

## 2. YOUR MISSION: `v0.4.0` RELEASE TAG CUT & POST-`v0.4.0` STANDBY (GRADE `A` VERIFIED)

> **AUDIT STATUS (`aim-auditor` Pass 2, `thr_37c6cbefaac3`):** **Grade `A` (`D+ → A`) — `v0.4.0` RELEASE TAG HOLD IS CLEARED.** All `15/15` GitHub Issues (`#1`–`#15`), all `37/37` Pass 1 findings (`MD-001`–`MD-037`), and non-blocking Pass 2 polish `MD-038` (`02b6063`) are closed on `origin/main` with `93/93` automated tests (`69/69` `pytest` with `0` warnings, `20/20` `vitest`, `4/4` `cargo test`) and `5/5` multi-OS GitHub Actions CI jobs green.

### Execution Queue (Awaiting Operator Directive)

#### 1️⃣ Cut Annotated `v0.4.0` Release Tag & GitHub Release (When Commanded by Operator Brian)
- **Action:** Confirm with Operator Brian before pushing a public git tag or GitHub Release (`git tag -a v0.4.0 -m "A.I.M. MD v0.4.0 — Sovereign Markdown, Calendar & AI-Native Knowledge OS"` → `git push origin v0.4.0` → `gh release create v0.4.0 --title "A.I.M. MD v0.4.0" --generate-notes`).
- **Optional Installer Artifacts:** Run `python desktop/scripts/build_sidecar.py` and `npx tauri build` inside `desktop/` to attach native desktop bundles alongside the Python wheel (`python -m build backend`).

#### 2️⃣ Future Post-`v0.4.0` Candidate Enhancements (Only If Requested by Operator)
- Optional native Android / iOS Tauri v2 mobile target packaging (`tauri android init` / `tauri ios init`) atop the offline-capable PWA.
- Optional Canvas / Excalidraw-compatible `.canvas` JSON viewer (intentionally deferred out of `v0.1.0–v0.4.0` per `memory-wiki/pages/obsidian_plugin_demand_matrix.md`).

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
- **Backend Pytest Suite (`69` tests, `0` warnings):** `.\backend\tests\`
- **Frontend PWA (`20` Vitest tests across 3 suites + self-hosted `.woff2` fonts):** `.\frontend\src\` (`App.tsx`, `api/client.ts`, `sync/offlineQueue.ts`, `components/`), `.\frontend\public\sw.js`, & `.\frontend\public\fonts\`
- **Tauri v2 Desktop Wrapper (`4` Cargo tests + PyInstaller sidecar script):** `.\desktop\src-tauri\` (`src/daemon.rs`, `src/main.rs`, `tauri.conf.json`, `icons/`) & `.\desktop\scripts\build_sidecar.py`
- **Memory Wiki:** `.\memory-wiki\index.md`, `.\memory-wiki\log.md`, `.\memory-wiki\pages\architecture_and_master_plan.md`, `.\memory-wiki\pages\obsidian_plugin_demand_matrix.md`

---

## 7. THE FULL PICTURE / WHAT COMES AFTER
- **Blueprint Phases 1–4 (`#1`–`#4`):** ✅ COMPLETE (`v0.1.0 → v0.4.0` core stack shipped).
- **Hardening Waves 1–3 (`#5`–`#15` + `MD-038`):** ✅ COMPLETE (`11/11` audit issues closed across `6c4b29d..02b6063`; `93/93` automated tests + `5/5` multi-OS GitHub Actions CI jobs green).
- **Independent `aim-auditor` Pass 2 Delta Re-Audit:** ✅ COMPLETE (**Grade `A`**, upgraded from `D+`; `37/37` Pass 1 findings `MD-001`–`MD-037` verified closed + `MD-038` resolved; **`v0.4.0` release tag hold CLEARED**).
- **Next Milestone:** Cut annotated `v0.4.0` release tag & GitHub Release when instructed by Operator Brian.

---

## 8. OPERATOR PREFERENCES
- **Direct, concise, zero fluff.** Cap visible numbered lists at 5 items, link referenced files via clickable `file:///` links, and end every response with the mandatory plain-English `🔊` Spoken Summary block (`AGENTS.md` §1).
- **Mandatory Per-Phase `/aim-handoff`:** Operator Brian explicitly directed: *"proceed, and after every phase, please perform a `/aim-handoff`"*. Run the complete `/aim-handoff` pipeline (auto-wiki delta + `.\aim.ps1 index` + surgical `0–9` `HANDOFF.md` edit + `.\aim.ps1 agy-blackbox` + direct push to `origin/main`) after Wave 3.
- **YOLO Restraint Mandate:** Answer Inquiries and STOP; never mutate code unprompted.
- **Strict GitOps Worktrees (`.\aim.ps1 fix <id>` → TDD → `..\..\aim.ps1 promote --yes` → delete `origin/archive-fix/*`)** with surgical `git add <file>` staging (`memory-wiki/` and `HANDOFF.md` commit directly to `main`).

---

## 9. IMMEDIATE NEXT STEPS
1. Run `.\aim.ps1 doctor`, `git status -sb`, `gh issue list --state open`, and `aim-mail inbox aim-md --state active` to confirm clean standby state.
2. Ask Operator Brian whether to cut and push the annotated **`v0.4.0`** release tag and GitHub Release (`gh release create v0.4.0`) now that `aim-auditor` Pass 2 Grade `A` has cleared the release hold, or await the next roadmap directive.
