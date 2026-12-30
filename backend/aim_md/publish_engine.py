"""`aim-md publish` — Zero-Paywall 6-Theme Emerald Matrix Static Site Exporter ($0 Forever)."""

from __future__ import annotations

import html
import json
import os
import posixpath
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote, unquote

from aim_md.markdown_index import (
    FRONTMATTER_RE,
    MULTI_INLINE_CODE_RE,
    MarkdownIndex,
    _slugify_heading,
    is_commonmark_fence_close,
    is_commonmark_fence_open,
)
from aim_md.media_bridge import MediaBridge
from aim_md.vault_fs import NoteNotFoundError, PathContainmentError, VaultFS


PUBLISH_MANIFEST_FILENAME = ".aim-publish-manifest.json"

PUBLISH_CSS = """
:root, [data-aim-theme="emerald"] {
  --bg: #050505; --panel: #080b0a; --card: #0d1110; --active: #0a1d16;
  --border: rgba(255,255,255,0.12); --accent: #00ffa3; --accent2: #00b8ff;
  --text: #f3f4f6; --muted: #9ca3af; --grid: rgba(255,255,255,0.028);
}
[data-aim-theme="oled"] {
  --bg: #000000; --panel: #020202; --card: #0b0b0c; --active: #061b13;
  --border: rgba(255,255,255,0.16); --accent: #00ffa3; --accent2: #00b8ff;
  --text: #ffffff; --muted: #a3a3a3; --grid: rgba(255,255,255,0.02);
}
[data-aim-theme="light"] {
  --bg: #f8fafc; --panel: #ffffff; --card: #ffffff; --active: rgba(4,120,87,0.08);
  --border: #cbd5e1; --accent: #047857; --accent2: #0369a1;
  --text: #09090b; --muted: #475569; --grid: rgba(15,23,42,0.04);
}
[data-aim-theme="navy"] {
  --bg: #050a14; --panel: #080f1e; --card: #0b162c; --active: rgba(255,87,34,0.12);
  --border: #2a4a7f; --accent: #ff5722; --accent2: #38bdf8;
  --text: #e2e8f0; --muted: #94a3b8; --grid: rgba(59,130,246,0.045);
}
[data-aim-theme="cyber"] {
  --bg: #07050f; --panel: #0d0918; --card: #120d22; --active: rgba(168,85,247,0.13);
  --border: rgba(168,85,247,0.38); --accent: #a855f7; --accent2: #22d3ee;
  --text: #f5f3ff; --muted: #b4a9d1; --grid: rgba(168,85,247,0.05);
}
[data-aim-theme="amber"] {
  --bg: #090704; --panel: #110d07; --card: #181208; --active: rgba(245,158,11,0.12);
  --border: rgba(245,158,11,0.35); --accent: #f59e0b; --accent2: #38bdf8;
  --text: #fef3c7; --muted: #cbb890; --grid: rgba(245,158,11,0.04);
}
* { box-sizing: border-box; }
body {
  margin: 0; font-family: 'Inter', system-ui, sans-serif;
  background-color: var(--bg); color: var(--text);
  background-image: linear-gradient(to right, var(--grid) 1px, transparent 1px),
                    linear-gradient(to bottom, var(--grid) 1px, transparent 1px);
  background-size: 40px 40px;
}
.pub-top {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 12px 20px; background: var(--panel); border-bottom: 1px solid var(--border);
}
.pub-brand { font-family: monospace; font-weight: 800; color: var(--accent); text-decoration: none; }
.pub-layout { display: grid; grid-template-columns: 260px minmax(0, 1fr); min-height: calc(100vh - 54px); }
.pub-nav { background: var(--panel); border-right: 1px solid var(--border); padding: 16px; }
.pub-nav a {
  display: block; padding: 6px 10px; border-radius: 7px; color: var(--muted);
  text-decoration: none; font-size: 13.5px; margin-bottom: 3px;
}
.pub-nav a:hover, .pub-nav a.active { background: var(--active); color: var(--accent); font-weight: 600; }
.pub-main { max-width: 820px; width: 100%; margin: 0 auto; padding: 32px 28px 72px; line-height: 1.7; }
.pub-wikilink, a { color: var(--accent); text-decoration: none; }
.pub-wikilink:hover, a:hover { text-decoration: underline; }
.pub-embed-img { max-width: 100%; height: auto; border-radius: 10px; border: 1px solid var(--border); margin: 10px 0; }
.pub-embed-audio { width: 100%; margin: 10px 0; }
.pub-tag {
  display: inline-block; padding: 2px 8px; border-radius: 999px; font-family: monospace;
  font-size: 11px; background: var(--active); color: var(--accent); border: 1px solid var(--accent);
  margin-right: 5px;
}
.pub-callout {
  background: var(--card); border: 1px solid var(--border); border-left: 3px solid var(--accent);
  border-radius: 10px; padding: 12px 16px; margin: 14px 0;
}
.pub-callout-title { font-family: monospace; font-weight: 700; color: var(--accent); margin-bottom: 4px; }
pre {
  background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  padding: 14px; overflow-x: auto; font-family: monospace; font-size: 13px;
}
code { font-family: monospace; color: var(--accent2); }
table { width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 13.5px; }
th, td { border: 1px solid var(--border); padding: 8px 10px; text-align: left; }
th { background: var(--card); color: var(--accent); font-family: monospace; }
.pub-backlinks { margin-top: 42px; padding-top: 18px; border-top: 1px solid var(--border); }
.pub-footer { margin-top: 36px; font-size: 12px; color: var(--muted); font-family: monospace; }
.pub-search {
  background: var(--card); color: var(--text); border: 1px solid var(--border);
  border-radius: 8px; padding: 6px 10px; font-size: 13px; width: 240px;
}
.pub-select {
  background: var(--card); color: var(--text); border: 1px solid var(--border);
  border-radius: 8px; padding: 5px 8px; font-family: monospace; font-size: 12px;
}
@media (max-width: 760px) { .pub-layout { grid-template-columns: 1fr; } .pub-nav { border-right: none; border-bottom: 1px solid var(--border); } }
"""

