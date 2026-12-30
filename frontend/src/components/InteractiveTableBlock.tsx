import React, { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Calculator, Check, Edit3, Plus, Trash2, X } from "lucide-react";
import { MatrixButton } from "./MatrixControls";

export type GfmAlignment = "none" | "left" | "center" | "right";

const FORMULA_COMMENT_RE = /^\s*<!--\s*(=[^>-]+?)\s*-->\s*(.*?)\s*$/;
const CELL_REF_RE = /^([A-Za-z]{1,2})(\d{1,4})$/;
const NUMBER_CLEAN_RE = /^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/;

export function splitGfmRow(line: string): string[] {
  let stripped = line.trim();
  if (stripped.startsWith("|")) stripped = stripped.slice(1);
  if (stripped.endsWith("|") && !stripped.endsWith("\\|")) stripped = stripped.slice(0, -1);

  const cells: string[] = [];
  let buf = "";
  for (let i = 0; i < stripped.length; i++) {
    const ch = stripped[i];
    if (ch === "\\" && i + 1 < stripped.length && stripped[i + 1] === "|") {
      buf += "\\|";
      i++;
      continue;
    }
    if (ch === "|") {
      cells.push(buf.trim());
      buf = "";
      continue;
    }
    buf += ch;
  }
  cells.push(buf.trim());
  return cells;
}

export function parseGfmAlignments(sepLine: string): GfmAlignment[] {
  return splitGfmRow(sepLine).map((raw) => {
    const c = raw.trim();
    const starts = c.startsWith(":");
    const ends = c.endsWith(":");
    if (starts && ends) return "center";
    if (starts) return "left";
    if (ends) return "right";
    return "none";
  });
}

export function extractFormulaAndDisplay(rawCell: string): { formula: string | null; display: string } {
  const trimmed = (rawCell || "").trim();
  const m = FORMULA_COMMENT_RE.exec(trimmed);
  if (m) {
    return { formula: m[1].trim(), display: m[2].trim() };
  }
  if (trimmed.startsWith("=") && trimmed.length > 1) {
    return { formula: trimmed, display: trimmed };
  }
  return { formula: null, display: trimmed };
}

export function parseNumericValue(raw: string): number | null {
  const { display } = extractFormulaAndDisplay(raw);
  let cleaned = display.trim();
  if (!cleaned) return null;
  if (cleaned.startsWith("$")) cleaned = cleaned.slice(1).trim();
  if (cleaned.endsWith("%")) cleaned = cleaned.slice(0, -1).trim();
  cleaned = cleaned.replace(/,/g, "");
  if (NUMBER_CLEAN_RE.test(cleaned)) {
    const v = Number(cleaned);
    return Number.isFinite(v) ? v : null;
  }
  return null;
}

function colLettersToIndex(letters: string): number {
  let idx = 0;
  const up = letters.toUpperCase();
  for (let i = 0; i < up.length; i++) {
    idx = idx * 26 + (up.charCodeAt(i) - 64);
  }
  return idx - 1;
}

export function indexToColLetters(index: number): string {
  let n = index + 1;
  let out = "";
  while (n > 0) {
    const rem = (n - 1) % 26;
    out = String.fromCharCode(65 + rem) + out;
    n = Math.floor((n - 1) / 26);
  }
  return out;
}

function formatNumberResult(val: number): string {
  if (!Number.isFinite(val)) return "#ERR!";
  const rounded = Math.round(val * 1e6) / 1e6;
  if (Math.abs(rounded - Math.round(rounded)) < 1e-9) {
    return String(Math.round(rounded));
  }
  return rounded.toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
}

/**
 * Zero-`eval()` recursive-descent spreadsheet formula evaluator matching `table_engine.py`.
 */
