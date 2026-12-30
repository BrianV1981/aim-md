import React, { useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowLeftRight,
  ArrowUp,
  BookOpen,
  CheckSquare,
  Cloud,
  FolderMinus,
  FolderPlus,
  Globe,
  LayoutTemplate,
  Lock,
  LockOpen,
  Palette,
  RotateCcw,
  Sliders,
} from "lucide-react";
import { VaultInfo } from "../api/client";
import {
  ALL_EXPLORER_WIDGETS,
  ALL_TOPBAR_WIDGETS,
  clampEditorFontSize,
  clampLeftWidth,
  clampRightWidth,
  DefaultEditorMode,
  ExplorerWidgetId,
  HudLayoutConfig,
  HudPresetKey,
  moveExplorerWidget,
  TopbarWidgetId,
} from "../layout/hudLayout";
import { AimThemeKey } from "../theme/themes";
import { CoffeeSupportCard, MatrixButton, SovereignHeroCard, ThemeSwatchGrid } from "./MatrixControls";

export type SettingsTabKey = "appearance" | "layout" | "vault" | "guide";

interface GuideSection {
  id: string;
  title: string;
  summary: string;
  bullets: string[];
}

const IN_APP_USER_GUIDE: GuideSection[] = [
  {
    id: "quickstart",
    title: "1. Plain .md & .canvas Vaults (100% Obsidian Drop-In)",
    summary:
      "Every note is a plain UTF-8 .md file and every board is an open JSON Canvas 1.0 .canvas file on disk — zero proprietary database lock-in and zero unsandboxed JS plugins.",
    bullets: [
      "Mount any existing Obsidian folder, Daily Notes directory, or project docs folder via + VAULT or Vault & Tools.",
      "Enable Read-Only Mode on any vault when you want strict OS-level guarantee that zero files on disk are modified.",
      "Derived search caches (.aim-md/) are excluded from sync and 100% rebuildable from your Markdown files.",
    ],
  },
  {
    id: "hud",
    title: "2. Game-Style HUD Layout Edit & Lock Mode",
    summary:
      "Streamline the interface like a customizable game HUD — unlock, drag dock widths, reorder or hide widgets, swap sides, and lock your layout in.",
    bullets: [
      "Click the HUD Layout button in the top-right bar (or 'Unlock Live HUD Edit Mode' in Settings → HUD & Layout).",
      "While UNLOCKED: drag the glowing vertical dock splitters to resize panes, click SWAP DOCKS to mirror Explorer and Inspector, reorder sidebar widgets with ↑/↓, or hide unused topbar pills.",
      "Click LOCK HUD when finished — all edit chrome vanishes so accidental drags never occur while writing.",
    ],
  },
  {
    id: "editor",
    title: "3. CodeMirror 6 Editor, Shortcuts & Periodic Rollups",
    summary:
      "Write in LIVE, SPLIT, READ, or KANBAN mode with instant Ctrl+K hybrid search and automated Daily, Weekly, and Monthly rollups.",
    bullets: [
      "Press Ctrl+K (or Cmd+K) anywhere for Quick Switcher & Hybrid FTS5 + LanceDB Semantic Search.",
      "Use [[Note Name]], [[Note#Heading|Alias]], ![[Embedded Note]], ![[Board.canvas]], and > [!NOTE] callouts.",
      "In the Calendar widget, click any date for Daily Notes (YYYY-MM-DD.md), click W01..W53 for ISO Weekly Rollups (YYYY-Www.md), or click <MON> ROLLUP for Monthly Rollups (YYYY-MM.md).",
      "Click REFRESH ROLLUP in the note toolbar to update aggregated Daily links and tasks in-place without overwriting your personal reflections.",
    ],
  },
  {
    id: "canvas-tables",
    title: "4. JSON .canvas Visual Boards & GFM Spreadsheet Tables",
    summary:
      "Map systems visually on infinite .canvas boards and run zero-eval() spreadsheet formulas inside standard Markdown tables.",
    bullets: [
      "Click the grid icon next to CANVASES to create a .canvas board; add + TEXT, + NOTE (live Markdown preview), + LINK, or + GROUP cards, and click CONNECT → to wire labeled SVG Bezier arrows.",
      "In SPLIT or READ view, click any GFM table column header to sort smartly, or click EDIT TABLE for an A1..Z99 spreadsheet grid (+ ROW, + COL, alignments).",
      "Write formulas like =SUM(B1:B4), =AVG(C1:C4), =MIN(...), =MAX(...), =COUNT(...), =ROUND(...), or =B1*C1 — stored cleanly in Markdown as <!-- =B1*C1 --> 300.",
    ],
  },
  {
    id: "sync-publish-ai",
    title: "5. 1-Click QR E2EE Sync, $0 Static Publish & AI/MCP Brain",
    summary:
      "Sync across devices for $0 with 256-bit AIMENC1 encryption, publish static sites, and connect AI agents safely.",
    bullets: [
      "EASY PAIR Sync: On Device A, open SYNC → select your Tailscale/Wi-Fi IP → enter an AIMENC1 passphrase → GENERATE PAIRING CODE & QR. On Device B, paste/scan aimpair1: + passphrase → PAIR & SYNC NOW (secrets live in OS Keyring; Auto-Sync runs in the background).",
      "POWER USER Sync & Publish: Supports Cloudflare R2 / AWS S3 / B2, Nextcloud/Synology WebDAV, and Git + 6-theme static HTML export (PUBLISH).",
      "AI & MCP: Use the right-pane AI tab (local Ollama, OS Keyring, or aim-vault lease) or connect coding agents via aim-md CLI and 12-tool aim-md-mcp.",
    ],
  },
];

