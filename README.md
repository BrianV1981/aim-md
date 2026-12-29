# A.I.M. MD (`aim-md`)

> **Own your stack. Don't rent a seat.**
> 100% open-source (Apache-2.0), paywall-free, local-first Markdown, Calendar & AI-Native Knowledge OS — built to replace closed-source Obsidian across Windows, Linux, Android, and iOS.

## Why `aim-md` Exists
Obsidian popularised local Markdown vaults, then locked cross-device sync behind a `\$4–\$8/mo` paywall while leaving calendar workflows, structured queries, tasks, and local AI agents scattered across fragile, unsandboxed community JS plugins.

**`aim-md`** keeps 100% drop-in compatibility with plain `.md` vaults (including existing Obsidian vaults, `aim-calendar` `YYYY-MM-DD.md` Daily Notes, and project `memory-wiki/` folders) and bakes the empirically highest-demand workflows natively into core:

1. **CodeMirror 6 Live-Preview Editor + 100% Vault Fidelity:** `[[wikilinks]]`, `![[embeds]]`, YAML frontmatter, `#tags`, `> [!NOTE]` callouts, and `- [ ]` checkboxes on plain `.md` files with zero proprietary database lock-in.
2. **Calendar, Tasks, Templates & Kanban Native:** First-class Daily/Weekly Calendar cockpit, dynamic templates, cross-vault `- [ ]` task rollups, and Markdown-backed Kanban boards.
3. **Native A.I.M. Ecosystem Media:** Inline playback of `aim-recorder` (`.m4a`/`.ogg`/`.flac`) calls with clickable Schema v2.1 timestamp bookmarks, geotags, and photo attachments alongside `aim-mobile-backup` MMS galleries.
4. **AI-Native Human + Agent Shared Brain:** Built-in **LanceDB hybrid semantic + full-text search** + harness-agnostic CLI (`aim-md`) and stdio MCP server so every local agent works on the same vault alongside you.
5. **Free Multi-Device Sync (`$0` Forever):** Built-in LAN/Tailscale delta sync, WebDAV, S3/R2, and Git backends with optional `AIMENC1` AES-256-GCM encryption and conflict-safe 3-way merging — accessible on desktop (Tauri) and Android/iOS (offline-capable Emerald Matrix PWA).

## Status
**Phase 0 — Architecture & Blueprint Locked.** See [`HANDOFF.md`](HANDOFF.md) and [`memory-wiki/index.md`](memory-wiki/index.md) for the complete phased build plan (`v0.1.0 → v0.4.0`).

## License
Apache License, Version 2.0 (`LICENSE` + `NOTICE`) — Copyright 2026 Brian (`@BrianV1981`), A.I.M. Ecosystem.
