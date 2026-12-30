"""Native Zero-`eval()` GitHub-Flavored Markdown (GFM) Table Formatter, Sorter & Formula Engine.

Replaces unsandboxed JS plugins like `Advanced Tables` with 100% plain-Markdown GFM tables:
- Escaped-pipe-safe (`\\|`) & CommonMark fence-aware table parsing
- Clean column pipe alignment & `:---` / `:---:` / `---:` alignment control
- Smart numeric / currency / percentage / ISO-date / text column sorting
- Zero-`eval()` recursive-descent spreadsheet formula evaluator (`=SUM`, `=AVG`, `=MIN`,
  `=MAX`, `=COUNT`, `=ROUND`, and `+ - * /` cell arithmetic like `=B1*C1`) persisted
  cleanly in standard Markdown as `<!-- =SUM(B1:B3) --> 125.5`
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any, Literal

from aim_md.markdown_index import MarkdownIndex, compute_fenced_line_numbers
from aim_md.vault_fs import NoteDocument, VaultFS


TableAlignment = Literal["none", "left", "center", "right"]

SEPARATOR_CELL_RE = re.compile(r"^:?-{1,}:?$")
FORMULA_COMMENT_RE = re.compile(r"^\s*<!--\s*(=[^>-]+?)\s*-->\s*(.*?)\s*$")
CELL_REF_RE = re.compile(r"^([A-Za-z]{1,2})(\d{1,4})$")
NUMBER_CLEAN_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$")


def split_gfm_row(line: str) -> list[str]:
    """Splits a GFM table row on unescaped `|` pipes while preserving `\\|` inside cells."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]

    cells: list[str] = []
    buf: list[str] = []
    i = 0
    while i < len(stripped):
        ch = stripped[i]
        if ch == "\\" and i + 1 < len(stripped) and stripped[i + 1] == "|":
            buf.append("\\|")
            i += 2
            continue
        if ch == "|":
            cells.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def is_gfm_separator_row(line: str) -> tuple[bool, list[TableAlignment]]:
    raw = line.strip()
    if "|" not in raw:
        return False, []
    cells = split_gfm_row(raw)
    if not cells:
        return False, []
    alignments: list[TableAlignment] = []
    for cell in cells:
        c = cell.strip()
        if not SEPARATOR_CELL_RE.match(c):
            return False, []
        starts = c.startswith(":")
        ends = c.endswith(":")
        if starts and ends:
            alignments.append("center")
        elif starts:
            alignments.append("left")
        elif ends:
            alignments.append("right")
        else:
            alignments.append("none")
    return True, alignments


def extract_cell_formula_and_display(raw_cell: str) -> tuple[str | None, str]:
    """Extracts `(formula, display_value)` from either `=SUM(...)` or `<!-- =SUM(...) --> 42`."""
    trimmed = raw_cell.strip()
    m = FORMULA_COMMENT_RE.match(trimmed)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    if trimmed.startswith("=") and len(trimmed) > 1:
        return trimmed, trimmed
    return None, trimmed


def parse_numeric_cell(raw_value: str) -> float | None:
    """Parses plain numbers, `$1,234.50` currency, or `42.5%` strings into floats."""
    _, display = extract_cell_formula_and_display(raw_value)
    cleaned = display.strip()
    if not cleaned:
        return None
    if cleaned.startswith("$"):
        cleaned = cleaned[1:].strip()
    if cleaned.endswith("%"):
        cleaned = cleaned[:-1].strip()
    cleaned = cleaned.replace(",", "")
    if NUMBER_CLEAN_RE.match(cleaned):
        val = float(cleaned)
        return val if math.isfinite(val) else None
    return None


def col_letters_to_index(letters: str) -> int:
    idx = 0
    for ch in letters.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def index_to_col_letters(index: int) -> str:
    n = index + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def _format_number(val: float) -> str:
    if not math.isfinite(val):
        return "#ERR!"
    rounded = round(val, 6)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(int(round(rounded)))
    text = f"{rounded:.4f}".rstrip("0").rstrip(".")
    return text


