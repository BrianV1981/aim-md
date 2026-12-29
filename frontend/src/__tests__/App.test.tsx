import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { computeScrambleFrame, MatrixScrambleProvider } from "../theme/scramble";
import { AIM_THEME_LIST, AIM_THEMES, applyAimTheme } from "../theme/themes";

describe("A.I.M. MD 6-Theme & Matrix Scramble Engine", () => {
  it("defines all 6 canonical aim-grammar themes and injects CSS custom properties", () => {
    expect(AIM_THEME_LIST.map((t) => t.key)).toEqual([
      "emerald",
      "oled",
      "light",
      "navy",
      "cyber",
      "amber",
    ]);

    applyAimTheme("cyber");
    expect(document.documentElement.getAttribute("data-aim-theme")).toBe("cyber");
    expect(document.documentElement.style.getPropertyValue("--aim-accent")).toBe(
      AIM_THEMES.cyber.accent
    );

    applyAimTheme("light");
    expect(document.documentElement.style.colorScheme).toBe("light");
    expect(document.documentElement.style.getPropertyValue("--aim-canvas")).toBe("#F8FAFC");
  });

  it("computes deterministic Matrix scramble frames preserving spaces and locking prefix", () => {
    const target = "Own your stack.";
    const frame0 = computeScrambleFrame(target, 0);
    expect(frame0.length).toBe(target.length);
    expect(frame0[3]).toBe(" ");
    expect(frame0[8]).toBe(" ");

    const frame4 = computeScrambleFrame(target, 4);
    expect(frame4.startsWith("Own ")).toBe(true);
    expect(computeScrambleFrame(target, target.length)).toBe(target);
  });
});

describe("A.I.M. MD 3-Pane Sovereign Knowledge Cockpit", () => {
  beforeEach(() => {
    localStorage.clear();
    HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  });

  it("renders Sovereign Hero, 6-theme switcher, and Buy Me a Coffee support card when no vault is mounted", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ active_vault_id: null, vaults: [] }),
    } as Response);

    render(
      <MatrixScrambleProvider>
        <App />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Own your stack.")).toBeInTheDocument();
    });
    expect(screen.getByText("Pure OLED Black")).toBeInTheDocument();
    expect(screen.getByText("Cyber Amethyst")).toBeInTheDocument();
    const bmcLink = screen.getByRole("link", { name: /BUY ME A COFFEE/i });
    expect(bmcLink).toHaveAttribute("href", "https://buymeacoffee.com/brianv1981");
  });

  it("loads an active vault into CodeMirror 6, displays Calendar & Backlinks, and opens Ctrl+K Quick Switcher", async () => {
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
          json: async () => ({ tags: [{ tag: "sovereign", count: 1 }] }),
        } as Response;
      }
      if (url.includes("/tasks")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ tasks: [] }),
        } as Response;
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
            days: {
              "2026-12-28": {
                date: "2026-12-28",
                path: "Daily Notes/2026-12-28.md",
                total_tasks: 1,
                completed_tasks: 1,
                headings_count: 2,
              },
            },
          }),
        } as Response;
      }
      if (url.includes("/graph")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            nodes: [{ id: "Home.md", label: "Home", path: "Home.md", exists: true }],
            edges: [],
          }),
        } as Response;
      }
      if (url.includes("/notes?")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: "Home.md",
            content: "# Sovereign Home\nWelcome to [[Architecture]].\n",
            etag: "a".repeat(64),
            mtime_ms: 1700000000000,
            size_bytes: 46,
            title: "Sovereign Home",
            frontmatter: { status: "active" },
            tags: ["sovereign"],
            headings: [{ level: 1, text: "Sovereign Home", slug: "sovereign-home", line_number: 1 }],
            tasks: [],
          }),
        } as Response;
      }
      if (url.includes("/backlinks")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: "Home.md",
            backlinks: [
              {
                source_path: "Daily Notes/2026-12-28.md",
                source_title: "2026-12-28",
                target_raw: "Home",
                heading: null,
                alias: null,
                is_embed: false,
                line_number: 4,
                context: "Reviewed [[Home]] dashboard",
              },
            ],
            outgoing: [],
            unlinked_mentions: [],
          }),
        } as Response;
      }
      if (url.includes("/search")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            mode: "hybrid",
            results: [{ path: "Home.md", title: "Sovereign Home", snippet: "Welcome", score: 9.5 }],
          }),
        } as Response;
      }
      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });

    render(
      <MatrixScrambleProvider>
        <App />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("codemirror-editor")).toBeInTheDocument();
    });
    expect(screen.getByText(/Reviewed \[\[Home\]\] dashboard/i)).toBeInTheDocument();

    // Trigger Ctrl+K Quick Switcher
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    await waitFor(() => {
      expect(
        screen.getByPlaceholderText(/Quick Switcher & Hybrid Search/i)
      ).toBeInTheDocument();
    });
  });
});

