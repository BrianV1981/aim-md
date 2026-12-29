# A.I.M. MD (`aim-md`) — `v0.3.0`

> **Own your stack. Don't rent a seat.**
> 100% open-source (Apache-2.0), paywall-free, local-first Markdown, Calendar & AI-Native Knowledge OS — built to replace closed-source Obsidian across Windows, Linux, Android, and iOS.

## Why `aim-md` Exists
Obsidian popularised local Markdown vaults, then locked cross-device sync behind a `$4–$8/mo` paywall while leaving calendar workflows, structured queries, tasks, Kanban boards, and local AI agents scattered across fragile, unsandboxed community JS plugins.

**`aim-md`** keeps 100% drop-in compatibility with plain `.md` vaults (including existing Obsidian vaults, `aim-calendar` `YYYY-MM-DD.md` Daily Notes, and project `memory-wiki/` folders) and bakes the empirically highest-demand workflows natively into core:

1. **CodeMirror 6 Live-Preview Editor + 100% Vault Fidelity:** `[[wikilinks]]`, `![[embeds]]`, YAML frontmatter, `#tags`, `> [!NOTE]` callouts, GFM tables, and interactive `- [ ]` checkboxes on plain UTF-8 `.md` files with atomic SHA-256 ETag concurrency (`409 Conflict` protection + conflict-copy helper) and zero proprietary database lock-in.
2. **Native Dataview Queries, Global Task Rollup & Markdown Kanban:** Render live `aim-query` YAML and Obsidian `dataview` (`TABLE`, `LIST`, `TASK`) blocks with zero JS plugins, filter/toggle tasks across your entire vault, and drag/move cards on standard `## Column` / `- [ ] Card` Markdown Kanban boards.
3. **Native A.I.M. Ecosystem Media Bridge:** Inline HTTP byte-range (`206 Partial Content`) playback of `aim-recorder` (`.m4a`/`.ogg`/`.flac`/`.wav`) recordings with clickable Schema v2.1 `.props/<stem>.json` timestamp bookmarks, `.props/media/*.jpg` evidence photos, SHA-256 provenance chain verification, GPS geotag pills, and `aim-mobile-backup` MMS photo strips.
4. **Zero-Paywall Multi-Device Sync (`$0` Forever — `v0.3.0`):** Built-in **LAN / Tailscale Direct Peer Sync**, **WebDAV** (Nextcloud / Synology), **S3 / Cloudflare R2 / Backblaze B2** (pure-Python AWS SigV4), and **Git** sync transports with deterministic **`diff3` 3-way line merging**, mobile PWA **IndexedDB offline draft queue**, and optional **`AIMENC1` AES-256-GCM** end-to-end encryption (`PBKDF2-HMAC-SHA256` 210k — 100% wire-compatible with `aim-mobile-backup`).
5. **6 Canonical `aim-grammar` Themes + PWA & Tauri v2 Desktop:** Switch live across `Emerald Matrix`, `Pure OLED Black`, `Daylight Crisp`, `Classic AIM Navy`, `Cyber Amethyst`, and `Tactical Amber` with tactile Matrix character scramble, force-directed Knowledge Graph, LanceDB hybrid semantic + SQLite FTS5 search, and native Tauri v2 desktop executable (`desktop/`).

---

## Quickstart (`v0.3.0`)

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
```

### 4. Run Test Suites
```powershell
# Backend pytest suite (34 tests)
cd backend
..\joshua_os\venv\Scripts\python.exe -m pytest -v

# Frontend Vitest suite (8 tests)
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
**Phase 3 (`v0.3.0`) — Shipped.** Next: **Phase 4 (`v0.4.0`)** AI-Native Shared Brain (`aim-md-mcp` Stdio Agent Server, optional `aim-vault`-brokered local AI sidebar, and `aim-md publish` free static site export).

## License
Apache License, Version 2.0 (`LICENSE` + `NOTICE`) — Copyright 2026 Brian (`@BrianV1981`), A.I.M. Ecosystem.
