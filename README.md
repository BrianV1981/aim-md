# A.I.M. MD (`aim-md`) — `v0.5.0`

> **Own your stack. Don't rent a seat.**
> 100% open-source (Apache-2.0), paywall-free, local-first Markdown, Calendar & AI-Native Knowledge OS — built to replace closed-source Obsidian across Windows, Linux, macOS, Android, and iOS.
>
> 📖 **New User? Read the Complete Step-by-Step Manual:** **[USER_GUIDE.md](USER_GUIDE.md)** *(also built directly into the app under **⚙️ Settings → User Guide**)*

## Why `aim-md` Exists
Obsidian popularised local Markdown vaults, then locked cross-device sync and static publishing behind `$4–$16/mo` paywalls while leaving calendar workflows, structured queries, tasks, Kanban boards, and local AI agents scattered across fragile, unsandboxed community JS plugins.

**`aim-md`** keeps 100% drop-in compatibility with plain `.md` vaults (including existing Obsidian vaults, `aim-calendar` `YYYY-MM-DD.md` Daily Notes, and project `memory-wiki/` folders) and bakes the empirically highest-demand workflows natively into core:

1. **CodeMirror 6 Live-Preview Editor, JSON `.canvas` Visual Boards & 100% Vault Fidelity:** `[[wikilinks]]`, `![[embeds]]` (media, note transclusion, and interactive `.canvas` boards), YAML frontmatter, `#tags`, `> [!NOTE]` callouts, interactive GFM tables with **visual grid editing, column sorting, and zero-`eval()` spreadsheet formulas** (`=SUM`, `=AVG`, `=MIN`, `=MAX`, `=COUNT`, `=ROUND`, `=B1*C1`), **JSON Canvas 1.0 (`.canvas`)** infinite pan/zoom architecture boards, and `- [ ]` checkboxes on plain UTF-8 files with atomic SHA-256 ETag concurrency (`409 Conflict` protection + conflict-copy helper) and self-hosted air-gapped `.woff2` typography.
2. **Calendar Daily, Weekly & Monthly Periodic Rollups + Native Dataview & Kanban:** First-class `YYYY-MM-DD.md` Daily Notes plus **ISO-8601 Weekly (`YYYY-Www.md`) and Monthly (`YYYY-MM.md`) Periodic Notes** with idempotent `<!-- aim-rollup:start/end -->` task/link/tag aggregation, zero-JS `aim-query` YAML and Obsidian `dataview` (`TABLE`, `LIST`, `TASK`) blocks, vault-wide task rollups, and `## Column` / `- [ ] Card` Markdown Kanban boards.
3. **Native A.I.M. Ecosystem Media Bridge:** Inline HTTP byte-range (`206 Partial Content`) playback of `aim-recorder` (`.m4a`/`.ogg`/`.opus`/`.flac`/`.mp3`/`.wav`) recordings with clickable Schema v2.1 `.props/<stem>.json` timestamp bookmarks, `.props/media/*.jpg` evidence photos, SHA-256 provenance chain verification, GPS geotag pills, and `aim-mobile-backup` MMS photo strips.
4. **Zero-Paywall Multi-Device E2EE Sync (`aimpair1:` QR + OS Keyring) & Free Static Site Publisher (`$0` Forever):** Effortless 1-click **`aimpair1:` + offline SVG QR pairing**, OS Keyring credential storage, background Auto-Sync, and **LAN / Tailscale Direct Peer**, **WebDAV**, **S3 / Cloudflare R2 / Backblaze B2** (pure-Python AWS SigV4), and **Git** sync transports with **`diff3` 3-way line merging**, PWA **IndexedDB offline draft queue**, optional **`AIMENC1` AES-256-GCM** E2EE, plus **`aim-md publish`** 6-theme static HTML site export replacing `$8/mo` Obsidian Publish.
5. **AI-Native Human + Agent Shared Brain:** Built-in **LanceDB hybrid semantic + SQLite FTS5 search**, containment-guarded **`aim-md-mcp` stdio MCP server** (12 tools for Antigravity, Claude Code, Codex, OpenCode, Grok, DSH), and **Zero-Trust AI Vault Copilot** (`Ollama` / `aim-vault` capability proxy leases / OS Keyring — zero plaintext `.env` sprawl) with offline extractive fallback.