@dataclass(slots=True)
class ParsedGfmTable:
    table_index: int
    start_line: int  # 1-indexed inclusive
    end_line: int  # 1-indexed inclusive
    headers: list[str]
    alignments: list[TableAlignment]
    rows: list[list[str]]

    def normalized_dimensions(self) -> tuple[list[str], list[TableAlignment], list[list[str]]]:
        col_count = max(
            len(self.headers),
            len(self.alignments),
            max((len(r) for r in self.rows), default=0),
            1,
        )
        headers = [self.headers[c] if c < len(self.headers) else f"Col {c + 1}" for c in range(col_count)]
        aligns: list[TableAlignment] = [
            self.alignments[c] if c < len(self.alignments) else "none" for c in range(col_count)
        ]
        rows = [
            [row[c] if c < len(row) else "" for c in range(col_count)]
            for row in self.rows
        ]
        return headers, aligns, rows

    def to_dict(self) -> dict[str, Any]:
        headers, aligns, rows = self.normalized_dimensions()
        return {
            "table_index": self.table_index,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "headers": headers,
            "alignments": aligns,
            "rows": rows,
            "markdown": format_gfm_table(headers, aligns, rows),
        }


def parse_gfm_tables(markdown_text: str) -> list[ParsedGfmTable]:
    """Extracts all top-level GFM tables outside fenced code blocks with 1-indexed line bounds."""
    lines = markdown_text.splitlines()
    fenced = compute_fenced_line_numbers(markdown_text)
    tables: list[ParsedGfmTable] = []
    i = 0
    tbl_idx = 0

    while i < len(lines):
        line_no = i + 1
        if line_no in fenced or (i + 1) >= len(lines) or (line_no + 1) in fenced:
            i += 1
            continue
        header_line = lines[i]
        sep_line = lines[i + 1]
        if "|" in header_line and header_line.strip():
            is_sep, alignments = is_gfm_separator_row(sep_line)
            headers = split_gfm_row(header_line)
            if is_sep and len(headers) == len(alignments):
                start_line = line_no
                i += 2
                rows: list[list[str]] = []
                while i < len(lines):
                    cur_line_no = i + 1
                    if cur_line_no in fenced:
                        break
                    cur = lines[i]
                    if not cur.strip() or "|" not in cur:
                        break
                    rows.append(split_gfm_row(cur))
                    i += 1
                end_line = i
                tables.append(
                    ParsedGfmTable(
                        table_index=tbl_idx,
                        start_line=start_line,
                        end_line=end_line,
                        headers=headers,
                        alignments=alignments,
                        rows=rows,
                    )
                )
                tbl_idx += 1
                continue
        i += 1

    return tables


def _escape_unescaped_pipes(cell: str) -> str:
    out: list[str] = []
    i = 0
    cleaned = cell.replace("\r", " ").replace("\n", " ").strip()
    while i < len(cleaned):
        if cleaned[i] == "\\" and i + 1 < len(cleaned) and cleaned[i + 1] == "|":
            out.append("\\|")
            i += 2
        elif cleaned[i] == "|":
            out.append("\\|")
            i += 1
        else:
            out.append(cleaned[i])
            i += 1
    return "".join(out)


def _alignment_marker(align: TableAlignment, width: int) -> str:
    w = max(3, width)
    if align == "left":
        return ":" + ("-" * (w - 1))
    if align == "right":
        return ("-" * (w - 1)) + ":"
    if align == "center":
        return ":" + ("-" * max(1, w - 2)) + ":"
    return "-" * w


def format_gfm_table(
    headers: list[str],
    alignments: list[TableAlignment],
    rows: list[list[str]],
) -> str:
    """Renders a cleanly padded, aligned GFM table string."""
    col_count = max(len(headers), len(alignments), max((len(r) for r in rows), default=0), 1)
    esc_headers = [_escape_unescaped_pipes(headers[c] if c < len(headers) else f"Col {c + 1}") for c in range(col_count)]
    norm_aligns: list[TableAlignment] = [
        alignments[c] if c < len(alignments) else "none" for c in range(col_count)
    ]
    esc_rows = [
        [_escape_unescaped_pipes(row[c] if c < len(row) else "") for c in range(col_count)]
        for row in rows
    ]

    widths = [max(3, len(esc_headers[c])) for c in range(col_count)]
    for r in esc_rows:
        for c in range(col_count):
            widths[c] = max(widths[c], len(r[c]))

    def _pad(text: str, width: int, align: TableAlignment) -> str:
        if align == "right":
            return text.rjust(width)
        if align == "center":
            rem = width - len(text)
            left = rem // 2
            right = rem - left
            return (" " * left) + text + (" " * right)
        return text.ljust(width)

    header_str = "| " + " | ".join(_pad(esc_headers[c], widths[c], norm_aligns[c]) for c in range(col_count)) + " |"
    sep_str = "| " + " | ".join(_alignment_marker(norm_aligns[c], widths[c]) for c in range(col_count)) + " |"
    row_strs = [
        "| " + " | ".join(_pad(r[c], widths[c], norm_aligns[c]) for c in range(col_count)) + " |"
        for r in esc_rows
    ]
    return "\n".join([header_str, sep_str, *row_strs])


