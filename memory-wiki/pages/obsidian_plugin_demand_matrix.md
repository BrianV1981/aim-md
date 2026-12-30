# Empirical Obsidian Plugin Demand Matrix (`12,353` Plugins Analyzed)

> **Source:** Live scan of `obsidianmd/obsidian-releases` (`community-plugins.json` + `community-plugin-stats.json`, `2026-12-28`)
> **Strategic Thesis:** Obsidian's public plugin download statistics are a free, empirical market-research dataset showing every capability users desperately want that Obsidian left out of core or paywalled.

---

## 1. Top Demand Clusters (Empirical Downloads)

| Rank | Demand Category | Top Obsidian Plugins & Download Counts | Combined Signal | Native `aim-md` Core Feature | Target Phase |
|---|---|---|---|---|---|
| **1** | **Calendar, Tasks & Kanban** | `Tasks` (`#5`, `4.85M`), `Calendar` (`#8`, `3.38M`), `TaskNotes` (`#10`, `3.09M`), `Kanban` (`#12`, `2.91M`) | **`14.23M+`** | Native Calendar Daily Notes (`YYYY-MM-DD.md` + monthly task heatmap), global `- [ ]` task rollup, Markdown-backed Kanban boards | Phase 1 & Phase 2 |
| **2** | **Structured Queries & Templates** | `Templater` (`#2`, `6.47M`), `Dataview` (`#3`, `5.58M`), `QuickAdd` (`#13`, `2.51M`) | **`14.56M+`** | Built-in dynamic templates (`{{date}}`, `{{time}}`, `{{weekday}}`, `{{year}}`, `{{month}}`, `{{day}}`, `{{title}}`, `{{date:FMT}}`), `Ctrl+K` note creation & `aim-md write --append` / `daily --append` CLI capture, + native `aim-query` YAML & `dataview` DQL tables/cards | Phase 1 & Phase 2 |
| **3** | **Local AI Agents Inside Vault** | `Copilot` (`#4`, `4.93M` — *"Run Claude Code, Codex, and OpenCode inside your vault"*), `Claudian` (`#9`, `3.11M`) | **`8.04M+`** | Built-in LanceDB hybrid semantic search (`nomic-embed-text`) + harness-agnostic CLI (`aim-md`) + `aim-md-mcp` + optional local AI sidebar brokered via `aim-vault` | Phase 1 & Phase 4 |
| **4** | **Free Paywall-Bypass Sync** | `Git` (`#6`, `3.68M`), `Remotely Save` (`#14`, `2.47M` — S3, WebDAV, Dropbox, Drive, OneDrive) | **`6.15M+`** | Built-in `$0` LAN/Tailscale delta sync + WebDAV, S3/R2, and Git backends + optional `AIMENC1` AES-256-GCM encryption | Phase 3 |
| **5** | **Search, Tables & Styling Polish** | `Advanced Tables` (`#7`, `3.49M`), `Style Settings` (`#11`, `2.96M`), `Omnisearch` (`#17`, `2.25M`) | **`8.70M+`** | Instant `Ctrl+K` fuzzy + FTS5 + semantic Omnisearch, native Markdown table editing in CodeMirror 6, and all 6 canonical `aim-grammar` themes | Phase 1 |

*(Note: `Excalidraw` (`#1`, `9.51M`) is a standalone visual whiteboarding tool — intentionally deferred out of Phase 1–2 MVP to avoid scope bloat; standard SVG/PNG/Canvas embeds work out of the box.)*

---

## 2. Why We Do NOT Emulate Obsidian Community JS Plugins
1. **The Wine/Proton Maintenance Trap:** Power plugins (`Dataview`, `Excalidraw`, `Kanban`, `LiveSync`, `Omnisearch`) hook undocumented internal Obsidian Electron/DOM APIs (`app.internalPlugins`), turning compatibility emulation into an endless bug-chasing treadmill.
2. **Zero-Trust Security Collision:** Obsidian plugins execute with **unrestricted Node.js filesystem and network access** — zero sandboxing, directly violating the A.I.M. Ecosystem's `aim-vault` zero-trust posture.
3. **80/20 Leverage:** Shipping the top 5 empirically proven clusters natively gives users ~90% of a heavily-modded Obsidian setup out of the box — faster, zero plugin breakage, unified 6-theme UI, and 100% vault-format compatible so migrating in or out is instant.
