# A.I.M. MD (`aim-md`) — `v0.4.0`

> **Own your stack. Don't rent a seat.**
> 100% open-source (Apache-2.0), paywall-free, local-first Markdown, Calendar & AI-Native Knowledge OS — built to replace closed-source Obsidian across Windows, Linux, Android, and iOS.

## Why `aim-md` Exists
Obsidian popularised local Markdown vaults, then locked cross-device sync and static publishing behind `$4–$16/mo` paywalls while leaving calendar workflows, structured queries, tasks, Kanban boards, and local AI agents scattered across fragile, unsandboxed community JS plugins.

**`aim-md`** keeps 100% drop-in compatibility with plain `.md` vaults (including existing Obsidian vaults, `aim-calendar` `YYYY-MM-DD.md` Daily Notes, and project `memory-wiki/` folders) and bakes the empirically highest-demand workflows natively into core:

1. **CodeMirror 6 Live-Preview Editor + 100% Vault Fidelity:** `[[wikilinks]]`, `![[embeds]]`, YAML frontmatter, `#tags`, `> [!NOTE]` callouts, GFM tables, and interactive `- [ ]` checkboxes on plain UTF-8 `.md` files with atomic SHA-256 ETag concurrency (`409 Conflict` protection + conflict-copy helper) and zero proprietary database lock-in.
2. **Native Dataview Queries, Global Task Rollup & Markdown Kanban:** Render live `aim-query` YAML and Obsidian `dataview` (`TABLE`, `LIST`, `TASK`) blocks with zero JS plugins, filter/toggle tasks across your entire vault, and drag/move cards on standard `## Column` / `- [ ] Card` Markdown Kanban boards.
3. **Native A.I.M. Ecosystem Media Bridge:** Inline HTTP byte-range (`206 Partial Content`) playback of `aim-recorder` (`.m4a`/`.ogg`/`.flac`/`.wav`) recordings with clickable Schema v2.1 `.props/<stem>.json` timestamp bookmarks, `.props/media/*.jpg` evidence photos, SHA-256 provenance chain verification, GPS geotag pills, and `aim-mobile-backup` MMS photo strips.
4. **Zero-Paywall Multi-Device Sync & Free Static Site Publisher (`$0` Forever):** Built-in **LAN / Tailscale Direct Peer Sync**, **WebDAV**, **S3 / Cloudflare R2 / Backblaze B2** (pure-Python AWS SigV4), and **Git** sync transports with deterministic **`diff3` 3-way line merging**, mobile PWA **IndexedDB offline draft queue**, optional **`AIMENC1` AES-256-GCM** E2EE, plus **`aim-md publish`** 6-theme static HTML site export replacing `$8/mo` Obsidian Publish.
5. **AI-Native Human + Agent Shared Brain (`v0.4.0`):** Built-in **LanceDB hybrid semantic + SQLite FTS5 search**, containment-guarded **`aim-md-mcp` stdio MCP server** (8 tools for Antigravity, Claude Code, Codex, OpenCode, Grok, DSH), and **Zero-Trust AI Vault Copilot** (`Ollama` / `aim-vault` capability proxy leases / OS Keyring — zero plaintext `.env` sprawl) with offline extractive fallback.

---

## Quickstart (`v0.4.0`)

### 1. Set Up Python Backend & Build Frontend Bundle
```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"

# Linux / WSL / macOS
# python3 -m venv .venv && ./.venv/bin/pip install -e "./backend[dev]"

cd frontend
npm install
npm run build
cd ..
```

### 2. Launch the Local Vault Daemon, PWA, or Native Tauri v2 Desktop
```powershell
# Windows (PowerShell / CMD)
.\aim-md.ps1 serve --vault "C:\path\to\your\markdown-vault" --port 8765

# Linux / WSL / macOS
./aim-md serve --vault ~/Notes --port 8765

# Native Tauri v2 Desktop Shell (spawns/attaches to local daemon automatically)
cd desktop\src-tauri
cargo run --release
```

### 3. Stdio MCP Server (`aim-md-mcp`) for AI Agents
Register `aim-md-mcp` (`aim-md-mcp.cmd` on Windows or `./aim-md-mcp` on POSIX) in any MCP-compatible agent harness:
```json
{
  "mcpServers": {
    "aim_md": {
      "command": "C:\\Users\\you\\aim-md\\aim-md-mcp.cmd",
      "args": ["--vault", "C:\\path\\to\\your\\markdown-vault"]
    }
  }
}
```
Exposed tools: `vault_list`, `vault_search`, `vault_read`, `vault_write`, `vault_daily_append`, `vault_query`, `vault_query_tasks`, `vault_backlinks`.

### 4. Harness-Agnostic CLI (`aim-md`)
```powershell
# Search, Query, Tasks & Daily Notes
.\aim-md.ps1 index --vault "C:\path\to\vault" --semantic
.\aim-md.ps1 search "architecture" --vault "C:\path\to\vault"
.\aim-md.ps1 query "TABLE status, priority FROM ""Projects"" WHERE status = ""active""" --syntax dataview --vault "C:\path\to\vault"
.\aim-md.ps1 tasks --status open --vault "C:\path\to\vault"
.\aim-md.ps1 daily today --vault "C:\path\to\vault" --append "- [ ] Captured from terminal"

# Zero-Paywall Multi-Device Sync & AIMENC1 Encryption
.\aim-md.ps1 sync status --vault "C:\path\to\vault"
.\aim-md.ps1 sync run --transport peer --endpoint "http://100.64.0.2:8765" --peer-vault-id "notes" --vault "C:\path\to\vault"
$env:AIM_MD_SYNC_PASSPHRASE = "your-sovereign-passphrase"
.\aim-md.ps1 encrypt "Secret.md" "Secret.md.aimenc"
.\aim-md.ps1 decrypt "Secret.md.aimenc" "Secret.decrypted.md"

# Free 6-Theme Static HTML Site Export ($0 Obsidian Publish Replacement)
.\aim-md.ps1 publish "C:\Sites\public-wiki" --vault "C:\path\to\vault" --tag publish --title "Sovereign Wiki"
```

### 5. Run Test Suites
```powershell
# Backend pytest suite
.\.venv\Scripts\python.exe -m pytest backend/tests -v
# POSIX: ./.venv/bin/pytest backend/tests -v

# Frontend Vitest suite
cd frontend
npm test

# Desktop Tauri v2 Rust tests
cd ..\desktop\src-tauri
cargo test
```

---

## Support Independent Sovereign Software
- **Buy Me a Coffee:** https://buymeacoffee.com/brianv1981
- **GitHub:** https://github.com/BrianV1981/aim-md

## Status
**All 4 Blueprint Phases (`v0.1.0 → v0.4.0`) — Shipped.** See [`HANDOFF.md`](HANDOFF.md) and [`memory-wiki/index.md`](memory-wiki/index.md) for architecture details.

## License
Apache License, Version 2.0 (`LICENSE` + `NOTICE`) — Copyright 2026 Brian (`@BrianV1981`), A.I.M. Ecosystem.
