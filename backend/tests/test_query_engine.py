"""TDD test suite for native aim-query YAML DSL & Obsidian Dataview DQL compatibility."""

from __future__ import annotations

from pathlib import Path

from aim_md.markdown_index import MarkdownIndex
from aim_md.query_engine import QueryEngine


def _seed_query_vault(vault: Path) -> MarkdownIndex:
    vault.mkdir(parents=True, exist_ok=True)
    (vault / "Projects").mkdir()
    (vault / "Daily Notes").mkdir()

    (vault / "Projects" / "Alpha.md").write_text(
        "---\n"
        "title: Project Alpha\n"
        "status: active\n"
        "priority: 1\n"
        "owner: Brian\n"
        "tags: [project, sovereign]\n"
        "---\n"
        "# Project Alpha\n"
        "- [ ] Ship query parser #backend 📅 2026-12-30\n"
        "- [x] Lock spec\n",
        encoding="utf-8",
    )
    (vault / "Projects" / "Beta.md").write_text(
        "---\n"
        "title: Project Beta\n"
        "status: active\n"
        "priority: 3\n"
        "owner: Brian\n"
        "tags: [project, mobile]\n"
        "---\n"
        "# Project Beta\n"
        "- [ ] Build Android sync\n",
        encoding="utf-8",
    )
    (vault / "Projects" / "Legacy.md").write_text(
        "---\n"
        "title: Legacy Archive\n"
        "status: archived\n"
        "priority: 5\n"
        "tags: [archive]\n"
        "---\n"
        "# Legacy Archive\n",
        encoding="utf-8",
    )
    (vault / "Daily Notes" / "2026-12-28.md").write_text(
        "---\n"
        "date: 2026-12-28\n"
        "weekday: Monday\n"
        "tags: [daily]\n"
        "---\n"
        "# 2026-12-28\n"
        "- [ ] Review [[Alpha]]\n",
        encoding="utf-8",
    )

    idx = MarkdownIndex(vault)
    idx.sync_vault()
    return idx


def test_aim_query_yaml_table_cards_and_filters(tmp_path: Path) -> None:
    idx = _seed_query_vault(tmp_path / "vault")
    engine = QueryEngine(idx)

    yaml_query = """
view: table
from: Projects
where:
  status: active
  priority: ">= 1"
fields:
  - title
  - status
  - priority
  - tasks_open
sort: priority desc
limit: 5
"""
    res = engine.execute(yaml_query, syntax="aim-query")
    assert res["view"] == "table"
    assert res["columns"] == ["title", "status", "priority", "tasks_open"]
    assert len(res["rows"]) == 2
    assert res["rows"][0]["title"] == "Project Beta"
    assert res["rows"][0]["priority"] == 3
    assert res["rows"][1]["title"] == "Project Alpha"
    assert res["rows"][1]["tasks_open"] == 1

    cards_query = """
view: cards
tag: sovereign
fields: [title, owner, status]
"""
    cards_res = engine.execute(cards_query, syntax="aim-query")
    assert cards_res["view"] == "cards"
    assert len(cards_res["rows"]) == 1
    assert cards_res["rows"][0]["path"] == "Projects/Alpha.md"


def test_obsidian_dataview_dql_table_list_and_task_compatibility(tmp_path: Path) -> None:
    idx = _seed_query_vault(tmp_path / "vault")
    engine = QueryEngine(idx)

    dql_table = (
        'TABLE status, priority FROM "Projects" '
        'WHERE status = "active" AND priority >= 1 '
        "SORT priority ASC LIMIT 10"
    )
    res_tbl = engine.execute(dql_table, syntax="dataview")
    assert res_tbl["view"] == "table"
    assert [r["title"] for r in res_tbl["rows"]] == ["Project Alpha", "Project Beta"]

    dql_list = 'LIST FROM #daily WHERE weekday = "Monday"'
    res_list = engine.execute(dql_list, syntax="dataview")
    assert res_list["view"] == "list"
    assert len(res_list["rows"]) == 1
    assert res_list["rows"][0]["path"] == "Daily Notes/2026-12-28.md"

    dql_tasks = 'TASK FROM "Projects" WHERE !completed'
    res_tasks = engine.execute(dql_tasks, syntax="dataview")
    assert res_tasks["view"] == "tasks"
    assert len(res_tasks["tasks"]) == 2
    assert all(not t["checked"] for t in res_tasks["tasks"])
