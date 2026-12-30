"""Regression test suite for Issue #11: static publisher DOM XSS & `</script>` guard, `publish: true/false` opt-in & stale HTML pruning, SVG `/media/raw` CSP sandbox, inline-code/URL `*` fidelity, media embed copying, and Tauri CSP."""

from __future__ import annotations

import json
from pathlib import Path
from fastapi.testclient import TestClient

from aim_md.main import create_app
from aim_md.markdown_index import MarkdownIndex
from aim_md.publish_engine import PublishEngine, _note_html_url_path
from aim_md.vault_fs import VaultFS


def test_publish_dom_xss_guard_svg_media_csp_sandbox_and_tauri_csp(tmp_path: Path) -> None:
    vault = tmp_path / "xss_vault"
    vault.mkdir()
    (vault / "evil.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        encoding="utf-8",
    )
    fs = VaultFS(vault)
    fs.write_note(
        "XSSNote.md",
        '---\ntitle: "<img src=x onerror=alert(1)>"\npublish: true\n---\n'
        '# <img src=x onerror=alert(1)>\n'
        'Payload `</script><script>alert(2)</script>` in body.\n',
    )
    idx = MarkdownIndex(vault)
    idx.sync_vault()

    out_dir = tmp_path / "xss_site"
    res = PublishEngine(fs, idx).export_site(out_dir)
    assert res["exported_notes"] == 1

    pub_js = (out_dir / "assets" / "aim-publish.js").read_text(encoding="utf-8")
    # Zero `innerHTML` usage in client search script, and `<` escaped as `\u003c` in serialized JSON!
    assert "innerHTML" not in pub_js
    assert "createElement('a')" in pub_js
    assert "textContent" in pub_js
    assert "</script>" not in pub_js
    assert "\\u003cimg src=x onerror=alert(1)\\u003e" in pub_js

    index_html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "<img src=x onerror=alert(1)>" not in index_html
    assert "Content-Security-Policy" in index_html

    # `/media/raw` serves `.svg` with `Content-Security-Policy: ... sandbox` and `X-Content-Type-Options: nosniff`
    app = create_app(config_path=tmp_path / "a.yaml", default_vault_path=vault, api_token="tok-xss-1234567890")
    with TestClient(app, headers={"Authorization": "Bearer tok-xss-1234567890"}) as client:
        vid = client.get("/api/health").json()["active_vault_id"]
        svg_res = client.get(f"/api/vaults/{vid}/media/raw", params={"path": "evil.svg"})
        assert svg_res.status_code == 200
        assert "sandbox" in svg_res.headers.get("content-security-policy", "")
        assert svg_res.headers.get("x-content-type-options") == "nosniff"

    # Tauri v2 config enforces a non-null CSP
    repo_root = Path(__file__).resolve().parents[2]
    tauri_cfg = json.loads((repo_root / "desktop" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    csp_val = tauri_cfg["app"]["security"]["csp"]
    assert isinstance(csp_val, str) and "default-src 'self'" in csp_val and "object-src 'none'" in csp_val


def test_publish_true_false_opt_in_and_stale_html_pruning_on_reexport(tmp_path: Path) -> None:
    vault = tmp_path / "optin_vault"
    (vault / "Docs").mkdir(parents=True)
    fs = VaultFS(vault)

    fs.write_note("PublicA.md", "---\npublish: true\n---\n# Public A\n")
    fs.write_note("PrivateDefault.md", "---\ntitle: Private By Default\n---\n# Secret Journal\n")
    fs.write_note("Docs/ExplicitNever.md", "---\npublish: false\ntags: [public]\n---\n# Explicitly Blocked\n")
    fs.write_note("Docs/FolderAllowed.md", "---\ntags: [public]\n---\n# Folder Allowed\n")

    idx = MarkdownIndex(vault)
    idx.sync_vault()
    pub = PublishEngine(fs, idx)
    out_dir = tmp_path / "optin_site"

    # 1. Default export without filters exports ONLY `publish: true` notes (`PublicA.md`)!
    r1 = pub.export_site(out_dir)
    assert r1["exported_notes"] == 1
    assert (out_dir / "notes" / "PublicA.html").is_file()
    assert not (out_dir / "notes" / "PrivateDefault.html").exists()
    assert not (out_dir / "notes" / "Docs" / "ExplicitNever.html").exists()

    # 2. Even when `filter_folder="Docs"`, ` filter_tag="public"`, or `publish_all=True`, `publish: false` is NEVER exported!
    r2 = pub.export_site(out_dir, filter_folder="Docs")
    assert r2["exported_notes"] == 1
    assert (out_dir / "notes" / "Docs" / "FolderAllowed.html").is_file()
    assert not (out_dir / "notes" / "Docs" / "ExplicitNever.html").exists()
    # Notice `PublicA.html` from r1 was pruned cleanly when r2 exported only `Docs/FolderAllowed.md`!
    assert not (out_dir / "notes" / "PublicA.html").exists()

    r3 = pub.export_site(out_dir, publish_all=True)
    assert r3["exported_notes"] == 3
    assert not (out_dir / "notes" / "Docs" / "ExplicitNever.html").exists()

    # 3. Flipping `PublicA.md` to `publish: false` and re-exporting deletes stale `PublicA.html` and removes it from JSON/JS!
    fs.write_note("PublicA.md", "---\npublish: false\n---\n# Now Private\n")
    r4 = pub.export_site(out_dir, publish_all=True)
    assert r4["exported_notes"] == 2
    assert r4["pruned_stale_files"] >= 1
    assert not (out_dir / "notes" / "PublicA.html").exists()
    assert "PublicA" not in (out_dir / "search-index.json").read_text(encoding="utf-8")
    assert "PublicA" not in (out_dir / "graph.json").read_text(encoding="utf-8")
    assert "PublicA" not in (out_dir / "assets" / "aim-publish.js").read_text(encoding="utf-8")


def test_publish_inline_code_url_asterisk_special_char_hrefs_media_embeds_and_heading_anchors(tmp_path: Path) -> None:
    vault = tmp_path / "fidelity_vault"
    (vault / "assets").mkdir(parents=True)
    (vault / "assets" / "diagram.png").write_bytes(b"\x89PNG\r\n\x1a\nFAKEPNG")

    assert _note_html_url_path("Notes/C# & Q? 100%.md") == "notes/Notes/C%23%20%26%20Q%3F%20100%25.html"

    fs = VaultFS(vault)
    fs.write_note(
        "C# & 100% + Guide.md",
        "---\npublish: true\n---\n## Deep Section\nTarget anchor content.\n",
    )
    fs.write_note(
        "index.md",
        "---\npublish: true\n---\n"
        "# Main Page\n"
        "Inline code with wikilink: `[[C# & 100% + Guide]]` and `*not italic*`.\n"
        "URL with asterisks: [Calc](https://example.com/2*3*4).\n"
        "Special wikilink with anchor: [[C# & 100% + Guide#Deep Section|Special Guide]].\n"
        "Relative md link: [RelLink](./C%23%20%26%20100%25%20%2B%20Guide.md#Deep Section).\n"
        "Embedded diagram: ![[diagram.png]]\n",
    )

    idx = MarkdownIndex(vault)
    idx.sync_vault()
    out_dir = tmp_path / "fidelity_site"
    res = PublishEngine(fs, idx).export_site(out_dir)
    assert res["exported_notes"] == 2

    root_html = (out_dir / "index.html").read_text(encoding="utf-8")
    # 1. Inline code preserved literally without turning `[[...]]` into `<a>` or `*...*` into `<em>`
    assert "<code>[[C# &amp; 100% + Guide]]</code>" in root_html
    assert "<code>*not italic*</code>" in root_html

    # 2. Asterisks in URL preserved intact (not broken into `<em>3</em>`)
    assert 'href="https://example.com/2*3*4"' in root_html

    # 3. Special `#`, `&`, `%`, `+` filename percent-encoded in href + `#deep-section` anchor
    assert "notes/C%23%20%26%20100%25%20%2B%20Guide.html#deep-section" in root_html

    # 4. Vault image embed copied to `media/assets/diagram.png` and rendered as `<img>`
    assert (out_dir / "media" / "assets" / "diagram.png").is_file()
    assert '<img class="pub-embed-img" src="media/assets/diagram.png"' in root_html

    # 5. Target note heading emitted `<h2 id="deep-section">`
    special_html = (out_dir / "notes" / "C# & 100% + Guide.html").read_text(encoding="utf-8")
    assert '<h2 id="deep-section">Deep Section</h2>' in special_html
