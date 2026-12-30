import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { EditorView } from "@codemirror/view";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import {
  clearAllOfflineDraftsForTest,
  enqueueOfflineDraft,
  listOfflineDrafts,
} from "../sync/offlineQueue";
import { MatrixScrambleProvider } from "../theme/scramble";

function setCodeMirrorText(newText: string): void {
  const host = screen.getByTestId("codemirror-editor");
  const cmContent = host.querySelector(".cm-content") as HTMLElement | null;
  const view = (cmContent ? EditorView.findFromDOM(cmContent) : null) ?? EditorView.findFromDOM(host);
  if (!view) {
    throw new Error("Unable to locate live CodeMirror EditorView in DOM");
  }
  view.dispatch({
    changes: { from: 0, to: view.state.doc.length, insert: newText },
  });
}

function makeNoteResponse(path: string, content: string, etagSeed: string) {
  return {
    path,
    content,
    etag: etagSeed.repeat(64).slice(0, 64),
    mtime_ms: 1700000000000,
    size_bytes: content.length,
    title: path.replace(/\.md$/i, ""),
    frontmatter: {},
    tags: [],
    headings: [],
    tasks: [],
  };
}

describe("Issue #9 Regression Suite: Editor Dirty-Flush, Cross-Note Isolation, Continuous Offline Queue & HTTP Error Separation", () => {
  beforeEach(async () => {
    localStorage.clear();
    await clearAllOfflineDraftsForTest();
    HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  });

  it("(a) & (b) flushes Note A dirty draft on rapid (<100ms) switch to Note B and never overwrites Note A with Note B on delayed PUT", async () => {
    const disk: Record<string, { content: string; etag: string }> = {
      "NoteA.md": { content: "# Note A Original\n", etag: "1".repeat(64) },
      "NoteB.md": { content: "# Note B Distinct Content\n", etag: "2".repeat(64) },
    };
    const putLog: Array<{ path: string; content: string; expected_etag: string | null }> = [];
    let resolveDelayedPutA: ((res: Response) => void) | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();

      if (url.endsWith("/api/vaults")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            active_vault_id: "v1",
            vaults: [{ id: "v1", name: "Vault 1", path: "/v1", daily_folder: "Daily Notes", templates_folder: "Templates", read_only: false }],
          }),
        } as Response);
      }
      if (url.includes("/tree")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            tree: [
              { name: "NoteA.md", path: "NoteA.md", type: "file" },
              { name: "NoteB.md", path: "NoteB.md", type: "file" },
            ],
            files: ["NoteA.md", "NoteB.md"],
          }),
        } as Response);
      }
      if (url.includes("/notes") && method === "GET") {
        const p = decodeURIComponent(url.split("path=")[1].split("&")[0]);
        const entry = disk[p];
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => makeNoteResponse(p, entry.content, entry.etag[0]),
        } as Response);
      }
      if (url.includes("/notes") && method === "PUT") {
        const body = JSON.parse(String(init?.body || "{}"));
        putLog.push({ path: body.path, content: body.content, expected_etag: body.expected_etag ?? null });
        if (body.path === "NoteA.md" && !resolveDelayedPutA) {
          return new Promise<Response>((resolve) => {
            resolveDelayedPutA = resolve;
          });
        }
        disk[body.path] = { content: body.content, etag: "9".repeat(64) };
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => makeNoteResponse(body.path, body.content, "9"),
        } as Response);
      }
      if (url.includes("/tags")) return Promise.resolve({ ok: true, status: 200, json: async () => ({ tags: [] }) } as Response);
      if (url.includes("/tasks")) return Promise.resolve({ ok: true, status: 200, json: async () => ({ tasks: [] }) } as Response);
      if (url.includes("/calendar")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ year: 2026, month: 12, days_in_month: 31, first_weekday_sun0: 2, daily_folder: "Daily Notes", days: {} }),
        } as Response);
      }
      if (url.includes("/graph")) return Promise.resolve({ ok: true, status: 200, json: async () => ({ nodes: [], edges: [] }) } as Response);
      if (url.includes("/backlinks")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ path: "NoteA.md", backlinks: [], outgoing: [], unlinked_mentions: [] }),
        } as Response);
      }
      return Promise.resolve({ ok: true, status: 200, json: async () => ({}) } as Response);
    });

    render(
      <MatrixScrambleProvider>
        <App />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      const cm = screen.getByTestId("codemirror-editor").querySelector(".cm-content") as HTMLElement | null;
      expect(cm).not.toBeNull();
      expect(EditorView.findFromDOM(cm!)).not.toBeNull();
      expect(screen.getByText("NoteA.md")).toBeInTheDocument();
    });

    // Type into Note A and IMMEDIATELY (<100ms, before 550ms debounce) click Note B in the file tree!
    act(() => {
      setCodeMirrorText("# Note A Dirty Before Fast Switch\n");
    });
    fireEvent.click(screen.getByRole("button", { name: /^NoteB$/i }));

    // Note A's PUT was immediately triggered by openNote's dirty flush
    await waitFor(() => {
      expect(putLog.length).toBe(1);
      expect(putLog[0]).toEqual({
        path: "NoteA.md",
        content: "# Note A Dirty Before Fast Switch\n",
        expected_etag: "1".repeat(64),
      });
    });

    // Now resolve the delayed PUT for Note A -> Note B opens cleanly and NEVER cross-contaminates Note A!
    act(() => {
      disk["NoteA.md"] = { content: "# Note A Dirty Before Fast Switch\n", etag: "3".repeat(64) };
      resolveDelayedPutA?.({
        ok: true,
        status: 200,
        json: async () => makeNoteResponse("NoteA.md", "# Note A Dirty Before Fast Switch\n", "3"),
      } as Response);
    });

    await waitFor(() => {
      expect(screen.getByText("NoteB.md")).toBeInTheDocument();
    });

    // Wait past the 550ms debounce window to prove zero spurious cross-note PUTs occur!
    await new Promise((r) => setTimeout(r, 650));
    expect(putLog.length).toBe(1);
    expect(disk["NoteA.md"].content).toBe("# Note A Dirty Before Fast Switch\n");
  });

  it("(c) preserves original baseEtag/baseContent across multi-paragraph offline edits and replays full text on reconnect", async () => {
    // Direct unit check on enqueueOfflineDraft ancestor preservation
    await enqueueOfflineDraft({
      vaultId: "v1",
      path: "Offline.md",
      draftContent: "Paragraph 1\n",
      baseEtag: "a".repeat(64),
      baseContent: "# Ancestor Base\n",
    });
    await enqueueOfflineDraft({
      vaultId: "v1",
      path: "Offline.md",
      draftContent: "Paragraph 1\n\nParagraph 2 while still offline\n",
      baseEtag: "stale-etag-should-not-overwrite",
      baseContent: "stale-base-should-not-overwrite",
    });
    const queuedDirect = await listOfflineDrafts("v1");
    expect(queuedDirect.length).toBe(1);
    expect(queuedDirect[0].baseEtag).toBe("a".repeat(64));
    expect(queuedDirect[0].baseContent).toBe("# Ancestor Base\n");
    expect(queuedDirect[0].draftContent).toBe("Paragraph 1\n\nParagraph 2 while still offline\n");
    await clearAllOfflineDraftsForTest();

    // End-to-end App offline typing + reconnect replay
    let networkOnline = true;
    const mergePayloads: Array<Record<string, unknown>> = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();
      if (url.endsWith("/api/vaults")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            active_vault_id: "v1",
            vaults: [{ id: "v1", name: "Vault 1", path: "/v1", daily_folder: "Daily Notes", templates_folder: "Templates", read_only: false }],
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
      if (url.includes("/notes") && method === "GET") {
        const content =
          mergePayloads.length > 0
            ? String(mergePayloads[mergePayloads.length - 1].draft_content)
            : "# Seed\n";
        return {
          ok: true,
          status: 200,
          json: async () => makeNoteResponse("Home.md", content, mergePayloads.length > 0 ? "b" : "a"),
        } as Response;
      }
      if (url.includes("/notes") && method === "PUT") {
        if (!networkOnline) {
          throw new TypeError("Failed to fetch");
        }
        const b = JSON.parse(String(init?.body || "{}"));
        return {
          ok: true,
          status: 200,
          json: async () => makeNoteResponse("Home.md", b.content, "b"),
        } as Response;
      }
      if (url.includes("/sync/merge-draft") && method === "POST") {
        const b = JSON.parse(String(init?.body || "{}"));
        mergePayloads.push(b);
        return {
          ok: true,
          status: 200,
          json: async () => ({
            status: "fast_forward",
            note: makeNoteResponse("Home.md", b.draft_content, "b"),
            conflict_path: null,
          }),
        } as Response;
      }
      if (url.includes("/tags")) return { ok: true, status: 200, json: async () => ({ tags: [] }) } as Response;
      if (url.includes("/tasks")) return { ok: true, status: 200, json: async () => ({ tasks: [] }) } as Response;
      if (url.includes("/calendar")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ year: 2026, month: 12, days_in_month: 31, first_weekday_sun0: 2, daily_folder: "Daily Notes", days: {} }),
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
      const cm = screen.getByTestId("codemirror-editor").querySelector(".cm-content") as HTMLElement | null;
      expect(cm).not.toBeNull();
      expect(EditorView.findFromDOM(cm!)).not.toBeNull();
    });

    // Drop network and type Paragraph 1 -> enters OFFLINE QUEUED
    networkOnline = false;
    act(() => {
      setCodeMirrorText("# Seed\nParagraph 1 offline\n");
    });

    await waitFor(
      () => {
        expect(screen.getByText(/OFFLINE QUEUED/i)).toBeInTheDocument();
      },
      { timeout: 2000 }
    );

    // Continue typing Paragraph 2 while ALREADY in offline mode!
    act(() => {
      setCodeMirrorText("# Seed\nParagraph 1 offline\n\nParagraph 2 also offline\n");
    });

    await waitFor(
      async () => {
        const drafts = await listOfflineDrafts("v1");
        expect(drafts[0]?.draftContent).toContain("Paragraph 2 also offline");
        expect(drafts[0]?.baseEtag).toBe("a".repeat(64));
        expect(drafts[0]?.baseContent).toBe("# Seed\n");
      },
      { timeout: 2000 }
    );

    // Reconnect and fire `online` event -> replays full 2-paragraph draft with original baseEtag/baseContent!
    networkOnline = true;
    act(() => {
      window.dispatchEvent(new Event("online"));
    });

    await waitFor(() => {
      expect(mergePayloads.length).toBe(1);
      expect(mergePayloads[0].draft_content).toBe("# Seed\nParagraph 1 offline\n\nParagraph 2 also offline\n");
      expect(mergePayloads[0].base_etag).toBe("a".repeat(64));
      expect(mergePayloads[0].base_content).toBe("# Seed\n");
    });
  });

  it("(d) & (e) never double-PUTs during a slow (>700ms) save and surfaces HTTP 500 as SAVE ERROR without poisoning offlineQueue", async () => {
    let putCalls = 0;
    let return500 = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();
      if (url.endsWith("/api/vaults")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            active_vault_id: "v1",
            vaults: [{ id: "v1", name: "Vault 1", path: "/v1", daily_folder: "Daily Notes", templates_folder: "Templates", read_only: false }],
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
      if (url.includes("/notes") && method === "GET") {
        return {
          ok: true,
          status: 200,
          json: async () => makeNoteResponse("Home.md", "# Initial\n", "a"),
        } as Response;
      }
      if (url.includes("/notes") && method === "PUT") {
        putCalls += 1;
        if (return500) {
          return {
            ok: false,
            status: 500,
            json: async () => ({ detail: "Simulated disk I/O error" }),
          } as Response;
        }
        // Slow 750ms save (> 550ms debounce)
        await new Promise((r) => setTimeout(r, 750));
        const b = JSON.parse(String(init?.body || "{}"));
        return {
          ok: true,
          status: 200,
          json: async () => makeNoteResponse("Home.md", b.content, "c"),
        } as Response;
      }
      if (url.includes("/tags")) return { ok: true, status: 200, json: async () => ({ tags: [] }) } as Response;
      if (url.includes("/tasks")) return { ok: true, status: 200, json: async () => ({ tasks: [] }) } as Response;
      if (url.includes("/calendar")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ year: 2026, month: 12, days_in_month: 31, first_weekday_sun0: 2, daily_folder: "Daily Notes", days: {} }),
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
      const cm = screen.getByTestId("codemirror-editor").querySelector(".cm-content") as HTMLElement | null;
      expect(cm).not.toBeNull();
      expect(EditorView.findFromDOM(cm!)).not.toBeNull();
    });

    // (d) Trigger slow 750ms PUT -> must execute EXACTLY 1 PUT (zero self-inflicted duplicate 409!)
    act(() => {
      setCodeMirrorText("# Slow Save Content\n");
    });

    await waitFor(
      () => {
        expect(screen.getByText(/SAVED · cccccccc/i)).toBeInTheDocument();
      },
      { timeout: 3000 }
    );
    expect(putCalls).toBe(1);

    // (e) Trigger HTTP 500 -> surfaces SAVE ERROR banner and leaves offlineQueue empty!
    return500 = true;
    act(() => {
      setCodeMirrorText("# Trigger Server 500\n");
    });

    await waitFor(
      () => {
        expect(screen.getByTestId("save-error-banner")).toHaveTextContent("Simulated disk I/O error");
      },
      { timeout: 2000 }
    );
    expect((await listOfflineDrafts("v1")).length).toBe(0);
  });
});