class _FormulaEvaluator:
    """Pure recursive-descent zero-`eval()` spreadsheet formula evaluator for GFM tables."""

    def __init__(self, rows: list[list[str]]) -> None:
        self.rows = [list(r) for r in rows]
        self._memo: dict[tuple[int, int], float] = {}
        self._visiting: set[tuple[int, int]] = set()

    def cell_numeric(self, row_idx: int, col_idx: int) -> float | None:
        if row_idx < 0 or row_idx >= len(self.rows):
            return None
        row = self.rows[row_idx]
        if col_idx < 0 or col_idx >= len(row):
            return None
        key = (row_idx, col_idx)
        if key in self._memo:
            return self._memo[key]
        raw = row[col_idx]
        formula, _ = extract_cell_formula_and_display(raw)
        if formula is not None:
            if key in self._visiting:
                raise ValueError("#CYCLE!")
            self._visiting.add(key)
            try:
                val = self.eval_formula(formula[1:].strip())
            finally:
                self._visiting.discard(key)
            self._memo[key] = val
            return val
        return parse_numeric_cell(raw)

    def expand_range(self, start_ref: str, end_ref: str) -> list[float]:
        m1 = CELL_REF_RE.match(start_ref.strip())
        m2 = CELL_REF_RE.match(end_ref.strip())
        if not m1 or not m2:
            raise ValueError(f"Invalid range {start_ref}:{end_ref}")
        c1, r1 = col_letters_to_index(m1.group(1)), int(m1.group(2)) - 1
        c2, r2 = col_letters_to_index(m2.group(1)), int(m2.group(2)) - 1
        r_lo, r_hi = min(r1, r2), max(r1, r2)
        c_lo, c_hi = min(c1, c2), max(c1, c2)
        nums: list[float] = []
        for r in range(r_lo, r_hi + 1):
            for c in range(c_lo, c_hi + 1):
                val = self.cell_numeric(r, c)
                if val is not None:
                    nums.append(val)
        return nums

    @staticmethod
    def _tokenize(expr: str) -> list[str]:
        token_re = re.compile(
            r"\s*(?:(\d+(?:\.\d+)?|\.\d+)|([A-Za-z_][A-Za-z0-9_]*)|([+\-*/(),:]))\s*"
        )
        pos = 0
        tokens: list[str] = []
        while pos < len(expr):
            m = token_re.match(expr, pos)
            if not m:
                raise ValueError(f"Unexpected character in formula at {expr[pos:]!r}")
            tok = m.group(1) or m.group(2) or m.group(3)
            if tok:
                tokens.append(tok)
            pos = m.end()
        return tokens

    def eval_formula(self, expr: str) -> float:
        tokens = self._tokenize(expr)
        if not tokens:
            return 0.0
        idx = 0

        def peek() -> str | None:
            return tokens[idx] if idx < len(tokens) else None

        def consume(expected: str | None = None) -> str:
            nonlocal idx
            if idx >= len(tokens):
                raise ValueError("Unexpected end of formula")
            tok = tokens[idx]
            if expected is not None and tok != expected:
                raise ValueError(f"Expected {expected!r}, got {tok!r}")
            idx += 1
            return tok

        def parse_expr() -> float:
            val = parse_term()
            while peek() in ("+", "-"):
                op = consume()
                rhs = parse_term()
                val = (val + rhs) if op == "+" else (val - rhs)
            return val

        def parse_term() -> float:
            val = parse_factor()
            while peek() in ("*", "/"):
                op = consume()
                rhs = parse_factor()
                if op == "*":
                    val *= rhs
                else:
                    if abs(rhs) < 1e-12:
                        raise ZeroDivisionError("#DIV/0!")
                    val /= rhs
            return val

        def parse_factor() -> float:
            tok = peek()
            if tok == "+":
                consume()
                return parse_factor()
            if tok == "-":
                consume()
                return -parse_factor()
            if tok == "(":
                consume("(")
                val = parse_expr()
                consume(")")
                return val
            if tok is None:
                raise ValueError("Incomplete formula")
            if NUMBER_CLEAN_RE.match(tok):
                consume()
                return float(tok)

            ident = consume()
            if peek() == "(":
                return parse_func_call(ident.upper())
            m = CELL_REF_RE.match(ident)
            if not m:
                raise ValueError(f"Unknown identifier {ident!r}")
            c_idx = col_letters_to_index(m.group(1))
            r_idx = int(m.group(2)) - 1
            num = self.cell_numeric(r_idx, c_idx)
            return num if num is not None else 0.0

        def parse_func_call(fn_name: str) -> float:
            consume("(")
            values: list[float] = []
            raw_args: list[float] = []
            if peek() != ")":
                while True:
                    # Check `A1:B4` range argument
                    if (
                        idx + 2 < len(tokens)
                        and tokens[idx + 1] == ":"
                        and CELL_REF_RE.match(tokens[idx])
                        and CELL_REF_RE.match(tokens[idx + 2])
                    ):
                        start_ref = consume()
                        consume(":")
                        end_ref = consume()
                        expanded = self.expand_range(start_ref, end_ref)
                        values.extend(expanded)
                        raw_args.extend(expanded)
                    else:
                        arg_val = parse_expr()
                        values.append(arg_val)
                        raw_args.append(arg_val)
                    if peek() == ",":
                        consume(",")
                        continue
                    break
            consume(")")

            if fn_name == "SUM":
                return float(sum(values))
            if fn_name in ("AVG", "AVERAGE"):
                return float(sum(values) / len(values)) if values else 0.0
            if fn_name == "MIN":
                return float(min(values)) if values else 0.0
            if fn_name == "MAX":
                return float(max(values)) if values else 0.0
            if fn_name == "COUNT":
                return float(len(values))
            if fn_name == "ROUND":
                if not raw_args:
                    return 0.0
                digits = int(round(raw_args[1])) if len(raw_args) > 1 else 0
                return float(round(raw_args[0], digits))
            raise ValueError(f"Unsupported formula function: {fn_name}")

        result = parse_expr()
        if idx != len(tokens):
            raise ValueError(f"Unexpected trailing token {tokens[idx]!r}")
        return result