describe("Phase 2 (v0.2.0): Dataview Queries, Kanban Board & A.I.M. Recorder Media Bridge", () => {
  it("renders aim-query live tables and aim-recorder v2.1 bookmark audio cards inside MarkdownPreview", async () => {
    const { MarkdownPreview } = await import("../components/MarkdownPreview");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/query")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            view: "table",
            columns: ["title", "status"],
            rows: [{ path: "Projects/Alpha.md", title: "Project Alpha", status: "active" }],
            count: 1,
          }),
        } as Response;
      }
      if (url.includes("/media/inspect")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            kind: "audio",
            path: "Recordings/memo_site.wav",
            filename: "memo_site.wav",
            mime_type: "audio/wav",
            size_bytes: 4096,
            stream_url: "/api/vaults/demo/media/raw?path=Recordings/memo_site.wav",
            sidecar: {
              schema_version: "2.1",
              recorder: "aim-recorder",
              source_type: "memo",
              direction: "memo",
              phone_number: null,
              contact_name: "Site Alpha",
              voip_app: null,
              started_at_iso: "2026-12-28T14:30:00Z",
              duration_ms: 90000,
              codec: "flac_lossless",
              sample_rate_hz: 32000,
              bitrate_bps: 512000,
              sha256: "a".repeat(64),
              integrity_verified: true,
              location: { lat: 42.3601, lon: -71.0589, accuracy_m: 5.0, label: "Boston Substation" },
              provenance: { chain_seq: 7, prev_sha256: "0".repeat(64), chain_hash: "b".repeat(64) },
              bookmarks: [
                {
                  offset_ms: 14200,
                  timestamp: "00:14",
                  label: "Main panel thermal reading",
                  created_at_iso: null,
                  photo_path: "Recordings/.props/media/memo_site_14200.jpg",
                  photo_url: "/api/vaults/demo/media/raw?path=Recordings/.props/media/memo_site_14200.jpg",
                },
              ],
              notes: "Breaker check",
            },
          }),
        } as Response;
      }
      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });

    const md = [
      "# Daily Briefing",
      "![[memo_site.wav]]",
      "```aim-query",
      "view: table",
      "fields: [title, status]",
      "```",
    ].join("\n");

    render(
      <MatrixScrambleProvider>
        <MarkdownPreview
          content={md}
          vaultId="demo"
          notePath="Daily Notes/2026-12-28.md"
          onOpenWikilink={() => {}}
          onToggleTaskLine={() => {}}
        />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("aim-query-card")).toBeInTheDocument();
      expect(screen.getByText("Project Alpha")).toBeInTheDocument();
      expect(screen.getByTestId("aim-recorder-player")).toBeInTheDocument();
    });

    expect(screen.getByText(/Boston Substation/i)).toBeInTheDocument();
    expect(screen.getByText(/CHAIN #7/i)).toBeInTheDocument();
    expect(screen.getByText(/Main panel thermal reading/i)).toBeInTheDocument();
  });

  it("renders Markdown KanbanBoard columns and dispatches card movement", async () => {
    const { KanbanBoard } = await import("../components/KanbanBoard");
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/kanban/move")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: "Board.md",
            title: "Board",
            etag: "b".repeat(64),
            is_kanban: true,
            frontmatter: { "kanban-plugin": "basic" },
            columns: [
              { index: 0, title: "Backlog", heading_line: 4, cards: [] },
              {
                index: 1,
                title: "In Progress",
                heading_line: 7,
                cards: [{ line_number: 8, checked: false, status: " ", text: "Ship Kanban", tags: ["ui"], due_date: null }],
              },
            ],
          }),
        } as Response;
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          path: "Board.md",
          title: "Board",
          etag: "a".repeat(64),
          is_kanban: true,
          frontmatter: { "kanban-plugin": "basic" },
          columns: [
            {
              index: 0,
              title: "Backlog",
              heading_line: 4,
              cards: [{ line_number: 5, checked: false, status: " ", text: "Ship Kanban", tags: ["ui"], due_date: null }],
            },
            { index: 1, title: "In Progress", heading_line: 7, cards: [] },
          ],
        }),
      } as Response;
    });

    render(
      <MatrixScrambleProvider>
        <KanbanBoard vaultId="demo" notePath="Board.md" onBoardMutated={() => {}} />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Ship Kanban")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTitle("Move card right"));
    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/kanban/move"),
        expect.anything()
      );
    });
  });
});

