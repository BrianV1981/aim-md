"""TDD test suite for incremental SQLite FTS5, wikilinks, frontmatter, tags & tasks."""

from __future__ import annotations

from pathlib import Path

from aim_md.markdown_index import MarkdownIndex


def test_parse_and_index_frontmatter_wikilinks_backlinks_tags_and_tasks(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "pages").mkdir()

    (vault / "Home.md").write_text(
        "---\n"
        "title: Sovereign Knowledge Hub\n"
        "tags:\n"
        "  - roadmap\n"
        "  - aim/core\n"
        "status: active\n"
        "---\n"
        "# Welcome to AIM MD\n\n"
        "Read [[architecture_and_master_plan#Storage|Master Blueprint]] and ![[diagram.png]].\n"
        "Inline tags: #sovereign #aim/pwa\n\n"
        "```python\n"
        "# [[fake_code_link]] and #not_a_tag inside code block\n"
        "color = '#00FFA3'\n"
        "```\n\n"
        "## Action Items\n"
        "- [ ] Ship Phase 1 MVP #launch 📅 2026-12-31\n"
        "- [x] Lock ADR-001 architecture\n",
        encoding="utf-8",
    )

    (vault / "pages" / "architecture_and_master_plan.md").write_text(
        "# Architecture (`aim-md`) & Master Plan\n\n"
        "Back-reference to [[Home]] and plain mention of Sovereign Knowledge Hub.\n"
        "## Storage\n"
        "Plain UTF-8 Markdown files on disk with LanceDB hybrid search.\n",
        encoding="utf-8",
    )

    idx = MarkdownIndex(vault)
    stats = idx.sync_vault()
    assert stats["indexed"] == 2
    assert (vault / ".aim-md" / "index.db").exists()

    # Verify frontmatter, tags, headings, tasks on Home.md
    meta = idx.get_note_metadata("Home.md")
    assert meta is not None
    assert meta["title"] == "Sovereign Knowledge Hub"
    assert meta["frontmatter"]["status"] == "active"
    assert sorted(meta["tags"]) == ["aim/core", "aim/pwa", "launch", "roadmap", "sovereign"]

    outline = idx.get_outline("Home.md")
    assert [h["text"] for h in outline["headings"]] == ["Welcome to AIM MD", "Action Items"]
    assert len(outline["tasks"]) == 2
    assert outline["tasks"][0]["checked"] is False
    assert outline["tasks"][0]["due_date"] == "2026-12-31"
    assert outline["tasks"][1]["checked"] is True

    # Verify inline code inside heading titles is preserved intact
    bp_meta = idx.get_note_metadata("pages/architecture_and_master_plan.md")
    assert bp_meta is not None
    assert bp_meta["title"] == "Architecture (`aim-md`) & Master Plan"

    # Verify stem-resolved wikilink & backlinks
    bp_backlinks = idx.get_backlinks("pages/architecture_and_master_plan.md")
    assert len(bp_backlinks["backlinks"]) == 1
    assert bp_backlinks["backlinks"][0]["source_path"] == "Home.md"
    assert bp_backlinks["backlinks"][0]["heading"] == "Storage"
    assert bp_backlinks["backlinks"][0]["alias"] == "Master Blueprint"

    # Verify unlinked mentions & incoming backlinks on Home.md
    home_backlinks = idx.get_backlinks("Home.md")
    assert len(home_backlinks["backlinks"]) == 1
    assert home_backlinks["backlinks"][0]["source_path"] == "pages/architecture_and_master_plan.md"

    # Verify code-fenced [[fake_code_link]] was NOT indexed
    graph = idx.get_graph()
    node_ids = {n["id"] for n in graph["nodes"]}
    assert "fake_code_link" not in node_ids
    assert "Home.md" in node_ids
    assert "pages/architecture_and_master_plan.md" in node_ids

    # Verify FTS5 full-text search
    hits = idx.search_fts("LanceDB hybrid")
    assert len(hits) >= 1
    assert hits[0]["path"] == "pages/architecture_and_master_plan.md"


def test_incremental_sync_skips_unchanged_and_prunes_deleted(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    a = vault / "A.md"
    b = vault / "B.md"
    a.write_text("# Note A\nAlpha token\n", encoding="utf-8")
    b.write_text("# Note B\nBravo token\n", encoding="utf-8")

    idx = MarkdownIndex(vault)
    first = idx.sync_vault()
    assert first["indexed"] == 2

    # Second sync with zero file changes should re-index 0 files
    second = idx.sync_vault()
    assert second["indexed"] == 0
    assert second["unchanged"] == 2

    # Delete B.md -> pruned from FTS and metadata
    b.unlink()
    third = idx.sync_vault()
    assert third["deleted"] == 1
    assert idx.get_note_metadata("B.md") is None
    assert idx.search_fts("Bravo") == []


def test_utf8_bom_frontmatter_and_underscore_stem_ranking(tmp_path: Path) -> None:
    vault = tmp_path / "bom_vault"
    vault.mkdir()
    (vault / "index.md").write_text(
        "\ufeff---\ntitle: BOM Hub\ntags: [sovereign, aim/core]\n---\n# Hub\nSee Demand Matrix.\n",
        encoding="utf-8",
    )
    (vault / "obsidian_plugin_demand_matrix.md").write_text(
        "# Empirical Obsidian Plugin Demand Matrix\nDetailed analysis.\n",
        encoding="utf-8",
    )

    idx = MarkdownIndex(vault)
    idx.sync_vault()

    meta = idx.get_note_metadata("index.md")
    assert meta is not None
    assert meta["title"] == "BOM Hub"
    assert sorted(meta["tags"]) == ["aim/core", "sovereign"]

    hits = idx.search_fts("Demand Matrix")
    assert hits[0]["path"] == "obsidian_plugin_demand_matrix.md"