def evaluate_table_formulas(rows: list[list[str]]) -> list[list[str]]:
    """Evaluates all `=...` and `<!-- =... -->` cells across `rows`, persisting `<!-- =EXPR --> VAL`."""
    evaluator = _FormulaEvaluator(rows)
    updated_rows: list[list[str]] = []
    for r_idx, row in enumerate(rows):
        out_row: list[str] = []
        for c_idx, cell in enumerate(row):
            formula, _ = extract_cell_formula_and_display(cell)
            if formula is None:
                out_row.append(cell)
                continue
            try:
                val = evaluator.cell_numeric(r_idx, c_idx)
                rendered = _format_number(val if val is not None else 0.0)
            except ZeroDivisionError:
                rendered = "#DIV/0!"
            except ValueError as exc:
                msg = str(exc)
                rendered = msg if msg.startswith("#") else "#ERR!"
            out_row.append(f"<!-- {formula} --> {rendered}")
        updated_rows.append(out_row)
    return updated_rows


def sort_table_rows(
    rows: list[list[str]],
    column_index: int,
    descending: bool = False,
) -> list[list[str]]:
    """Sorts rows by `column_index` (numbers before strings, blanks always last)."""
    non_blank: list[tuple[tuple[int, float | str], int, list[str]]] = []
    blanks: list[list[str]] = []

    for orig_idx, row in enumerate(rows):
        raw = row[column_index] if column_index < len(row) else ""
        _, display = extract_cell_formula_and_display(raw)
        if not display.strip():
            blanks.append(list(row))
            continue
        num = parse_numeric_cell(display)
        if num is not None:
            key: tuple[int, float | str] = (0, num)
        else:
            key = (1, display.strip().lower())
        non_blank.append((key, orig_idx, list(row)))

    non_blank.sort(key=lambda item: (item[0][0], item[0][1]), reverse=descending)
    return [item[2] for item in non_blank] + blanks


