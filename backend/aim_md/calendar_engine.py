"""First-class YYYY-MM-DD.md Calendar Daily Notes & dynamic template engine."""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime
from typing import Any

from aim_md.markdown_index import MarkdownIndex
from aim_md.vault_fs import ConcurrencyConflictError, NoteDocument, NoteNotFoundError, VaultFS


DAILY_FILENAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")
CUSTOM_DATE_FMT_RE = re.compile(r"\{\{date:([^}]+)\}\}")
STRFTIME_DIRECTIVE_RE = re.compile(r"%([-_#]?[A-Za-z%]|.)?")
VALID_STD_STRFTIME_CODES = frozenset({
    "%", "a", "A", "w", "d", "b", "B", "m", "y", "Y",
    "H", "I", "p", "M", "S", "f", "z", "Z", "j", "U",
    "W", "c", "x", "X", "G", "u", "V",
})


def _format_portable_strftime(dt: datetime, fmt: str) -> str:
    """Cross-platform strftime supporting `%-d`/`%#d` while rejecting invalid directives on both Linux & Windows."""
    nopad_map = {
        "d": str(dt.day),
        "m": str(dt.month),
        "y": str(dt.year % 100),
        "H": str(dt.hour),
        "I": str((dt.hour % 12) or 12),
        "M": str(dt.minute),
        "S": str(dt.second),
        "j": str(int(dt.strftime("%j"))),
    }

    def _replace_spec(match: re.Match[str]) -> str:
        spec = match.group(1)
        if not spec:
            raise ValueError(f"Trailing '%' in date format: {fmt!r}")
        if spec == "%":
            return "%"
        if len(spec) == 2 and spec[0] in ("-", "#", "_"):
            code = spec[1]
            if code in nopad_map:
                if spec[0] == "_":
                    return nopad_map[code].rjust(2, " ")
                return nopad_map[code]
            raise ValueError(f"Unsupported modified strftime directive '%{spec}' in {fmt!r}")
        if spec not in VALID_STD_STRFTIME_CODES:
            raise ValueError(f"Unsupported strftime directive '%{spec}' in {fmt!r}")
        return dt.strftime(f"%{spec}")

    return STRFTIME_DIRECTIVE_RE.sub(_replace_spec, fmt)

DEFAULT_DAILY_TEMPLATE = """---
date: {{date}}
weekday: {{weekday}}
tags:
  - daily
---
# {{date}} — {{weekday}}

## Focus & Schedule
- [ ] Top priority for {{weekday}}

## Notes & Captures

"""