export const SettingsModal: React.FC<{
  open: boolean;
  initialTab?: SettingsTabKey;
  themeKey: AimThemeKey;
  hudLayout: HudLayoutConfig;
  hudEditMode: boolean;
  activeVault: VaultInfo | null;
  openTaskCount: number;
  onClose: () => void;
  onSelectTheme: (next: AimThemeKey) => void;
  onUpdateHudLayout: (updater: (prev: HudLayoutConfig) => HudLayoutConfig) => void;
  onApplyPreset: (preset: HudPresetKey) => void;
  onToggleHudEditMode: (next?: boolean) => void;
  onOpenMountVault: () => void;
  onOpenUnmountVault: () => void;
  onOpenSync: () => void;
  onOpenTasks: () => void;
  onOpenPublish: () => void;
}> = ({
  open,
  initialTab = "appearance",
  themeKey,
  hudLayout,
  hudEditMode,
  activeVault,
  openTaskCount,
  onClose,
  onSelectTheme,
  onUpdateHudLayout,
  onApplyPreset,
  onToggleHudEditMode,
  onOpenMountVault,
  onOpenUnmountVault,
  onOpenSync,
  onOpenTasks,
  onOpenPublish,
}) => {
  const [tab, setTab] = useState<SettingsTabKey>(initialTab);
  const [guideFilter, setGuideFilter] = useState("");

  React.useEffect(() => {
    if (open) {
      setTab(initialTab);
    }
  }, [open, initialTab]);

  const filteredGuide = useMemo(() => {
    const q = guideFilter.trim().toLowerCase();
    if (!q) return IN_APP_USER_GUIDE;
    return IN_APP_USER_GUIDE.filter(
      (sec) =>
        sec.title.toLowerCase().includes(q) ||
        sec.summary.toLowerCase().includes(q) ||
        sec.bullets.some((b) => b.toLowerCase().includes(q))
    );
  }, [guideFilter]);

  if (!open) return null;

  const toggleTopbarItem = (id: TopbarWidgetId) => {
    onUpdateHudLayout((prev) => ({
      ...prev,
      topbarVisible: {
        ...prev.topbarVisible,
        [id]: !prev.topbarVisible[id],
      },
    }));
  };

  const toggleExplorerHidden = (id: ExplorerWidgetId) => {
    onUpdateHudLayout((prev) => ({
      ...prev,
      explorerHidden: {
        ...prev.explorerHidden,
        [id]: !prev.explorerHidden[id],
      },
    }));
  };

  const reorderExplorer = (id: ExplorerWidgetId, dir: "up" | "down") => {
    onUpdateHudLayout((prev) => ({
      ...prev,
      explorerOrder: moveExplorerWidget(prev.explorerOrder, id, dir),
    }));
  };

  return (
    <div
      className="aim-modal-backdrop"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="A.I.M. MD Settings & User Guide"
      data-testid="settings-modal"
    >
      <div
        className="aim-dialog-card"
        style={{ width: "min(780px, 94vw)", maxHeight: "88vh", display: "flex", flexDirection: "column" }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "12px 18px",
            borderBottom: "1px solid var(--aim-border)",
          }}
        >
          <span className="aim-section-label" style={{ marginBottom: 0 }}>
            ⚙️ A.I.M. MD · SETTINGS, HUD LAYOUT & USER GUIDE
          </span>
          <MatrixButton label="DONE" variant="primary" onClick={onClose} />
        </div>

        {/* Navigation Tabs */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 6,
            padding: "10px 18px",
            borderBottom: "1px solid var(--aim-border)",
            background: "var(--aim-panel)",
          }}
          role="tablist"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === "appearance"}
            className={`aim-chip ${tab === "appearance" ? "aim-chip-active" : ""}`}
            onClick={() => setTab("appearance")}
          >
            <Palette size={12} style={{ marginRight: 5, verticalAlign: "middle" }} />
            APPEARANCE & EDITOR
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "layout"}
            className={`aim-chip ${tab === "layout" ? "aim-chip-active" : ""}`}
            data-testid="settings-tab-layout"
            onClick={() => setTab("layout")}
          >
            <LayoutTemplate size={12} style={{ marginRight: 5, verticalAlign: "middle" }} />
            HUD & LAYOUT
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "vault"}
            className={`aim-chip ${tab === "vault" ? "aim-chip-active" : ""}`}
            data-testid="settings-tab-vault"
            onClick={() => setTab("vault")}
          >
            <Sliders size={12} style={{ marginRight: 5, verticalAlign: "middle" }} />
            VAULT & TOOLS
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "guide"}
            className={`aim-chip ${tab === "guide" ? "aim-chip-active" : ""}`}
            data-testid="settings-tab-guide"
            onClick={() => setTab("guide")}
          >
            <BookOpen size={12} style={{ marginRight: 5, verticalAlign: "middle" }} />
            USER GUIDE
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="aim-dialog-body" style={{ overflowY: "auto", flex: 1 }}>
          {tab === "appearance" && (
            <>
              <div>
                <div className="aim-section-label">INTERFACE THEME (6 CANONICAL PALETTES)</div>
                <ThemeSwatchGrid activeTheme={themeKey} onSelectTheme={onSelectTheme} />
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                  gap: 12,
                  background: "var(--aim-card)",
                  border: "1px solid var(--aim-border)",
                  borderRadius: 10,
                  padding: 12,
                }}
              >
                <div>
                  <div className="aim-section-label">
                    EDITOR FONT SIZE ({hudLayout.editorFontSize}PX)
                  </div>
                  <input
                    type="range"
                    min={12}
                    max={20}
                    step={1}
                    aria-label="Editor Font Size"
                    value={hudLayout.editorFontSize}
                    onChange={(e) =>
                      onUpdateHudLayout((prev) => ({
                        ...prev,
                        editorFontSize: clampEditorFontSize(Number(e.target.value)),
                      }))
                    }
                    style={{ width: "100%", accentColor: "var(--aim-accent)" }}
                  />
                </div>

                <div>
                  <div className="aim-section-label">DEFAULT NOTE VIEW MODE</div>
                  <div className="aim-seg-group">
                    {(["live", "split", "read"] as DefaultEditorMode[]).map((m) => (
                      <button
                        key={m}
                        type="button"
                        className={`aim-seg-btn ${
                          hudLayout.defaultEditorMode === m ? "active" : ""
                        }`}
                        onClick={() =>
                          onUpdateHudLayout((prev) => ({ ...prev, defaultEditorMode: m }))
                        }
                      >
                        {m.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="aim-section-label">UI DENSITY</div>
                  <div className="aim-seg-group">
                    {(["comfortable", "compact"] as const).map((d) => (
                      <button
                        key={d}
                        type="button"
                        className={`aim-seg-btn ${hudLayout.density === d ? "active" : ""}`}
                        onClick={() => onUpdateHudLayout((prev) => ({ ...prev, density: d }))}
                      >
                        {d.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="aim-section-label">PROSE COLUMN WIDTH</div>
                  <label className="aim-task-row" style={{ marginTop: 4 }}>
                    <input
                      type="checkbox"
                      checked={hudLayout.fullWidthEditor}
                      onChange={(e) =>
                        onUpdateHudLayout((prev) => ({
                          ...prev,
                          fullWidthEditor: e.target.checked,
                        }))
                      }
                    />
                    <span style={{ fontSize: 12 }}>Full-bleed wide editor (uncheck for 800px)</span>
                  </label>
                </div>
              </div>

              <SovereignHeroCard compact />
              <CoffeeSupportCard />
            </>
          )}

          {tab === "layout" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {/* Game-Style HUD Edit/Lock Hero Box */}
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 10,
                  padding: 12,
                  borderRadius: 10,
                  border: `1px solid ${hudEditMode ? "var(--aim-warning)" : "var(--aim-accent)"}`,
                  background: "var(--aim-card-active)",
                }}
              >
                <div style={{ flex: 1, minWidth: 220 }}>
                  <div
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontWeight: 700,
                      fontSize: 12,
                      color: hudEditMode ? "var(--aim-warning)" : "var(--aim-accent)",
                    }}
                  >
                    {hudEditMode
                      ? "🔓 HUD LAYOUT IS UNLOCKED (EDIT MODE ACTIVE)"
                      : "🔒 HUD LAYOUT IS LOCKED IN"}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--aim-text-secondary)", marginTop: 3 }}>
                    Unlock Live HUD Edit Mode to drag sidebar splitters, reorder widgets directly on
                    the cockpit, swap left/right docks, and lock your setup in like a game HUD.
                  </div>
                </div>
                <MatrixButton
                  label={hudEditMode ? "LOCK HUD NOW" : "UNLOCK LIVE HUD EDIT"}
                  variant={hudEditMode ? "amber" : "primary"}
                  icon={hudEditMode ? <Lock size={13} /> : <LockOpen size={13} />}
                  data-testid="settings-toggle-hud-edit-btn"
                  onClick={() => {
                    const next = !hudEditMode;
                    onToggleHudEditMode(next);
                    if (next) onClose();
                  }}
                />
              </div>

              {/* 1-Click Layout Presets */}
              <div>
                <div className="aim-section-label">1-CLICK HUD PRESETS</div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                  <MatrixButton
                    label="BALANCED COCKPIT"
                    variant="outline"
                    onClick={() => onApplyPreset("cockpit")}
                  />
                  <MatrixButton
                    label="ZEN WRITER"
                    variant="outline"
                    data-testid="hud-preset-zen-btn"
                    onClick={() => onApplyPreset("zen")}
                  />
                  <MatrixButton
                    label="ARCHITECT WIDE"
                    variant="outline"
                    onClick={() => onApplyPreset("architect")}
                  />
                  <MatrixButton
                    label="SOUTHPAW MIRRORED"
                    variant="outline"
                    icon={<ArrowLeftRight size={12} />}
                    onClick={() => onApplyPreset("mirrored")}
                  />
                </div>
              </div>

              {/* Dock Sizing & Mirroring */}
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                  gap: 12,
                  background: "var(--aim-card)",
                  border: "1px solid var(--aim-border)",
                  borderRadius: 10,
                  padding: 12,
                }}
              >
                <div>
                  <div className="aim-section-label">
                    EXPLORER DOCK WIDTH ({hudLayout.leftWidth}PX)
                  </div>
                  <input
                    type="range"
                    min={180}
                    max={480}
                    value={hudLayout.leftWidth}
                    aria-label="Explorer Dock Width"
                    onChange={(e) =>
                      onUpdateHudLayout((prev) => ({
                        ...prev,
                        leftWidth: clampLeftWidth(Number(e.target.value)),
                      }))
                    }
                    style={{ width: "100%", accentColor: "var(--aim-accent)" }}
                  />
                </div>

                <div>
                  <div className="aim-section-label">
                    INSPECTOR DOCK WIDTH ({hudLayout.rightWidth}PX)
                  </div>
                  <input
                    type="range"
                    min={220}
                    max={520}
                    value={hudLayout.rightWidth}
                    aria-label="Inspector Dock Width"
                    onChange={(e) =>
                      onUpdateHudLayout((prev) => ({
                        ...prev,
                        rightWidth: clampRightWidth(Number(e.target.value)),
                      }))
                    }
                    style={{ width: "100%", accentColor: "var(--aim-accent)" }}
                  />
                </div>

                <div style={{ display: "flex", alignItems: "center" }}>
                  <label className="aim-task-row">
                    <input
                      type="checkbox"
                      checked={hudLayout.swapDocks}
                      onChange={(e) =>
                        onUpdateHudLayout((prev) => ({ ...prev, swapDocks: e.target.checked }))
                      }
                    />
                    <span style={{ fontSize: 12 }}>
                      Swap Left & Right Docks (Inspector Left / Explorer Right)
                    </span>
                  </label>
                </div>
              </div>

              {/* Topbar Streamlining */}
              <div
                style={{
                  background: "var(--aim-card)",
                  border: "1px solid var(--aim-border)",
                  borderRadius: 10,
                  padding: 12,
                }}
              >
                <div className="aim-section-label">
                  STREAMLINE TOPBAR QUICK ACTIONS (UNCHECK TO HIDE FROM TOP HEADER)
                </div>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                    gap: 8,
                  }}
                >
                  {ALL_TOPBAR_WIDGETS.map((w) => (
                    <label key={w.id} className="aim-task-row" style={{ fontSize: 12.5 }}>
                      <input
                        type="checkbox"
                        checked={hudLayout.topbarVisible[w.id]}
                        onChange={() => toggleTopbarItem(w.id)}
                      />
                      <span>{w.label}</span>
                    </label>
                  ))}
                </div>
              </div>

              {/* Explorer Sidebar Widget Order & Visibility */}
              <div
                style={{
                  background: "var(--aim-card)",
                  border: "1px solid var(--aim-border)",
                  borderRadius: 10,
                  padding: 12,
                }}
              >
                <div className="aim-section-label">EXPLORER SIDEBAR MODULE ORDER & VISIBILITY</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {hudLayout.explorerOrder.map((widgetId, idx) => {
                    const meta = ALL_EXPLORER_WIDGETS.find((w) => w.id === widgetId)!;
                    const visible = !hudLayout.explorerHidden[widgetId];
                    return (
                      <div
                        key={widgetId}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          padding: "6px 10px",
                          borderRadius: 7,
                          background: "var(--aim-input)",
                          border: "1px solid var(--aim-border)",
                        }}
                      >
                        <label className="aim-task-row" style={{ margin: 0, fontSize: 12.5 }}>
                          <input
                            type="checkbox"
                            checked={visible}
                            onChange={() => toggleExplorerHidden(widgetId)}
                          />
                          <span>{meta.label}</span>
                        </label>
                        <div style={{ display: "flex", gap: 4 }}>
                          <button
                            type="button"
                            className="aim-icon-btn"
                            disabled={idx === 0}
                            title={`Move ${meta.label} Up`}
                            onClick={() => reorderExplorer(widgetId, "up")}
                          >
                            <ArrowUp size={12} />
                          </button>
                          <button
                            type="button"
                            className="aim-icon-btn"
                            disabled={idx === hudLayout.explorerOrder.length - 1}
                            title={`Move ${meta.label} Down`}
                            onClick={() => reorderExplorer(widgetId, "down")}
                          >
                            <ArrowDown size={12} />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <MatrixButton
                  label="RESET HUD TO DEFAULT"
                  variant="outline"
                  icon={<RotateCcw size={12} />}
                  onClick={() => onApplyPreset("cockpit")}
                />
              </div>
            </div>
          )}

          {tab === "vault" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div
                style={{
                  background: "var(--aim-card)",
                  border: "1px solid var(--aim-border)",
                  borderRadius: 10,
                  padding: 12,
                }}
              >
                <div className="aim-section-label">ACTIVE VAULT CONFIGURATION</div>
                {activeVault ? (
                  <div style={{ fontSize: 12.5, lineHeight: 1.65 }}>
                    <div>
                      <strong>Name:</strong> {activeVault.name}{" "}
                      {activeVault.read_only && (
                        <span className="aim-tag-pill active">READ-ONLY</span>
                      )}
                    </div>
                    <div>
                      <strong>Path on Disk:</strong>{" "}
                      <code className="aim-preview-inline-code">{activeVault.path}</code>
                    </div>
                    <div>
                      <strong>Daily Notes Folder:</strong>{" "}
                      <code className="aim-preview-inline-code">
                        {activeVault.daily_folder || "(vault root)"}
                      </code>{" "}
                      · <strong>Templates:</strong>{" "}
                      <code className="aim-preview-inline-code">
                        {activeVault.templates_folder || "Templates"}
                      </code>
                    </div>
                  </div>
                ) : (
                  <div style={{ fontSize: 12.5, color: "var(--aim-text-secondary)" }}>
                    No vault currently mounted. Click Mount Local Vault below to open an existing
                    Obsidian or Markdown folder.
                  </div>
                )}

                <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 12 }}>
                  <MatrixButton
                    label="+ MOUNT LOCAL VAULT"
                    variant="primary"
                    icon={<FolderPlus size={13} />}
                    onClick={() => {
                      onClose();
                      onOpenMountVault();
                    }}
                  />
                  {activeVault && (
                    <MatrixButton
                      label="UNMOUNT ACTIVE VAULT"
                      variant="amber"
                      icon={<FolderMinus size={13} />}
                      onClick={() => {
                        onClose();
                        onOpenUnmountVault();
                      }}
                    />
                  )}
                </div>
              </div>

              <div
                style={{
                  background: "var(--aim-card)",
                  border: "1px solid var(--aim-border)",
                  borderRadius: 10,
                  padding: 12,
                }}
              >
                <div className="aim-section-label">
                  VAULT OPERATIONS & TOOLS (ALWAYS ACCESSIBLE EVEN IF HIDDEN FROM TOPBAR)
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                  <MatrixButton
                    label="MULTI-DEVICE E2EE SYNC & QR PAIR"
                    variant="outline"
                    icon={<Cloud size={13} />}
                    disabled={!activeVault}
                    onClick={() => {
                      onClose();
                      onOpenSync();
                    }}
                  />
                  <MatrixButton
                    label={`GLOBAL TASK ROLLUP (${openTaskCount})`}
                    variant="outline"
                    icon={<CheckSquare size={13} />}
                    disabled={!activeVault}
                    onClick={() => {
                      onClose();
                      onOpenTasks();
                    }}
                  />
                  <MatrixButton
                    label="STATIC SITE PUBLISHER ($0)"
                    variant="outline"
                    icon={<Globe size={13} />}
                    disabled={!activeVault}
                    onClick={() => {
                      onClose();
                      onOpenPublish();
                    }}
                  />
                </div>
              </div>
            </div>
          )}

          {tab === "guide" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }} data-testid="in-app-user-guide">
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                <input
                  type="text"
                  className="aim-input-field"
                  placeholder="Filter User Guide topics (e.g. HUD, Canvas, SUM, QR Sync, Rollup)…"
                  value={guideFilter}
                  onChange={(e) => setGuideFilter(e.target.value)}
                />
              </div>

              {filteredGuide.map((sec) => (
                <div
                  key={sec.id}
                  style={{
                    background: "var(--aim-card)",
                    border: "1px solid var(--aim-border)",
                    borderRadius: 10,
                    padding: 12,
                  }}
                >
                  <div
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontWeight: 700,
                      fontSize: 12.5,
                      color: "var(--aim-accent)",
                      marginBottom: 4,
                    }}
                  >
                    {sec.title}
                  </div>
                  <div style={{ fontSize: 12.5, color: "var(--aim-text-secondary)", marginBottom: 8 }}>
                    {sec.summary}
                  </div>
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.55 }}>
                    {sec.bullets.map((b, i) => (
                      <li key={i} style={{ marginBottom: 4 }}>
                        {b}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}

              <div style={{ fontSize: 11.5, color: "var(--aim-text-muted)", fontFamily: "var(--font-mono)" }}>
                Full standalone manual also available in repository root: <code>USER_GUIDE.md</code>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
