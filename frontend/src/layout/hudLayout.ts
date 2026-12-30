/**
 * Game-Style Customizable HUD Layout Engine (`aim-md-hud-layout-v1`).
 *
 * Allows users to unlock the cockpit HUD, resize docks, swap Left/Right sidebars,
 * reorder or hide Explorer modules, streamline Topbar quick-action pills, adjust
 * editor typography/width/density, apply 1-click presets, and LOCK the layout in.
 */

export type ExplorerWidgetId = "calendar" | "tags" | "canvases" | "notes";
export type TopbarWidgetId = "vaultCreate" | "search" | "publish" | "sync" | "tasks" | "today";
export type HudDensity = "comfortable" | "compact";
export type DefaultEditorMode = "live" | "split" | "read";
export type HudPresetKey = "cockpit" | "zen" | "architect" | "mirrored";

export interface HudLayoutConfig {
  version: 1;
  leftWidth: number; // 180..480 px
  rightWidth: number; // 220..520 px
  swapDocks: boolean;
  density: HudDensity;
  editorFontSize: number; // 12..20 px
  fullWidthEditor: boolean;
  defaultEditorMode: DefaultEditorMode;
  explorerOrder: ExplorerWidgetId[];
  explorerHidden: Record<ExplorerWidgetId, boolean>;
  topbarVisible: Record<TopbarWidgetId, boolean>;
}

export const HUD_STORAGE_KEY = "aim-md-hud-layout-v1";

export const ALL_EXPLORER_WIDGETS: Array<{ id: ExplorerWidgetId; label: string }> = [
  { id: "calendar", label: "Calendar & Periodic Rollups" },
  { id: "tags", label: "Tag Cloud Strip" },
  { id: "canvases", label: "JSON Canvas Boards" },
  { id: "notes", label: "Markdown Notes Tree" },
];

export const ALL_TOPBAR_WIDGETS: Array<{ id: TopbarWidgetId; label: string }> = [
  { id: "vaultCreate", label: "+ Vault Button" },
  { id: "search", label: "Quick Switcher Search Bar (Ctrl+K)" },
  { id: "publish", label: "Publish Button" },
  { id: "sync", label: "Sync Status Button" },
  { id: "tasks", label: "Global Tasks Button" },
  { id: "today", label: "Today Daily Note Button" },
];

export const DEFAULT_HUD_LAYOUT: HudLayoutConfig = {
  version: 1,
  leftWidth: 276,
  rightWidth: 304,
  swapDocks: false,
  density: "comfortable",
  editorFontSize: 14,
  fullWidthEditor: false,
  defaultEditorMode: "live",
  explorerOrder: ["calendar", "tags", "canvases", "notes"],
  explorerHidden: {
    calendar: false,
    tags: false,
    canvases: false,
    notes: false,
  },
  topbarVisible: {
    vaultCreate: true,
    search: true,
    publish: true,
    sync: true,
    tasks: true,
    today: true,
  },
};

export function clampLeftWidth(px: number): number {
  if (!Number.isFinite(px)) return DEFAULT_HUD_LAYOUT.leftWidth;
  return Math.max(180, Math.min(480, Math.round(px)));
}

export function clampRightWidth(px: number): number {
  if (!Number.isFinite(px)) return DEFAULT_HUD_LAYOUT.rightWidth;
  return Math.max(220, Math.min(520, Math.round(px)));
}

export function clampEditorFontSize(px: number): number {
  if (!Number.isFinite(px)) return DEFAULT_HUD_LAYOUT.editorFontSize;
  return Math.max(12, Math.min(20, Math.round(px)));
}

