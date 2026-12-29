# A.I.M. MD (`aim-md`) — `v0.2.0`

> **Own your stack. Don't rent a seat.**
> 100% open-source (Apache-2.0), paywall-free, local-first Markdown, Calendar & AI-Native Knowledge OS — built to replace closed-source Obsidian across Windows, Linux, Android, and iOS.

## Why `aim-md` Exists
Obsidian popularised local Markdown vaults, then locked cross-device sync behind a `$4–$8/mo` paywall while leaving calendar workflows, structured queries, tasks, Kanban boards, and local AI agents scattered across fragile, unsandboxed community JS plugins.

**`aim-md`** keeps 100% drop-in compatibility with plain `.md` vaults (including existing Obsidian vaults, `aim-calendar` `YYYY-MM-DD.md` Daily Notes, and project `memory-wiki/` folders) and bakes the empirically highest-demand workflows natively into core:

1. **CodeMirror 6 Live-Preview Editor + 100% Vault Fidelity:** `[[wikilinks]]`, `![[embeds]]`, YAML frontmatter, `#tags`, `> [!NOTE]` callouts, GFM tables, and interactive `- [ ]` checkboxes on plain UTF-8 `.md` files with atomic SHA-256 ETag concurrency (`409 Conflict` protection + conflict-copy helper) and zero proprietary database lock-in.
2. **Native Dataview Queries, Global Task Rollup & Markdown Kanban (`v0.2.0`):** Render live `aim-query` YAML and Obsidian `dataview` (`TABLE`, `LIST`, `TASK`) blocks with zero JS plugins, filter/toggle tasks across your entire vault, and drag/move cards on standard `## Column` / `- [ ] Card` Markdown Kanban boards.
3. **Native A.I.M. Ecosystem Media Bridge (`v0.2.0`):** Inline HTTP byte-range (`206 Partial Content`) playback of `aim-recorder` (`.m4a`/`.ogg`/`.flac`/`.wav`) recordings with clickable Schema v2.1 `.props/<stem>.json` timestamp bookmarks, `.props/media/*.jpg` evidence photos, SHA-256 provenance chain verification, GPS geotag pills, and `aim-mobile-backup` MMS photo strips.
4. **6 Canonical `aim-grammar` Themes + Emerald Matrix PWA & Tauri v2 Desktop (`v0.2.0`):** Switch live across `Emerald Matrix`, `Pure OLED Black`, `Daylight Crisp`, `Classic AIM Navy`, `Cyber Amethyst`, and `Tactical Amber` with tactile Matrix character scramble, force-directed Knowledge Graph, Backlinks inspector, offline-capable PWA, and native Rust/Tauri v2 desktop executable (`desktop/`).
5. **AI-Native Human + Agent Shared Brain:** Built-in **LanceDB hybrid semantic + SQLite FTS5 full-text search** (`Ctrl+K` Quick Switcher with automatic offline FTS5 fallback) + harness-agnostic CLI (`aim-md`).

---

## Quickstart (`v0.2.0`)

### 1. Build the Frontend Bundle
```powershell
cd frontend
npm install
npm run build
cd ..
```

### 2. Launch the Local Vault Daemon & Emerald Matrix PWA (or Native Tauri v2 Desktop)
```powershell
# Windows (PowerShell / CMD)
.\aim-md.ps1 serve --vault "C:\path\to\your\markdown-vault" --port 8765

# Linux / WSL / macOS
./aim-md serve --vault ~/Notes --port 8765

# Native Tauri v2 Desktop Shell (spawns/attaches to local daemon automatically)
cd desktop\src-tauri
cargo run --release
```

### 3. Harness-Agnostic CLI (`aim-md`)
```powershell
.\aim-md.ps1 vaults list
.\aim-md.ps1 index --vault "C:\path\to\vault" --semantic
.\aim-md.ps1 search "architecture" --vault "C:\path\to\vault"
.\aim-md.ps1 query "TABLE status, priority FROM ""Projects"" WHERE status = ""active""" --syntax dataview --vault "C:\path\to\vault"
.\aim-md.ps1 tasks --status open --vault "C:\path\to\vault"
.\aim-md.ps1 daily today --vault "C:\path\to\vault" --append "- [ ] Captured from terminal"
.\aim-md.ps1 backlinks "Home.md" --vault "C:\path\to\vault" --json
```

### 4. Run Test Suites
```powershell
# Backend pytest suite (24 tests)
cd backend
..\joshua_os\venv\Scripts\python.exe -m pytest -v

# Frontend Vitest suite (6 tests)
cd ..\frontend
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
**Phase 2 (`v0.2.0`) — Shipped.** Next: **Phase 3 (`v0.3.0`)** Zero-Paywall Multi-Device Sync (`LAN/Tailscale`, `WebDAV`, `S3/R2`, `Git` + `AIMENC1` AES-256-GCM) and **Phase 4 (`v0.4.0`)** `aim-md-mcp` Stdio Agent Server.

## License
Apache License, Version 2.0 (`LICENSE` + `NOTICE`) — Copyright 2026 Brian (`@BrianV1981`), A.I.M. Ecosystem.