export function evaluateGfmFormulas(rows: string[][]): string[][] {
  const memo = new Map<string, number>();
  const visiting = new Set<string>();

  const cellNumeric = (rIdx: number, cIdx: number): number | null => {
    if (rIdx < 0 || rIdx >= rows.length) return null;
    const row = rows[rIdx];
    if (cIdx < 0 || cIdx >= row.length) return null;
    const key = `${rIdx}:${cIdx}`;
    if (memo.has(key)) return memo.get(key)!;
    const raw = row[cIdx] ?? "";
    const { formula } = extractFormulaAndDisplay(raw);
    if (formula) {
      if (visiting.has(key)) throw new Error("#CYCLE!");
      visiting.add(key);
      try {
        const v = evalExprString(formula.slice(1).trim());
        memo.set(key, v);
        return v;
      } finally {
        visiting.delete(key);
      }
    }
    return parseNumericValue(raw);
  };

  const expandRange = (startRef: string, endRef: string): number[] => {
    const m1 = CELL_REF_RE.exec(startRef);
    const m2 = CELL_REF_RE.exec(endRef);
    if (!m1 || !m2) throw new Error("#REF!");
    const c1 = colLettersToIndex(m1[1]);
    const r1 = Number(m1[2]) - 1;
    const c2 = colLettersToIndex(m2[1]);
    const r2 = Number(m2[2]) - 1;
    const nums: number[] = [];
    for (let r = Math.min(r1, r2); r <= Math.max(r1, r2); r++) {
      for (let c = Math.min(c1, c2); c <= Math.max(c1, c2); c++) {
        const n = cellNumeric(r, c);
        if (n !== null) nums.push(n);
      }
    }
    return nums;
  };

  const evalExprString = (expr: string): number => {
    const tokRe = /\s*(?:(\d+(?:\.\d+)?|\.\d+)|([A-Za-z_][A-Za-z0-9_]*)|([+\-*/(),:]))\s*/gy;
    const tokens: string[] = [];
    let pos = 0;
    while (pos < expr.length) {
      tokRe.lastIndex = pos;
      const m = tokRe.exec(expr);
      if (!m) throw new Error("#ERR!");
      const tok = m[1] || m[2] || m[3];
      if (tok) tokens.push(tok);
      pos = tokRe.lastIndex;
    }
    if (tokens.length === 0) return 0;
    let idx = 0;
    const peek = () => (idx < tokens.length ? tokens[idx] : null);
    const consume = (exp?: string) => {
      if (idx >= tokens.length) throw new Error("#ERR!");
      const t = tokens[idx++];
      if (exp && t !== exp) throw new Error("#ERR!");
      return t;
    };

    const parseExpr = (): number => {
      let v = parseTerm();
      while (peek() === "+" || peek() === "-") {
        const op = consume();
        const rhs = parseTerm();
        v = op === "+" ? v + rhs : v - rhs;
      }
      return v;
    };

    const parseTerm = (): number => {
      let v = parseFactor();
      while (peek() === "*" || peek() === "/") {
        const op = consume();
        const rhs = parseFactor();
        if (op === "*") v *= rhs;
        else {
          if (Math.abs(rhs) < 1e-12) throw new Error("#DIV/0!");
          v /= rhs;
        }
      }
      return v;
    };

    const parseFactor = (): number => {
      const t = peek();
      if (t === "+") {
        consume();
        return parseFactor();
      }
      if (t === "-") {
        consume();
        return -parseFactor();
      }
      if (t === "(") {
        consume("(");
        const v = parseExpr();
        consume(")");
        return v;
      }
      if (!t) throw new Error("#ERR!");
      if (NUMBER_CLEAN_RE.test(t)) {
        consume();
        return Number(t);
      }
      const ident = consume();
      if (peek() === "(") {
        return parseFn(ident.toUpperCase());
      }
      const cm = CELL_REF_RE.exec(ident);
      if (!cm) throw new Error("#NAME?");
      const num = cellNumeric(Number(cm[2]) - 1, colLettersToIndex(cm[1]));
      return num ?? 0;
    };

    const parseFn = (fnName: string): number => {
      consume("(");
      const vals: number[] = [];
      if (peek() !== ")") {
        while (true) {
          if (
            idx + 2 < tokens.length &&
            tokens[idx + 1] === ":" &&
            CELL_REF_RE.test(tokens[idx]) &&
            CELL_REF_RE.test(tokens[idx + 2])
          ) {
            const s = consume();
            consume(":");
            const e = consume();
            vals.push(...expandRange(s, e));
          } else {
            vals.push(parseExpr());
          }
          if (peek() === ",") {
            consume(",");
            continue;
          }
          break;
        }
      }
      consume(")");
      if (fnName === "SUM") return vals.reduce((a, b) => a + b, 0);
      if (fnName === "AVG" || fnName === "AVERAGE")
        return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0;
      if (fnName === "MIN") return vals.length ? Math.min(...vals) : 0;
      if (fnName === "MAX") return vals.length ? Math.max(...vals) : 0;
      if (fnName === "COUNT") return vals.length;
      if (fnName === "ROUND") {
        if (!vals.length) return 0;
        const d = vals.length > 1 ? Math.round(vals[1]) : 0;
        const p = Math.pow(10, d);
        return Math.round(vals[0] * p) / p;
      }
      throw new Error("#NAME?");
    };

    const out = parseExpr();
    if (idx !== tokens.length) throw new Error("#ERR!");
    return out;
  };

  return rows.map((row, rIdx) =>
    row.map((cell, cIdx) => {
      const { formula } = extractFormulaAndDisplay(cell);
      if (!formula) return cell;
      try {
        const val = cellNumeric(rIdx, cIdx);
        return `<!-- ${formula} --> ${formatNumberResult(val ?? 0)}`;
      } catch (err) {
        const code = err instanceof Error && err.message.startsWith("#") ? err.message : "#ERR!";
        return `<!-- ${formula} --> ${code}`;
      }
    })
  );
}