PUBLISH_JS = """
(function() {
  var rootEl = document.documentElement;
  var rootPrefix = rootEl.getAttribute('data-aim-root-prefix') || '';
  var saved = localStorage.getItem('aim-pub-theme') || rootEl.getAttribute('data-aim-theme') || 'emerald';
  rootEl.setAttribute('data-aim-theme', saved);

  function isSafeRelativeHref(href) {
    if (typeof href !== 'string' || !href) return false;
    if (href.indexOf('//') === 0 || href.indexOf('/') === 0 || href.indexOf('\\\\') !== -1) return false;
    if (/^[A-Za-z][A-Za-z0-9+.-]*:/i.test(href)) return false;
    return true;
  }

  window.addEventListener('DOMContentLoaded', function() {
    var sel = document.getElementById('aim-theme-select');
    if (sel) {
      sel.value = saved;
      sel.addEventListener('change', function() {
        rootEl.setAttribute('data-aim-theme', sel.value);
        localStorage.setItem('aim-pub-theme', sel.value);
      });
    }
    var searchInput = document.getElementById('aim-pub-search');
    var resultsBox = document.getElementById('aim-pub-results');
    if (searchInput && resultsBox && Array.isArray(window.AIM_SEARCH_INDEX)) {
      searchInput.addEventListener('input', function() {
        var q = searchInput.value.trim().toLowerCase();
        resultsBox.textContent = '';
        if (!q) return;
        var hits = window.AIM_SEARCH_INDEX.filter(function(it) {
          var t = String(it.title || '').toLowerCase();
          var b = String(it.body || '').toLowerCase();
          return t.indexOf(q) !== -1 || b.indexOf(q) !== -1;
        }).slice(0, 8);
        hits.forEach(function(h) {
          if (!isSafeRelativeHref(h.href)) return;
          var link = document.createElement('a');
          link.setAttribute('href', rootPrefix + h.href);
          link.textContent = String(h.title || h.path || '');
          resultsBox.appendChild(link);
        });
      });
    }
  });
})();
"""


def _strip_md_extension(md_rel_path: str) -> str:
    low = md_rel_path.lower()
    if low.endswith(".markdown"):
        return md_rel_path[:-9]
    if low.endswith(".md"):
        return md_rel_path[:-3]
    return md_rel_path


def _note_html_fs_rel_path(md_rel_path: str) -> str:
    return f"notes/{_strip_md_extension(md_rel_path)}.html"


def _encode_rel_url_path(fs_rel_path: str) -> str:
    return "/".join(quote(seg, safe="-_.~") for seg in fs_rel_path.split("/"))


def _note_html_url_path(md_rel_path: str) -> str:
    return _encode_rel_url_path(_note_html_fs_rel_path(md_rel_path))


