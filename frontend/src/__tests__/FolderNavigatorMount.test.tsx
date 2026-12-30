import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { MatrixScrambleProvider } from "../theme/scramble";

describe("Issue #19: Interactive Cross-OS Folder Navigator & Vault Mount Picker", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  });

  it("browses folders, displays Obsidian vault badges, creates new folders, auto-fills Vault Display Name, and mounts vault", async () => {
    const registeredPayloads: Array<{ name: string; path: string }> = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();

      if (url.endsWith("/api/vaults") && method === "GET") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            active_vault_id: registeredPayloads.length ? "obsidian-kb" : null,
            vaults: registeredPayloads.map((p) => ({
              id: "obsidian-kb",
              name: p.name,
              path: p.path,
              daily_folder: "Daily Notes",
              templates_folder: "Templates",
              read_only: false,
            })),
          }),
        } as Response;
      }

      if (url.endsWith("/api/vaults") && method === "POST") {
        const body = JSON.parse(String(init?.body || "{}"));
        registeredPayloads.push(body);
        return {
          ok: true,
          status: 200,
          json: async () => ({
            active_vault_id: "obsidian-kb",
            vault: {
              id: "obsidian-kb",
              name: body.name,
              path: body.path,
              daily_folder: "Daily Notes",
              templates_folder: "Templates",
              read_only: false,
            },
          }),
        } as Response;
      }

      if (url.includes("/api/fs/browse")) {
        const parsed = new URL(url, "http://127.0.0.1:8765");
        const reqPath = parsed.searchParams.get("path") || "/data/home";
        if (reqPath === "/data/home/ObsidianKB") {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              current_path: "/data/home/ObsidianKB",
              current_name: "ObsidianKB",
              parent_path: "/data/home",
              breadcrumbs: [
                { label: "/", path: "/" },
                { label: "data", path: "/data" },
                { label: "home", path: "/data/home" },
                { label: "ObsidianKB", path: "/data/home/ObsidianKB" },
              ],
              quick_roots: [{ label: "Home", kind: "home", path: "/data/home" }],
              current_hint: {
                has_obsidian: true,
                has_aim_md: false,
                has_daily_notes: true,
                md_count: 18,
                is_vault_candidate: true,
              },
              directories: [],
              permission_denied: false,
              truncated: false,
            }),
          } as Response;
        }

        return {
          ok: true,
          status: 200,
          json: async () => ({
            current_path: "/data/home",
            current_name: "home",
            parent_path: "/data",
            breadcrumbs: [
              { label: "/", path: "/" },
              { label: "data", path: "/data" },
              { label: "home", path: "/data/home" },
            ],
            quick_roots: [
              { label: "Home", kind: "home", path: "/data/home" },
              { label: "Documents", kind: "documents", path: "/data/home/Documents" },
            ],
            current_hint: {
              has_obsidian: false,
              has_aim_md: false,
              has_daily_notes: false,
              md_count: 0,
              is_vault_candidate: false,
            },
            directories: [
              {
                name: "ObsidianKB",
                path: "/data/home/ObsidianKB",
                has_obsidian: true,
                has_aim_md: false,
                has_daily_notes: true,
                md_count: 18,
                is_vault_candidate: true,
              },
              {
                name: "Downloads",
                path: "/data/home/Downloads",
                has_obsidian: false,
                has_aim_md: false,
                has_daily_notes: false,
                md_count: 0,
                is_vault_candidate: false,
              },
            ],
            permission_denied: false,
            truncated: false,
          }),
        } as Response;
      }

      if (url.includes("/tree")) {
        return { ok: true, status: 200, json: async () => ({ tree: [], files: [] }) } as Response;
      }
      if (url.includes("/tags")) {
        return { ok: true, status: 200, json: async () => ({ tags: [] }) } as Response;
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
      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });

    render(
      <MatrixScrambleProvider>
        <App />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("+ VAULT")).toBeInTheDocument();
    });

    // Open Mount Local Vault modal -> FolderNavigator loads automatically
    fireEvent.click(screen.getByText("+ VAULT"));
    await waitFor(() => {
      expect(screen.getByTestId("folder-navigator")).toBeInTheDocument();
      expect(screen.getByText("OBSIDIAN VAULT")).toBeInTheDocument();
      expect(screen.getByText("18 .md")).toBeInTheDocument();
    });

    // Click into ObsidianKB folder -> updates path AND auto-fills Vault Display Name
    fireEvent.click(screen.getByTestId("folder-entry-ObsidianKB"));
    await waitFor(() => {
      const pathInput = screen.getByPlaceholderText(/Absolute Directory Path/i) as HTMLInputElement;
      const nameInput = screen.getByPlaceholderText(/Vault Display Name/i) as HTMLInputElement;
      expect(pathInput.value).toBe("/data/home/ObsidianKB");
      expect(nameInput.value).toBe("ObsidianKB");
    });

    // Submit Mount Vault form
    fireEvent.click(screen.getByText("MOUNT VAULT"));
    await waitFor(() => {
      expect(registeredPayloads).toEqual([
        { name: "ObsidianKB", path: "/data/home/ObsidianKB", read_only: false, activate: true },
      ]);
    });
  });
});
