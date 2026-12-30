"""Regression test suite for Issue #10: LanceDB ghost-note pruning & lossless chunking, QueryEngine 400/sort/bool/quote-safe DQL, CommonMark fences & Kanban sub-bullets/CRLF, Windows strftime guard, and URL-encoded chunked media Range 416."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from fastapi.testclient import TestClient

from aim_md.ai_assistant import AiVaultAssistant
from aim_md.kanban_engine import KanbanEngine
from aim_md.main import create_app
from aim_md.markdown_index import MarkdownIndex
from aim_md.query_engine import QueryEngine
from aim_md.semantic_search import SemanticSearchEngine, _chunk_markdown
from aim_md.vault_fs import VaultFS


def _embed_8d(texts: list[str]) -> list[list[float]]:
    out: list[list[float]] = []
    for t in texts:
        low = t.lower()
        vec = [
            1.0 if ("quantum" in low or "qubit" in low or "superposition" in low) else 0.05,
            1.0 if ("garden" in low or "tomato" in low) else 0.05,
            0.1, 0.1, 0.1, 0.1, 0.1, 0.1,
        ]
        n = math.sqrt(sum(v * v for v in vec))
        out.append([v / n for v in vec])
    return out


def test_lancedb_deleted_note_immediately_pruned_from_search_and_ai_rag_plus_lossless_chunking(tmp_path: Path) -> None:
    vault = tmp_path / "lance_ghost_vault"
    vault.mkdir()
    fs = VaultFS(vault)
    idx = MarkdownIndex(vault)
    fs.write_note("Ghost.md", "# Quantum Computing\nSuperposition of qubits enables search speedup.\n")
    fs.write_note("Alive.md", "# Backyard Garden\nPlant heirloom tomato seedlings in May.\n")
    idx.sync_vault()

    sem = SemanticSearchEngine(vault, idx, embed_fn=_embed_8d)
    sem.index_vault()
    ai = AiVaultAssistant(fs, idx, sem)

    # Before deletion, conceptual query "qubit" matches Ghost.md
    hits_before = sem.search("qubit", limit=5)
    assert any(r["path"] == "Ghost.md" for r in hits_before["results"])

    # Delete Ghost.md from VaultFS + MarkdownIndex -> MUST immediately disappear from SemanticSearch & AI ask_vault!
    fs.delete_note("Ghost.md")
    idx.remove_file("Ghost.md")

    hits_after = sem.search("qubit", limit=5)
    assert all(r["path"] != "Ghost.md" for r in hits_after["results"])

    rag_after = ai.ask_vault("qubit")
    assert all(c["path"] != "Ghost.md" for c in rag_after["citations"])

    # Oversized single-newline task list (>2,500 chars without `\n\n`) retains tail items past char 1,200!
    long_single_newline = "\n".join(f"- [ ] Checklist item number {i:03d} with extra padding text" for i in range(60))
    chunks = _chunk_markdown("LongList", long_single_newline, max_chars=800)
    assert len(chunks) >= 3
    assert any("item number 059" in c for c in chunks)


def test_query_engine_malformed_yaml_400_mixed_type_sort_none_last_bool_guard_and_quoted_dql(tmp_path: Path) -> None:
    vault = tmp_path / "q_vault"
    vault.mkdir()
    (vault / "N1.md").write_text("---\nscore: 10\nflag: true\nnote: \"Notes FROM 2026 WHERE SORT LIMIT\"\n---\n# N1\n", encoding="utf-8")
    (vault / "N2.md").write_text("---\nscore: \"alpha\"\nflag: 1\n---\n# N2\n", encoding="utf-8")
    (vault / "N3.md").write_text("---\nscore: true\nflag: false\n---\n# N3\n", encoding="utf-8")
    (vault / "N4_Missing.md").write_text("---\ntitle: Missing Score\n---\n# Missing Score\n", encoding="utf-8")

    idx = MarkdownIndex(vault)
    idx.sync_vault()
    qe = QueryEngine(idx)

    # Boolean `true` is NOT equal to numeric `1`!
    bool_eq = qe.execute("view: table\nwhere:\n  flag: true\nfields: [title, flag]", syntax="aim-query")
    assert [r["path"] for r in bool_eq["rows"]] == ["N1.md"]

    # Mixed bool / int / str / None SORT ASC and SORT DESC both succeed without TypeError and keep None LAST!
    asc_res = qe.execute("view: table\nsort: score asc\nfields: [score]", syntax="aim-query")
    desc_res = qe.execute("view: table\nsort: score desc\nfields: [score]", syntax="aim-query")
    assert asc_res["rows"][-1]["path"] == "N4_Missing.md"
    assert desc_res["rows"][-1]["path"] == "N4_Missing.md"

    # Quoted DQL string containing FROM / WHERE / SORT / LIMIT keywords is NOT split!
    quoted_dql = qe.execute(
        'TABLE note FROM "" WHERE note = "Notes FROM 2026 WHERE SORT LIMIT" SORT score DESC LIMIT 5',
        syntax="dataview",
    )
    assert [r["path"] for r in quoted_dql["rows"]] == ["N1.md"]

    # API returns HTTP 400 (never 500) on malformed YAML or invalid limit, and on invalid strftime directive
    app = create_app(config_path=tmp_path / "q.yaml", default_vault_path=vault, api_token="tok-q-123456789012")
    with TestClient(app, headers={"Authorization": "Bearer tok-q-123456789012"}) as client:
        vid = client.get("/api/health").json()["active_vault_id"]
        bad_yaml = client.post(f"/api/vaults/{vid}/query", json={"query": "view: [unclosed", "syntax": "aim-query"})
        assert bad_yaml.status_code == 400

        bad_limit = client.post(f"/api/vaults/{vid}/query", json={"query": "view: table\nlimit: nope", "syntax": "aim-query"})
        assert bad_limit.status_code == 400

        # Portable `{{date:%-d}}` succeeds on Windows & Linux, while invalid `{{date:%Q}}` returns 400 (not 500)
        ok_tpl = client.post(
            f"/api/vaults/{vid}/templates/expand",
            json={"template": "Day {{date:%-d}} — {{title}}", "date": "2026-12-05", "title": "Literal {{date:%Q}}"},
        )
        assert ok_tpl.status_code == 200
        assert ok_tpl.json()["rendered"] == "Day 5 — Literal {{date:%Q}}"

        bad_tpl = client.post(
            f"/api/vaults/{vid}/templates/expand",
            json={"template": "Bad {{date:%Q}}", "date": "2026-12-05"},
        )
        assert bad_tpl.status_code == 400


def test_commonmark_single_line_and_4backtick_fences_kanban_subbullets_crlf_and_backlink_isolation(tmp_path: Path) -> None:
    vault = tmp_path / "fence_vault"
    (vault / "ProjectA").mkdir(parents=True)
    (vault / "ProjectB").mkdir(parents=True)

    # Single-line ```inline``` at column 0 MUST NOT swallow headings/tasks/links below it; `` `[[Fake]]` `` stays masked!
    (vault / "Fences.md").write_text(
        "```inline_snippet```\n"
        "`` `[[FakeLink]]` ``\n"
        "## Real Heading After Single-Line Code\n"
        "- [ ] Real task #focus\n"
        "See [[ProjectA/index]].\n\n"
        "````markdown\n"
        "```python\n"
        "- [ ] Fenced task inside nested 3-backtick block\n"
        "```\n"
        "````\n"
        "Unrelated paragraph mentioning #other_tag.\n"
        "- [ ] Second task without focus tag\n",
        encoding="utf-8",
    )
    (vault / "ProjectA" / "index.md").write_text("# Index A\n", encoding="utf-8")
    (vault / "ProjectB" / "index.md").write_text("# Index B\n", encoding="utf-8")

    # Kanban board with 4-backtick nested fence, indented sub-bullets under a card, and CRLF line endings!
    kanban_crlf = (
        "---\r\n"
        "kanban-plugin: basic\r\n"
        "---\r\n"
        "## Backlog\r\n"
        "- [ ] Card Alpha\r\n"
        "  - Sub-bullet A1\r\n"
        "  - Sub-bullet A2\r\n"
        "````markdown\r\n"
        "```md\r\n"
        "## Fake Fenced Column\r\n"
        "- [ ] Fake Fenced Card\r\n"
        "```\r\n"
        "````\r\n"
        "\r\n"
        "## Doing\r\n"
        "- [ ] Card Beta\r\n"
    )
    (vault / "Kanban.md").write_bytes(kanban_crlf.encode("utf-8"))

    fs = VaultFS(vault)
    idx = MarkdownIndex(vault)
    idx.sync_vault()

    # 1. Single-line ```inline_snippet``` did NOT swallow `## Real Heading` or `- [ ] Real task`, and `` `[[FakeLink]]` `` was masked
    outline = idx.get_outline("Fences.md")
    assert [h["text"] for h in outline["headings"]] == ["Real Heading After Single-Line Code"]
    assert [t["text"] for t in outline["tasks"]] == ["Real task #focus", "Second task without focus tag"]

    # 2. Task tag filtering scopes inline `#other_tag` away from unrelated tasks
    focus_tasks = idx.list_tasks(tag="focus")
    assert len(focus_tasks) == 1
    assert focus_tasks[0]["text"] == "Real task #focus"
    other_tasks = idx.list_tasks(tag="other_tag")
    assert len(other_tasks) == 0

    # 3. Duplicate stem `index.md` backlink isolation: `[[ProjectA/index]]` links ONLY to `ProjectA/index.md`, NOT `ProjectB/index.md`!
    bl_a = idx.get_backlinks("ProjectA/index.md")
    bl_b = idx.get_backlinks("ProjectB/index.md")
    assert [b["source_path"] for b in bl_a["backlinks"]] == ["Fences.md"]
    assert bl_b["backlinks"] == []

    # 4. Kanban ignores `## Fake Fenced Column` inside 4-backtick nested fence, moves Card Alpha WITH its sub-bullets, and preserves CRLF!
    kb = KanbanEngine(fs, idx)
    board = kb.read_board("Kanban.md")
    assert [c["title"] for c in board["columns"]] == ["Backlog", "Doing"]
    assert len(board["columns"][0]["cards"]) == 1

    kb.add_card("Kanban.md", column_index=0, text="Card After Subbullets")
    raw_after_add = (vault / "Kanban.md").read_bytes()
    assert b"\r\n" in raw_after_add
    text_after_add = raw_after_add.decode("utf-8")
    assert text_after_add.index("Sub-bullet A2") < text_after_add.index("Card After Subbullets")

    alpha_line = kb.read_board("Kanban.md")["columns"][0]["cards"][0]["line_number"]
    kb.move_card("Kanban.md", card_line_number=alpha_line, target_column_index=1)
    moved_text = (vault / "Kanban.md").read_bytes().decode("utf-8")
    doing_section = moved_text.split("## Doing\r\n", 1)[1]
    assert "- [ ] Card Alpha\r\n  - Sub-bullet A1\r\n  - Sub-bullet A2" in doing_section


def test_media_special_char_url_encoding_malformed_range_416_and_fenced_toggle_task_guard(tmp_path: Path) -> None:
    vault = tmp_path / "media_special_vault"
    rec = vault / "Recordings"
    rec.mkdir(parents=True)
    special_wav = rec / "call #1 + 50% test.wav"
    with wave.open(str(special_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"".join(struct.pack("<h", i % 100) for i in range(400)))

    (vault / "CodeTask.md").write_text(
        "# Code\n```md\n- [ ] Do not toggle fenced checkbox\n```\n- [ ] Toggle real checkbox\n",
        encoding="utf-8",
    )

    app = create_app(config_path=tmp_path / "m.yaml", default_vault_path=vault, api_token="tok-m-123456789012")
    with TestClient(app, headers={"Authorization": "Bearer tok-m-123456789012"}) as client:
        vid = client.get("/api/health").json()["active_vault_id"]

        # `#`, `+`, `%` in filename are properly percent-encoded in `stream_url` so direct GET succeeds!
        insp = client.get(f"/api/vaults/{vid}/media/inspect", params={"path": "Recordings/call #1 + 50% test.wav"})
        assert insp.status_code == 200
        stream_url = insp.json()["stream_url"]
        assert "%23" in stream_url and "%2B" in stream_url and "%25" in stream_url

        stream_ok = client.get(stream_url)
        assert stream_ok.status_code == 200
        assert len(stream_ok.content) == special_wav.stat().st_size

        # Malformed Range header returns 416 Range Not Satisfiable (never silent 206!)
        bad_range = client.get(stream_url, headers={"Range": "bytes=abc-def"})
        assert bad_range.status_code == 416

        # Toggling fenced checkbox on line 3 returns HTTP 400, while real checkbox on line 5 succeeds!
        fenced_toggle = client.post(
            f"/api/vaults/{vid}/notes/toggle-task",
            json={"path": "CodeTask.md", "line_number": 3},
        )
        assert fenced_toggle.status_code == 400
        real_toggle = client.post(
            f"/api/vaults/{vid}/notes/toggle-task",
            json={"path": "CodeTask.md", "line_number": 5},
        )
        assert real_toggle.status_code == 200
        assert real_toggle.json()["tasks"][0]["checked"] is True