---

## Competitor & Open-Source Comparison Matrix

`aim-md` treats Obsidian's public `12,353`-plugin download telemetry as empirical product research — baking the highest-demand workflows natively into audited core code while refusing unsandboxed third-party JavaScript execution and subscription paywalls:

| Capability | **`aim-md`** | **Obsidian** | **Logseq** | **Joplin** | **SilverBullet** | **Anytype / AppFlowy** |
|---|---|---|---|---|---|---|
| **License** | **Apache-2.0 (100% FOSS)** | Closed-source proprietary | AGPL-3.0 | AGPL-3.0 | MIT | Source-avail / AGPL-3.0 |
| **On-Disk Source of Truth** | **Plain `.md` + `.canvas` folders** (100% Obsidian drop-in) | Plain `.md` + `.canvas` folders | Outliner bullets / migrating to DB | **SQLite DB + UUID blobs** | Plain `.md` folders (server-centric) | **Proprietary CRDT / Object DB** |
| **Multi-Device E2EE Sync** | **`$0` built-in** (1-click QR `aimpair1:`, Tailscale/LAN, S3/R2, WebDAV, Git + `AIMENC1` AES-256-GCM + OS Keyring + Auto-Sync) | **`$4–$5/mo` paywall** (or fragile 3rd-party plugins) | Paid Sync / manual Git | Paid Joplin Cloud or manual S3/WebDAV | Self-hosted server only | Capped free tier, paid cloud upsell |
| **Static Web Publishing** | **`$0` built-in** (`aim-md publish`, 6 themes, XSS-safe search & graph) | **`$8–$10/mo` paywall** | Manual CI export | None native | Public server exposure | Limited shared pages |
| **Calendar, Weekly/Monthly Rollups, Dataview, Kanban, Tables & `.canvas`** | **All native in core** (`YYYY-MM-DD`/`YYYY-Www`/`YYYY-MM` rollups, `dataview` DQL, Kanban, GFM visual tables + `=SUM` formulas, `.canvas` boards) | Requires 6–10 community JS plugins (`Dataview`, `Templater`, `Tasks`, `Calendar`, `Periodic Notes`, `Kanban`, `Advanced Tables`) | Built-in queries, weak prose/tables | Requires plugins | Lua/SpaceScript queries, no `.canvas` | Block databases (non-Markdown) |
| **Plugin Security Posture** | **Zero unsandboxed JS** (sandboxed CLI & stdio MCP only) | **Unrestricted Node.js `fs` & network** per plugin | Unrestricted JS plugins | Sandboxed iframe plugins | Lua / JS plugs | Custom extensions |
| **Human + AI Agent Shared Brain** | **Native CLI + `aim-md-mcp` (12 tools) + LanceDB vectors + OS file locks/ETags + `aim-vault`** | Community plugins (`Copilot`) + `.env` API key sprawl | Community plugins | Basic REST clipper API | HTTP API, no native MCP/vectors | Cloud AI subscription upsell |
| **Field Audio & Provenance** | **Native `aim-recorder` v2.1** (`206` byte-range seek, bookmarks, photos, GPS, SHA-256 chain) | None | None | Attachment link only | None | Basic audio block |
| **Desktop & Mobile Footprint** | **~10 MB Tauri v2 + Air-Gapped Offline PWA** | ~250+ MB Electron + Store apps | ~300+ MB Electron | ~250+ MB Electron | Browser PWA only | ~250+ MB Electron / Flutter |

---

## Quickstart (`v0.5.0`)

