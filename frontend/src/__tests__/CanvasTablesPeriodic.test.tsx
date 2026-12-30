import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CalendarWidget } from "../components/CalendarWidget";
import { CanvasBoard } from "../components/CanvasBoard";
import {
  evaluateGfmFormulas,
  formatGfmTableMarkdown,
  InteractiveTableBlock,
} from "../components/InteractiveTableBlock";
import { MatrixScrambleProvider } from "../theme/scramble";

describe("Issue #17: Native JSON Canvas 1.0, Visual GFM Table Tools/Formulas & Weekly/Monthly Periodic Rollups", () => {
  it("evaluates GFM spreadsheet formulas without eval() and saves visual grid edits back to Markdown", () => {
    const evaluated = evaluateGfmFormulas([
      ["Workstation", "2", "1200", "=B1*C1"],
      ["NVMe", "3", "150", "=B2*C2"],
      ["Total", "=SUM(B1:B2)", "=AVG(C1:C2)", "=SUM(D1:D2)"],
    ]);
    expect(evaluated[0][3]).toBe("<!-- =B1*C1 --> 2400");
    expect(evaluated[1][3]).toBe("<!-- =B2*C2 --> 450");
    expect(evaluated[2][1]).toBe("<!-- =SUM(B1:B2) --> 5");
    expect(evaluated[2][2]).toBe("<!-- =AVG(C1:C2) --> 675");
    expect(evaluated[2][3]).toBe("<!-- =SUM(D1:D2) --> 2850");

    const formatted = formatGfmTableMarkdown(
      ["Item", "Qty", "Price", "Total"],
      ["left", "center", "right", "right"],
      evaluated
    );
    expect(formatted).toContain("| Item");
    expect(formatted).toContain(":---");

    const onWrite = vi.fn();
    render(
      <MatrixScrambleProvider>
        <InteractiveTableBlock
          headers={["Item", "Qty", "Total"]}
          alignments={["left", "center", "right"]}
          rows={[
            ["NodeA", "2", "=B1*10"],
            ["NodeB", "5", "=B2*10"],
          ]}
          startLine={4}
          endLine={7}
          readOnly={false}
          renderCellInline={(txt) => txt}
          onWriteMarkdownLines={onWrite}
        />
      </MatrixScrambleProvider>
    );

    // Formula display hides raw HTML comments and renders computed 20 & 50
    expect(screen.getByText("20")).toBeInTheDocument();
    expect(screen.getByText("50")).toBeInTheDocument();

    // Open Visual Table Editor, update Cell B1 from 2 -> 4, and save back to Markdown
    fireEvent.click(screen.getByTestId("edit-gfm-table-btn"));
    expect(screen.getByTestId("gfm-table-grid-editor")).toBeInTheDocument();
    const cellB1 = screen.getByLabelText("Cell B1") as HTMLInputElement;
    fireEvent.change(cellB1, { target: { value: "4" } });
    fireEvent.click(screen.getByText("CALC & SAVE TO .MD"));

    expect(onWrite).toHaveBeenCalledTimes(1);
    const [sLine, eLine, mdOut] = onWrite.mock.calls[0];
    expect(sLine).toBe(4);
    expect(eLine).toBe(7);
    expect(mdOut).toContain("<!-- =B1*10 --> 40");
  });

  it("renders JSON Canvas 1.0 board, adds text cards, and opens embedded vault notes", async () => {
    const putCalls: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();
      if (url.includes("/canvas?") && method === "GET") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: "Boards/SystemMap.canvas",
            name: "SystemMap",
            etag: "a".repeat(64),
            mtime_ms: 1700000000000,
            size_bytes: 256,
            nodes: [
              {
                id: "n_file",
                type: "file",
                x: 40,
                y: 40,
                width: 260,
                height: 150,
                file: "Architecture.md",
                color: "1",
              },
            ],
            edges: [],
            file_previews: {
              "Architecture.md": {
                exists: true,
                kind: "note",
                title: "Sovereign Architecture",
                excerpt: "Plain .md + .canvas truth.",
              },
            },
          }),
        } as Response;
      }
      if (url.endsWith("/canvas") && method === "PUT") {
        const body = JSON.parse(String(init?.body || "{}"));
        putCalls.push(body);
        return {
          ok: true,
          status: 200,
          json: async () => ({
            path: body.path,
            name: "SystemMap",
            etag: "b".repeat(64),
            mtime_ms: 1700000001000,
            size_bytes: 512,
            nodes: body.nodes,
            edges: body.edges,
            file_previews: {},
          }),
        } as Response;
      }
      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });

    const onOpenNote = vi.fn();
    render(
      <MatrixScrambleProvider>
        <CanvasBoard
          vaultId="demo"
          canvasPath="Boards/SystemMap.canvas"
          allNoteFiles={["Architecture.md"]}
          readOnly={false}
          onOpenNote={onOpenNote}
          onDeleteCanvas={() => {}}
        />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Sovereign Architecture")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("OPEN"));
    expect(onOpenNote).toHaveBeenCalledWith("Architecture.md");

    // Add a text card and verify debounced PUT persists 2 nodes
    fireEvent.click(screen.getByText("+ TEXT"));
    await waitFor(
      () => {
        expect(putCalls.length).toBeGreaterThanOrEqual(1);
      },
      { timeout: 1500 }
    );
    const latestPut = putCalls[putCalls.length - 1] as { nodes: unknown[] };
    expect(latestPut.nodes.length).toBe(2);
  });

  it("triggers Weekly (YYYY-Www) and Monthly (YYYY-MM) periodic rollups from CalendarWidget", () => {
    const onWeekly = vi.fn();
    const onMonthly = vi.fn();
    render(
      <MatrixScrambleProvider>
        <CalendarWidget
          year={2026}
          month={12}
          monthData={{
            year: 2026,
            month: 12,
            days_in_month: 31,
            first_weekday_sun0: 2,
            daily_folder: "Daily Notes",
            days: {},
            weeks: [
              {
                period: "2026-W53",
                week_num: 53,
                start_date: "2026-12-28",
                end_date: "2027-01-03",
                path: "Daily Notes/Weekly/2026-W53.md",
                exists: true,
              },
            ],
            monthly_note: {
              period: "2026-12",
              path: "Daily Notes/Monthly/2026-12.md",
              exists: true,
            },
          }}
          activeNotePath={null}
          onChangeMonth={() => {}}
          onSelectDate={() => {}}
          onSelectWeekly={onWeekly}
          onSelectMonthly={onMonthly}
        />
      </MatrixScrambleProvider>
    );

    fireEvent.click(screen.getByTestId("cal-month-rollup-btn"));
    expect(onMonthly).toHaveBeenCalledWith("2026-12");

    fireEvent.click(screen.getByTestId("cal-week-btn-2026-W53"));
    expect(onWeekly).toHaveBeenCalledWith("2026-W53");
  });
});
