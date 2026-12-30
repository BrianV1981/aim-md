"""Markdown-backed Kanban board parser & atomic ETag-safe card mutator."""

from __future__ import annotations

import re
from typing import Any

from aim_md.markdown_index import DUE_DATE_RE, FRONTMATTER_RE, INLINE_TAG_RE, MarkdownIndex
from aim_md.vault_fs import VaultFS


COLUMN_HEADING_RE = re.compile(r"^##[ \t]+(.+?)[ \t]*$")
KANBAN_TASK_RE = re.compile(r"^([ \t]*[-*+][ \t]+\[)([ xX/\-])(\][ \t]+)(.+?)[ \t]*$")
KANBAN_SETTINGS_RE = re.compile(r"^%%[ \t]*kanban:settings\b", re.IGNORECASE)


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
        in_fence = False

        for idx0 in range(body_start_line - 1, len(scan_lines)):
            line_no = idx0 + 1
            line = scan_lines[idx0]
            trimmed = line.strip()

            if KANBAN_SETTINGS_RE.match(trimmed):
                break
            if trimmed.startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            col_m = COLUMN_HEADING_RE.match(line)
            if col_m:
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
                task_m = KANBAN_TASK_RE.match(line)
                if task_m:
                    state_ch = task_m.group(2)
                    card_text = task_m.group(4).strip()
                    due_m = DUE_DATE_RE.search(card_text)
                    tags = [m.group(1) for m in INLINE_TAG_RE.finditer(card_text)]
                    current_col["cards"].append({
                        "line_number": line_no,
                        "checked": state_ch.lower() == "x",
                        "status": state_ch,
                        "text": card_text,
                        "tags": tags,
                        "due_date": due_m.group(1) if due_m else None,
                    })
                    current_col["last_insert_line"] = line_no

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

            new_content = "\n".join(lines) + ("\n" if doc.content.endswith("\n") else "")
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
            lines = doc.content.splitlines()
            src_idx0 = card_line_number - 1
            if src_idx0 < 0 or src_idx0 >= len(lines):
                raise ValueError(f"Card line {card_line_number} out of range.")
            if not KANBAN_TASK_RE.match(lines[src_idx0]):
                raise ValueError(f"Line {card_line_number} is not a Kanban task card.")

            card_raw_line = lines.pop(src_idx0)
            interim_content = "\n".join(lines) + "\n"
            columns = self._parse_columns(interim_content)
            if target_column_index < 0 or target_column_index >= len(columns):
                raise ValueError(f"Target column index {target_column_index} out of range.")

            target_col = columns[target_column_index]
            cards = target_col["cards"]
            if not cards:
                insert_idx0 = target_col["heading_line"]  # right after `## Heading`
            elif target_position is None or target_position >= len(cards):
                insert_idx0 = cards[-1]["line_number"]
            else:
                pos = max(0, target_position)
                insert_idx0 = cards[pos]["line_number"] - 1

            lines.insert(insert_idx0, card_raw_line)
            new_content = "\n".join(lines) + ("\n" if doc.content.endswith("\n") else "")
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

            new_content = "\n".join(lines).rstrip() + "\n"
            self.fs.write_note(
                doc.path,
                new_content,
                expected_etag=expected_etag if expected_etag is not None else doc.etag,
            )
            self.index.index_file(doc.path)
            return self.read_board(doc.path)
