"""TDD test suite for Markdown-backed Kanban board parser & atomic card mutations."""

from __future__ import annotations

from pathlib import Path

from aim_md.kanban_engine import KanbanEngine
from aim_md.markdown_index import MarkdownIndex
from aim_md.vault_fs import VaultFS


def test_parse_move_add_and_preserve_obsidian_kanban_markdown(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    board_rel = "Boards/Sprint.md"

    fs = VaultFS(vault)
    fs.write_note(
        board_rel,
        "---\n"
        "kanban-plugin: basic\n"
        "tags: [board]\n"
        "---\n\n"
        "## Backlog\n"
        "- [ ] Build Dataview query engine #phase2 📅 2026-12-30\n"
        "- [ ] Package Tauri v2 desktop app #desktop\n\n"
        "## In Progress\n"
        "- [ ] Wire aim-recorder v2.1 audio player #media\n\n"
        "## Done\n"
        "- [x] Ship Phase 1 MVP\n\n"
        "%% kanban:settings\n"
        '{"kanban-plugin":"basic"}\n'
        "%%\n",
    )
    idx = MarkdownIndex(vault)
    idx.sync_vault()

    kanban = KanbanEngine(fs, idx)
    board = kanban.read_board(board_rel)
    assert board["is_kanban"] is True
    assert [c["title"] for c in board["columns"]] == ["Backlog", "In Progress", "Done"]
    assert len(board["columns"][0]["cards"]) == 2
    assert board["columns"][0]["cards"][0]["due_date"] == "2026-12-30"

    # Move first Backlog card -> In Progress (column index 1)
    first_card_line = board["columns"][0]["cards"][0]["line_number"]
    moved = kanban.move_card(
        board_rel,
        card_line_number=first_card_line,
        target_column_index=1,
        target_position=0,
        expected_etag=board["etag"],
    )
    assert len(moved["columns"][0]["cards"]) == 1
    assert len(moved["columns"][1]["cards"]) == 2
    assert "Build Dataview query engine" in moved["columns"][1]["cards"][0]["text"]

    # Add a new card to Backlog (column index 0)
    added = kanban.add_card(
        board_rel,
        column_index=0,
        text="Write Tauri smoke test #qa",
        expected_etag=moved["etag"],
    )
    assert len(added["columns"][0]["cards"]) == 2
    assert any("Write Tauri smoke test" in c["text"] for c in added["columns"][0]["cards"])

    # Verify YAML frontmatter and trailing %% kanban:settings %% block survived intact!
    raw_after = fs.read_note(board_rel).content
    assert "kanban-plugin: basic" in raw_after
    assert "%% kanban:settings" in raw_after