### 0. Pre-Built Release Installers, Wheels & SHA-256 Verification
Download pre-built desktop installers, portable binaries, or Python wheels from **[GitHub Releases](https://github.com/BrianV1981/aim-md/releases/latest)** and verify `SHA256SUMS.txt`:
```bash
# Linux / macOS / WSL2
sha256sum -c SHA256SUMS.txt --ignore-missing
```
```powershell
# Windows (PowerShell)
Get-Content .\SHA256SUMS.txt | ForEach-Object {
  $parts = $_ -split '\s+', 2
  if ($parts.Count -eq 2 -and (Test-Path $parts[1])) {
    $actual = (Get-FileHash -Algorithm SHA256 $parts[1]).Hash.ToLower()
    if ($actual -ne $parts[0].ToLower()) { throw "SHA-256 mismatch for $($parts[1])" }
    Write-Host "[OK] $($parts[1])"
  }
}
```

### 1. Clean `.venv` Bootstrap & Frontend Build
```bash
# Linux / macOS / WSL2
python3 -m venv .venv
./.venv/bin/python3 -m pip install --upgrade pip
./.venv/bin/python3 -m pip install -r backend/requirements.txt
./.venv/bin/python3 -m pip install -e "./backend[dev]"

cd frontend
npm ci
npm run build
cd ..
```

```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"

cd frontend
npm ci
npm run build
cd ..
```

### 2. Launch the Local Vault Daemon, PWA, or Native Tauri v2 Desktop
```powershell
# Windows (PowerShell / CMD)
.\aim-md.ps1 serve --vault "D:\Vaults\Notes" --port 8765

# Linux / macOS / WSL2
./aim-md serve --vault ~/Notes --port 8765

# Non-loopback / Tailscale interface (requires AIM_MD_API_TOKEN >= 16 chars)
$env:AIM_MD_API_TOKEN = "replace-with-32-byte-random-secret-token"
.\aim-md.ps1 serve --host 100.64.0.10 --port 8765 --vault "D:\Vaults\Notes"
```

#### Native Tauri v2 Desktop Build & Standalone Sidecar Packaging (`desktop/`)
Prerequisites: Rust stable toolchain (`rustc` >= `1.77.2`), Node.js >= `20`, and platform WebView headers (Windows WebView2; macOS Xcode CLT; Linux `libwebkit2gtk-4.1-dev libappindicator3-dev librsvg2-dev patchelf`).
```bash
# Optional: freeze a standalone zero-Python `aim-md-daemon` sidecar binary via PyInstaller
./.venv/bin/python3 -m pip install pyinstaller
./.venv/bin/python3 desktop/scripts/build_sidecar.py

# Run Rust daemon lifecycle & health-identity tests
cargo test --manifest-path desktop/src-tauri/Cargo.toml

# Build native desktop installer (.msi / .exe / .deb / .AppImage / .dmg)
cd desktop
npm install
npx tauri build
```

### 3. Stdio MCP Server (`aim-md-mcp`) for AI Agents
Register `aim-md-mcp` (`aim-md-mcp.cmd` on Windows or `./aim-md-mcp` on POSIX, or `aim-md` / `aim-md-mcp` from `.venv/bin` / `.venv/Scripts`) in any MCP-compatible agent harness:
```json
{
  "mcpServers": {
    "aim_md": {
      "command": "/opt/aim-md/aim-md-mcp",
      "args": ["--vault", "/data/vaults/notes", "--config", "/data/vaults/aim-md.yaml"]
    }
  }
}
```
Exposed tools: `vault_list`, `vault_search`, `vault_read`, `vault_write`, `vault_daily_append`, `vault_periodic_rollup`, `vault_query`, `vault_query_tasks`, `vault_backlinks`, `vault_canvas_list`, `vault_canvas_read`, `vault_canvas_write` (pass `--read-only` to enforce strict process-wide read-only containment).

### 4. Harness-Agnostic CLI (`aim-md`)
Every core capability works directly from shell scripts and terminal pipelines (`--config <path>` overrides `aim-md.yaml` globally or per subcommand):
```bash
# Manage Vault Registry (~/.aim/aim-md.yaml or --config)
./aim-md vaults add "Personal Notes" ~/Notes --daily-folder "Daily Notes"
./aim-md vaults list --json
./aim-md vaults use personal-notes
./aim-md vaults remove personal-notes

# Create, Overwrite (ETag-Guarded), Append & Read Notes
./aim-md write "Projects/Roadmap.md" --content "# Roadmap\n- [ ] Ship v0.5.0\n" --create-only --json
echo "- [ ] Appended from stdin pipeline" | ./aim-md write "Projects/Roadmap.md" --stdin --append
./aim-md write "Projects/Roadmap.md" --content "# Updated\n" --expected-etag "<64-hex-sha256>"
./aim-md read "Projects/Roadmap.md"

# Hybrid Search, Structured Queries, Task Rollups, Backlinks & Daily Notes
./aim-md index --vault ~/Notes --semantic
./aim-md search "zero-trust sync" --vault ~/Notes
./aim-md query 'TABLE status, priority FROM "Projects" WHERE status = "active"' --syntax dataview --vault ~/Notes
./aim-md tasks --status open --tag roadmap --vault ~/Notes
./aim-md backlinks "Projects/Roadmap.md" --vault ~/Notes
./aim-md daily today --vault ~/Notes --append "- [ ] Captured from terminal"

# Weekly (YYYY-Www.md) & Monthly (YYYY-MM.md) Periodic Notes & Automated Rollups
./aim-md periodic weekly 2026-W53 --vault ~/Notes --refresh-rollup
./aim-md periodic monthly 2026-12 --vault ~/Notes --refresh-rollup --json

# Open JSON Canvas 1.0 (.canvas) Visual Boards & GFM Spreadsheet Table Formulas
./aim-md canvas create "Boards/SystemMap.canvas" --vault ~/Notes
./aim-md canvas add-node "Boards/SystemMap.canvas" --type file --file "Projects/Roadmap.md" --vault ~/Notes
./aim-md table format "Finance/Budget.md" --vault ~/Notes
./aim-md table sort "Finance/Budget.md" --table 0 --col 3 --desc --vault ~/Notes

# Zero-Paywall Multi-Device Sync, 1-Click Device Pairing & AIMENC1 Encryption
./aim-md sync status --vault ~/Notes
# Generate a 1-click `aimpair1:` pairing code (paste into Desktop/Web UI or `pair-join` on Device B)
./aim-md sync pair-init --vault ~/Notes --endpoint "http://100.64.0.2:18765"
./aim-md sync pair-join "aimpair1:..." --vault ~/Notes
# Run sync using saved pairing/target profile + OS Keyring (or explicit flags)
./aim-md sync run --vault ~/Notes
AIM_MD_SYNC_PASSPHRASE="your-sovereign-passphrase" ./aim-md encrypt "Secret.md" "Secret.md.aimenc"
AIM_MD_SYNC_PASSPHRASE="your-sovereign-passphrase" ./aim-md decrypt "Secret.md.aimenc" "Secret.decrypted.md"

# Free 6-Theme Static HTML Site Export ($0 Obsidian Publish Replacement)
# Default exports notes with `publish: true` frontmatter (and always excludes `publish: false`); pass --all to export all non-excluded notes.
./aim-md publish ~/Sites/public-wiki --vault ~/Notes --title "Sovereign Wiki" --theme emerald
```

---

## Configuration & Environment Variables Reference

All environment variables read across `backend/aim_md/` and `desktop/src-tauri/` are optional unless noted:

| Variable | Component | Default | Purpose |
|---|---|---|---|
| `AIM_MD_CONFIG` | Daemon / CLI / MCP | `~/.aim/aim-md.yaml` | Path to the YAML multi-vault registry file (overridden by `--config`). |
| `AIM_MD_CACHE_DIR` | Storage (`VaultFS`) | `~/.aim/cache/aim-md` | Base directory for relocated SQLite/LanceDB derived indexes when a vault is mounted `--read-only` or has `0555` permissions. |
| `AIM_MD_FRONTEND_DIST` | Daemon (`main.py`) | `frontend/dist` | Explicit path to the built Vite PWA static asset directory served at `/`. |
| `AIM_MD_API_TOKEN` | Daemon / Desktop | Random 256-bit per boot | Bearer token authenticating `/api/*` and `/ws/vaults/*` (**required**, `>= 16` chars, when binding `aim-md serve` to a non-loopback `--host`). |
| `AIM_MD_ALLOWED_ORIGINS` | Daemon (`main.py`) | Loopback + `tauri://localhost` | Comma-separated extra CORS/`Origin` allowlist entries (e.g. `https://notes.tailnet.ts.net`). |
| `AIM_MD_ALLOW_DYNAMIC_VAULTS` | Daemon (`main.py`) | `0` (`false`) | Set to `1`/`true` to permit `POST /api/vaults` and `DELETE /api/vaults/{id}` when bound to a non-loopback host. |
| `AIM_MD_PORT` | Desktop (`daemon.rs`) | `8765` (fallback `18765`) | Preferred local TCP port probed/spawned by the Tauri v2 desktop wrapper. |
| `AIM_MD_PYTHON` | Desktop (`daemon.rs`) | Auto-detected `.venv` / `python3` | Explicit Python interpreter path for `BundledResources` / `DevCheckout` Tauri launch modes. |
| `AIM_MD_SIDECAR_BIN` | Desktop (`daemon.rs`) | `aim-md-daemon[.exe]` | Explicit path to a standalone frozen `aim-md-daemon` sidecar executable. |
| `AIM_MD_PEER_TOKEN` | Peer Sync | Generated `aimpair1:` or unset | Shared Bearer secret authenticating `/api/vaults/{id}/sync/peer/*` LAN/Tailscale sync (alongside UI/CLI-generated hashed `aimpair1:` tokens; fails closed with `403` when neither is active). |
| `AIM_MD_SYNC_PASSPHRASE` | Sync / Crypto CLI | OS Keyring or unset | Passphrase for `AIMENC1` (`PBKDF2-HMAC-SHA256` + `AES-256-GCM`) transport encryption and `aim-md encrypt`/`decrypt`. |
| `AIM_MD_KEYRING_BACKEND` | Sync Keyring Store | OS Native Keyring | Set to `memory` in isolated automated test runners so test credentials never touch the host OS Keyring. |
| `AIM_MD_WEBDAV_USER` | WebDAV Sync | Unset | Basic-auth username for WebDAV sync targets (Nextcloud, OwnCloud, Synology). |
| `AIM_MD_WEBDAV_PASS` | WebDAV Sync | Unset | Basic-auth app password for WebDAV sync targets. |
| `AIM_MD_WEBDAV_TOKEN` | WebDAV Sync | Unset | Optional Bearer token for OAuth/token-authenticated WebDAV endpoints. |
| `AIM_MD_S3_ACCESS_KEY` | S3 / R2 Sync | Unset | AWS SigV4 Access Key ID for S3, Cloudflare R2, Backblaze B2, or MinIO sync. |
| `AIM_MD_S3_SECRET_KEY` | S3 / R2 Sync | Unset | AWS SigV4 Secret Access Key for S3-compatible object storage sync. |
| `AIM_OLLAMA_URL` | Semantic & AI Copilot | `http://127.0.0.1:11434` | Base URL for local Ollama embeddings and chat completions. |
| `AIM_EMBED_MODEL` | Semantic Search | `nomic-embed-text` | Embedding model requested from `AIM_OLLAMA_URL` (`/api/embed`) for LanceDB vectors. |
| `AIM_LLM_MODEL` | AI Vault Copilot | `llama3.2` | Default LLM model name for note summarization, task extraction, and grounded vault Q&A. |
| `AIM_VAULT_LEASE` | AI `SecretBroker` | Unset | Ephemeral zero-trust capability lease token injected by `aim-vault` (never hijacks local `ollama` provider). |
| `AIM_VAULT_PROXY_URL` | AI `SecretBroker` | Unset | Optional `aim-vault` capability proxy endpoint URL paired with `AIM_VAULT_LEASE`. |

---

## Wire Formats, Query Grammar & Schema Specifications

### 1. Daily Note Templates (`CalendarEngine`)
Templates in `<vault>/Templates/Daily.md` (or the built-in Daily template) expand single-pass tokens with zero code execution:
- `{{date}}` (`YYYY-MM-DD`), `{{time}}` (`HH:MM`), `{{weekday}}` (e.g. `Monday`), `{{year}}` (`YYYY`), `{{month}}` (`MM`), `{{day}}` (`DD`), `{{title}}`, and `{{date:FMT}}` (portable `strftime` directives including `%-d`, `%#d`, `%_d`).

### 2. Declarative `aim-query` YAML & Obsidian `dataview` DQL Subset
Embed live zero-JS query blocks in any note using ` ```aim-query ` or ` ```dataview ` fences:

```yaml
# ```aim-query
view: table                 # table | cards | list | tasks
from: "Projects"            # Optional folder prefix ("Projects") or tag ("#active")
tags: [roadmap, v0.4]       # Optional required tag or list of tags
where:                      # Field comparisons: =, ==, !=, >, >=, <, <=, contains
  status: active
  priority: ">= 2"
fields: [title, status, priority, file.mtime]
sort: "priority desc"       # <field> asc | desc (missing/null values sort last)
limit: 50                   # Bounded 1..500 (default 100)
status: open                # For `view: tasks`: open | done | all
# ```
```

Supported Obsidian `dataview` DQL subset:
- Views: `TABLE field1, field2`, `LIST`, or `TASK`
- Clauses: `FROM "Folder" | #tag`, `WHERE <field> (=|==|!=|>|>=|<|<=|contains) <value> [AND ...]`, `SORT <field> [ASC|DESC]`, `LIMIT <1..500>`
- Built-in file metadata aliases: `file.path`, `file.name`, `file.folder`, `file.mtime`, `file.size`, `file.tags`.

### 3. `AIMENC1` Binary Encryption Envelope (`41`-Byte AAD Header)
`aim-md` shares byte-for-byte wire compatibility with `aim-mobile-backup` (`BundleEncryptor.kt`):

| Byte Offset | Length | Type | Description |
|---|---|---|---|
| `0..7` | `8 B` | `ASCII` | Magic header `b"AIMENC1\x00"` |
| `8` | `1 B` | `uint8` | Envelope format version (`0x01`) |
| `9..12` | `4 B` | `uint32 BE` | `PBKDF2-HMAC-SHA256` iteration count (default `210,000`; enforced `10,000..600,000`) |
| `13..28` | `16 B` | `bytes` | CSPRNG salt (`secrets.token_bytes(16)`) |
| `29..40` | `12 B` | `bytes` | CSPRNG `AES-256-GCM` IV / nonce (`secrets.token_bytes(12)`) |
| `41..N` | `var` | `bytes` | `AES-256-GCM` ciphertext + trailing `16`-byte (`128`-bit) authentication tag with header bytes `[0..40]` bound as AAD |

### 4. `aim-recorder` Schema v2.1 Audio Sidecar (`.props/<stem>.json`)
When rendering `![[recording.m4a]]` (or `.ogg`/`.opus`/`.flac`/`.mp3`/`.wav`), `MediaBridge` inspects `<audio_dir>/.props/<stem>.json` and `<audio_dir>/.props/media/<stem>_<offset_ms>.jpg|png|webp`:

```json
{
  "schema_version": "2.1",
  "recorder": "aim-recorder",
  "source_type": "call",
  "direction": "incoming",
  "contact_name": "Site Alpha",
  "phone_number": "+1-555-0100",
  "voip_app": null,
  "started_at_iso": "2026-12-28T14:30:00Z",
  "duration_ms": 90000,
  "codec": "flac_lossless",
  "sample_rate_hz": 32000,
  "bitrate_bps": 512000,
  "sha256": "<64-hex-sha256-verified-against-audio-bytes>",
  "location": { "lat": 42.3601, "lon": -71.0589, "accuracy_m": 5.0, "label": "Substation A" },
  "provenance": { "chain_seq": 7, "prev_sha256": "<64-hex>", "chain_hash": "<64-hex>" },
  "bookmarks": [
    {
      "offset_ms": 14200,
      "label": "Panel thermal reading",
      "created_at_iso": "2026-12-28T14:30:14Z",
      "attachment": ".props/media/memo_site_14200.jpg"
    }
  ],
  "notes": "Breaker inspection clean."
}
```

---

## Test Suites
```bash
# Backend pytest suite (unit, AppSec, storage locks, sync/crypto, publish, AI, & CLI parity)
./.venv/bin/python3 -m pytest backend/tests -v

# Frontend TypeScript & Vitest suite
cd frontend && npx tsc --noEmit && npm test

# Native Tauri v2 Rust unit tests
cargo test --manifest-path desktop/src-tauri/Cargo.toml
```

## Support Independent Sovereign Software
- **Buy Me a Coffee:** https://buymeacoffee.com/brianv1981
- **GitHub:** https://github.com/BrianV1981/aim-md

## License
Apache License, Version 2.0 (`LICENSE` + `NOTICE`) — Copyright 2026 Brian (`@BrianV1981`), A.I.M. Ecosystem.
