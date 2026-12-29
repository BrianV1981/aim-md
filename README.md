# A.I.M. MD (`aim-md`)

> **Own your stack. Don't rent a seat.**
> 100% open-source (Apache-2.0), paywall-free, local-first Markdown, Calendar & AI-Native Knowledge OS — built to replace closed-source Obsidian across Windows, Linux, Android, and iOS.

## Why `aim-md` Exists
Obsidian popularised local Markdown vaults, then locked cross-device sync behind a `$4–$8/mo` paywall while leaving calendar workflows, structured queries, tasks, and local AI agents scattered across fragile, unsandboxed community JS plugins.

**`aim-md`** keeps 100% drop-in compatibility with plain `.md` vaults (including existing Obsidian vaults, `aim-calendar` `YYYY-MM-DD.md` Daily Notes, and project `memory-wiki/` folders) and bakes the empirically highest-demand workflows natively into core:

1. **CodeMirror 6 Live-Preview Editor + 100% Vault Fidelity:** `[[wikilinks]]`, `![[embeds]]`, YAML frontmatter, `#tags`, `> [!NOTE]` callouts, GFM tables, and interactive `- [ ]` checkboxes on plain UTF-8 `.md` files with atomic SHA-256 ETag concurrency (`409 Conflict` protection + conflict-copy helper) and zero proprietary database lock-in.
2. **Calendar, Tasks & Templates Native:** First-class `YYYY-MM-DD.md` Daily Notes calendar cockpit with dynamic templates (`{{date}}`, `{{time}}`, `{{weekday}}`, `{{title}}`) and atomic checkbox write-back.
3. **6 Canonical `aim-grammar` Themes + Emerald Matrix PWA:** Switch live across `Emerald Matrix`, `Pure OLED Black`, `Daylight Crisp`, `Classic AIM Navy`, `Cyber Amethyst`, and `Tactical Amber` with tactile Matrix character scramble, interactive force-directed Knowledge Graph, Backlinks inspector, and offline-capable PWA installability across desktop and mobile.
4. **AI-Native Human + Agent Shared Brain:** Built-in **LanceDB hybrid semantic + SQLite FTS5 full-text search** (`Ctrl+K` Quick Switcher with automatic offline FTS5 fallback) + harness-agnostic CLI (`aim-md`).
5. **Roadmap (`v0.2.0 → v0.4.0`):** Native Dataview frontmatter queries & Kanban (`v0.2.0`), inline `aim-recorder` v2.1 audio bookmarks & Tauri v2 desktop shell (`v0.2.0`), `$0` multi-device sync over LAN/Tailscale/WebDAV/S3/Git with `AIMENC1` AES-256-GCM encryption (`v0.3.0`), and `aim-md-mcp` stdio agent server (`v0.4.0`).

---

## Quickstart (`v0.1.0`)

### 1. Build the Frontend PWA Bundle
```powershell
cd frontend
npm install
npm run build
cd ..
```

### 2. Launch the Local Vault Daemon & Emerald Matrix PWA
```powershell
# Windows (PowerShell / CMD)
.\aim-md.ps1 serve --vault "C:\path\to\your\markdown-vault" --port 8765

# Linux / WSL / macOS
./aim-md serve --vault ~/Notes --port 8765
```
Open `http://127.0.0.1:8765` (or bind `--host 0.0.0.0` over Tailscale to install the PWA on Android / iOS). Pass `--read-only` to browse any vault with strict zero-mutation guarantees.

### 3. Harness-Agnostic CLI (`aim-md`)
```powershell
.\aim-md.ps1 vaults list
.\aim-md.ps1 index --vault "C:\path\to\vault" --semantic
.\aim-md.ps1 search "architecture" --vault "C:\path\to\vault"
.\aim-md.ps1 daily today --vault "C:\path\to\vault" --append "- [ ] Captured from terminal"
.\aim-md.ps1 read "Home.md" --vault "C:\path\to\vault"
.\aim-md.ps1 backlinks "Home.md" --vault "C:\path\to\vault" --json
```

### 4. Run Test Suites
```powershell
# Backend pytest suite (19 tests)
cd backend
..\joshua_os\venv\Scripts\python.exe -m pytest -v

# Frontend Vitest suite (4 tests)
cd ..\frontend
npm test
```

---

## Support Independent Sovereign Software
- **Buy Me a Coffee:** https://buymeacoffee.com/brianv1981
- **GitHub:** https://github.com/BrianV1981/aim-md

## Status
**Phase 1 (`v0.1.0`) — Shipped.** See [`HANDOFF.md`](HANDOFF.md) and [`memory-wiki/index.md`](memory-wiki/index.md) for the complete phased roadmap (`v0.1.0 → v0.4.0`).

## License
Apache License, Version 2.0 (`LICENSE` + `NOTICE`) — Copyright 2026 Brian (`@BrianV1981`), A.I.M. Ecosystem.