class CalendarEngine:
    """Manages YYYY-MM-DD.md Daily Notes and {{date}}/{{time}}/{{weekday}}/{{title}} templates."""

    def __init__(
        self,
        vault_fs: VaultFS,
        markdown_index: MarkdownIndex,
        daily_folder: str = "Daily Notes",
        templates_folder: str = "Templates",
    ) -> None:
        self.fs = vault_fs
        self.index = markdown_index
        self.daily_folder = daily_folder.strip().strip("/\\").replace("\\", "/")
        self.templates_folder = templates_folder.strip().strip("/\\").replace("\\", "/")

    @staticmethod
    def parse_date(date_str: str) -> date:
        cleaned = date_str.strip().lower()
        if cleaned == "today":
            return date.today()
        return date.fromisoformat(cleaned)

    def daily_note_rel_path(self, target_date: date) -> str:
        fname = f"{target_date.isoformat()}.md"
        if self.daily_folder:
            return f"{self.daily_folder}/{fname}"
        return fname

    def find_existing_daily_path(self, target_date: date) -> str | None:
        primary = self.daily_note_rel_path(target_date)
        try:
            self.fs.resolve_safe_path(primary, allow_missing=False)
            return primary
        except NoteNotFoundError:
            pass

        # Fallback: check root YYYY-MM-DD.md if vault uses flat aim-calendar layout
        flat = f"{target_date.isoformat()}.md"
        if flat != primary:
            try:
                self.fs.resolve_safe_path(flat, allow_missing=False)
                return flat
            except NoteNotFoundError:
                pass
        return None

    @staticmethod
    def expand_template(
        template_text: str,
        target_date: date,
        title: str | None = None,
        now: datetime | None = None,
    ) -> str:
        clock = now or datetime.now()
        combined_dt = datetime(
            target_date.year,
            target_date.month,
            target_date.day,
            clock.hour,
            clock.minute,
            clock.second,
        )
        resolved_title = title or target_date.isoformat()
        weekday_name = target_date.strftime("%A")

        # 1. Expand `{{date:FMT}}` first (using portable validator) BEFORE substituting `{{title}}`!
        rendered = CUSTOM_DATE_FMT_RE.sub(
            lambda m: _format_portable_strftime(combined_dt, m.group(1)),
            template_text,
        )

        # 2. Single-pass token replacement so user-supplied `{{title}}` cannot inject template tokens
        replacements = {
            "{{date}}": target_date.isoformat(),
            "{{time}}": clock.strftime("%H:%M"),
            "{{weekday}}": weekday_name,
            "{{year}}": f"{target_date.year:04d}",
            "{{month}}": f"{target_date.month:02d}",
            "{{day}}": f"{target_date.day:02d}",
            "{{title}}": resolved_title,
        }
        token_re = re.compile("|".join(re.escape(k) for k in replacements))
        return token_re.sub(lambda m: replacements[m.group(0)], rendered)

    def load_daily_template(self) -> str:
        candidates: list[str] = []
        if self.templates_folder:
            candidates.extend([
                f"{self.templates_folder}/Daily.md",
                f"{self.templates_folder}/daily.md",
                f"{self.templates_folder}/Daily Note.md",
            ])
        candidates.append("Daily Template.md")
        for cand in candidates:
            try:
                return self.fs.read_note(cand).content
            except NoteNotFoundError:
                continue
        return DEFAULT_DAILY_TEMPLATE

    def list_templates(self) -> list[dict[str, str]]:
        if not self.templates_folder:
            return []
        prefix = f"{self.templates_folder}/"
        items: list[dict[str, str]] = []
        for rel in self.fs.list_markdown_files():
            if rel.startswith(prefix):
                items.append({
                    "name": rel[len(prefix):-3],
                    "path": rel,
                })
        return items

    def get_or_create_daily_note(
        self,
        target_date: date,
        create_if_missing: bool = True,
        custom_template: str | None = None,
        now: datetime | None = None,
    ) -> tuple[NoteDocument, bool]:
        existing_path = self.find_existing_daily_path(target_date)
        if existing_path is not None:
            return self.fs.read_note(existing_path), False

        if not create_if_missing:
            raise NoteNotFoundError(f"Daily note does not exist for {target_date.isoformat()}")

        rel_path = self.daily_note_rel_path(target_date)
        tpl = custom_template if custom_template is not None else self.load_daily_template()
        rendered = self.expand_template(tpl, target_date=target_date, title=target_date.isoformat(), now=now)

        try:
            doc = self.fs.write_note(rel_path, rendered, create_only=True)
            self.index.index_file(doc.path)
            return doc, True
        except ConcurrencyConflictError:
            return self.fs.read_note(rel_path), False

    def get_month_view(self, year: int, month: int) -> dict[str, Any]:
        if not (1 <= month <= 12):
            raise ValueError(f"Invalid month: {month}")
        _, days_in_month = calendar.monthrange(year, month)
        first_weekday = (date(year, month, 1).weekday() + 1) % 7  # 0=Sunday .. 6=Saturday

        prefix_ym = f"{year:04d}-{month:02d}-"
        day_entries: dict[str, dict[str, Any]] = {}

        for rel in self.fs.list_markdown_files():
            fname = rel.rsplit("/", 1)[-1]
            m = DAILY_FILENAME_RE.match(fname)
            if not m:
                continue
            is_configured_daily = bool(self.daily_folder and rel == f"{self.daily_folder}/{fname}")
            is_flat_root_daily = rel == fname
            if not (is_configured_daily or is_flat_root_daily):
                continue
            date_iso = m.group(1)
            if not date_iso.startswith(prefix_ym):
                continue
            # Prefer configured daily_folder path if both exist
            if date_iso in day_entries and not is_configured_daily:
                continue

            outline = self.index.get_outline(rel)
            tasks = outline["tasks"]
            day_entries[date_iso] = {
                "date": date_iso,
                "path": rel,
                "total_tasks": len(tasks),
                "completed_tasks": sum(1 for t in tasks if t["checked"]),
                "headings_count": len(outline["headings"]),
            }

        return {
            "year": year,
            "month": month,
            "days_in_month": days_in_month,
            "first_weekday_sun0": first_weekday,
            "daily_folder": self.daily_folder,
            "days": day_entries,
        }
