"""First-class Calendar Daily (`YYYY-MM-DD.md`), Weekly (`YYYY-Www.md`), & Monthly (`YYYY-MM.md`)
Periodic Notes, idempotent period rollups, and dynamic template engine."""

from __future__ import annotations

import calendar
from collections import Counter
from datetime import date, datetime, timedelta
import re
from typing import Any

from aim_md.markdown_index import MarkdownIndex
from aim_md.vault_fs import ConcurrencyConflictError, NoteDocument, NoteNotFoundError, VaultFS


DAILY_FILENAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")
ISO_WEEK_SPEC_RE = re.compile(r"^(\d{4})-W(\d{1,2})$", re.IGNORECASE)
MONTH_SPEC_RE = re.compile(r"^(\d{4})-(\d{2})$")
CUSTOM_DATE_FMT_RE = re.compile(r"\{\{date:([^}]+)\}\}")
STRFTIME_DIRECTIVE_RE = re.compile(r"%([-_#]?[A-Za-z%]|.)?")
VALID_STD_STRFTIME_CODES = frozenset({
    "%", "a", "A", "w", "d", "b", "B", "m", "y", "Y",
    "H", "I", "p", "M", "S", "f", "z", "Z", "j", "U",
    "W", "c", "x", "X", "G", "u", "V",
})

ROLLUP_START_MARKER = "<!-- aim-rollup:start -->"
ROLLUP_END_MARKER = "<!-- aim-rollup:end -->"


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

DEFAULT_WEEKLY_TEMPLATE = """---
period: {{period}}
period_type: weekly
start_date: {{start_date}}
end_date: {{end_date}}
tags:
  - periodic
  - weekly
---
# {{period}} — Weekly Review ({{start_date}} → {{end_date}})

## Weekly Objectives & Reflections
- [ ] Key outcome for {{period}}

## Automated Period Rollup
{{rollup_block}}
"""

DEFAULT_MONTHLY_TEMPLATE = """---
period: {{period}}
period_type: monthly
start_date: {{start_date}}
end_date: {{end_date}}
tags:
  - periodic
  - monthly
---
# {{month_name}} {{year}} — Monthly Rollup ({{period}})

## Monthly Themes & Retrospective
- [ ] Top focus for {{month_name}} {{year}}

## Automated Period Rollup
{{rollup_block}}
"""


def _replace_or_append_rollup_block(existing_content: str, new_block: str) -> str:
    newline = "\r\n" if "\r\n" in existing_content else "\n"
    normalized_block = new_block.replace("\r\n", "\n").replace("\n", newline)
    start_idx = existing_content.find(ROLLUP_START_MARKER)
    end_idx = existing_content.find(ROLLUP_END_MARKER)
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        end_after = end_idx + len(ROLLUP_END_MARKER)
        return existing_content[:start_idx] + normalized_block + existing_content[end_after:]
    sep = "" if existing_content.endswith(("\n", "\r\n")) else newline
    return f"{existing_content}{sep}{newline}## Automated Period Rollup{newline}{normalized_block}{newline}"