def _relative_prefix_to_root(html_rel_path: str) -> str:
    depth = html_rel_path.count("/")
    if depth == 0:
        return ""
    return "../" * depth


def _safe_js_json_literal(data: Any) -> str:
    """Serializes JSON while escaping `<`, `>`, `&`, U+2028, and U+2029 so `</script>` can never break out."""
    raw = json.dumps(data, ensure_ascii=False)
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _parse_frontmatter_publish_flag(frontmatter: dict[str, Any] | None) -> bool | None:
    if not isinstance(frontmatter, dict):
        return None
    for k, val in frontmatter.items():
        if str(k).strip().lower() == "publish":
            if val is None:
                return None
            if isinstance(val, bool):
                return val
            if isinstance(val, (int, float)):
                return bool(val)
            s = str(val).strip().lower()
            if s in ("true", "yes", "1", "on"):
                return True
            if s in ("false", "no", "0", "off"):
                return False
            return bool(s)
    return None


class PublishEngine:
    """Exports plain `.md` vaults into standalone 6-theme static HTML sites ($0 Obsidian Publish replacement)."""

    def __init__(self, vault_fs: VaultFS, markdown_index: MarkdownIndex) -> None:
        self.fs = vault_fs
        self.index = markdown_index
        self.media = MediaBridge(vault_fs)

    def _prune_stale_managed_outputs(self, out_root: Path, current_managed: set[str]) -> int:
        manifest_file = out_root / PUBLISH_MANIFEST_FILENAME
        if not manifest_file.is_file():
            return 0
        try:
            prev_data = json.loads(manifest_file.read_text(encoding="utf-8"))
            prev_files = prev_data.get("managed_files") if isinstance(prev_data, dict) else None
            if not isinstance(prev_files, list):
                return 0
        except Exception:
            return 0

        pruned = 0
        for rel_item in prev_files:
            if not isinstance(rel_item, str) or rel_item in current_managed:
                continue
            norm = rel_item.replace("\\", "/").lstrip("/")
            if not (norm.startswith("notes/") or norm.startswith("media/")):
                continue
            candidate = Path(os.path.realpath(str(out_root / norm)))
            try:
                candidate.relative_to(out_root)
            except ValueError:
                continue
            if candidate.is_file():
                try:
                    candidate.unlink()
                    pruned += 1
                except OSError:
                    pass
                parent = candidate.parent
                while parent != out_root and parent.name not in ("notes", "media"):
                    try:
                        parent.rmdir()
                    except OSError:
                        break
                    parent = parent.parent
        return pruned

    def export_site(
        self,
        output_dir: Path | str,
        site_title: str = "A.I.M. MD Knowledge Base",
        filter_tag: str | None = None,
        filter_folder: str | None = None,
        default_theme: str = "emerald",
        publish_all: bool = False,
        protected_roots: Iterable[Path] = (),
    ) -> dict[str, Any]:
        out_root = Path(os.path.realpath(str(Path(output_dir).expanduser())))
        if out_root.parent == out_root:
            raise ValueError(f"Output directory cannot be filesystem root ({out_root}).")
        home_root = Path(os.path.realpath(str(Path.home())))
        if out_root == home_root or out_root in home_root.parents:
            raise ValueError(f"Output directory cannot overwrite home or system ancestor directory ({out_root}).")
        app_root = Path(os.path.realpath(str(Path(__file__).resolve().parents[2])))
        if (app_root / "backend").is_dir() and (
            out_root == app_root or app_root in out_root.parents or out_root in app_root.parents
        ):
            raise ValueError(f"Output directory cannot overlap aim-md application root ({app_root}).")
        if out_root == self.fs.root or self.fs.root in out_root.parents:
            raise ValueError(f"Output directory cannot be inside active vault root ({self.fs.root}).")
        if out_root in self.fs.root.parents:
            raise ValueError(f"Output directory cannot be an ancestor of active vault root ({self.fs.root}).")
        for extra_root in protected_roots:
            canon_extra = Path(os.path.realpath(str(extra_root)))
            if out_root == canon_extra or canon_extra in out_root.parents or out_root in canon_extra.parents:
                raise ValueError(f"Output directory cannot overlap registered vault ({canon_extra}).")

        self.index.sync_vault()
        all_notes = self.index.list_notes_for_query()

        clean_tag = filter_tag.strip().lstrip("#").lower() if filter_tag and filter_tag.strip() else None
        clean_folder = (
            filter_folder.strip().strip("/\\").replace("\\", "/").lower()
            if filter_folder and filter_folder.strip()
            else None
        )
        require_explicit_opt_in = (clean_tag is None) and (clean_folder is None) and (not publish_all)

        selected_notes: list[dict[str, Any]] = []
        for n in all_notes:
            pub_flag = _parse_frontmatter_publish_flag(n.get("frontmatter"))
            # CRITICAL (MD-007): `publish: false` ALWAYS blocks export regardless of tag, folder, or `publish_all`!
            if pub_flag is False:
                continue
            if require_explicit_opt_in and pub_flag is not True:
                continue
            if clean_folder and not n["path"].lower().startswith(f"{clean_folder}/"):
                continue
            if clean_tag:
                note_tags_low = [t.lower() for t in n.get("tags", [])]
                if not any(nt == clean_tag or nt.startswith(f"{clean_tag}/") for nt in note_tags_low):
                    continue
            selected_notes.append(n)

        published_by_path: dict[str, dict[str, Any]] = {n["path"]: n for n in selected_notes}
        stem_lookup: dict[str, str] = {}
        for n in selected_notes:
            stem_lookup.setdefault(n["stem"].lower(), n["path"])
            stem_lookup[n["path"].lower()] = n["path"]
            stripped_p = _strip_md_extension(n["path"]).lower()
            stem_lookup[stripped_p] = n["path"]

        (out_root / "assets").mkdir(parents=True, exist_ok=True)
        (out_root / "assets" / "aim-publish.css").write_text(PUBLISH_CSS.strip(), encoding="utf-8")

        search_entries: list[dict[str, str]] = []
        for n in selected_notes:
            doc = self.fs.read_note(n["path"])
            body_clean = FRONTMATTER_RE.sub("", doc.content).strip()
            search_entries.append({
                "path": n["path"],
                "title": n["title"],
                "href": _note_html_url_path(n["path"]),
                "body": body_clean[:1500],
            })

        (out_root / "search-index.json").write_text(
            json.dumps(search_entries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        safe_js_index = _safe_js_json_literal(search_entries)
        (out_root / "assets" / "aim-publish.js").write_text(
            f"window.AIM_SEARCH_INDEX = {safe_js_index};\n{PUBLISH_JS.strip()}\n",
            encoding="utf-8",
        )

        # Filtered knowledge graph containing only published notes
        full_graph = self.index.get_graph()
        pub_ids = set(published_by_path.keys())
        pub_graph = {
            "nodes": [nd for nd in full_graph["nodes"] if nd["id"] in pub_ids],
            "edges": [
                ed for ed in full_graph["edges"] if ed["source"] in pub_ids and ed["target"] in pub_ids
            ],
        }
        (out_root / "graph.json").write_text(json.dumps(pub_graph, indent=2), encoding="utf-8")

        home_note = next(
            (
                n
                for n in selected_notes
                if Path(n["path"]).name.lower() in ("index.md", "home.md", "readme.md")
            ),
            selected_notes[0] if selected_notes else None,
        )

        managed_files: set[str] = set()

        for n in selected_notes:
            html_fs_rel = _note_html_fs_rel_path(n["path"])
            page_file = out_root / html_fs_rel
            page_file.parent.mkdir(parents=True, exist_ok=True)
            rendered = self._render_note_page(
                note=n,
                html_rel_path=html_fs_rel,
                out_root=out_root,
                managed_files=managed_files,
                site_title=site_title,
                default_theme=default_theme,
                selected_notes=selected_notes,
                published_by_path=published_by_path,
                stem_lookup=stem_lookup,
            )
            page_file.write_text(rendered, encoding="utf-8")
            managed_files.add(html_fs_rel)

        if home_note is not None:
            root_html = self._render_note_page(
                note=home_note,
                html_rel_path="index.html",
                out_root=out_root,
                managed_files=managed_files,
                site_title=site_title,
                default_theme=default_theme,
                selected_notes=selected_notes,
                published_by_path=published_by_path,
                stem_lookup=stem_lookup,
            )
        else:
            root_html = self._wrap_shell(
                page_title=site_title,
                site_title=site_title,
                root_prefix="",
                default_theme=default_theme,
                active_path="",
                selected_notes=[],
                body_html="<h1>No Notes Matched Export Filter</h1>",
            )
        (out_root / "index.html").write_text(root_html, encoding="utf-8")

        pruned_stale = self._prune_stale_managed_outputs(out_root, managed_files)
        (out_root / PUBLISH_MANIFEST_FILENAME).write_text(
            json.dumps(
                {
                    "version": 1,
                    "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "managed_files": sorted(managed_files),
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        return {
            "output_dir": str(out_root),
            "site_title": site_title,
            "exported_notes": len(selected_notes),
            "pruned_stale_files": pruned_stale,
            "index_html": str(out_root / "index.html"),
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    def _copy_and_resolve_media_embed(
        self,
        target: str,
        source_note_path: str,
        out_root: Path,
        root_prefix: str,
        managed_files: set[str],
    ) -> tuple[str, str] | None:
        """Copies a referenced vault image/audio embed into `out_root/media/` and returns `(kind, encoded_href)`."""
        try:
            abs_media = self.media.resolve_media_path(target, source_note_path=source_note_path)
            _mime, kind = self.media.get_mime_and_kind(abs_media)
        except (NoteNotFoundError, PathContainmentError, ValueError):
            return None

        vault_rel = self.fs.to_rel_posix(abs_media)
        dest_rel = f"media/{vault_rel}"
        dest_abs = out_root / dest_rel
        dest_abs.parent.mkdir(parents=True, exist_ok=True)
        if not dest_abs.exists() or dest_abs.stat().st_size != abs_media.stat().st_size:
            shutil.copy2(abs_media, dest_abs)
        managed_files.add(dest_rel)
        return kind, f"{root_prefix}{_encode_rel_url_path(dest_rel)}"

    def _resolve_relative_md_href(
        self,
        raw_url: str,
        source_note_path: str,
        root_prefix: str,
        published_by_path: dict[str, dict[str, Any]],
        stem_lookup: dict[str, str],
    ) -> str | None:
        path_part, _, frag_part = raw_url.partition("#")
        unquoted = unquote(path_part.strip()).replace("\\", "/")
        if not unquoted:
            return f"#{quote(_slugify_heading(unquote(frag_part)), safe='-_.~')}" if frag_part else None
        low_unquoted = unquoted.lower()
        if not (low_unquoted.endswith(".md") or low_unquoted.endswith(".markdown")):
            return None

        source_dir = posixpath.dirname(source_note_path)
        joined = posixpath.normpath(posixpath.join(source_dir, unquoted)) if source_dir else posixpath.normpath(unquoted)
        joined = joined.lstrip("/")
        if joined.startswith(".."):
            return None

        resolved_note = published_by_path.get(joined)
        resolved_path = resolved_note["path"] if resolved_note else stem_lookup.get(joined.lower())
        if not resolved_path:
            return None

        href = f"{root_prefix}{_note_html_url_path(resolved_path)}"
        if frag_part:
            slug = _slugify_heading(unquote(frag_part))
            if slug:
                href = f"{href}#{quote(slug, safe='-_.~')}"
        return href

    def _render_note_page(
        self,
        note: dict[str, Any],
        html_rel_path: str,
        out_root: Path,
        managed_files: set[str],
        site_title: str,
        default_theme: str,
        selected_notes: list[dict[str, Any]],
        published_by_path: dict[str, dict[str, Any]],
        stem_lookup: dict[str, str],
    ) -> str:
        root_prefix = _relative_prefix_to_root(html_rel_path)
        doc = self.fs.read_note(note["path"])
        body_md = FRONTMATTER_RE.sub("", doc.content)

        tags_html = "".join(
            f'<span class="pub-tag">#{html.escape(tg)}</span>' for tg in note.get("tags", [])
        )
        tags_bar = f'<div style="margin-bottom:14px">{tags_html}</div>' if tags_html else ""

        content_html = self._markdown_to_safe_html(
            body_md,
            source_note_path=note["path"],
            out_root=out_root,
            managed_files=managed_files,
            root_prefix=root_prefix,
            published_by_path=published_by_path,
            stem_lookup=stem_lookup,
        )

        # Incoming backlinks restricted strictly to published notes
        bl_data = self.index.get_backlinks(note["path"])
        pub_backlinks = [
            bl for bl in bl_data["backlinks"] if bl["source_path"] in published_by_path
        ]
        bl_html = ""
        if pub_backlinks:
            items = []
            for bl in pub_backlinks:
                href = f"{root_prefix}{_note_html_url_path(bl['source_path'])}"
                items.append(
                    f'<li><a href="{html.escape(href, quote=True)}">'
                    f'{html.escape(bl["source_title"])}</a> — '
                    f'<code>{html.escape(bl["context"][:140])}</code></li>'
                )
            bl_html = (
                '<section class="pub-backlinks">'
                f"<h3>Linked Mentions ({len(pub_backlinks)})</h3>"
                f"<ul>{''.join(items)}</ul></section>"
            )

        return self._wrap_shell(
            page_title=f"{note['title']} — {site_title}",
            site_title=site_title,
            root_prefix=root_prefix,
            default_theme=default_theme,
            active_path=note["path"],
            selected_notes=selected_notes,
            body_html=f"{tags_bar}{content_html}{bl_html}",
        )

    def _wrap_shell(
        self,
        page_title: str,
        site_title: str,
        root_prefix: str,
        default_theme: str,
        active_path: str,
        selected_notes: list[dict[str, Any]],
        body_html: str,
    ) -> str:
        nav_links = []
        for n in selected_notes:
            href = f"{root_prefix}{_note_html_url_path(n['path'])}"
            cls = ' class="active"' if n["path"] == active_path else ""
            nav_links.append(
                f'<a href="{html.escape(href, quote=True)}"{cls}>{html.escape(n["title"])}</a>'
            )

        safe_theme = default_theme if default_theme in ("emerald", "oled", "light", "navy", "cyber", "amber") else "emerald"
        esc_prefix = html.escape(root_prefix, quote=True)

        return f"""<!doctype html>
<html lang="en" data-aim-theme="{safe_theme}" data-aim-root-prefix="{esc_prefix}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; img-src 'self' data:; media-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'none';" />
  <title>{html.escape(page_title)}</title>
  <link rel="stylesheet" href="{esc_prefix}assets/aim-publish.css" />
  <script defer src="{esc_prefix}assets/aim-publish.js"></script>
</head>
<body>
  <header class="pub-top">
    <a class="pub-brand" href="{esc_prefix}index.html">{html.escape(site_title)}</a>
    <div style="display:flex;align-items:center;gap:10px;">
      <input id="aim-pub-search" class="pub-search" type="search" placeholder="Search published notes…" />
      <select id="aim-theme-select" class="pub-select" aria-label="Theme">
        <option value="emerald">Emerald Matrix</option>
        <option value="oled">Pure OLED Black</option>
        <option value="light">Daylight Crisp</option>
        <option value="navy">Classic AIM Navy</option>
        <option value="cyber">Cyber Amethyst</option>
        <option value="amber">Tactical Amber</option>
      </select>
    </div>
  </header>
  <div class="pub-layout">
    <nav class="pub-nav">
      <div id="aim-pub-results" style="margin-bottom:10px;"></div>
      {''.join(nav_links)}
    </nav>
    <main class="pub-main">
      {body_html}
      <footer class="pub-footer">
        Published with A.I.M. MD — Own your stack. Don't rent a seat. (Apache-2.0 · $0 Forever) ·
        <a href="{esc_prefix}search-index.json">search-index.json</a> ·
        <a href="{esc_prefix}graph.json">graph.json</a>
      </footer>
    </main>
  </div>
</body>
</html>"""

    def _render_inline_text_only(self, raw_text: str) -> str:
        """Formats inline code, bold, and italic on plain label text without links."""
        placeholders: dict[str, str] = {}

        def _stash(rendered_html: str) -> str:
            tok = f"\x00INL{len(placeholders)}\x00"
            placeholders[tok] = rendered_html
            return tok

        step = MULTI_INLINE_CODE_RE.sub(
            lambda m: _stash(f"<code>{html.escape(m.group(2))}</code>"),
            raw_text,
        )
        escaped = html.escape(step, quote=True)
        escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)
        for tok, val in placeholders.items():
            escaped = escaped.replace(tok, val)
        return escaped

    def _render_inline(
        self,
        raw_line: str,
        source_note_path: str,
        out_root: Path,
        managed_files: set[str],
        root_prefix: str,
        published_by_path: dict[str, dict[str, Any]],
        stem_lookup: dict[str, str],
    ) -> str:
        placeholders: dict[str, str] = {}

        def _stash(rendered_html: str) -> str:
            tok = f"\x00PUBTOK{len(placeholders)}\x00"
            placeholders[tok] = rendered_html
            return tok

        # 1. Tokenize inline code spans FIRST so `[[wikilink]]` or `*` inside code is NEVER mutated!
        working = MULTI_INLINE_CODE_RE.sub(
            lambda m: _stash(f"<code>{html.escape(m.group(2))}</code>"),
            raw_line,
        )

        # 2. Tokenize Obsidian `![[embeds]]` and `[[wikilinks]]`
        def _replace_wikilink(m: re.Match[str]) -> str:
            is_embed = m.group(1) == "!"
            inner = m.group(2)
            target_part, *alias_parts = inner.split("|")
            raw_target, _, section_part = target_part.partition("#")
            target_clean = raw_target.strip().replace("\\", "/")
            label = alias_parts[0].strip() if alias_parts else target_part.strip()

            if is_embed and target_clean:
                copied = self._copy_and_resolve_media_embed(
                    target_clean,
                    source_note_path=source_note_path,
                    out_root=out_root,
                    root_prefix=root_prefix,
                    managed_files=managed_files,
                )
                if copied is not None:
                    kind, media_href = copied
                    esc_src = html.escape(media_href, quote=True)
                    esc_alt = html.escape(label, quote=True)
                    if kind == "image":
                        return _stash(f'<img class="pub-embed-img" src="{esc_src}" alt="{esc_alt}" loading="lazy" />')
                    return _stash(f'<audio class="pub-embed-audio" controls preload="metadata" src="{esc_src}"></audio>')

            resolved = stem_lookup.get(target_clean.lower()) or stem_lookup.get(
                Path(target_clean).stem.lower()
            )
            if resolved:
                href = f"{root_prefix}{_note_html_url_path(resolved)}"
                if section_part.strip():
                    sec_slug = _slugify_heading(section_part.strip())
                    if sec_slug:
                        href = f"{href}#{quote(sec_slug, safe='-_.~')}"
                return _stash(
                    f'<a class="pub-wikilink" href="{html.escape(href, quote=True)}">{html.escape(label)}</a>'
                )
            return _stash(f'<span class="pub-wikilink">{html.escape(label)}</span>')

        working = re.sub(r"(!?)\[\[([^\]]+)\]\]", _replace_wikilink, working)

        # 3. Tokenize Markdown images `![alt](url)` and links `[label](url)` BEFORE `*emphasis*` so `*` in URLs survives!
        def _replace_md_link(m: re.Match[str]) -> str:
            bang = m.group(1)
            raw_lbl = m.group(2)
            raw_url = m.group(3).strip()

            if bang == "!":
                if re.match(r"^https?://", raw_url, flags=re.IGNORECASE):
                    return _stash(
                        f'<img class="pub-embed-img" src="{html.escape(raw_url, quote=True)}" '
                        f'alt="{html.escape(raw_lbl, quote=True)}" loading="lazy" />'
                    )
                copied = self._copy_and_resolve_media_embed(
                    unquote(raw_url),
                    source_note_path=source_note_path,
                    out_root=out_root,
                    root_prefix=root_prefix,
                    managed_files=managed_files,
                )
                if copied is not None and copied[0] == "image":
                    return _stash(
                        f'<img class="pub-embed-img" src="{html.escape(copied[1], quote=True)}" '
                        f'alt="{html.escape(raw_lbl, quote=True)}" loading="lazy" />'
                    )
                return _stash(html.escape(raw_lbl))

            lbl_html = self._render_inline_text_only(raw_lbl)
            if raw_url.startswith("//") or re.match(r"^(javascript|data|vbscript):", raw_url, flags=re.IGNORECASE):
                return _stash(lbl_html)

            rel_md_href = self._resolve_relative_md_href(
                raw_url,
                source_note_path=source_note_path,
                root_prefix=root_prefix,
                published_by_path=published_by_path,
                stem_lookup=stem_lookup,
            )
            if rel_md_href is not None:
                return _stash(f'<a href="{html.escape(rel_md_href, quote=True)}">{lbl_html}</a>')

            if re.match(r"^(https?://|mailto:|#)", raw_url, flags=re.IGNORECASE):
                return _stash(
                    f'<a href="{html.escape(raw_url, quote=True)}" rel="noopener noreferrer">{lbl_html}</a>'
                )

            return _stash(lbl_html)

        working = re.sub(r"(!?)\[([^\]]+)\]\(([^)]+)\)", _replace_md_link, working)

        # 4. Escape remaining prose and apply bold/italic
        escaped = html.escape(working, quote=True)
        escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)

        # 5. Restore protected inline tokens
        for tok, val in placeholders.items():
            escaped = escaped.replace(tok, val)
        return escaped

    def _markdown_to_safe_html(
        self,
        body: str,
        source_note_path: str,
        out_root: Path,
        managed_files: set[str],
        root_prefix: str,
        published_by_path: dict[str, dict[str, Any]],
        stem_lookup: dict[str, str],
    ) -> str:
        lines = body.splitlines()
        blocks: list[str] = []
        used_slugs: dict[str, int] = {}
        i = 0

        def _inline(s: str) -> str:
            return self._render_inline(
                s,
                source_note_path=source_note_path,
                out_root=out_root,
                managed_files=managed_files,
                root_prefix=root_prefix,
                published_by_path=published_by_path,
                stem_lookup=stem_lookup,
            )

        while i < len(lines):
            ln = lines[i]
            if not ln.strip():
                i += 1
                continue

            opened_fence = is_commonmark_fence_open(ln)
            if opened_fence is not None:
                f_char, f_len = opened_fence
                code_lines: list[str] = []
                i += 1
                while i < len(lines) and not is_commonmark_fence_close(lines[i], f_char, f_len):
                    code_lines.append(html.escape(lines[i]))
                    i += 1
                i += 1
                blocks.append(f"<pre><code>{chr(10).join(code_lines)}</code></pre>")
                continue

            hm = re.match(r"^(#{1,6})\s+(.+)$", ln)
            if hm:
                lvl = len(hm.group(1))
                raw_heading = hm.group(2).strip()
                base_slug = _slugify_heading(raw_heading) or f"section-{i + 1}"
                cnt = used_slugs.get(base_slug, 0)
                used_slugs[base_slug] = cnt + 1
                final_slug = base_slug if cnt == 0 else f"{base_slug}-{cnt}"
                blocks.append(
                    f'<h{lvl} id="{html.escape(final_slug, quote=True)}">{_inline(raw_heading)}</h{lvl}>'
                )
                i += 1
                continue

            if ln.lstrip().startswith(">"):
                q_lines: list[str] = []
                while i < len(lines) and lines[i].lstrip().startswith(">"):
                    q_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                ch = re.match(r"^\[!([A-Za-z]+)\]\s*(.*)$", q_lines[0] if q_lines else "")
                if ch:
                    title = ch.group(2).strip() or ch.group(1).upper()
                    inner = "".join(f"<p>{_inline(ql)}</p>" for ql in q_lines[1:])
                    blocks.append(
                        f'<div class="pub-callout"><div class="pub-callout-title">'
                        f"{html.escape(title)}</div>{inner}</div>"
                    )
                else:
                    inner = "".join(f"<p>{_inline(ql)}</p>" for ql in q_lines)
                    blocks.append(f"<blockquote>{inner}</blockquote>")
                continue

            if "|" in ln and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]*$", lines[i + 1]):
                def _cells(row_str: str) -> list[str]:
                    return [c.strip() for c in row_str.strip().strip("|").split("|")]

                headers = _cells(ln)
                i += 2
                rows: list[list[str]] = []
                while i < len(lines) and "|" in lines[i] and lines[i].strip():
                    rows.append(_cells(lines[i]))
                    i += 1
                th_html = "".join(f"<th>{_inline(h)}</th>" for h in headers)
                tr_html = "".join(
                    "<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>"
                    for r in rows
                )
                blocks.append(f"<table><thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table>")
                continue

            tm = re.match(r"^\s*[-*+]\s+\[([ xX/\-])\]\s+(.+)$", ln)
            if tm:
                checked_attr = " checked" if tm.group(1).lower() == "x" else ""
                blocks.append(
                    f'<div><input type="checkbox" disabled{checked_attr} /> '
                    f"{_inline(tm.group(2))}</div>"
                )
                i += 1
                continue

            lm = re.match(r"^\s*[-*+]\s+(.+)$", ln)
            if lm:
                items: list[str] = []
                while i < len(lines):
                    sub = re.match(r"^\s*[-*+]\s+(.+)$", lines[i])
                    if not sub or re.match(r"^\s*[-*+]\s+\[[ xX/\-]\]", lines[i]):
                        break
                    items.append(f"<li>{_inline(sub.group(1))}</li>")
                    i += 1
                blocks.append(f"<ul>{''.join(items)}</ul>")
                continue

            blocks.append(f"<p>{_inline(ln)}</p>")
            i += 1

        return "\n".join(blocks)
