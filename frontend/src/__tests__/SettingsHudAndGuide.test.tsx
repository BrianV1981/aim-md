import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { HUD_STORAGE_KEY, loadStoredHudLayout } from "../layout/hudLayout";
import { MatrixScrambleProvider } from "../theme/scramble";

describe("Issue #18: Streamlined Settings Gear Hub, Game-Style HUD Edit/Lock Mode & In-App User Guide", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/vaults")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            active_vault_id: "demo",
            vaults: [
              {
                id: "demo",
                name: "Demo Vault",
                path: "/tmp/demo",
                daily_folder: "Daily Notes",
                templates_folder: "Templates",
                read_only: false,
              },
            ],
          }),
        } as Response;
      }
      if (url.includes("/tree")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            tree: [{ name: "Home.md", path: "Home.md", type: "file" }],
            files: ["Home.md"],
          }),
        } as Response;
      }
      if (url.includes("/tags")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ tags: [{ tag: "hud", count: 1 }] }),
        } as Response;
      }
      if (url.includes("/tasks")) {
        return { ok: true, status: 200, json: async () => ({ tasks: [] }) } as Response;
      }
      if (url.includes("/calendar")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            year: 2026,
            month: 12,
            days_in_month: 31,
            first_weekday_sun0: 2,
            daily_folder: "Daily Notes",
            days: {},
          }),
        } as Response;
      }
      if (url.includes("/canvases")) {
        return { ok: true, status: 200, json: async () => ({ canvases: [] }) } as Response;
      }
      if (url.includes("/graph")) {
        return { ok: true, status: 200, json: async () => ({ nodes: [], edges: [] }) } as Response;
      }
      if (url.includes("/notes?")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: "Home.md",
            content: "# Home\n",
            etag: "a".repeat(64),
            mtime_ms: 1,
            size_bytes: 7,
            title: "Home",
            frontmatter: {},
            tags: [],
            headings: [],
            tasks: [],
          }),
        } as Response;
      }
      if (url.includes("/backlinks")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ path: "Home.md", backlinks: [], outgoing: [], unlinked_mentions: [] }),
        } as Response;
      }
      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });
  });

  it("replaces topbar EMERALD MATRIX text button with compact Settings gear icon and renders searchable User Guide", async () => {
    render(
      <MatrixScrambleProvider>
        <App />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("codemirror-editor")).toBeInTheDocument();
    });

    // Verbose theme name is no longer cluttering the top header
    expect(screen.queryByRole("button", { name: /EMERALD MATRIX/i })).toBeNull();

    // Clicking the Settings gear icon opens SettingsModal with Appearance, HUD & Layout, Vault & Tools, and User Guide
    fireEvent.click(screen.getByTestId("topbar-settings-btn"));
    const modal = screen.getByTestId("settings-modal");
    expect(modal).toBeInTheDocument();
    expect(within(modal).getByText("Cyber Amethyst")).toBeInTheDocument();

    // Switch to User Guide tab and search for 'HUD'
    fireEvent.click(screen.getByTestId("settings-tab-guide"));
    expect(screen.getByTestId("in-app-user-guide")).toBeInTheDocument();
    expect(screen.getByText(/Game-Style HUD Layout Edit & Lock Mode/i)).toBeInTheDocument();
  });

  it("unlocks Game-Style HUD Edit Mode, reorders/swaps/hides HUD widgets, persists to localStorage, and locks clean", async () => {
    render(
      <MatrixScrambleProvider>
        <App />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("topbar-hud-edit-btn")).toBeInTheDocument();
    });

    // Locked by default: zero HUD Edit banner clutter
    expect(screen.queryByTestId("hud-edit-banner")).toBeNull();

    // Unlock Live HUD Edit Mode directly from the topbar HUD button
    fireEvent.click(screen.getByTestId("topbar-hud-edit-btn"));
    expect(screen.getByTestId("hud-edit-banner")).toBeInTheDocument();

    // Swap Left & Right docks in live HUD Edit mode
    fireEvent.click(screen.getByTestId("hud-swap-docks-btn"));
    expect(loadStoredHudLayout().swapDocks).toBe(true);

    // Hide the PUBLISH button from the topbar using the live HUD Edit chip
    expect(screen.getByRole("button", { name: /^PUBLISH$/i })).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("hud-toggle-topbar-publish"));
    expect(screen.queryByRole("button", { name: /^PUBLISH$/i })).toBeNull();
    expect(loadStoredHudLayout().topbarVisible.publish).toBe(false);

    // Move 'notes' module up in Explorer order
    const initialOrder = loadStoredHudLayout().explorerOrder;
    expect(initialOrder[3]).toBe("notes");
    fireEvent.click(screen.getByTestId("hud-move-up-notes"));
    expect(loadStoredHudLayout().explorerOrder[2]).toBe("notes");

    // Lock the HUD Layout in: edit banner & tactical chrome disappear while layout stays locked in localStorage
    fireEvent.click(screen.getByTestId("hud-lock-btn"));
    expect(screen.queryByTestId("hud-edit-banner")).toBeNull();
    expect(localStorage.getItem(HUD_STORAGE_KEY)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^PUBLISH$/i })).toBeNull();
  });
});
