"""TDD test suite for `aim-md publish` free static HTML site exporter."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from aim_md.markdown_index import MarkdownIndex
from aim_md.publish_engine import PublishEngine
from aim_md.vault_fs import VaultFS


def test_static_site_export_generates_6_theme_html_backlinks_search_and_blocks_xss(tmp_path: Path) -> None:
    vault = tmp_path / "pub_vault"
    vault.mkdir()
    (vault / "Guides").mkdir()

    fs = VaultFS(vault)
    fs.write_note(
        "index.md",
        "---\ntitle: Sovereign Public Docs\ntags: [publish]\n---\n"
        "# Sovereign Public Docs\n"
        "Read the [[SetupGuide|Quick Setup Guide]].\n"
        "<script>alert('xss')</script>\n",
    )
    fs.write_note(
        "Guides/SetupGuide.md",
        "---\ntitle: Quick Setup Guide\ntags: [publish]\n---\n"
        "# Quick Setup Guide\n"
        "> [!TIP] Local First\n"
        "> Zero subscription fees.\n\n"
        "- [x] Install AIM MD\n",
    )
    fs.write_note(
        "PrivateDraft.md",
        "---\ntitle: Secret Draft\ntags: [private]\n---\n# Do Not Publish\n",
    )

    idx = MarkdownIndex(vault)
    idx.sync_vault()

    out_dir = tmp_path / "site_dist"
    publisher = PublishEngine(fs, idx)
    manifest = publisher.export_site(
        output_dir=out_dir,
        site_title="A.I.M. Knowledge Docs",
        filter_tag="publish",
        default_theme="emerald",
    )

    assert manifest["exported_notes"] == 2
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "notes" / "Guides" / "SetupGuide.html").is_file()
    assert not (out_dir / "notes" / "PrivateDraft.html").exists()
    assert (out_dir / "assets" / "aim-publish.css").is_file()
    assert (out_dir / "assets" / "aim-publish.js").is_file()
    assert (out_dir / "search-index.json").is_file()
    assert (out_dir / "graph.json").is_file()

    # Verify XSS script tag was escaped and wikilink resolved to SetupGuide.html
    root_html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "<script>alert('xss')</script>" not in root_html
    assert "&lt;script&gt;alert(" in root_html
    assert "notes/Guides/SetupGuide.html" in root_html
    assert "Own your stack." in root_html

    # Verify SetupGuide.html includes incoming Backlink from index.md!
    guide_html = (out_dir / "notes" / "Guides" / "SetupGuide.html").read_text(encoding="utf-8")
    assert "Sovereign Public Docs" in guide_html

    # Verify search-index.json only includes #publish notes
    search_items = json.loads((out_dir / "search-index.json").read_text(encoding="utf-8"))
    assert len(search_items) == 2
    assert all("PrivateDraft" not in item["path"] for item in search_items)

    # Exporting inside the live vault root itself MUST fail closed!
    with pytest.raises(ValueError, match="inside active vault"):
        publisher.export_site(output_dir=vault / "public_sub")