class CalendarEngine:
    """Manages Daily (`YYYY-MM-DD.md`), Weekly (`YYYY-Www.md`), and Monthly (`YYYY-MM.md`) Periodic Notes."""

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

    @staticmethod
    def parse_week_spec(spec: str) -> tuple[int, int, date, date]:
        cleaned = (spec or "").strip()
        lower = cleaned.lower()
        if lower in ("", "today", "current", "this-week"):
            today = date.today()
            iso = today.isocalendar()
            monday = date.fromisocalendar(iso.year, iso.week, 1)
            return iso.year, iso.week, monday, monday + timedelta(days=6)

        m = ISO_WEEK_SPEC_RE.match(cleaned)
        if m:
            iso_year = int(m.group(1))
            iso_week = int(m.group(2))
            monday = date.fromisocalendar(iso_year, iso_week, 1)
            return iso_year, iso_week, monday, monday + timedelta(days=6)

        anchor = date.fromisoformat(cleaned)
        iso = anchor.isocalendar()
        monday = date.fromisocalendar(iso.year, iso.week, 1)
        return iso.year, iso.week, monday, monday + timedelta(days=6)

    @staticmethod
    def parse_month_spec(spec: str) -> tuple[int, int, date, date]:
        cleaned = (spec or "").strip()
        lower = cleaned.lower()
        if lower in ("", "today", "current", "this-month"):
            today = date.today()
            y, mo = today.year, today.month
        else:
            m = MONTH_SPEC_RE.match(cleaned)
            if m:
                y, mo = int(m.group(1)), int(m.group(2))
            else:
                anchor = date.fromisoformat(cleaned)
                y, mo = anchor.year, anchor.month

        if not (1 <= mo <= 12):
            raise ValueError(f"Invalid month in period spec: {spec!r}")
        _, last_day = calendar.monthrange(y, mo)
        return y, mo, date(y, mo, 1), date(y, mo, last_day)

    def daily_note_rel_path(self, target_date: date) -> str:
        fname = f"{target_date.isoformat()}.md"
        if self.daily_folder:
            return f"{self.daily_folder}/{fname}"
        return fname

    def weekly_note_rel_path(self, iso_year: int, iso_week: int) -> str:
        fname = f"{iso_year:04d}-W{iso_week:02d}.md"
        if self.daily_folder:
            return f"{self.daily_folder}/Weekly/{fname}"
        return f"Weekly/{fname}"

    def monthly_note_rel_path(self, year: int, month: int) -> str:
        fname = f"{year:04d}-{month:02d}.md"
        if self.daily_folder:
            return f"{self.daily_folder}/Monthly/{fname}"
        return f"Monthly/{fname}"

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

    def find_existing_weekly_path(self, iso_year: int, iso_week: int) -> str | None:
        fname = f"{iso_year:04d}-W{iso_week:02d}.md"
        candidates = [
            self.weekly_note_rel_path(iso_year, iso_week),
            f"Weekly/{fname}",
            f"Periodic/Weekly/{fname}",
            fname,
        ]
        seen: set[str] = set()
        for cand in candidates:
            if cand in seen:
                continue
            seen.add(cand)
            try:
                self.fs.resolve_safe_path(cand, allow_missing=False)
                return cand
            except NoteNotFoundError:
                continue
        return None

    def find_existing_monthly_path(self, year: int, month: int) -> str | None:
        fname = f"{year:04d}-{month:02d}.md"
        candidates = [
            self.monthly_note_rel_path(year, month),
            f"Monthly/{fname}",
            f"Periodic/Monthly/{fname}",
            fname,
        ]
        seen: set[str] = set()
        for cand in candidates:
            if cand in seen:
                continue
            seen.add(cand)
            try:
                self.fs.resolve_safe_path(cand, allow_missing=False)
                return cand
            except NoteNotFoundError:
                continue
        return None

    @staticmethod
    def expand_template(
        template_text: str,
        target_date: date,
        title: str | None = None,
        now: datetime | None = None,
        extra_tokens: dict[str, str] | None = None,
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
        month_name = target_date.strftime("%B")
        iso_cal = target_date.isocalendar()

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
            "{{month_name}}": month_name,
            "{{day}}": f"{target_date.day:02d}",
            "{{week}}": f"{iso_cal.year:04d}-W{iso_cal.week:02d}",
            "{{week_num}}": f"{iso_cal.week:02d}",
            "{{title}}": resolved_title,
        }
        if extra_tokens:
            replacements.update(extra_tokens)
        token_re = re.compile("|".join(re.escape(k) for k in replacements))
        return token_re.sub(lambda m: replacements[m.group(0)], rendered)

    def _load_named_template(self, names: list[str], fallback: str) -> str:
        candidates: list[str] = []
        if self.templates_folder:
            for nm in names:
                candidates.append(f"{self.templates_folder}/{nm}")
        candidates.extend(names)
        for cand in candidates:
            try:
                return self.fs.read_note(cand).content
            except NoteNotFoundError:
                continue
        return fallback

    def load_daily_template(self) -> str:
        return self._load_named_template(
            ["Daily.md", "daily.md", "Daily Note.md", "Daily Template.md"],
            DEFAULT_DAILY_TEMPLATE,
        )

    def load_weekly_template(self) -> str:
        return self._load_named_template(
            ["Weekly.md", "weekly.md", "Weekly Note.md", "Weekly Template.md"],
            DEFAULT_WEEKLY_TEMPLATE,
        )

    def load_monthly_template(self) -> str:
        return self._load_named_template(
            ["Monthly.md", "monthly.md", "Monthly Note.md", "Monthly Template.md"],
            DEFAULT_MONTHLY_TEMPLATE,
        )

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

    def _iter_daily_notes_in_range(self, start_date: date, end_date: date) -> list[tuple[date, str]]:
        selected: dict[date, tuple[bool, str]] = {}
        for rel in self.fs.list_markdown_files():
            fname = rel.rsplit("/", 1)[-1]
            m = DAILY_FILENAME_RE.match(fname)
            if not m:
                continue
            is_configured_daily = bool(self.daily_folder and rel == f"{self.daily_folder}/{fname}")
            is_flat_root_daily = rel == fname
            if not (is_configured_daily or is_flat_root_daily):
                continue
            try:
                d = date.fromisoformat(m.group(1))
            except ValueError:
                continue
            if not (start_date <= d <= end_date):
                continue
            prev = selected.get(d)
            if prev is None or (is_configured_daily and not prev[0]):
                selected[d] = (is_configured_daily, rel)

        return [(d, selected[d][1]) for d in sorted(selected.keys())]

    def collect_period_rollup(self, start_date: date, end_date: date) -> dict[str, Any]:
        """Aggregates Daily Note links, open/completed tasks, and active `#tags` across `[start_date, end_date]`."""
        total_span_days = max(1, (end_date - start_date).days + 1)
        daily_matches = self._iter_daily_notes_in_range(start_date, end_date)

        daily_notes: list[dict[str, Any]] = []
        open_tasks: list[dict[str, Any]] = []
        completed_items: list[dict[str, Any]] = []
        tag_counter: Counter[str] = Counter()

        for d, rel_path in daily_matches:
            outline = self.index.get_outline(rel_path)
            tasks = outline["tasks"]
            meta = self.index.get_note_metadata(rel_path)
            if meta:
                for tg in meta.get("tags", []):
                    if tg != "daily":
                        tag_counter[tg] += 1

            done_cnt = sum(1 for t in tasks if t["checked"])
            total_cnt = len(tasks)
            weekday_name = d.strftime("%A")
            link_target = rel_path[:-3] if rel_path.lower().endswith(".md") else rel_path
            daily_notes.append(
                {
                    "date": d.isoformat(),
                    "weekday": weekday_name,
                    "path": rel_path,
                    "wikilink": f"[[{link_target}|{d.isoformat()} ({weekday_name})]]",
                    "total_tasks": total_cnt,
                    "completed_tasks": done_cnt,
                }
            )
            for t in tasks:
                entry = {
                    "date": d.isoformat(),
                    "path": rel_path,
                    "line_number": t["line_number"],
                    "text": t["text"],
                    "wikilink": f"[[{link_target}|{d.isoformat()}]]",
                }
                if t["checked"]:
                    completed_items.append(entry)
                else:
                    open_tasks.append(entry)

        total_tasks = len(open_tasks) + len(completed_items)
        completed_count = len(completed_items)
        pct = round((completed_count / total_tasks) * 100.0, 1) if total_tasks > 0 else 0.0
        top_tags = [{"tag": tg, "count": cnt} for tg, cnt in tag_counter.most_common(8)]

        md_lines: list[str] = [
            ROLLUP_START_MARKER,
            (
                f"> [!NOTE] Period Telemetry ({start_date.isoformat()} → {end_date.isoformat()})\n"
                f"> **Days Logged:** `{len(daily_notes)}/{total_span_days}` · "
                f"**Tasks Completed:** `{completed_count}/{total_tasks}` (`{pct}%`)"
                + (
                    " · **Active Tags:** " + ", ".join(f"`#{t['tag']}` ({t['count']})" for t in top_tags)
                    if top_tags
                    else ""
                )
            ),
            "",
            "### Daily Notes Logged",
        ]

        if daily_notes:
            for dn in daily_notes:
                task_badge = (
                    f"{dn['completed_tasks']}/{dn['total_tasks']} tasks done"
                    if dn["total_tasks"] > 0
                    else "notes logged"
                )
                md_lines.append(f"- {dn['wikilink']} — {task_badge}")
        else:
            md_lines.append(f"- *No Daily Notes logged between {start_date.isoformat()} and {end_date.isoformat()} yet.*")

        md_lines.extend(["", "### Carry-Forward Open Tasks"])
        if open_tasks:
            for ot in open_tasks:
                md_lines.append(f"- [ ] {ot['text']} *(from {ot['wikilink']})*")
        else:
            md_lines.append("- *Zero open tasks carried forward from Daily Notes in this period.*")

        md_lines.extend(["", "### Completed Wins"])
        if completed_items:
            for ct in completed_items:
                md_lines.append(f"- [x] {ct['text']} *({ct['wikilink']})*")
        else:
            md_lines.append("- *No completed Daily Note tasks recorded yet.*")

        md_lines.append(ROLLUP_END_MARKER)
        markdown_block = "\n".join(md_lines)

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "total_span_days": total_span_days,
            "days_logged": len(daily_notes),
            "total_tasks": total_tasks,
            "completed_tasks": completed_count,
            "open_tasks_count": len(open_tasks),
            "completion_pct": pct,
            "top_tags": top_tags,
            "daily_notes": daily_notes,
            "open_tasks": open_tasks,
            "completed_task_items": completed_items,
            "markdown_block": markdown_block,
        }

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

    def get_or_create_weekly_note(
        self,
        spec: str = "this-week",
        create_if_missing: bool = True,
        refresh_rollup: bool = False,
        custom_template: str | None = None,
        now: datetime | None = None,
    ) -> tuple[NoteDocument, bool, dict[str, Any]]:
        iso_year, iso_week, monday, sunday = self.parse_week_spec(spec)
        period_id = f"{iso_year:04d}-W{iso_week:02d}"
        rollup = self.collect_period_rollup(monday, sunday)

        existing_path = self.find_existing_weekly_path(iso_year, iso_week)
        if existing_path is not None:
            if refresh_rollup:
                with self.fs.write_lock():
                    cur = self.fs.read_note(existing_path)
                    merged = _replace_or_append_rollup_block(cur.content, rollup["markdown_block"])
                    if merged != cur.content:
                        cur = self.fs.write_note(existing_path, merged, expected_etag=cur.etag)
                        self.index.index_file(cur.path)
                    return cur, False, {"period": period_id, "kind": "weekly", **rollup}
            return self.fs.read_note(existing_path), False, {"period": period_id, "kind": "weekly", **rollup}

        if not create_if_missing:
            raise NoteNotFoundError(f"Weekly note does not exist for {period_id}")

        rel_path = self.weekly_note_rel_path(iso_year, iso_week)
        tpl = custom_template if custom_template is not None else self.load_weekly_template()
        rendered = self.expand_template(
            tpl,
            target_date=monday,
            title=period_id,
            now=now,
            extra_tokens={
                "{{period}}": period_id,
                "{{start_date}}": monday.isoformat(),
                "{{end_date}}": sunday.isoformat(),
                "{{rollup_block}}": rollup["markdown_block"],
            },
        )
        if ROLLUP_START_MARKER not in rendered:
            rendered = _replace_or_append_rollup_block(rendered, rollup["markdown_block"])

        try:
            doc = self.fs.write_note(rel_path, rendered, create_only=True)
            self.index.index_file(doc.path)
            return doc, True, {"period": period_id, "kind": "weekly", **rollup}
        except ConcurrencyConflictError:
            return self.fs.read_note(rel_path), False, {"period": period_id, "kind": "weekly", **rollup}

    def get_or_create_monthly_note(
        self,
        spec: str = "this-month",
        create_if_missing: bool = True,
        refresh_rollup: bool = False,
        custom_template: str | None = None,
        now: datetime | None = None,
    ) -> tuple[NoteDocument, bool, dict[str, Any]]:
        year, month, first_day, last_day = self.parse_month_spec(spec)
        period_id = f"{year:04d}-{month:02d}"
        rollup = self.collect_period_rollup(first_day, last_day)

        existing_path = self.find_existing_monthly_path(year, month)
        if existing_path is not None:
            if refresh_rollup:
                with self.fs.write_lock():
                    cur = self.fs.read_note(existing_path)
                    merged = _replace_or_append_rollup_block(cur.content, rollup["markdown_block"])
                    if merged != cur.content:
                        cur = self.fs.write_note(existing_path, merged, expected_etag=cur.etag)
                        self.index.index_file(cur.path)
                    return cur, False, {"period": period_id, "kind": "monthly", **rollup}
            return self.fs.read_note(existing_path), False, {"period": period_id, "kind": "monthly", **rollup}

        if not create_if_missing:
            raise NoteNotFoundError(f"Monthly note does not exist for {period_id}")

        rel_path = self.monthly_note_rel_path(year, month)
        tpl = custom_template if custom_template is not None else self.load_monthly_template()
        rendered = self.expand_template(
            tpl,
            target_date=first_day,
            title=period_id,
            now=now,
            extra_tokens={
                "{{period}}": period_id,
                "{{start_date}}": first_day.isoformat(),
                "{{end_date}}": last_day.isoformat(),
                "{{rollup_block}}": rollup["markdown_block"],
            },
        )
        if ROLLUP_START_MARKER not in rendered:
            rendered = _replace_or_append_rollup_block(rendered, rollup["markdown_block"])

        try:
            doc = self.fs.write_note(rel_path, rendered, create_only=True)
            self.index.index_file(doc.path)
            return doc, True, {"period": period_id, "kind": "monthly", **rollup}
        except ConcurrencyConflictError:
            return self.fs.read_note(rel_path), False, {"period": period_id, "kind": "monthly", **rollup}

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

        # Enumerate ISO weeks touching any day of this calendar month
        seen_weeks: set[tuple[int, int]] = set()
        weeks_meta: list[dict[str, Any]] = []
        for day_num in range(1, days_in_month + 1):
            d = date(year, month, day_num)
            iso = d.isocalendar()
            key = (iso.year, iso.week)
            if key in seen_weeks:
                continue
            seen_weeks.add(key)
            monday = date.fromisocalendar(iso.year, iso.week, 1)
            sunday = monday + timedelta(days=6)
            existing_wk = self.find_existing_weekly_path(iso.year, iso.week)
            expected_wk = self.weekly_note_rel_path(iso.year, iso.week)
            weeks_meta.append(
                {
                    "period": f"{iso.year:04d}-W{iso.week:02d}",
                    "week_num": iso.week,
                    "start_date": monday.isoformat(),
                    "end_date": sunday.isoformat(),
                    "path": existing_wk or expected_wk,
                    "exists": existing_wk is not None,
                }
            )

        existing_mo = self.find_existing_monthly_path(year, month)
        expected_mo = self.monthly_note_rel_path(year, month)
        monthly_meta = {
            "period": f"{year:04d}-{month:02d}",
            "path": existing_mo or expected_mo,
            "exists": existing_mo is not None,
        }

        return {
            "year": year,
            "month": month,
            "days_in_month": days_in_month,
            "first_weekday_sun0": first_weekday,
            "daily_folder": self.daily_folder,
            "days": day_entries,
            "weeks": weeks_meta,
            "monthly_note": monthly_meta,
        }
