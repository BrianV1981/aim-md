# Empirical Obsidian Plugin Demand Matrix (`12,353` Plugins Analyzed)

> **Source:** Live scan of `obsidianmd/obsidian-releases` (`community-plugins.json` + `community-plugin-stats.json`, `2026-12-28`)
> **Strategic Thesis:** Obsidian's public plugin download statistics are a free, empirical market-research dataset showing every capability users desperately want that Obsidian left out of core or paywalled.

---

## 1. Top Demand Clusters (Empirical Downloads)

| Rank | Demand Category | Top Obsidian Plugins & Download Counts | Combined Signal | Native `aim-md` Core Feature | Target Phase |
|---|---|---|---|---|---|
| **1** | **Calendar, Periodic Rollups, Tasks & Kanban** | `Tasks` (`#5`, `4.85M`), `Calendar` (`#8`, `3.38M`), `TaskNotes` (`#10`, `3.09M`), `Kanban` (`#12`, `2.91M`), `Periodic Notes` | **`15.0M+`** | Native Daily (`YYYY-MM-DD.md`), ISO Weekly (`YYYY-Www.md`), and Monthly (`YYYY-MM.md`) Periodic Notes with idempotent `<!-- aim-rollup:start/end -->` task/link/tag rollups, global `- [ ]` task rollup, and Markdown Kanban boards | Phase 1, Phase 2 & Issue `#17` (✅ SHIPPED) |
| **2** | **Structured Queries & Templates** | `Templater` (`#2`, `6.47M`), `Dataview` (`#3`, `5.58M`), `QuickAdd` (`#13`, `2.51M`) | **`14.56M+`** | Built-in dynamic templates (`{{date}}`, `{{week}}`, `{{month_name}}`, `{{rollup_block}}`, `{{date:FMT}}`), `Ctrl+K` note creation & `aim-md write --append` / `daily` / `periodic` CLI capture, + native `aim-query` YAML & `dataview` DQL tables/cards | Phase 1, Phase 2 & Issue `#17` (✅ SHIPPED) |
| **3** | **Visual Canvas & Infinite Boards** | `Excalidraw` (`#1`, `9.51M`) + JSON Canvas 1.0 (`.canvas`) | **`9.51M+`** | Native Open **JSON Canvas 1.0 (`.canvas`)** visual boards (`CanvasEngine` + `CanvasBoard.tsx` + `aim-md canvas` CLI + `vault_canvas_*` MCP + multi-device E2EE sync) with pan/zoom, `text`/`file`/`link`/`group` nodes, and directed labeled Bezier edges | Issue `#17` (✅ SHIPPED) |
| **4** | **Search, Visual GFM Tables/Formulas & Styling** | `Advanced Tables` (`#7`, `3.49M`), `Style Settings` (`#11`, `2.96M`), `Omnisearch` (`#17`, `2.25M`) | **`8.70M+`** | Instant `Ctrl+K` hybrid Omnisearch, **visual GFM table grid editor + click-to-sort + zero-`eval()` spreadsheet formulas** (`=SUM`, `=AVG`, `=MIN`, `=MAX`, `=COUNT`, `=ROUND`, `=B1*C1` via `GfmTableEngine` & `InteractiveTableBlock.tsx`), and all 6 canonical `aim-grammar` themes | Phase 1 & Issue `#17` (✅ SHIPPED) |
| **5** | **Local AI Agents & Free Paywall-Bypass Sync** | `Copilot` (`#4`, `4.93M`), `Git` (`#6`, `3.68M`), `Claudian` (`#9`, `3.11M`), `Remotely Save` (`#14`, `2.47M`) | **`14.19M+`** | LanceDB hybrid semantic search + `aim-md` CLI + 12-tool `aim-md-mcp` + `aim-vault` AI Copilot + `$0` 1-click `aimpair1:` QR E2EE sync (OS Keyring, Auto-Sync, Tailscale/WebDAV/S3/Git) + `$0` 6-theme `aim-md publish` | Phase 1, Phase 3, Phase 4, Issue `#16` & `#17` (✅ SHIPPED) |

---

## 2. Why We Do NOT Emulate Obsidian Community JS Plugins
1. **The Wine/Proton Maintenance Trap:** Power plugins (`Dataview`, `Excalidraw`, `Kanban`, `LiveSync`, `Omnisearch`) hook undocumented internal Obsidian Electron/DOM APIs (`app.internalPlugins`), turning compatibility emulation into an endless bug-chasing treadmill.
2. **Zero-Trust Security Collision:** Obsidian plugins execute with **unrestricted Node.js filesystem and network access** — zero sandboxing, directly violating the A.I.M. Ecosystem's `aim-vault` zero-trust posture.
3. **80/20 Leverage → Complete Top-Cluster Coverage:** Shipping all top empirically proven demand clusters natively gives users a heavily-modded Obsidian setup out of the box — faster, zero plugin breakage, unified 6-theme UI, and 100% `.md` + `.canvas` vault-format compatibility so migrating in or out is instant.

---

## 3. Head-to-Head Competitor & Open-Source Moat Matrix

| Capability | **`aim-md`** | **Obsidian** | **Logseq** | **Joplin** | **SilverBullet** | **Anytype / AppFlowy** |
|---|---|---|---|---|---|---|
| **License** | **Apache-2.0 (100% FOSS)** | Closed-source proprietary | AGPL-3.0 | AGPL-3.0 | MIT | Source-avail / AGPL-3.0 |
| **On-Disk Source of Truth** | **Plain `.md` + `.canvas` folders** (100% Obsidian drop-in) | Plain `.md` + `.canvas` folders | Outliner bullets / migrating to DB | **SQLite DB + UUID blobs** | Plain `.md` folders (server-centric) | **Proprietary CRDT / Object DB** |
| **Multi-Device E2EE Sync** | **`$0` built-in** (1-click QR `aimpair1:`, Tailscale/LAN, S3/R2, WebDAV, Git + `AIMENC1` AES-256-GCM + OS Keyring + Auto-Sync) | **`$4–$5/mo` paywall** | Paid Sync / manual Git | Paid Joplin Cloud or manual S3/WebDAV | Self-hosted server only | Capped free tier, paid cloud |
| **Static Web Publishing** | **`$0` built-in** (`aim-md publish`, 6 themes, XSS-safe search & graph) | **`$8–$10/mo` paywall** | Manual CI export | None native | Public server exposure | Limited shared pages |
| **Plugin Security Posture** | **Zero unsandboxed JS** (sandboxed CLI & 12-tool stdio MCP) | **Unrestricted Node.js `fs` & network** per plugin | Unrestricted JS plugins | Sandboxed iframe plugins | Lua / JS plugs | Custom extensions |
| **Human + AI Agent Shared Brain** | **Native CLI + `aim-md-mcp` (12 tools) + LanceDB vectors + OS file locks/ETags + `aim-vault`** | Community plugins (`Copilot`) + `.env` API key sprawl | Community plugins | Basic REST clipper API | HTTP API, no native MCP/vectors | Cloud AI subscription upsell |
| **Field Audio & Provenance** | **Native `aim-recorder` v2.1** (`206` byte-range seek, bookmarks, photos, GPS, SHA-256 chain) | None | None | Attachment link only | None | Basic audio block |
| **Desktop & Mobile Footprint** | **~10 MB Tauri v2 + Air-Gapped Offline PWA** | ~250+ MB Electron + Store apps | ~300+ MB Electron | ~250+ MB Electron | Browser PWA only | ~250+ MB Electron / Flutter |