function escapeCellPipes(cell: string): string {
  const clean = (cell || "").replace(/\r?\n/g, " ").trim();
  let out = "";
  for (let i = 0; i < clean.length; i++) {
    if (clean[i] === "\\" && i + 1 < clean.length && clean[i + 1] === "|") {
      out += "\\|";
      i++;
    } else if (clean[i] === "|") {
      out += "\\|";
    } else {
      out += clean[i];
    }
  }
  return out;
}

export function formatGfmTableMarkdown(
  headers: string[],
  alignments: GfmAlignment[],
  rows: string[][]
): string {
  const colCount = Math.max(
    headers.length,
    alignments.length,
    rows.reduce((m, r) => Math.max(m, r.length), 0),
    1
  );
  const escHeaders = Array.from({ length: colCount }, (_, c) =>
    escapeCellPipes(headers[c] ?? `Col ${c + 1}`)
  );
  const normAligns: GfmAlignment[] = Array.from(
    { length: colCount },
    (_, c) => alignments[c] ?? "none"
  );
  const escRows = rows.map((r) =>
    Array.from({ length: colCount }, (_, c) => escapeCellPipes(r[c] ?? ""))
  );

  const widths = escHeaders.map((h) => Math.max(3, h.length));
  for (const r of escRows) {
    for (let c = 0; c < colCount; c++) {
      widths[c] = Math.max(widths[c], r[c].length);
    }
  }

  const pad = (txt: string, w: number, a: GfmAlignment) => {
    if (a === "right") return txt.padStart(w, " ");
    if (a === "center") {
      const rem = w - txt.length;
      const left = Math.floor(rem / 2);
      return " ".repeat(left) + txt + " ".repeat(rem - left);
    }
    return txt.padEnd(w, " ");
  };

  const marker = (a: GfmAlignment, w: number) => {
    if (a === "left") return ":" + "-".repeat(w - 1);
    if (a === "right") return "-".repeat(w - 1) + ":";
    if (a === "center") return ":" + "-".repeat(Math.max(1, w - 2)) + ":";
    return "-".repeat(w);
  };

  const hLine =
    "| " + escHeaders.map((h, c) => pad(h, widths[c], normAligns[c])).join(" | ") + " |";
  const sLine = "| " + normAligns.map((a, c) => marker(a, widths[c])).join(" | ") + " |";
  const rLines = escRows.map(
    (r) => "| " + r.map((cell, c) => pad(cell, widths[c], normAligns[c])).join(" | ") + " |"
  );
  return [hLine, sLine, ...rLines].join("\n");
}

