import { Text } from "@codemirror/state";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import indexHtml from "../../index.html?raw";
import interFontUrl from "../../public/fonts/inter-latin-wght-normal.woff2?url";
import jbMonoFontUrl from "../../public/fonts/jetbrains-mono-latin-wght-normal.woff2?url";
import swSource from "../../public/sw.js?raw";
import { App } from "../App";
import {
  buildVaultWsUrl,
  getAimMdBaseUrl,
  resolveAimMdApiUrl,
  resolveAimMdMediaUrl,
} from "../api/client";
import { CalendarWidget } from "../components/CalendarWidget";
import { CodeMirrorEditor, computeDocumentLineKinds } from "../components/CodeMirrorEditor";
import { GraphView } from "../components/GraphView";
import { MarkdownPreview } from "../components/MarkdownPreview";
import { MatrixButton } from "../components/MatrixControls";
import { SyncModal } from "../components/SyncModal";
import { taskMatchesTagFilter, TasksModal } from "../components/TasksModal";
import stylesCss from "../styles.css?raw";
import { MatrixScrambleProvider, useMatrixPulseDispatch } from "../theme/scramble";
import { applyAimTheme } from "../theme/themes";

describe("Issue #13 Regression Suite: Air-Gapped Fonts, Service Worker, Preview/CodeMirror/Graph & UX Guards", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  });

  it("(MD-024) ships self-hosted Inter & JetBrains Mono woff2 fonts with zero external Google Fonts CDN links", () => {
    for (const content of [indexHtml, stylesCss, swSource]) {
      expect(content).not.toContain("fonts.googleapis.com");
      expect(content).not.toContain("fonts.gstatic.com");
    }

    expect(interFontUrl).toContain("inter-latin-wght-normal");
    expect(jbMonoFontUrl).toContain("jetbrains-mono-latin-wght-normal");
    expect(stylesCss).toContain('font-family: "Inter"');
    expect(stylesCss).toContain('font-family: "JetBrains Mono"');
    expect(stylesCss).toContain(".aim-btn-amber");
  });

  it("(MD-023) sw.js skips /media/raw & Range requests, ignores HTTP 206 & 500 responses, evicts deleted notes, and uses network-first HTML navigation", async () => {
    expect(swSource).toContain('CACHE_NAME = "aim-md-pwa-v0.5.0"');

    const listeners: Record<string, (ev: unknown) => void> = {};
    const stored = new Map<string, { req: Request; res: Response }>();
    const putSpy = vi.fn(async (req: Request | string, res: Response) => {
      const r = typeof req === "string" ? new Request(`http://127.0.0.1:8765${req}`) : req;
      stored.set(r.url, { req: r, res });
    });
    const deleteKeySpy = vi.fn(async (req: Request) => stored.delete(req.url));

    const mockCache = {
      addAll: vi.fn(async () => {}),
      put: putSpy,
      keys: vi.fn(async () => Array.from(stored.values()).map((v) => v.req)),
      delete: deleteKeySpy,
    };

    const mockCaches = {
      open: vi.fn(async () => mockCache),
      keys: vi.fn(async () => ["aim-md-pwa-v0.1.0", "aim-md-pwa-v0.4.0", "aim-md-pwa-v0.5.0"]),
      delete: vi.fn(async () => true),
      match: vi.fn(async (req: Request | string) => {
        const url =
          typeof req === "string" ? `http://127.0.0.1:8765${req}` : req.url;
        return stored.get(url)?.res;
      }),
    };

    let fetchHandlerImpl: (req: Request) => Promise<Response> = async () =>
      new Response("ok", { status: 200 });

    const mockSelf = {
      skipWaiting: vi.fn(),
      clients: { claim: vi.fn() },
      addEventListener: (type: string, fn: (ev: unknown) => void) => {
        listeners[type] = fn;
      },
    };
    const runner = new Function(
      "URL",
      "Request",
      "Response",
      "Promise",
      "caches",
      "fetch",
      "self",
      swSource
    );
    runner(
      URL,
      Request,
      Response,
      Promise,
      mockCaches,
      (req: Request) => fetchHandlerImpl(req),
      mockSelf
    );

    const dispatchFetch = async (req: Request, mode?: string): Promise<Response | null> => {
      let responded: Promise<Response> | null = null;
      const wrappedReq = mode
        ? (new Proxy(req, {
            get(target, prop) {
              if (prop === "mode") return mode;
              const val = Reflect.get(target, prop);
              return typeof val === "function" ? val.bind(target) : val;
            },
          }) as Request)
        : req;
      listeners.fetch({
        request: wrappedReq,
        respondWith: (p: Promise<Response>) => {
          responded = p;
        },
      });
      return responded ? await responded : null;
    };

    // 1. /media/raw and Range requests bypass Service Worker completely
    const mediaRes = await dispatchFetch(
      new Request("http://127.0.0.1:8765/api/vaults/v1/media/raw?path=clip.m4a")
    );
    expect(mediaRes).toBeNull();

    const rangeRes = await dispatchFetch(
      new Request("http://127.0.0.1:8765/assets/chunk.bin", {
        headers: { Range: "bytes=0-511" },
      })
    );
    expect(rangeRes).toBeNull();

    // 2. HTTP 206 Partial Content and HTTP 500 Server Error are NEVER cached
    fetchHandlerImpl = async () => new Response("partial", { status: 206 });
    const res206 = await dispatchFetch(new Request("http://127.0.0.1:8765/api/vaults/v1/tree"));
    expect(res206?.status).toBe(206);
    expect(putSpy).not.toHaveBeenCalled();

    fetchHandlerImpl = async () => new Response('{"detail":"boom"}', { status: 500 });
    const res500 = await dispatchFetch(new Request("http://127.0.0.1:8765/api/vaults/v1/tree"));
    expect(res500?.status).toBe(500);
    expect(putSpy).not.toHaveBeenCalled();

    // 3. Clean HTTP 200 GET /notes IS cached, and DELETE /notes evicts that exact cached note
    const noteGetUrl = "http://127.0.0.1:8765/api/vaults/v1/notes?path=Secret.md";
    fetchHandlerImpl = async () => new Response('{"path":"Secret.md"}', { status: 200 });
    await dispatchFetch(new Request(noteGetUrl));
    expect(stored.has(noteGetUrl)).toBe(true);

    fetchHandlerImpl = async () => new Response('{"deleted":"Secret.md"}', { status: 200 });
    await dispatchFetch(
      new Request(
        "http://127.0.0.1:8765/api/vaults/v1/notes?path=Secret.md&expected_etag=abc",
        { method: "DELETE" }
      )
    );
    expect(stored.has(noteGetUrl)).toBe(false);

    // 4. HTML navigation uses network-first (returning fresh HTML instead of stale cache) and falls back offline
    await putSpy("/index.html", new Response("<html>cached-v0.5.0</html>", { status: 200 }));
    fetchHandlerImpl = async () => new Response("<html>fresh-from-network</html>", { status: 200 });
    const navOnline = await dispatchFetch(new Request("http://127.0.0.1:8765/"), "navigate");
    expect(await navOnline?.text()).toBe("<html>fresh-from-network</html>");

    fetchHandlerImpl = async () => {
      throw new TypeError("Offline");
    };
    const navOffline = await dispatchFetch(
      new Request("http://127.0.0.1:8765/deep-link"),
      "navigate"
    );
    expect(await navOffline?.text()).toBe("<html>cached-v0.5.0</html>");
  });

  it("(MD-026) MarkdownPreview renders MediaEmbedCard inside lists/callouts/tables and NoteTransclusionCard for ![[Note]]", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/media/inspect")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            kind: "image",
            path: "Attachments/diagram.png",
            filename: "diagram.png",
            mime_type: "image/png",
            size_bytes: 1024,
            stream_url: "/api/vaults/v1/media/raw?path=Attachments/diagram.png",
            sidecar: null,
          }),
        } as Response;
      }
      if (url.includes("/notes?path=SubNote.md")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: "SubNote.md",
            title: "SubNote",
            content: "---\ntags: [ref]\n---\nTranscluded architecture body paragraph.",
            etag: "a".repeat(64),
            mtime_ms: 1,
            size_bytes: 40,
            frontmatter: {},
            tags: ["ref"],
            headings: [],
            tasks: [],
          }),
        } as Response;
      }
      return { ok: true, status: 404, json: async () => ({}) } as Response;
    });

    const md = [
      "- Bullet with image: ![[diagram.png]]",
      "> [!NOTE] Field Evidence",
      "> Callout image: ![[diagram.png]]",
      "",
      "![[SubNote]]",
    ].join("\n");

    render(
      <MarkdownPreview
        content={md}
        vaultId="v1"
        notePath="Daily.md"
        onOpenWikilink={() => {}}
        onToggleTaskLine={() => {}}
      />
    );

    await waitFor(() => {
      expect(screen.getAllByTestId("mms-image-embed").length).toBe(2);
      expect(screen.getByTestId("note-embed-card")).toHaveTextContent(
        "Transcluded architecture body paragraph."
      );
    });
  });

  it("(MD-026) never creates bogus .png.md notes on missing media links and requires confirmation before deleting a note or unmounting a vault", async () => {
    const putPaths: string[] = [];
    const deleteNotePaths: string[] = [];
    const removedVaults: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();
      if (url.endsWith("/api/vaults") && method === "GET") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            active_vault_id: removedVaults.includes("v1") ? null : "v1",
            vaults: removedVaults.includes("v1")
              ? []
              : [
                  {
                    id: "v1",
                    name: "Vault One",
                    path: "/vaults/v1",
                    daily_folder: "Daily Notes",
                    templates_folder: "Templates",
                    read_only: false,
                  },
                ],
          }),
        } as Response;
      }
      if (url.endsWith("/api/vaults/v1") && method === "DELETE") {
        removedVaults.push("v1");
        return {
          ok: true,
          status: 200,
          json: async () => ({ removed: "v1", active_vault_id: null }),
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
      if (url.includes("/notes") && method === "GET") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: "Home.md",
            content: "# Home\n[[missing_photo.png]]\n",
            etag: "a".repeat(64),
            mtime_ms: 1,
            size_bytes: 28,
            title: "Home",
            frontmatter: {},
            tags: [],
            headings: [],
            tasks: [],
          }),
        } as Response;
      }
      if (url.includes("/notes") && method === "PUT") {
        const body = JSON.parse(String(init?.body || "{}"));
        putPaths.push(body.path);
        return { ok: true, status: 200, json: async () => ({}) } as Response;
      }
      if (url.includes("/notes") && method === "DELETE") {
        deleteNotePaths.push(url);
        return { ok: true, status: 200, json: async () => ({ deleted: "Home.md" }) } as Response;
      }
      if (url.includes("/tags")) return { ok: true, status: 200, json: async () => ({ tags: [] }) } as Response;
      if (url.includes("/tasks")) return { ok: true, status: 200, json: async () => ({ tasks: [] }) } as Response;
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
      if (url.includes("/graph")) return { ok: true, status: 200, json: async () => ({ nodes: [], edges: [] }) } as Response;
      if (url.includes("/backlinks")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ path: "Home.md", backlinks: [], outgoing: [], unlinked_mentions: [] }),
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
      expect(screen.getByText("Home.md")).toBeInTheDocument();
    });

    // Switch to READ mode and click [[missing_photo.png]] -> must NOT create missing_photo.png.md!
    fireEvent.click(screen.getByRole("button", { name: "READ" }));
    fireEvent.click(screen.getByRole("button", { name: "[[missing_photo.png]]" }));

    await waitFor(() => {
      expect(screen.getByTestId("ui-error-banner")).toHaveTextContent(
        "Attachment not found in vault: missing_photo.png"
      );
    });
    expect(putPaths).toEqual([]);

    // Clicking Trash opens confirmation dialog WITHOUT deleting yet
    fireEvent.click(screen.getByTitle("Delete Note"));
    expect(screen.getByTestId("confirm-delete-note-modal")).toBeInTheDocument();
    expect(deleteNotePaths.length).toBe(0);

    // Confirming deletes the note
    fireEvent.click(screen.getByTestId("confirm-delete-note-btn"));
    await waitFor(() => {
      expect(deleteNotePaths.length).toBe(1);
    });

    // Unmount Active Vault requires confirmation and calls DELETE /api/vaults/v1
    fireEvent.click(screen.getByTitle("Unmount Active Vault"));
    expect(screen.getByTestId("confirm-unmount-vault-modal")).toBeInTheDocument();
    expect(removedVaults).toEqual([]);

    fireEvent.click(screen.getByTestId("confirm-unmount-vault-btn"));
    await waitFor(() => {
      expect(removedVaults).toEqual(["v1"]);
    });
  });

  it("(MD-026) CodeMirrorEditor styles YAML frontmatter without Setext H2, respects CommonMark fences, and navigates wikilinks on single tap in read-only/touch mode", async () => {
    const sampleDoc = Text.of([
      "---",
      "title: Sovereign Note",
      "---",
      "````markdown",
      "```",
      "# Inside outer 4-backtick fence",
      "````",
      "Visit [[TargetNote]] today.",
    ]);
    const kinds = computeDocumentLineKinds(sampleDoc);
    expect(kinds[1]).toBe(1); // FrontmatterDelim
    expect(kinds[2]).toBe(2); // FrontmatterBody
    expect(kinds[3]).toBe(1); // FrontmatterDelim (NOT heading!)
    expect(kinds[4]).toBe(3); // CodeFenceDelim
    expect(kinds[5]).toBe(4); // CodeFenceBody (3 backticks does NOT close 4-backtick fence!)
    expect(kinds[6]).toBe(4); // CodeFenceBody
    expect(kinds[7]).toBe(3); // CodeFenceDelim
    expect(kinds[8]).toBe(0); // Normal

    const opened: string[] = [];
    render(
      <CodeMirrorEditor
        notePath="ReadOnlyNote.md"
        value={sampleDoc.toString()}
        readOnly={true}
        onChange={() => {}}
        onSaveShortcut={() => {}}
        onOpenWikilink={(t) => opened.push(t)}
      />
    );

    await waitFor(() => {
      const host = screen.getByTestId("codemirror-editor");
      expect(host.querySelector(".cm-aim-frontmatter-delim")).not.toBeNull();
      expect(host.querySelector(".cm-aim-frontmatter-line")).not.toBeNull();
      expect(host.querySelector("[data-wikilink='TargetNote']")).not.toBeNull();
    });

    const linkSpan = screen
      .getByTestId("codemirror-editor")
      .querySelector("[data-wikilink='TargetNote']") as HTMLElement;
    fireEvent.click(linkSpan);
    expect(opened).toEqual(["TargetNote"]);
  });

  it("(MD-026, MD-033, MD-034) repaints GraphView on theme change, clears SyncModal secrets on close, matches exact tags/daily dates, and isolates Matrix pulse dispatch", async () => {
    // 1. GraphView repaints canvas when themeKey switches
    const clearRectSpy = vi.fn();
    const fillStyles: string[] = [];
    const mockCtx = {
      setTransform: vi.fn(),
      clearRect: clearRectSpy,
      save: vi.fn(),
      restore: vi.fn(),
      translate: vi.fn(),
      scale: vi.fn(),
      beginPath: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      stroke: vi.fn(),
      arc: vi.fn(),
      fill: vi.fn(),
      fillText: vi.fn(),
      set fillStyle(v: string) {
        fillStyles.push(v);
      },
      get fillStyle() {
        return fillStyles[fillStyles.length - 1] || "";
      },
      strokeStyle: "",
      globalAlpha: 1,
      lineWidth: 1,
      font: "",
      textAlign: "center",
    };
    HTMLCanvasElement.prototype.getContext = vi.fn(
      () => mockCtx
    ) as unknown as typeof HTMLCanvasElement.prototype.getContext;

    const sampleGraph = {
      nodes: [{ id: "A.md", label: "A", path: "A.md", exists: true }],
      edges: [],
    };
    applyAimTheme("emerald");
    const { rerender } = render(
      <GraphView
        graph={sampleGraph}
        activeNotePath="A.md"
        localMode={false}
        themeKey="emerald"
        onToggleMode={() => {}}
        onSelectNode={() => {}}
      />
    );
    expect(clearRectSpy).toHaveBeenCalledTimes(1);

    applyAimTheme("cyber");
    rerender(
      <GraphView
        graph={sampleGraph}
        activeNotePath="A.md"
        localMode={false}
        themeKey="cyber"
        onToggleMode={() => {}}
        onSelectNode={() => {}}
      />
    );
    expect(clearRectSpy).toHaveBeenCalledTimes(2);

    // 2. SyncModal clears password/secret inputs when closed
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        device_id: "laptop",
        last_sync_iso: null,
        last_result: null,
        tracked_files: 0,
        target_config: {
          transport: "s3",
          endpoint: "https://example.r2.cloudflarestorage.com",
          peer_vault_id: "",
          bucket: "vault",
          prefix: "aim-md",
          region: "auto",
          git_remote: "origin",
          git_branch: "main",
          encrypt_aimenc1: true,
          device_id: "laptop",
        },
      }),
    } as Response);

    const { rerender: rerenderSync } = render(
      <MatrixScrambleProvider>
        <SyncModal
          open={true}
          vaultId="v1"
          offlineDrafts={[]}
          onClose={() => {}}
          onFlushOfflineQueue={async () => {}}
          onSyncCompleted={() => {}}
        />
      </MatrixScrambleProvider>
    );

    const passphraseInput = (await screen.findByPlaceholderText(
      /AIMENC1 Encryption Passphrase/i
    )) as HTMLInputElement;
    fireEvent.change(passphraseInput, { target: { value: "top-secret-passphrase" } });
    expect(passphraseInput.value).toBe("top-secret-passphrase");

    rerenderSync(
      <MatrixScrambleProvider>
        <SyncModal
          open={false}
          vaultId="v1"
          offlineDrafts={[]}
          onClose={() => {}}
          onFlushOfflineQueue={async () => {}}
          onSyncCompleted={() => {}}
        />
      </MatrixScrambleProvider>
    );
    rerenderSync(
      <MatrixScrambleProvider>
        <SyncModal
          open={true}
          vaultId="v1"
          offlineDrafts={[]}
          onClose={() => {}}
          onFlushOfflineQueue={async () => {}}
          onSyncCompleted={() => {}}
        />
      </MatrixScrambleProvider>
    );
    const reopenedPassphrase = (await screen.findByPlaceholderText(
      /AIMENC1 Encryption Passphrase/i
    )) as HTMLInputElement;
    expect(reopenedPassphrase.value).toBe("");

    // 3. TasksModal exact tag boundary (#ai never false-matches #aim-md)
    expect(taskMatchesTagFilter("Ship #aim-md release", "ai")).toBe(false);
    expect(taskMatchesTagFilter("Audit #ai pipeline", "ai")).toBe(true);
    expect(taskMatchesTagFilter("Audit #ai/agents pipeline", "ai")).toBe(true);

    render(
      <MatrixScrambleProvider>
        <TasksModal
          open={true}
          tasks={[
            { path: "A.md", line_number: 1, checked: false, status: " ", text: "Ship #aim-md", due_date: null },
            { path: "B.md", line_number: 2, checked: false, status: " ", text: "Train #ai model", due_date: null },
          ]}
          tags={[
            { tag: "ai", count: 1 },
            { tag: "aim-md", count: 1 },
          ]}
          readOnly={false}
          onClose={() => {}}
          onToggleTask={() => {}}
          onOpenNote={() => {}}
        />
      </MatrixScrambleProvider>
    );
    fireEvent.change(screen.getByLabelText("Filter by Tag"), { target: { value: "ai" } });
    expect(screen.getByTestId("global-tasks-list")).toHaveTextContent("Train #ai model");
    expect(screen.getByTestId("global-tasks-list")).not.toHaveTextContent("Ship #aim-md");

    // 4. CalendarWidget exact daily note path match (never matches Project-2026-12-28.md)
    const monthData = {
      year: 2026,
      month: 12,
      days_in_month: 31,
      first_weekday_sun0: 2,
      daily_folder: "Daily Notes",
      days: {},
    };
    const { container: calFake } = render(
      <MatrixScrambleProvider>
        <CalendarWidget
          year={2026}
          month={12}
          monthData={monthData}
          activeNotePath="Projects/Roadmap-2026-12-28.md"
          onChangeMonth={() => {}}
          onSelectDate={() => {}}
        />
      </MatrixScrambleProvider>
    );
    expect(calFake.querySelector(".aim-cal-day-selected")).toBeNull();

    const { container: calExact } = render(
      <MatrixScrambleProvider>
        <CalendarWidget
          year={2026}
          month={12}
          monthData={monthData}
          activeNotePath="Daily Notes/2026-12-28.md"
          onChangeMonth={() => {}}
          onSelectDate={() => {}}
        />
      </MatrixScrambleProvider>
    );
    expect(calExact.querySelector(".aim-cal-day-selected")).toHaveTextContent("28");

    // 5. useMatrixPulseDispatch consumers do NOT re-render when MatrixButton pulses globalTick
    let dispatchOnlyRenders = 0;
    const DispatchConsumer: React.FC = () => {
      useMatrixPulseDispatch();
      dispatchOnlyRenders += 1;
      return <div data-testid="dispatch-consumer" />;
    };

    render(
      <MatrixScrambleProvider>
        <DispatchConsumer />
        <MatrixButton label="PULSE TEST" onClick={() => {}} />
      </MatrixScrambleProvider>
    );
    expect(dispatchOnlyRenders).toBe(1);
    fireEvent.click(screen.getByRole("button", { name: "PULSE TEST" }));
    expect(dispatchOnlyRenders).toBe(1);
  });

  it("(MD-011) resolves Tauri injected daemon base URL + bearer token for REST/WS/media and renders captured stderr diagnostics when daemon startup fails", async () => {
    const win = window as unknown as Record<string, unknown>;
    win.__AIM_MD_DAEMON_URL__ = "http://127.0.0.1:18765/";
    win.__AIM_MD_TOKEN__ = "tauri-session-token-0123456789abcdef";
    win.__AIM_MD_DAEMON_STATUS__ = {
      healthy: false,
      port: 18765,
      base_url: "http://127.0.0.1:18765",
      mode: "failed",
      error: "Simulated sidecar boot crash",
      stderr: ["Traceback: ImportError in custom module"],
    };

    try {
      expect(getAimMdBaseUrl()).toBe("http://127.0.0.1:18765");
      expect(resolveAimMdApiUrl("/api/vaults")).toBe("http://127.0.0.1:18765/api/vaults");
      expect(buildVaultWsUrl("demo")).toBe(
        "ws://127.0.0.1:18765/ws/vaults/demo?token=tauri-session-token-0123456789abcdef"
      );
      expect(resolveAimMdMediaUrl("/api/vaults/demo/media/raw?path=clip.wav")).toBe(
        "http://127.0.0.1:18765/api/vaults/demo/media/raw?path=clip.wav&token=tauri-session-token-0123456789abcdef"
      );

      vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Connection refused"));

      render(
        <MatrixScrambleProvider>
          <App />
        </MatrixScrambleProvider>
      );

      await waitFor(() => {
        const diag = screen.getByTestId("tauri-daemon-diagnostic");
        expect(diag).toHaveTextContent("Simulated sidecar boot crash");
        expect(diag).toHaveTextContent("Traceback: ImportError in custom module");
      });
    } finally {
      delete win.__AIM_MD_DAEMON_URL__;
      delete win.__AIM_MD_TOKEN__;
      delete win.__AIM_MD_DAEMON_STATUS__;
    }
  });
});
