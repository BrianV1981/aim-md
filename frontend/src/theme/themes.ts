/**
 * Exact 6 canonical semantic themes unified across aim-grammar, aim-connect V4,
 * aim-mobile-backup, aim-recorder, and aim-md.
 */

export type AimThemeKey = "emerald" | "oled" | "light" | "navy" | "cyber" | "amber";

export interface AimThemeDefinition {
  key: AimThemeKey;
  label: string;
  subtitle: string;
  isDark: boolean;
  swatchBg: string;
  swatchAccent: string;
  swatchSecondary: string;
  canvas: string;
  panel: string;
  card: string;
  cardActive: string;
  input: string;
  consoleBg: string;
  borderHairline: string;
  borderStrong: string;
  accent: string;
  accentSecondary: string;
  accentFg: string;
  textPrimary: string;
  textSecondary: string;
  textMuted: string;
  gridLine: string;
  auroraPrimary: string;
  auroraSecondary: string;
  statusOnline: string;
  statusWarning: string;
  statusError: string;
}

export const AIM_THEMES: Record<AimThemeKey, AimThemeDefinition> = {
  emerald: {
    key: "emerald",
    label: "Emerald Matrix",
    subtitle: "Onyx · Neon Mint",
    isDark: true,
    swatchBg: "#050505",
    swatchAccent: "#00FFA3",
    swatchSecondary: "#00B8FF",
    canvas: "#050505",
    panel: "#080B0A",
    card: "#0D1110",
    cardActive: "#0A1D16",
    input: "#0A0D0C",
    consoleBg: "#040505",
    borderHairline: "rgba(255, 255, 255, 0.08)",
    borderStrong: "rgba(255, 255, 255, 0.16)",
    accent: "#00FFA3",
    accentSecondary: "#00B8FF",
    accentFg: "#030705",
    textPrimary: "#F3F4F6",
    textSecondary: "#9CA3AF",
    textMuted: "#6B7280",
    gridLine: "rgba(255, 255, 255, 0.028)",
    auroraPrimary: "rgba(0, 255, 163, 0.12)",
    auroraSecondary: "rgba(0, 184, 255, 0.05)",
    statusOnline: "#00FFA3",
    statusWarning: "#F59E0B",
    statusError: "#EF4444",
  },
  oled: {
    key: "oled",
    label: "Pure OLED Black",
    subtitle: "True Black · Mint",
    isDark: true,
    swatchBg: "#000000",
    swatchAccent: "#00FFA3",
    swatchSecondary: "#00B8FF",
    canvas: "#000000",
    panel: "#020202",
    card: "#0B0B0C",
    cardActive: "#061B13",
    input: "#070707",
    consoleBg: "#000000",
    borderHairline: "rgba(255, 255, 255, 0.095)",
    borderStrong: "rgba(255, 255, 255, 0.20)",
    accent: "#00FFA3",
    accentSecondary: "#00B8FF",
    accentFg: "#000000",
    textPrimary: "#FFFFFF",
    textSecondary: "#A3A3A3",
    textMuted: "#666666",
    gridLine: "rgba(255, 255, 255, 0.02)",
    auroraPrimary: "transparent",
    auroraSecondary: "transparent",
    statusOnline: "#00FFA3",
    statusWarning: "#F59E0B",
    statusError: "#EF4444",
  },
  light: {
    key: "light",
    label: "Daylight Crisp",
    subtitle: "Bright · Forest",
    isDark: false,
    swatchBg: "#F8FAFC",
    swatchAccent: "#047857",
    swatchSecondary: "#0369A1",
    canvas: "#F8FAFC",
    panel: "#FFFFFF",
    card: "#FFFFFF",
    cardActive: "rgba(4, 120, 87, 0.08)",
    input: "#F1F5F9",
    consoleBg: "#F1F5F9",
    borderHairline: "#E2E8F0",
    borderStrong: "#CBD5E1",
    accent: "#047857",
    accentSecondary: "#0369A1",
    accentFg: "#FFFFFF",
    textPrimary: "#09090B",
    textSecondary: "#334155",
    textMuted: "#64748B",
    gridLine: "rgba(15, 23, 42, 0.04)",
    auroraPrimary: "rgba(16, 185, 129, 0.07)",
    auroraSecondary: "rgba(3, 105, 161, 0.04)",
    statusOnline: "#059669",
    statusWarning: "#D97706",
    statusError: "#DC2626",
  },
  navy: {
    key: "navy",
    label: "Classic AIM Navy",
    subtitle: "Deep Navy · Ember",
    isDark: true,
    swatchBg: "#050A14",
    swatchAccent: "#FF5722",
    swatchSecondary: "#38BDF8",
    canvas: "#050A14",
    panel: "#080F1E",
    card: "#0B162C",
    cardActive: "rgba(255, 87, 34, 0.12)",
    input: "#070E1D",
    consoleBg: "#081122",
    borderHairline: "#1C305C",
    borderStrong: "#2A4A7F",
    accent: "#FF5722",
    accentSecondary: "#38BDF8",
    accentFg: "#FFFFFF",
    textPrimary: "#E2E8F0",
    textSecondary: "#94A3B8",
    textMuted: "#64748B",
    gridLine: "rgba(59, 130, 246, 0.045)",
    auroraPrimary: "rgba(59, 130, 246, 0.13)",
    auroraSecondary: "rgba(255, 87, 34, 0.07)",
    statusOnline: "#22C55E",
    statusWarning: "#F59E0B",
    statusError: "#EF4444",
  },
  cyber: {
    key: "cyber",
    label: "Cyber Amethyst",
    subtitle: "Violet · Neon Cyan",
    isDark: true,
    swatchBg: "#07050F",
    swatchAccent: "#A855F7",
    swatchSecondary: "#22D3EE",
    canvas: "#07050F",
    panel: "#0D0918",
    card: "#120D22",
    cardActive: "rgba(168, 85, 247, 0.13)",
    input: "#0C0918",
    consoleBg: "#090613",
    borderHairline: "rgba(168, 85, 247, 0.20)",
    borderStrong: "rgba(168, 85, 247, 0.42)",
    accent: "#A855F7",
    accentSecondary: "#22D3EE",
    accentFg: "#FFFFFF",
    textPrimary: "#F5F3FF",
    textSecondary: "#B4A9D1",
    textMuted: "#7C7299",
    gridLine: "rgba(168, 85, 247, 0.05)",
    auroraPrimary: "rgba(168, 85, 247, 0.16)",
    auroraSecondary: "rgba(34, 211, 238, 0.06)",
    statusOnline: "#34D399",
    statusWarning: "#F59E0B",
    statusError: "#F43F5E",
  },
  amber: {
    key: "amber",
    label: "Tactical Amber",
    subtitle: "Obsidian · Gold",
    isDark: true,
    swatchBg: "#090704",
    swatchAccent: "#F59E0B",
    swatchSecondary: "#38BDF8",
    canvas: "#090704",
    panel: "#110D07",
    card: "#181208",
    cardActive: "rgba(245, 158, 11, 0.12)",
    input: "#110D06",
    consoleBg: "#0D0A05",
    borderHairline: "rgba(245, 158, 11, 0.18)",
    borderStrong: "rgba(245, 158, 11, 0.38)",
    accent: "#F59E0B",
    accentSecondary: "#38BDF8",
    accentFg: "#120B02",
    textPrimary: "#FEF3C7",
    textSecondary: "#CBB890",
    textMuted: "#8A7957",
    gridLine: "rgba(245, 158, 11, 0.04)",
    auroraPrimary: "rgba(245, 158, 11, 0.13)",
    auroraSecondary: "rgba(56, 189, 248, 0.04)",
    statusOnline: "#10B981",
    statusWarning: "#F59E0B",
    statusError: "#EF4444",
  },
};

