"""Markdown-backed Kanban board parser & atomic ETag-safe card mutator."""

from __future__ import annotations

import re
from typing import Any

from aim_md.markdown_index import (
    DUE_DATE_RE,
    FRONTMATTER_RE,
    INLINE_TAG_RE,
    MarkdownIndex,
    is_commonmark_fence_close,
    is_commonmark_fence_open,
)
from aim_md.vault_fs import VaultFS


COLUMN_HEADING_RE = re.compile(r"^##[ \t]+(.+?)[ \t]*$")
TOP_CARD_TASK_RE = re.compile(r"^([ \t]{0,1}[-*+][ \t]+\[)([ xX/\-])(\][ \t]+)(.+?)[ \t]*$")
KANBAN_SETTINGS_RE = re.compile(r"^%%[ \t]*kanban:settings\b", re.IGNORECASE)


def _detect_eol(content: str) -> str:
    return "\r\n" if "\r\n" in content else "\n"


def _join_preserving_eol(lines: list[str], original_content: str, force_trailing_newline: bool = False) -> str:
    eol = _detect_eol(original_content)
    has_trailing = force_trailing_newline or original_content.endswith(("\r\n", "\n"))
    return eol.join(lines) + (eol if has_trailing else "")


class KanbanEngine:
    """Reads and mutates standard `## Column` / `- [ ] Card` Markdown Kanban files atomically."""

    def __init__(self, vault_fs: VaultFS, markdown_index: MarkdownIndex) -> None:
        self.fs = vault_fs
        self.index = markdown_index

    def read_board(self, rel_path: str) -> dict[str, Any]:
        doc = self.fs.read_note(rel_path)
        meta = self.index.get_note_metadata(doc.path)
        if meta is None:
            self.index.index_file(doc.path)
            meta = self.index.get_note_metadata(doc.path) or {"title": doc.path, "frontmatter": {}}

        fm = meta.get("frontmatter") or {}
        columns = self._parse_columns(doc.content)
        explicit_flag = bool(fm.get("kanban") or fm.get("kanban-plugin"))
        has_cards = any(len(c["cards"]) > 0 for c in columns)

        return {
            "path": doc.path,
            "title": meta.get("title") or doc.path,
            "etag": doc.etag,
            "is_kanban": explicit_flag or (len(columns) >= 2 and has_cards),
            "frontmatter": fm,
            "columns": columns,
        }

    def _parse_columns(self, content: str) -> list[dict[str, Any]]:
        body_start_line = 1
        fm_match = FRONTMATTER_RE.match(content)
        scan_lines = content.splitlines()
        if fm_match:
            fm_line_count = content[: fm_match.end()].count("\n")
            body_start_line = fm_line_count + 1

        columns: list[dict[str, Any]] = []
        current_col: dict[str, Any] | None = None
        active_card: dict[str, Any] | None = None
        in_fence = False
        fence_char = ""
        fence_len = 0

        for idx0 in range(body_start_line - 1, len(scan_lines)):
            line_no = idx0 + 1
            line = scan_lines[idx0]
            trimmed = line.strip()

            if not in_fence and KANBAN_SETTINGS_RE.match(trimmed):
                break

            if not in_fence:
                opened = is_commonmark_fence_open(line)
                if opened is not None:
                    in_fence = True
                    fence_char, fence_len = opened
                    if active_card is not None and line.startswith(("  ", "\t")):
                        active_card["end_line_number"] = line_no
                        if current_col is not None:
                            current_col["last_insert_line"] = line_no
                    continue
            else:
                if active_card is not None and line.startswith(("  ", "\t")):
                    active_card["end_line_number"] = line_no
                    if current_col is not None:
                        current_col["last_insert_line"] = line_no
                if is_commonmark_fence_close(line, fence_char, fence_len):
                    in_fence = False
                    fence_char = ""
                    fence_len = 0
                continue

            col_m = COLUMN_HEADING_RE.match(line)
            if col_m:
                active_card = None
                current_col = {
                    "index": len(columns),
                    "title": col_m.group(1).strip(),
                    "heading_line": line_no,
                    "last_insert_line": line_no,
                    "cards": [],
                }
                columns.append(current_col)
                continue

            if current_col is not None:
                task_m = TOP_CARD_TASK_RE.match(line)
                if task_m:
                    state_ch = task_m.group(2)
                    card_text = task_m.group(4).strip()
                    due_m = DUE_DATE_RE.search(card_text)
                    tags = [m.group(1) for m in INLINE_TAG_RE.finditer(card_text)]
                    active_card = {
                        "line_number": line_no,
                        "end_line_number": line_no,
                        "checked": state_ch.lower() == "x",
                        "status": state_ch,
                        "text": card_text,
                        "tags": tags,
                        "due_date": due_m.group(1) if due_m else None,
                    }
                    current_col["cards"].append(active_card)
                    current_col["last_insert_line"] = line_no
                elif active_card is not None and trimmed != "" and line.startswith(("  ", "\t")):
                    # Indented sub-bullet or continuation note stays attached to its parent Kanban card!
                    active_card["end_line_number"] = line_no
                    current_col["last_insert_line"] = line_no
                elif trimmed != "":
                    active_card = None

        return columns

    def add_card(
        self,
        rel_path: str,
        column_index: int,
        text: str,
        checked: bool = False,
        expected_etag: str | None = None,
    ) -> dict[str, Any]:
        clean_text = text.strip().replace("\n", " ")
        if not clean_text:
            raise ValueError("Card text cannot be empty.")

        with self.fs.write_lock():
            doc = self.fs.read_note(rel_path)
            columns = self._parse_columns(doc.content)
            if column_index < 0 or column_index >= len(columns):
                raise ValueError(f"Column index {column_index} out of range.")

            target_col = columns[column_index]
            insert_after_idx0 = target_col["last_insert_line"] - 1
            lines = doc.content.splitlines()
            mark = "x" if checked else " "
            lines.insert(insert_after_idx0 + 1, f"- [{mark}] {clean_text}")

            new_content = _join_preserving_eol(lines, doc.content)
            self.fs.write_note(
                doc.path,
                new_content,
                expected_etag=expected_etag if expected_etag is not None else doc.etag,
            )
            self.index.index_file(doc.path)
            return self.read_board(doc.path)

    def move_card(
        self,
        rel_path: str,
        card_line_number: int,
        target_column_index: int,
        target_position: int | None = None,
        expected_etag: str | None = None,
    ) -> dict[str, Any]:
        with self.fs.write_lock():
            doc = self.fs.read_note(rel_path)
            initial_columns = self._parse_columns(doc.content)
            located_card: dict[str, Any] | None = None
            for col in initial_columns:
                for c in col["cards"]:
                    if c["line_number"] == card_line_number:
                        located_card = c
                        break
                if located_card is not None:
                    break

            lines = doc.content.splitlines()
            src_idx0 = card_line_number - 1
            if src_idx0 < 0 or src_idx0 >= len(lines) or located_card is None:
                raise ValueError(f"Line {card_line_number} is not a Kanban task card.")

            end_idx0 = located_card["end_line_number"] - 1
            card_block_lines = lines[src_idx0 : end_idx0 + 1]
            del lines[src_idx0 : end_idx0 + 1]

            interim_content = "\n".join(lines) + "\n"
            columns = self._parse_columns(interim_content)
            if target_column_index < 0 or target_column_index >= len(columns):
                raise ValueError(f"Target column index {target_column_index} out of range.")

            target_col = columns[target_column_index]
            cards = target_col["cards"]
            if not cards:
                insert_idx0 = target_col["heading_line"]  # right after `## Heading`
            elif target_position is None or target_position >= len(cards):
                insert_idx0 = cards[-1]["end_line_number"]
            else:
                pos = max(0, target_position)
                insert_idx0 = cards[pos]["line_number"] - 1

            lines[insert_idx0:insert_idx0] = card_block_lines
            new_content = _join_preserving_eol(lines, doc.content)
            self.fs.write_note(
                doc.path,
                new_content,
                expected_etag=expected_etag if expected_etag is not None else doc.etag,
            )
            self.index.index_file(doc.path)
            return self.read_board(doc.path)

    def add_column(
        self,
        rel_path: str,
        title: str,
        expected_etag: str | None = None,
    ) -> dict[str, Any]:
        clean_title = title.strip().replace("\n", " ")
        if not clean_title:
            raise ValueError("Column title cannot be empty.")

        with self.fs.write_lock():
            doc = self.fs.read_note(rel_path)
            eol = _detect_eol(doc.content)
            lines = doc.content.splitlines()
            settings_idx0 = next(
                (i for i, ln in enumerate(lines) if KANBAN_SETTINGS_RE.match(ln.strip())),
                None,
            )
            block = ["", f"## {clean_title}", ""]
            if settings_idx0 is not None:
                lines[settings_idx0:settings_idx0] = block
            else:
                lines.extend(block)

            new_content = eol.join(lines).rstrip() + eol
            self.fs.write_note(
                doc.path,
                new_content,
                expected_etag=expected_etag if expected_etag is not None else doc.etag,
            )
            self.index.index_file(doc.path)
            return self.read_board(doc.path)