describe("Phase 3 (v0.3.0): IndexedDB Offline Draft Queue & 4-Transport Sync Cockpit", () => {
  it("enqueues, lists, and clears offline drafts preserving ancestor base_etag & base_content", async () => {
    const {
      clearAllOfflineDraftsForTest,
      enqueueOfflineDraft,
      listOfflineDrafts,
      removeOfflineDraft,
    } = await import("../sync/offlineQueue");

    await clearAllOfflineDraftsForTest();
    await enqueueOfflineDraft({
      vaultId: "demo",
      path: "Daily Notes/2026-12-29.md",
      draftContent: "# Offline Edit\n- [x] Queued while disconnected\n",
      baseEtag: "e".repeat(64),
      baseContent: "# Original\n",
    });

    const drafts = await listOfflineDrafts("demo");
    expect(drafts.length).toBe(1);
    expect(drafts[0].baseEtag).toBe("e".repeat(64));
    expect(drafts[0].draftContent).toContain("Queued while disconnected");

    await removeOfflineDraft("demo", "Daily Notes/2026-12-29.md");
    expect((await listOfflineDrafts("demo")).length).toBe(0);
  });

  it("renders SyncModal with LAN/Tailscale, WebDAV, S3/R2, Git transports and AIMENC1 toggle", async () => {
    const { SyncModal } = await import("../components/SyncModal");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/sync/status")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            device_id: "laptop",
            last_sync_iso: "2026-12-29T00:40:00Z",
            last_result: null,
            tracked_files: 4,
            target_config: {
              transport: "s3",
              endpoint: "https://acct.r2.cloudflarestorage.com",
              peer_vault_id: "",
              bucket: "aim-vault",
              prefix: "aim-md",
              region: "auto",
              git_remote: "origin",
              git_branch: "main",
              encrypt_aimenc1: true,
              device_id: "laptop",
            },
          }),
        } as Response;
      }
      if (url.includes("/sync/config")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ config: {} }),
        } as Response;
      }
      if (url.includes("/sync/run")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            transport: "s3",
            pushed: 2,
            pulled: 1,
            merged: 1,
            conflicts: 0,
            encrypted: true,
          }),
        } as Response;
      }
      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });

    render(
      <MatrixScrambleProvider>
        <SyncModal
          open={true}
          vaultId="demo"
          offlineDrafts={[]}
          onClose={() => {}}
          onFlushOfflineQueue={async () => {}}
          onSyncCompleted={() => {}}
        />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("sync-modal")).toBeInTheDocument();
      expect(screen.getByText(/AIMENC1 Client-Side AES-256-GCM Encryption/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("SYNC NOW"));
    await waitFor(() => {
      expect(screen.getByTestId("sync-receipt")).toBeInTheDocument();
      expect(screen.getByText(/3-way merged: 1/i)).toBeInTheDocument();
    });
  });
});

describe("Phase 4 (v0.4.0): Local AI Vault Assistant & Free Static Site Publisher", () => {
  it("renders AiAssistantTab auth badge, summarizes notes, and runs grounded RAG Q&A", async () => {
    const { AiAssistantTab } = await import("../components/AiAssistantTab");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/ai/config")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            config: {
              provider: "aim-vault-proxy",
              base_url: "http://127.0.0.1:19400",
              model: "llama3.2",
              keyring_key: "openai-api-key",
            },
            auth_mode: "aim-vault-lease",
          }),
        } as Response;
      }
      if (url.includes("/ai/summarize")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: "Home.md",
            mode: "local_extractive",
            summary: "- Sovereign knowledge summary",
          }),
        } as Response;
      }
      if (url.includes("/ai/ask")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            mode: "llm",
            answer: "Mesh sync uses [[TailscaleSync]].",
            citations: [{ path: "TailscaleSync.md", title: "Tailscale Sync", snippet: "Mesh delta" }],
          }),
        } as Response;
      }
      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });

    render(
      <MatrixScrambleProvider>
        <AiAssistantTab
          vaultId="demo"
          activeNotePath="Home.md"
          activeNoteEtag={"a".repeat(64)}
          readOnly={false}
          onOpenNote={() => {}}
          onAppendTasksToNote={async () => {}}
          onNoteMutated={async () => {}}
        />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/AUTH: AIM-VAULT-LEASE/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("SUMMARIZE"));
    await waitFor(() => {
      expect(screen.getByTestId("ai-summary-card")).toHaveTextContent("Sovereign knowledge summary");
    });

    fireEvent.change(screen.getByPlaceholderText(/Ask a question across your vault/i), {
      target: { value: "How does sync work?" },
    });
    fireEvent.click(screen.getByText("ASK VAULT"));
    await waitFor(() => {
      expect(screen.getByTestId("ai-qa-card")).toHaveTextContent("Mesh sync uses [[TailscaleSync]].");
    });
  });

  it("exports static 6-theme HTML site via PublishModal", async () => {
    const { PublishModal } = await import("../components/PublishModal");
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        output_dir: "C:/Sites/public-wiki",
        site_title: "A.I.M. MD Knowledge Base",
        exported_notes: 5,
        index_html: "C:/Sites/public-wiki/index.html",
        generated_at: "2026-12-29T16:00:00Z",
      }),
    } as Response);

    render(
      <MatrixScrambleProvider>
        <PublishModal
          open={true}
          vaultId="demo"
          defaultTheme="emerald"
          onClose={() => {}}
        />
      </MatrixScrambleProvider>
    );

    fireEvent.change(screen.getByPlaceholderText(/Target Output Directory/i), {
      target: { value: "C:/Sites/public-wiki" },
    });
    fireEvent.click(screen.getByText("EXPORT STATIC SITE"));

    await waitFor(() => {
      expect(screen.getByTestId("publish-receipt")).toHaveTextContent("EXPORTED 5 NOTES");
    });
  });
});
