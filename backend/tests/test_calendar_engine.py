"""TDD test suite for YYYY-MM-DD.md Daily Notes & dynamic template expansion."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import pytest

from aim_md.calendar_engine import CalendarEngine
from aim_md.markdown_index import MarkdownIndex
from aim_md.vault_fs import VaultFS


def test_template_expansion_and_daily_note_creation(tmp_path: Path) -> None:
    vault = tmp_path / "calendar_vault"
    vault.mkdir()
    (vault / "Templates").mkdir()
    (vault / "Templates" / "Daily.md").write_text(
        "---\n"
        "date: {{date}}\n"
        "weekday: {{weekday}}\n"
        "---\n"
        "# {{title}} ({{weekday}})\n"
        "Captured at {{time}}\n\n"
        "## Tasks\n"
        "- [ ] Morning triage\n",
        encoding="utf-8",
    )

    fs = VaultFS(vault)
    idx = MarkdownIndex(vault)
    cal = CalendarEngine(fs, idx, daily_folder="Daily Notes", templates_folder="Templates")

    fixed_now = datetime(2026, 12, 28, 9, 45)
    note, created = cal.get_or_create_daily_note(
        date(2026, 12, 28),
        create_if_missing=True,
        now=fixed_now,
    )
    assert created is True
    assert note.path == "Daily Notes/2026-12-28.md"
    assert "weekday: Monday" in note.content
    assert "# 2026-12-28 (Monday)" in note.content
    assert "Captured at 09:45" in note.content

    # Subsequent call is idempotent and preserves user edits
    fs.write_note(note.path, note.content + "- [x] Shipped engine\n", expected_etag=note.etag)
    idx.index_file(note.path)

    again, created_again = cal.get_or_create_daily_note(date(2026, 12, 28))
    assert created_again is False
    assert "Shipped engine" in again.content

    # Month view reports note presence and task stats
    month = cal.get_month_view(2026, 12)
    assert month["year"] == 2026
    assert month["month"] == 12
    assert "2026-12-28" in month["days"]
    day_info = month["days"]["2026-12-28"]
    assert day_info["path"] == "Daily Notes/2026-12-28.md"
    assert day_info["total_tasks"] == 2
    assert day_info["completed_tasks"] == 1


def test_flat_aim_calendar_root_layout_detection(tmp_path: Path) -> None:
    vault = tmp_path / "aim_calendar_flat"
    vault.mkdir()
    (vault / "2026-12-25.md").write_text("# 2026-12-25\nCall log summary\n", encoding="utf-8")

    fs = VaultFS(vault)
    idx = MarkdownIndex(vault)
    idx.sync_vault()
    cal = CalendarEngine(fs, idx, daily_folder="")

    month = cal.get_month_view(2026, 12)
    assert "2026-12-25" in month["days"]
    assert month["days"]["2026-12-25"]["path"] == "2026-12-25.md"

    with pytest.raises(ValueError):
        cal.parse_date("2026-99-99")