function sortRowsSmart(rows: string[][], colIdx: number, desc: boolean): string[][] {
  const nonBlank: Array<{ num: number | null; str: string; row: string[] }> = [];
  const blanks: string[][] = [];
  for (const r of rows) {
    const raw = r[colIdx] ?? "";
    const { display } = extractFormulaAndDisplay(raw);
    if (!display.trim()) {
      blanks.push([...r]);
      continue;
    }
    nonBlank.push({
      num: parseNumericValue(display),
      str: display.trim().toLowerCase(),
      row: [...r],
    });
  }
  nonBlank.sort((a, b) => {
    let cmp = 0;
    if (a.num !== null && b.num !== null) cmp = a.num - b.num;
    else if (a.num !== null) cmp = -1;
    else if (b.num !== null) cmp = 1;
    else cmp = a.str.localeCompare(b.str);
    return desc ? -cmp : cmp;
  });
  return [...nonBlank.map((x) => x.row), ...blanks];
}

export const InteractiveTableBlock: React.FC<{
  headers: string[];
  alignments: GfmAlignment[];
  rows: string[][];
  startLine: number;
  endLine: number;
  readOnly: boolean;
  renderCellInline: (displayValue: string) => React.ReactNode;
  onWriteMarkdownLines?: (startLine: number, endLine: number, newMarkdownBlock: string) => void;
}> = ({
  headers,
  alignments,
  rows,
  startLine,
  endLine,
  readOnly,
  renderCellInline,
  onWriteMarkdownLines,
}) => {
  const [sortState, setSortState] = useState<{ col: number; desc: boolean } | null>(null);
  const [editing, setEditing] = useState(false);

  const [editHeaders, setEditHeaders] = useState<string[]>([]);
  const [editAligns, setEditAligns] = useState<GfmAlignment[]>([]);
  const [editRows, setEditRows] = useState<string[][]>([]);

  const colCount = Math.max(
    headers.length,
    alignments.length,
    rows.reduce((m, r) => Math.max(m, r.length), 0),
    1
  );

  const normalizedRows = useMemo(() => {
    const padded = rows.map((r) => Array.from({ length: colCount }, (_, c) => r[c] ?? ""));
    return evaluateGfmFormulas(padded);
  }, [rows, colCount]);

  const displayedRows = useMemo(() => {
    if (!sortState) return normalizedRows;
    return sortRowsSmart(normalizedRows, sortState.col, sortState.desc);
  }, [normalizedRows, sortState]);

  const hasAnyFormula = useMemo(
    () =>
      normalizedRows.some((r) =>
        r.some((cell) => extractFormulaAndDisplay(cell).formula !== null)
      ),
    [normalizedRows]
  );

  const openEditor = () => {
    setEditHeaders(Array.from({ length: colCount }, (_, c) => headers[c] ?? `Col ${c + 1}`));
    setEditAligns(Array.from({ length: colCount }, (_, c) => alignments[c] ?? "none"));
    setEditRows(
      normalizedRows.map((r) =>
        r.map((cell) => {
          const { formula, display } = extractFormulaAndDisplay(cell);
          return formula || display;
        })
      )
    );
    setEditing(true);
  };

  const commitGridEdits = () => {
    if (!onWriteMarkdownLines || readOnly) {
      setEditing(false);
      return;
    }
    const evaluated = evaluateGfmFormulas(editRows);
    const md = formatGfmTableMarkdown(editHeaders, editAligns, evaluated);
    onWriteMarkdownLines(startLine, endLine, md);
    setEditing(false);
    setSortState(null);
  };

  const commitSortedView = () => {
    if (!onWriteMarkdownLines || readOnly || !sortState) return;
    const evaluated = evaluateGfmFormulas(displayedRows);
    const md = formatGfmTableMarkdown(headers, alignments, evaluated);
    onWriteMarkdownLines(startLine, endLine, md);
    setSortState(null);
  };

  const cycleAlign = (cIdx: number) => {
    const order: GfmAlignment[] = ["none", "left", "center", "right"];
    setEditAligns((prev) =>
      prev.map((a, idx) => (idx === cIdx ? order[(order.indexOf(a) + 1) % order.length] : a))
    );
  };

  if (editing && !readOnly) {
    return (
      <div className="aim-table-wrap" data-testid="gfm-table-grid-editor">
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 6,
            padding: "6px 10px",
            background: "var(--aim-console)",
            border: "1px solid var(--aim-border)",
            borderBottom: "none",
            borderRadius: "8px 8px 0 0",
            fontSize: 11,
          }}
        >
          <span style={{ fontFamily: "var(--aim-font-mono)" }}>
            📊 GFM VISUAL TABLE & FORMULA EDITOR (use <code>=SUM(B1:B3)</code>, <code>=AVG(...)</code>,{" "}
            <code>=B1*C1</code>)
          </span>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <MatrixButton
              label="+ ROW"
              variant="outline"
              icon={<Plus size={11} />}
              onClick={() =>
                setEditRows((prev) => [...prev, Array.from({ length: editHeaders.length }, () => "")])
              }
            />
            <MatrixButton
              label="+ COL"
              variant="outline"
              icon={<Plus size={11} />}
              onClick={() => {
                setEditHeaders((prev) => [...prev, `Col ${prev.length + 1}`]);
                setEditAligns((prev) => [...prev, "none"]);
                setEditRows((prev) => prev.map((r) => [...r, ""]));
              }}
            />
            <MatrixButton
              label="CALC & SAVE TO .MD"
              variant="primary"
              icon={<Check size={11} />}
              onClick={commitGridEdits}
            />
            <MatrixButton
              label="CANCEL"
              variant="ghost"
              icon={<X size={11} />}
              onClick={() => setEditing(false)}
            />
          </div>
        </div>

        <table className="aim-preview-table">
          <thead>
            <tr>
              <th style={{ width: 34, textAlign: "center", opacity: 0.6 }}>#</th>
              {editHeaders.map((h, cIdx) => (
                <th key={cIdx}>
                  <div style={{ display: "flex", alignItems: "center", gap: 4, marginBottom: 4 }}>
                    <span
                      style={{
                        fontFamily: "var(--aim-font-mono)",
                        fontSize: 10,
                        opacity: 0.7,
                      }}
                    >
                      {indexToColLetters(cIdx)}
                    </span>
                    <button
                      type="button"
                      className="aim-tag-pill"
                      title="Cycle column alignment"
                      onClick={() => cycleAlign(cIdx)}
                    >
                      {editAligns[cIdx] === "left"
                        ? ":--"
                        : editAligns[cIdx] === "center"
                        ? ":-:"
                        : editAligns[cIdx] === "right"
                        ? "--:"
                        : "---"}
                    </button>
                    {editHeaders.length > 1 && (
                      <button
                        type="button"
                        className="aim-icon-btn"
                        title={`Delete Column ${indexToColLetters(cIdx)}`}
                        onClick={() => {
                          setEditHeaders((prev) => prev.filter((_, i) => i !== cIdx));
                          setEditAligns((prev) => prev.filter((_, i) => i !== cIdx));
                          setEditRows((prev) => prev.map((r) => r.filter((_, i) => i !== cIdx)));
                        }}
                      >
                        <Trash2 size={11} />
                      </button>
                    )}
                  </div>
                  <input
                    type="text"
                    className="aim-input-field"
                    aria-label={`Header ${indexToColLetters(cIdx)}`}
                    value={h}
                    onChange={(e) => {
                      const val = e.target.value;
                      setEditHeaders((prev) => prev.map((x, i) => (i === cIdx ? val : x)));
                    }}
                  />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {editRows.map((r, rIdx) => (
              <tr key={rIdx}>
                <td style={{ textAlign: "center", fontFamily: "var(--aim-font-mono)", fontSize: 11 }}>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 3 }}>
                    <span>{rIdx + 1}</span>
                    {editRows.length > 1 && (
                      <button
                        type="button"
                        className="aim-icon-btn"
                        title={`Delete Row ${rIdx + 1}`}
                        onClick={() => setEditRows((prev) => prev.filter((_, i) => i !== rIdx))}
                      >
                        <Trash2 size={10} />
                      </button>
                    )}
                  </div>
                </td>
                {editHeaders.map((_, cIdx) => (
                  <td key={cIdx}>
                    <input
                      type="text"
                      className="aim-input-field"
                      aria-label={`Cell ${indexToColLetters(cIdx)}${rIdx + 1}`}
                      value={r[cIdx] ?? ""}
                      placeholder={`${indexToColLetters(cIdx)}${rIdx + 1}`}
                      onChange={(e) => {
                        const val = e.target.value;
                        setEditRows((prev) =>
                          prev.map((row, ri) =>
                            ri === rIdx
                              ? row.map((cell, ci) => (ci === cIdx ? val : cell))
                              : row
                          )
                        );
                      }}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="aim-table-wrap">
      {!readOnly && onWriteMarkdownLines && (
        <div
          style={{
            display: "flex",
            justifyContent: "flex-end",
            alignItems: "center",
            gap: 6,
            marginBottom: 4,
          }}
        >
          {sortState && (
            <button
              type="button"
              className="aim-tag-pill active"
              onClick={commitSortedView}
              title="Write sorted row order to Markdown file"
            >
              SAVE SORT TO .MD
            </button>
          )}
          {hasAnyFormula && (
            <button
              type="button"
              className="aim-tag-pill"
              title="Recalculate spreadsheet formulas & align Markdown pipes"
              onClick={() => {
                const md = formatGfmTableMarkdown(headers, alignments, normalizedRows);
                onWriteMarkdownLines(startLine, endLine, md);
              }}
            >
              <Calculator size={11} style={{ marginRight: 3, verticalAlign: "middle" }} />
              RECALC fx
            </button>
          )}
          <button
            type="button"
            className="aim-tag-pill"
            onClick={openEditor}
            data-testid="edit-gfm-table-btn"
          >
            <Edit3 size={11} style={{ marginRight: 3, verticalAlign: "middle" }} />
            EDIT TABLE
          </button>
        </div>
      )}

      <table className="aim-preview-table">
        <thead>
          <tr>
            {Array.from({ length: colCount }, (_, hIdx) => {
              const align = alignments[hIdx] ?? "none";
              const isSorted = sortState?.col === hIdx;
              return (
                <th
                  key={hIdx}
                  onClick={() =>
                    setSortState((prev) =>
                      prev && prev.col === hIdx ? { col: hIdx, desc: !prev.desc } : { col: hIdx, desc: false }
                    )
                  }
                  title="Click to sort column"
                  style={{
                    cursor: "pointer",
                    userSelect: "none",
                    textAlign: align === "none" ? "left" : align,
                  }}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                    <span>{renderCellInline((headers[hIdx] ?? "").replace(/\\\|/g, "|"))}</span>
                    {isSorted &&
                      (sortState?.desc ? <ArrowDown size={11} /> : <ArrowUp size={11} />)}
                  </span>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {displayedRows.map((r, rIdx) => (
            <tr key={rIdx}>
              {Array.from({ length: colCount }, (_, cIdx) => {
                const align = alignments[cIdx] ?? "none";
                const rawCell = r[cIdx] ?? "";
                const { formula, display } = extractFormulaAndDisplay(rawCell);
                return (
                  <td
                    key={cIdx}
                    title={formula ? `Formula: ${formula}` : undefined}
                    style={{ textAlign: align === "none" ? "left" : align }}
                  >
                    {renderCellInline(display.replace(/\\\|/g, "|"))}
                    {formula && (
                      <span
                        style={{
                          marginLeft: 5,
                          fontSize: 9.5,
                          opacity: 0.55,
                          fontFamily: "var(--aim-font-mono)",
                        }}
                      >
                        fx
                      </span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