class GfmTableEngine:
    """Atomic, ETag-guarded GFM table inspection, formatting, sorting & formula recalculation."""

    def __init__(self, vault_fs: VaultFS, markdown_index: MarkdownIndex) -> None:
        self.fs = vault_fs
        self.index = markdown_index

    def list_tables_in_note(self, rel_path: str) -> dict[str, Any]:
        doc = self.fs.read_note(rel_path)
        tables = [t.to_dict() for t in parse_gfm_tables(doc.content)]
        return {"path": doc.path, "etag": doc.etag, "count": len(tables), "tables": tables}

    def update_table_in_note(
        self,
        rel_path: str,
        table_index: int,
        headers: list[str] | None = None,
        alignments: list[TableAlignment] | None = None,
        rows: list[list[str]] | None = None,
        sort_column: int | None = None,
        sort_desc: bool = False,
        evaluate_formulas: bool = True,
        expected_etag: str | None = None,
    ) -> dict[str, Any]:
        with self.fs.write_lock():
            doc = self.fs.read_note(rel_path)
            etag = expected_etag if expected_etag is not None else doc.etag
            parsed_tables = parse_gfm_tables(doc.content)
            if table_index < 0 or table_index >= len(parsed_tables):
                raise ValueError(
                    f"Table index {table_index} out of range (note has {len(parsed_tables)} GFM tables)."
                )

            target = parsed_tables[table_index]
            cur_h, cur_a, cur_r = target.normalized_dimensions()
            next_headers = list(headers) if headers is not None else cur_h
            next_aligns = list(alignments) if alignments is not None else cur_a
            next_rows = [list(r) for r in rows] if rows is not None else cur_r

            if sort_column is not None:
                if sort_column < 0 or sort_column >= max(len(next_headers), 1):
                    raise ValueError(f"Sort column {sort_column} out of range.")
                next_rows = sort_table_rows(next_rows, sort_column, descending=sort_desc)

            if evaluate_formulas:
                next_rows = evaluate_table_formulas(next_rows)

            formatted_block = format_gfm_table(next_headers, next_aligns, next_rows)
            newline = "\r\n" if "\r\n" in doc.content else "\n"
            formatted_lines = [ln + newline for ln in formatted_block.split("\n")]

            raw_lines = doc.content.splitlines(keepends=True)
            if raw_lines and not raw_lines[-1].endswith(("\n", "\r\n")) and target.end_line == len(raw_lines):
                # Preserve absence of trailing newline only if end of file had none
                formatted_lines[-1] = formatted_lines[-1].rstrip("\r\n")

            updated_text = "".join(
                raw_lines[: target.start_line - 1]
                + formatted_lines
                + raw_lines[target.end_line :]
            )
            saved: NoteDocument = self.fs.write_note(doc.path, updated_text, expected_etag=etag)
            self.index.index_file(saved.path)
            refreshed = parse_gfm_tables(saved.content)[table_index].to_dict()
            return {
                "note": saved.to_dict(),
                "table": refreshed,
            }

    def format_all_tables_in_note(
        self,
        rel_path: str,
        evaluate_formulas: bool = True,
        expected_etag: str | None = None,
    ) -> dict[str, Any]:
        with self.fs.write_lock():
            doc = self.fs.read_note(rel_path)
            etag = expected_etag if expected_etag is not None else doc.etag
            tables = parse_gfm_tables(doc.content)
            if not tables:
                return {"note": doc.to_dict(), "tables_updated": 0}

            newline = "\r\n" if "\r\n" in doc.content else "\n"
            raw_lines = doc.content.splitlines(keepends=True)
            for target in reversed(tables):
                h, a, r = target.normalized_dimensions()
                if evaluate_formulas:
                    r = evaluate_table_formulas(r)
                block = format_gfm_table(h, a, r)
                block_lines = [ln + newline for ln in block.split("\n")]
                raw_lines = raw_lines[: target.start_line - 1] + block_lines + raw_lines[target.end_line :]

            saved = self.fs.write_note(doc.path, "".join(raw_lines), expected_etag=etag)
            self.index.index_file(saved.path)
            return {"note": saved.to_dict(), "tables_updated": len(tables)}