export function normalizeHudLayout(raw: Partial<HudLayoutConfig> | null | undefined): HudLayoutConfig {
  if (!raw || typeof raw !== "object") {
    return structuredCloneLayout(DEFAULT_HUD_LAYOUT);
  }

  const validIds: ExplorerWidgetId[] = ["calendar", "tags", "canvases", "notes"];
  const seen = new Set<ExplorerWidgetId>();
  const order: ExplorerWidgetId[] = [];
  if (Array.isArray(raw.explorerOrder)) {
    for (const item of raw.explorerOrder) {
      if (validIds.includes(item as ExplorerWidgetId) && !seen.has(item as ExplorerWidgetId)) {
        seen.add(item as ExplorerWidgetId);
        order.push(item as ExplorerWidgetId);
      }
    }
  }
  for (const fallbackId of validIds) {
    if (!seen.has(fallbackId)) order.push(fallbackId);
  }

  return {
    version: 1,
    leftWidth: clampLeftWidth(Number(raw.leftWidth ?? DEFAULT_HUD_LAYOUT.leftWidth)),
    rightWidth: clampRightWidth(Number(raw.rightWidth ?? DEFAULT_HUD_LAYOUT.rightWidth)),
    swapDocks: Boolean(raw.swapDocks),
    density: raw.density === "compact" ? "compact" : "comfortable",
    editorFontSize: clampEditorFontSize(
      Number(raw.editorFontSize ?? DEFAULT_HUD_LAYOUT.editorFontSize)
    ),
    fullWidthEditor: Boolean(raw.fullWidthEditor),
    defaultEditorMode:
      raw.defaultEditorMode === "split" || raw.defaultEditorMode === "read"
        ? raw.defaultEditorMode
        : "live",
    explorerOrder: order,
    explorerHidden: {
      calendar: Boolean(raw.explorerHidden?.calendar),
      tags: Boolean(raw.explorerHidden?.tags),
      canvases: Boolean(raw.explorerHidden?.canvases),
      notes: Boolean(raw.explorerHidden?.notes),
    },
    topbarVisible: {
      vaultCreate:
        raw.topbarVisible?.vaultCreate !== undefined ? Boolean(raw.topbarVisible.vaultCreate) : true,
      search: raw.topbarVisible?.search !== undefined ? Boolean(raw.topbarVisible.search) : true,
      publish: raw.topbarVisible?.publish !== undefined ? Boolean(raw.topbarVisible.publish) : true,
      sync: raw.topbarVisible?.sync !== undefined ? Boolean(raw.topbarVisible.sync) : true,
      tasks: raw.topbarVisible?.tasks !== undefined ? Boolean(raw.topbarVisible.tasks) : true,
      today: raw.topbarVisible?.today !== undefined ? Boolean(raw.topbarVisible.today) : true,
    },
  };
}

function structuredCloneLayout(cfg: HudLayoutConfig): HudLayoutConfig {
  return {
    ...cfg,
    explorerOrder: [...cfg.explorerOrder],
    explorerHidden: { ...cfg.explorerHidden },
    topbarVisible: { ...cfg.topbarVisible },
  };
}

export function loadStoredHudLayout(): HudLayoutConfig {
  try {
    const raw = localStorage.getItem(HUD_STORAGE_KEY);
    if (!raw) return structuredCloneLayout(DEFAULT_HUD_LAYOUT);
    return normalizeHudLayout(JSON.parse(raw));
  } catch {
    return structuredCloneLayout(DEFAULT_HUD_LAYOUT);
  }
}

export function saveStoredHudLayout(cfg: HudLayoutConfig): void {
  try {
    localStorage.setItem(HUD_STORAGE_KEY, JSON.stringify(cfg));
  } catch {
    // Ignore storage quota errors in private browsing
  }
}

export function moveExplorerWidget(
  order: ExplorerWidgetId[],
  widgetId: ExplorerWidgetId,
  direction: "up" | "down"
): ExplorerWidgetId[] {
  const idx = order.indexOf(widgetId);
  if (idx === -1) return order;
  const targetIdx = direction === "up" ? idx - 1 : idx + 1;
  if (targetIdx < 0 || targetIdx >= order.length) return order;
  const copy = [...order];
  const [item] = copy.splice(idx, 1);
  copy.splice(targetIdx, 0, item);
  return copy;
}

export function buildHudPreset(
  preset: HudPresetKey,
  current: HudLayoutConfig
): { layout: HudLayoutConfig; collapseLeft: boolean; collapseRight: boolean } {
  if (preset === "zen") {
    return {
      collapseLeft: true,
      collapseRight: true,
      layout: normalizeHudLayout({
        ...current,
        swapDocks: false,
        fullWidthEditor: false,
        editorFontSize: 15,
        topbarVisible: {
          vaultCreate: false,
          search: true,
          publish: false,
          sync: true,
          tasks: false,
          today: false,
        },
      }),
    };
  }

  if (preset === "architect") {
    return {
      collapseLeft: false,
      collapseRight: false,
      layout: normalizeHudLayout({
        ...DEFAULT_HUD_LAYOUT,
        leftWidth: 300,
        rightWidth: 370,
        density: "compact",
        fullWidthEditor: true,
        explorerOrder: ["canvases", "notes", "calendar", "tags"],
      }),
    };
  }

  if (preset === "mirrored") {
    return {
      collapseLeft: false,
      collapseRight: false,
      layout: normalizeHudLayout({
        ...current,
        swapDocks: true,
      }),
    };
  }

  return {
    collapseLeft: false,
    collapseRight: false,
    layout: structuredCloneLayout(DEFAULT_HUD_LAYOUT),
  };
}
