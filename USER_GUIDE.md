# A.I.M. MD (`aim-md`) — Complete User Guide

> **Own your stack. Don't rent a seat.**
> Welcome to **A.I.M. MD** — your 100% open-source (Apache-2.0), zero-paywall, local-first Markdown, Calendar, Visual Canvas & AI-Native Knowledge OS.

---

## Table of Contents
1. [Core Philosophy: Plain `.md` & `.canvas` Files on Disk](#1-core-philosophy-plain-md--canvas-files-on-disk)
2. [Getting Started & Mounting Existing Obsidian Vaults](#2-getting-started--mounting-existing-obsidian-vaults)
3. [Customizing Your Cockpit: Settings Gear & Game-Style HUD Edit/Lock Mode](#3-customizing-your-cockpit-settings-gear--game-style-hud-editlock-mode)
4. [Writing & Navigating Notes (Live, Split, Read & Shortcuts)](#4-writing--navigating-notes-live-split-read--shortcuts)
5. [Calendar, Daily Notes & Weekly/Monthly Periodic Rollups](#5-calendar-daily-notes--weeklymonthly-periodic-rollups)
6. [Visual JSON Canvas 1.0 (`.canvas`) Architecture Boards](#6-visual-json-canvas-10-canvas-architecture-boards)
7. [Visual GFM Tables, Sorting & Spreadsheet Formulas (`=SUM`)](#7-visual-gfm-tables-sorting--spreadsheet-formulas-sum)
8. [Native Dataview Queries, Global Tasks & Kanban Boards](#8-native-dataview-queries-global-tasks--kanban-boards)
9. [Field Audio & Evidence Bridge (`aim-recorder` & MMS)](#9-field-audio--evidence-bridge-aim-recorder--mms)
10. [Effortless Zero-Paywall E2EE Sync (`⚡ EASY PAIR` QR + Power User)](#10-effortless-zero-paywall-e2ee-sync--easy-pair-qr--power-user)
11. [Free 6-Theme Static Website Publishing (`$0` Forever)](#11-free-6-theme-static-website-publishing-0-forever)
12. [Zero-Trust Local AI Copilot, CLI & MCP Agent Shared Brain](#12-zero-trust-local-ai-copilot-cli--mcp-agent-shared-brain)

---

## 1. Core Philosophy: Plain `.md` & `.canvas` Files on Disk

- **Zero Database Lock-In:** Every note you write is a normal UTF-8 `.md` file in a normal folder on your computer. Every visual board is a standard open JSON Canvas 1.0 `.canvas` file.
- **100% Drop-In Obsidian Compatibility:** Point `aim-md` at any existing Obsidian vault and start working immediately — zero import/export wizards and zero file conversion.
- **Zero Unsandboxed Community JS Plugins:** Instead of executing untrusted third-party JavaScript plugins with raw filesystem/network access, `aim-md` bakes the top workflows (`Calendar`, `Periodic Notes`, `Dataview`, `Tasks`, `Kanban`, `Advanced Tables`, `.canvas`, `Omnisearch`, `Copilot`, `Sync`, and `Publish`) natively into audited core code.
- **Derived Cache Isolation:** Fast search indexes live inside `.aim-md/` (or `~/.aim/cache/aim-md/` for read-only vaults), are excluded from sync, and can be rebuilt from your `.md` files at any time.

---

## 2. Getting Started & Mounting Existing Obsidian Vaults

1. **Desktop App (`aim-md-desktop`) or Local Web/PWA (`aim-md serve`):**
   - Launch the native Tauri desktop app, or run `.\aim-md.ps1 serve --vault "D:\Notes"` (Windows) / `./aim-md serve --vault ~/Notes` (Linux/macOS).
2. **Mounting Multiple Vaults (Built-In Folder Navigator):**
   - Click **`+ VAULT`** in the top bar (or open **⚙️ Settings → Vault & Tools → Mount Local Vault**).
   - Browse your drives (`C:`, `D:`, `Home`, `Documents`, `Desktop`) visually in the built-in **Folder Navigator** — existing Obsidian and Markdown folders are highlighted automatically with **`OBSIDIAN VAULT`** and **`.md`** count badges, clicking a folder auto-fills the display name, and **`+ NEW FOLDER`** lets you create a fresh vault folder right in place (power users can also paste any path directly and click **`GO`**).
   - Check **Read-Only Mode** anytime you want strict guarantee that `aim-md` will never modify a single byte on disk.
3. **Switching or Unmounting Vaults:**
   - Use the vault dropdown in the top-left header to switch between registered vaults instantaneously. Unmounting a vault only removes it from the dropdown — your files on disk are never deleted.

---

## 3. Customizing Your Cockpit: Settings Gear & Game-Style HUD Edit/Lock Mode

`aim-md` keeps the top header streamlined around a single **⚙️ Settings** gear icon and a game-inspired **HUD Layout Edit & Lock** system:

1. **⚙️ Settings Hub (Top-Right Gear Icon):**
   - **Appearance & Editor:** Switch among all 6 canonical `aim-grammar` palettes (`Emerald Matrix`, `Pure OLED Black`, `Daylight Slate`, `Tactical Navy`, `Cyber Amethyst`, `Amber Terminal`), tune editor font size (`12px–20px`), toggle **Readable Column (`800px`)** vs **Full-Width Editor**, pick your default editor mode (`LIVE`, `SPLIT`, `READ`), and switch UI density (`Comfortable` vs `Compact`).
   - **HUD & Layout:** Pick presets, toggle topbar quick-action pills, reorder or hide sidebar widgets, adjust exact pixel widths, or swap Left/Right docks.
   - **Vault & Tools:** Launch **Sync**, **Global Tasks**, **Static Publisher**, or vault management even when you hide their shortcut buttons from the top bar.
   - **User Guide:** Read this complete guide offline directly inside the app.
2. **🕹️ Game-Style Live HUD Edit & Lock Mode (`🔓 EDIT HUD` → `🔒 LOCK HUD`):**
   - Click the **HUD Layout** icon button next to the ⚙️ gear icon (or click **Enter Live HUD Edit Mode** inside Settings) to unlock your layout.
   - **While Unlocked (`🔓`):**
     - Drag the glowing vertical dock splitters to resize your Explorer (`180px–480px`) and Inspector (`220px–520px`) panes live.
     - Click **`⇄ SWAP DOCKS`** to mirror the Explorer and Knowledge Inspector (great for ultrawide monitors or southpaw setups).
     - Use **`↑` / `↓`** and **`HIDE`** badges directly on sidebar cards (`Calendar`, `Tags`, `Canvases`, `Notes`) to stack your favorite tools on top and hide anything you don't use.
     - Toggle topbar pills (`+ Vault`, `Search`, `Publish`, `Sync`, `Tasks`, `Today`) or apply 1-click presets (`Balanced Cockpit`, `Zen Writer`, `Architect Wide`, `Southpaw Mirrored`).
   - **Lock It In (`🔒 LOCK HUD`):** Click **LOCK HUD** when finished. Every dashed frame, resize handle, and reorder control disappears and your layout locks cleanly into local storage so accidental drags never happen while writing.

---

## 4. Writing & Navigating Notes (Live, Split, Read & Shortcuts)

- **View Modes (Note Toolbar):**
  - **`LIVE`:** CodeMirror 6 single-pane live preview — renders headings, clickable `[[wikilinks]]`, callouts, `#tags`, and interactive `- [ ]` checkboxes inline while revealing raw Markdown syntax on the active cursor line.
  - **`SPLIT`:** Side-by-side raw/live editor on the left and rich interactive preview (queries, formulas, audio bookmarks, note embeds) on the right.
  - **`READ`:** Distraction-free interactive reading pane.
  - **`KANBAN`:** Renders any `## Column` / `- [ ] Card` Markdown file as an interactive Kanban board.
- **Essential Shortcuts & Syntax:**
  - `Ctrl+K` (or `Cmd+K`): Open **Quick Switcher & Hybrid Omnisearch** (combines filename fuzzy match, SQLite FTS5 keyword BM25, and optional LanceDB semantic vectors; press Enter to open or create a note).
  - `Ctrl+S` (or `Cmd+S`): Force immediate flush of the active note (auto-save also runs automatically with atomic SHA-256 ETag conflict protection).
  - `[[Note Name]]` or `[[Note#Heading|Custom Label]]`: Link notes together (Ctrl/Cmd-click in Live mode or single-click in Read mode).
  - `![[Other Note]]` / `![[Board.canvas]]` / `![[recording.m4a]]`: Embed live note transclusions, `.canvas` boards, images, or `aim-recorder` audio players.
  - `> [!NOTE]` / `> [!TIP]` / `> [!IMPORTANT]` / `> [!WARNING]` / `> [!CAUTION]`: Render styled callout boxes.

---

## 5. Calendar, Daily Notes & Weekly/Monthly Periodic Rollups

- **Daily Notes (`YYYY-MM-DD.md`):** Click **TODAY** or any date in the Calendar widget to open (or create from `Templates/Daily.md`) that day's note. Dots underneath dates show task progress (emerald when all tasks on that day are complete).
- **ISO Weekly (`YYYY-Www.md`) & Monthly (`YYYY-MM.md`) Rollups:**
  - Click **`WEEK Wxx`** (or any `W01..W53` button in the left column of the calendar grid) to open or generate that week's Periodic Note (`Daily Notes/Weekly/YYYY-Www.md`).
  - Click **`<MON> ROLLUP`** to open or generate the displayed month's Periodic Note (`Daily Notes/Monthly/YYYY-MM.md`).
  - **Idempotent `REFRESH ROLLUP`:** Every Weekly and Monthly note automatically aggregates Daily Note `[[wikilinks]]`, carry-forward open `- [ ]` tasks, completed `- [x]` wins, completion percentage, and top `#tags` inside `<!-- aim-rollup:start --> ... <!-- aim-rollup:end -->` markers. Write your own goals and reflections anywhere outside that block — clicking **`REFRESH ROLLUP`** in the note toolbar updates the automated summary in-place without ever overwriting your writing!

---

## 6. Visual JSON Canvas 1.0 (`.canvas`) Architecture Boards

- **Create or Open a Board:** Click the grid icon next to **`CANVASES`** in the Explorer sidebar (or type `Diagram.canvas` when creating a file, or click `![[Diagram.canvas]]` in a note).
- **Build & Connect:**
  - **`+ TEXT`:** Add freeform Markdown cards onto the infinite grid.
  - **`+ NOTE`:** Embed live vault `.md` notes onto the board with automatic excerpts and a 1-click **`OPEN`** jump button.
  - **`+ LINK`** & **`+ GROUP`:** Add external `https://` reference cards and labeled background zones.
  - **Wire Directed Arrows:** Select any node, optionally type an arrow label, click **`CONNECT →`**, and click the target node to draw a smooth SVG Bezier arrow.
  - **Navigate:** Drag empty space to pan, use `- / 100% / + / FIT` (or `Ctrl + Mouse Wheel`) to zoom, and pick from the 6 canonical JSON Canvas color swatches.

---

## 7. Visual GFM Tables, Sorting & Spreadsheet Formulas (`=SUM`)

1. **Insert a Table:** Click the **Table** icon in the note toolbar (or write any standard GitHub-Flavored Markdown pipe table) and view it in **`SPLIT`** or **`READ`** mode.
2. **Click-to-Sort Columns:** Click any column header (`▲` / `▼`) to sort numbers, `$1,200.50` currency, `42%` percentages, or text. Click **`SAVE SORT TO .MD`** to commit the sorted row order to disk.
3. **Visual Spreadsheet Grid Editor (`EDIT TABLE`):** Click **`EDIT TABLE`** above any table to edit cells in a labeled `A1..Z99` spreadsheet grid, add/delete rows & columns, cycle column alignment (`:--`, `:-:`, `--:`), and click **`CALC & SAVE TO .MD`** to auto-align Markdown pipes cleanly.
4. **Zero-`eval()` Spreadsheet Formulas:** Write formulas starting with `=` inside any table cell:
   - Range functions: `=SUM(B1:B5)`, `=AVG(C1:C5)`, `=MIN(B1:B5)`, `=MAX(B1:B5)`, `=COUNT(B1:B5)`, `=ROUND(SUM(D1:D5), 2)`
   - Cell arithmetic: `=B1*C1`, `=(B2-C2)/B2*100`
   - Formulas save cleanly in standard Markdown as `<!-- =B1*C1 --> 300`, so GitHub, Obsidian, and static HTML exports render `300` while `aim-md` preserves the live formula!

---

## 8. Native Dataview Queries, Global Tasks & Kanban Boards

- **Live Frontmatter Queries (Zero JS):** Add a fenced `aim-query` YAML block or Obsidian `dataview` block to any note:
  ````markdown
  ```dataview
  TABLE status, priority, file.mtime
  FROM "Projects"
  WHERE status = "active"
  SORT priority DESC
  LIMIT 25
  ```
  ````
- **Global Task Rollup:** Click **`TASKS`** in the top bar (or inside Settings → Vault & Tools) to filter every `- [ ]` and `- [x]` task across your entire vault by status, `#tag`, folder, or keyword — toggling checkboxes updates the underlying `.md` line atomically.
- **Markdown Kanban:** Switch any note with `## Column` headings and `- [ ]` task bullets to **`KANBAN`** mode to move cards across columns, toggle completion, or add columns/cards while keeping a clean `.md` file on disk.

---

## 9. Field Audio & Evidence Bridge (`aim-recorder` & MMS)

Embed recordings with `![[interview.m4a]]` (or `.ogg`, `.opus`, `.flac`, `.mp3`, `.wav`). When an `aim-recorder` Schema v2.1 `.props/<stem>.json` sidecar is present, `aim-md` automatically displays SHA-256 cryptographic provenance verification, GPS geotag badges, clickable timestamp bookmarks that seek the `<audio>` player instantaneously, and `.props/media/*.jpg` evidence thumbnails. Placing 2+ image embeds (`![[img1.jpg]] ![[img2.jpg]]`) renders a responsive MMS/field photo strip.

---

## 10. Effortless Zero-Paywall E2EE Sync (`⚡ EASY PAIR` QR + Power User)

Click **`SYNC`** (or open **⚙️ Settings → Vault & Tools → Open Sync**):

1. **`⚡ EASY PAIR (1-CLICK)` — Consumer Setup in 30 Seconds:**
   - **On Device A (Host):** Select your auto-discovered **Tailscale (`100.x`)** or **Local Wi-Fi** IP, type a strong `AIMENC1` AES-256-GCM encryption passphrase, keep **Remember secrets in OS Keyring** checked, and click **`GENERATE PAIRING CODE & QR`**.
   - **On Device B (Join):** Paste or scan the `aimpair1:` code (your passphrase is never embedded inside the QR code for two-factor security), enter the same passphrase, keep **Enable Background Auto-Sync** checked, and click **`PAIR & SYNC NOW`**.
   - Both devices now sync notes, `.canvas` boards, and media automatically 5 seconds after edits and on your chosen interval (`SYNC · AUTO`), merging concurrent offline edits via deterministic `diff3` 3-way merge (or saving explicit `.conflict-*.md` copies so zero bytes are ever lost).
2. **`🛠️ POWER USER` — Cloud Object Storage, NAS & Git:**
   - Switch to the **POWER USER** tab to sync against **Cloudflare R2 / AWS S3 / Backblaze B2 / MinIO** (built-in AWS SigV4), **Nextcloud / Synology WebDAV**, or **Git**, use RAM-only session credentials, click **`FORGET SAVED KEYS`** to wipe OS Keyring entries, or click **`REVOKE`** to invalidate a pairing invite immediately.

---

## 11. Free 6-Theme Static Website Publishing (`$0` Forever)

Click **`PUBLISH`** (or run `aim-md publish ./site --vault ~/Notes`) to export your notes into a fast, standalone static HTML knowledge base with all 6 `aim-grammar` themes, instant client-side search, interactive backlink graph, and strict XSS/CSP protection — ready to drop onto GitHub Pages, Cloudflare Pages, Netlify, or any web folder for `$0/month`. By default only notes with `publish: true` in YAML frontmatter are exported (and `publish: false` is always excluded); check **Export all notes** (`--all`) to publish an entire vault.

---

## 12. Zero-Trust Local AI Copilot, CLI & MCP Agent Shared Brain

- **Right Inspector (`BACKLINKS` · `OUTLINE` · `GRAPH` · `AI`):** Inspect incoming/outgoing `[[wikilinks]]` and unlinked mentions, jump to headings, explore the interactive force-directed link graph (`Local` or `Global`), or use the **`AI`** tab to summarize notes, extract action items, auto-link unlinked mentions, and ask grounded Q&A across your vault using local **Ollama** (`127.0.0.1:11434`), **OS Keyring**, or **`aim-vault`** leases (zero plaintext `.env` API key files).
- **CLI (`aim-md`) & Stdio MCP (`aim-md-mcp`):** Every feature works from terminal scripts (`aim-md search`, `write`, `daily`, `periodic`, `canvas`, `table`, `query`, `tasks`, `sync`, `publish`) and via the 12-tool `aim-md-mcp` server so Antigravity, Claude Code, Codex, OpenCode, and Grok can collaborate on your vault safely with SHA-256 ETag concurrency locks.