export const AIM_THEME_LIST: AimThemeDefinition[] = [
  AIM_THEMES.emerald,
  AIM_THEMES.oled,
  AIM_THEMES.light,
  AIM_THEMES.navy,
  AIM_THEMES.cyber,
  AIM_THEMES.amber,
];

const THEME_STORAGE_KEY = "aim-md-theme";

export function loadStoredTheme(): AimThemeKey {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY) as AimThemeKey | null;
    if (saved && saved in AIM_THEMES) {
      return saved;
    }
  } catch {
    // ignore storage errors
  }
  return "emerald";
}

export function applyAimTheme(key: AimThemeKey): AimThemeDefinition {
  const t = AIM_THEMES[key] ?? AIM_THEMES.emerald;
  try {
    localStorage.setItem(THEME_STORAGE_KEY, t.key);
  } catch {
    // ignore
  }
  const root = document.documentElement;
  root.setAttribute("data-aim-theme", t.key);
  root.style.colorScheme = t.isDark ? "dark" : "light";
  root.style.setProperty("--aim-canvas", t.canvas);
  root.style.setProperty("--aim-panel", t.panel);
  root.style.setProperty("--aim-card", t.card);
  root.style.setProperty("--aim-card-active", t.cardActive);
  root.style.setProperty("--aim-input", t.input);
  root.style.setProperty("--aim-console", t.consoleBg);
  root.style.setProperty("--aim-border", t.borderHairline);
  root.style.setProperty("--aim-border-strong", t.borderStrong);
  root.style.setProperty("--aim-accent", t.accent);
  root.style.setProperty("--aim-accent-secondary", t.accentSecondary);
  root.style.setProperty("--aim-accent-fg", t.accentFg);
  root.style.setProperty("--aim-text", t.textPrimary);
  root.style.setProperty("--aim-text-secondary", t.textSecondary);
  root.style.setProperty("--aim-text-muted", t.textMuted);
  root.style.setProperty("--aim-grid", t.gridLine);
  root.style.setProperty("--aim-aurora-1", t.auroraPrimary);
  root.style.setProperty("--aim-aurora-2", t.auroraSecondary);
  root.style.setProperty("--aim-online", t.statusOnline);
  root.style.setProperty("--aim-warning", t.statusWarning);
  root.style.setProperty("--aim-error", t.statusError);

  const metaTheme = document.querySelector('meta[name="theme-color"]');
  if (metaTheme) {
    metaTheme.setAttribute("content", t.canvas);
  }
  return t;
}
