"""Incremental SQLite FTS5 + [[wikilink]] / YAML frontmatter / tag / task graph indexer."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator
import yaml

from aim_md.vault_fs import HIDDEN_SKIP_DIRS, VaultFS, compute_etag, resolve_vault_meta_dir


FRONTMATTER_RE = re.compile(r"\A\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
FENCE_LINE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
MULTI_INLINE_CODE_RE = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
WIKILINK_RE = re.compile(r"(!?)\[\[([^\]|#\r\n]+)(?:#([^\]|\r\n]+))?(?:\|([^\]\r\n]+))?\]\]")
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
TASK_RE = re.compile(r"^[ \t]*[-*+][ \t]+\[([ xX/\-])\][ \t]+(.+?)[ \t]*$")
INLINE_TAG_RE = re.compile(r"(?:(?<=^)|(?<=[\s(\[{]))#([A-Za-z][A-Za-z0-9_/\-]*)")
DUE_DATE_RE = re.compile(r"(?:📅|due::)[ \t]*(\d{4}-\d{2}-\d{2})")
MEDIA_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg",
    ".m4a", ".ogg", ".opus", ".flac", ".mp3", ".wav", ".amr", ".aac", ".mp4", ".webm", ".pdf",
})


def _slugify_heading(text: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", text.strip().lower())
    return re.sub(r"[\s_]+", "-", slug).strip("-")


def is_commonmark_fence_open(line: str) -> tuple[str, int] | None:
    """Returns `(fence_char, fence_len)` if `line` opens a CommonMark fenced code block, else `None`."""
    m = FENCE_LINE_RE.match(line)
    if not m:
        return None
    token, rest = m.group(1), m.group(2)
    ch = token[0]
    # CommonMark §4.5: A backtick fence info string cannot contain any backtick character (e.g. ```inline``` is NOT a fence!)
    if ch == "`" and "`" in rest:
        return None
    return ch, len(token)


def is_commonmark_fence_close(line: str, fence_char: str, fence_len: int) -> bool:
    """Returns True if `line` closes an open CommonMark fenced block of `(fence_char, fence_len)`."""
    m = FENCE_LINE_RE.match(line)
    if not m:
        return False
    token, rest = m.group(1), m.group(2)
    return token[0] == fence_char and len(token) >= fence_len and rest.strip() == ""


def compute_fenced_line_numbers(content: str) -> set[int]:
    """Returns 1-based line numbers across `content` that belong to fenced code blocks (including fence delimiter lines)."""
    fm_match = FRONTMATTER_RE.match(content)
    start_idx0 = content[: fm_match.end()].count("\n") if fm_match else 0
    lines = content.splitlines()
    fenced: set[int] = set()
    in_fence = False
    fence_char = ""
    fence_len = 0
    for idx0 in range(start_idx0, len(lines)):
        raw_line = lines[idx0]
        if not in_fence:
            opened = is_commonmark_fence_open(raw_line)
            if opened is not None:
                in_fence = True
                fence_char, fence_len = opened
                fenced.add(idx0 + 1)
        else:
            fenced.add(idx0 + 1)
            if is_commonmark_fence_close(raw_line, fence_char, fence_len):
                in_fence = False
                fence_char = ""
                fence_len = 0
    return fenced


def _mask_inline_code_spans(raw_line: str) -> str:
    return MULTI_INLINE_CODE_RE.sub(lambda match: " " * len(match.group(0)), raw_line)


def _mask_code_preserving_lines(body: str) -> list[str]:
    """Masks CommonMark fenced code blocks and multi-backtick inline spans while keeping exact 1-based line alignment."""
    masked_lines: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for raw_line in body.splitlines():
        if not in_fence:
            opened = is_commonmark_fence_open(raw_line)
            if opened is not None:
                in_fence = True
                fence_char, fence_len = opened
                masked_lines.append("")
                continue
            masked_lines.append(_mask_inline_code_spans(raw_line))
        else:
            masked_lines.append("")
            if is_commonmark_fence_close(raw_line, fence_char, fence_len):
                in_fence = False
                fence_char = ""
                fence_len = 0
    return masked_lines


@dataclass(slots=True)
class ParsedMarkdown:
    title: str
    frontmatter: dict[str, Any]
    body: str
    tags: list[str]
    headings: list[dict[str, Any]]
    tasks: list[dict[str, Any]]
    links: list[dict[str, Any]]


def parse_markdown_document(rel_path: str, content: str) -> ParsedMarkdown:
    frontmatter: dict[str, Any] = {}
    body = content
    body_start_line = 1

    fm_match = FRONTMATTER_RE.match(content)
    if fm_match:
        fm_raw = fm_match.group(1)
        body = content[fm_match.end():]
        body_start_line = content[:fm_match.end()].count("\n") + 1
        try:
            loaded = yaml.safe_load(fm_raw)
            if isinstance(loaded, dict):
                # Convert date/datetime keys/values cleanly to JSON-safe primitives
                frontmatter = json.loads(json.dumps(loaded, default=str))
        except yaml.YAMLError:
            frontmatter = {}

    tags_set: set[str] = set()
    raw_fm_tags = frontmatter.get("tags") or frontmatter.get("tag")
    if isinstance(raw_fm_tags, list):
        for t in raw_fm_tags:
            cleaned = str(t).strip().lstrip("#")
            if cleaned:
                tags_set.add(cleaned)
    elif isinstance(raw_fm_tags, str):
        for part in re.split(r"[,\s]+", raw_fm_tags):
            cleaned = part.strip().lstrip("#")
            if cleaned:
                tags_set.add(cleaned)

    raw_body_lines = body.splitlines()
    masked_lines = _mask_code_preserving_lines(body)

    headings: list[dict[str, Any]] = []
    tasks: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []

    for offset, masked in enumerate(masked_lines):
        line_no = body_start_line + offset
        raw_line = raw_body_lines[offset] if offset < len(raw_body_lines) else masked

        if not masked.strip():
            continue

        h_match = HEADING_RE.match(masked)
        if h_match:
            raw_h = HEADING_RE.match(raw_line)
            level = len(h_match.group(1))
            h_text = (raw_h.group(2) if raw_h else h_match.group(2)).strip()
            headings.append({
                "level": level,
                "text": h_text,
                "slug": _slugify_heading(h_text),
                "line_number": line_no,
            })

        t_match = TASK_RE.match(masked)
        if t_match:
            state_ch = t_match.group(1)
            task_text = raw_line.split("]", 1)[1].strip() if "]" in raw_line else t_match.group(2).strip()
            due_m = DUE_DATE_RE.search(task_text)
            tasks.append({
                "line_number": line_no,
                "checked": state_ch.lower() == "x",
                "status": state_ch,
                "text": task_text,
                "due_date": due_m.group(1) if due_m else None,
            })

        for tag_m in INLINE_TAG_RE.finditer(masked):
            tags_set.add(tag_m.group(1))

        for wl_m in WIKILINK_RE.finditer(masked):
            is_embed = wl_m.group(1) == "!"
            target_raw = wl_m.group(2).strip()
            heading_ref = wl_m.group(3).strip() if wl_m.group(3) else None
            alias_ref = wl_m.group(4).strip() if wl_m.group(4) else None
            if target_raw:
                links.append({
                    "target_raw": target_raw,
                    "heading": heading_ref,
                    "alias": alias_ref,
                    "is_embed": is_embed,
                    "line_number": line_no,
                    "context": raw_line.strip()[:240],
                })

    stem = Path(rel_path).stem
    title = str(frontmatter.get("title") or "").strip()
    if not title and headings:
        title = headings[0]["text"]
    if not title:
        title = stem

    return ParsedMarkdown(
        title=title,
        frontmatter=frontmatter,
        body=body,
        tags=sorted(tags_set),
        headings=headings,
        tasks=tasks,
        links=links,
    )


class MarkdownIndex:
    """Derived SQLite FTS5 + backlink/tag/task index stored under `<vault>/.aim-md/index.db` (or `~/.aim/cache/aim-md/` when read-only)."""

    def __init__(
        self,
        vault_root: Path | str,
        read_only: bool = False,
        meta_dir: Path | None = None,
    ) -> None:
        self.root = Path(os.path.realpath(str(Path(vault_root).expanduser())))
        self.read_only = read_only
        self.meta_dir = meta_dir if meta_dir is not None else resolve_vault_meta_dir(self.root, read_only=read_only)
        self.db_path = self.meta_dir / "index.db"
        self._lock = threading.RLock()
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.meta_dir.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    path TEXT PRIMARY KEY,
                    stem TEXT NOT NULL,
                    title TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    mtime_ns INTEGER NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    frontmatter_json TEXT NOT NULL,
                    body TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_notes_stem ON notes(LOWER(stem));

                CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
                    path UNINDEXED,
                    title,
                    body,
                    tags,
                    tokenize='porter unicode61'
                );

                CREATE TABLE IF NOT EXISTS links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
                    target_raw TEXT NOT NULL,
                    resolved_path TEXT,
                    heading TEXT,
                    alias TEXT,
                    is_embed INTEGER NOT NULL DEFAULT 0,
                    line_number INTEGER NOT NULL,
                    context TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_links_source ON links(source_path);
                CREATE INDEX IF NOT EXISTS idx_links_resolved ON links(resolved_path);
                CREATE INDEX IF NOT EXISTS idx_links_target_raw ON links(LOWER(target_raw));

                CREATE TABLE IF NOT EXISTS tags (
                    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
                    tag TEXT NOT NULL,
                    PRIMARY KEY (path, tag)
                );
                CREATE INDEX IF NOT EXISTS idx_tags_tag ON tags(tag);

                CREATE TABLE IF NOT EXISTS headings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
                    level INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    slug TEXT NOT NULL,
                    line_number INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_headings_path ON headings(path);

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
                    line_number INTEGER NOT NULL,
                    checked INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    text TEXT NOT NULL,
                    due_date TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_tasks_path ON tasks(path);
                """
            )

    def rebuild(self) -> dict[str, int]:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM notes;")
            conn.execute("DELETE FROM notes_fts;")
        return self.sync_vault()

    def _scan_disk_files(self) -> dict[str, tuple[Path, int, int]]:
        found: dict[str, tuple[Path, int, int]] = {}
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(
                d for d in dirnames if d.lower() not in HIDDEN_SKIP_DIRS and not d.startswith(".")
            )
            curr = Path(dirpath)
            for fname in sorted(filenames):
                if fname.startswith(".") or fname.endswith(".tmp") or not fname.lower().endswith(".md"):
                    continue
                full = Path(os.path.realpath(str(curr / fname)))
                try:
                    rel = full.relative_to(self.root).as_posix()
                    st = full.stat()
                except (ValueError, OSError):
                    continue
                found[rel] = (full, st.st_mtime_ns, st.st_size)
        return found

    def _upsert_note_in_tx(
        self,
        conn: sqlite3.Connection,
        rel_path: str,
        full_path: Path,
        mtime_ns: int,
        size_bytes: int,
    ) -> None:
        raw = full_path.read_bytes()
        sha256 = hashlib.sha256(raw).hexdigest()
        content = raw.decode("utf-8", errors="replace")
        parsed = parse_markdown_document(rel_path, content)
        stem = Path(rel_path).stem

        conn.execute("DELETE FROM notes WHERE path = ?;", (rel_path,))
        conn.execute("DELETE FROM notes_fts WHERE path = ?;", (rel_path,))

        conn.execute(
            """
            INSERT INTO notes(path, stem, title, sha256, mtime_ns, size_bytes, frontmatter_json, body)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                rel_path,
                stem,
                parsed.title,
                sha256,
                mtime_ns,
                size_bytes,
                json.dumps(parsed.frontmatter),
                parsed.body,
            ),
        )
        conn.execute(
            "INSERT INTO notes_fts(path, title, body, tags) VALUES (?, ?, ?, ?);",
            (rel_path, parsed.title, parsed.body, " ".join(parsed.tags)),
        )

        for tag in parsed.tags:
            conn.execute("INSERT OR IGNORE INTO tags(path, tag) VALUES (?, ?);", (rel_path, tag))

        for h in parsed.headings:
            conn.execute(
                "INSERT INTO headings(path, level, text, slug, line_number) VALUES (?, ?, ?, ?, ?);",
                (rel_path, h["level"], h["text"], h["slug"], h["line_number"]),
            )

        for task in parsed.tasks:
            conn.execute(
                "INSERT INTO tasks(path, line_number, checked, status, text, due_date) VALUES (?, ?, ?, ?, ?, ?);",
                (
                    rel_path,
                    task["line_number"],
                    1 if task["checked"] else 0,
                    task["status"],
                    task["text"],
                    task["due_date"],
                ),
            )

        for link in parsed.links:
            conn.execute(
                """
                INSERT INTO links(source_path, target_raw, resolved_path, heading, alias, is_embed, line_number, context)
                VALUES (?, ?, NULL, ?, ?, ?, ?, ?);
                """,
                (
                    rel_path,
                    link["target_raw"],
                    link["heading"],
                    link["alias"],
                    1 if link["is_embed"] else 0,
                    link["line_number"],
                    link["context"],
                ),
            )

    def _resolve_all_links_in_tx(self, conn: sqlite3.Connection) -> None:
        note_rows = conn.execute("SELECT path, stem FROM notes;").fetchall()
        exact_lower: dict[str, str] = {}
        stem_map: dict[str, list[str]] = {}
        for r in note_rows:
            p = r["path"]
            exact_lower[p.lower()] = p
            if p.lower().endswith(".md"):
                exact_lower[p[:-3].lower()] = p
            stem_key = r["stem"].lower()
            stem_map.setdefault(stem_key, []).append(p)

        for paths in stem_map.values():
            paths.sort(key=lambda item: (item.count("/"), len(item), item))

        link_rows = conn.execute("SELECT id, target_raw FROM links;").fetchall()
        for lr in link_rows:
            cleaned = lr["target_raw"].strip().replace("\\", "/").lstrip("/")
            low = cleaned.lower()
            resolved = exact_lower.get(low)
            if resolved is None:
                stem_guess = Path(cleaned).stem.lower()
                if Path(cleaned).suffix.lower() in ("", ".md") and stem_guess in stem_map:
                    resolved = stem_map[stem_guess][0]
            conn.execute("UPDATE links SET resolved_path = ? WHERE id = ?;", (resolved, lr["id"]))

    def sync_vault(self) -> dict[str, int]:
        with self._lock:
            disk_files = self._scan_disk_files()
            indexed = 0
            unchanged = 0
            deleted = 0

            with self._connect() as conn:
                existing = {
                    row["path"]: (row["mtime_ns"], row["size_bytes"])
                    for row in conn.execute("SELECT path, mtime_ns, size_bytes FROM notes;").fetchall()
                }

                for old_path in set(existing.keys()) - set(disk_files.keys()):
                    conn.execute("DELETE FROM notes WHERE path = ?;", (old_path,))
                    conn.execute("DELETE FROM notes_fts WHERE path = ?;", (old_path,))
                    deleted += 1

                for rel_path, (full_path, mtime_ns, size_bytes) in disk_files.items():
                    prev = existing.get(rel_path)
                    if prev is not None and prev[0] == mtime_ns and prev[1] == size_bytes:
                        unchanged += 1
                        continue
                    self._upsert_note_in_tx(conn, rel_path, full_path, mtime_ns, size_bytes)
                    indexed += 1

                if indexed > 0 or deleted > 0:
                    self._resolve_all_links_in_tx(conn)

            return {"indexed": indexed, "unchanged": unchanged, "deleted": deleted}

    def index_file(self, rel_path: str) -> None:
        norm = rel_path.replace("\\", "/").lstrip("/")
        full = Path(os.path.realpath(str(self.root / norm)))
        with self._lock, self._connect() as conn:
            if not full.exists() or not full.is_file():
                conn.execute("DELETE FROM notes WHERE path = ?;", (norm,))
                conn.execute("DELETE FROM notes_fts WHERE path = ?;", (norm,))
            else:
                st = full.stat()
                self._upsert_note_in_tx(conn, norm, full, st.st_mtime_ns, st.st_size)
            self._resolve_all_links_in_tx(conn)

    def remove_file(self, rel_path: str) -> None:
        norm = rel_path.replace("\\", "/").lstrip("/")
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM notes WHERE path = ?;", (norm,))
            conn.execute("DELETE FROM notes_fts WHERE path = ?;", (norm,))
            self._resolve_all_links_in_tx(conn)

    def get_note_metadata(self, rel_path: str) -> dict[str, Any] | None:
        norm = rel_path.replace("\\", "/").lstrip("/")
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT path, stem, title, sha256, frontmatter_json FROM notes WHERE path = ?;",
                (norm,),
            ).fetchone()
            if row is None:
                return None
            tags = [
                r["tag"]
                for r in conn.execute("SELECT tag FROM tags WHERE path = ? ORDER BY tag;", (norm,)).fetchall()
            ]
            return {
                "path": row["path"],
                "stem": row["stem"],
                "title": row["title"],
                "sha256": row["sha256"],
                "frontmatter": json.loads(row["frontmatter_json"]),
                "tags": tags,
            }

    def get_outline(self, rel_path: str) -> dict[str, Any]:
        norm = rel_path.replace("\\", "/").lstrip("/")
        with self._lock, self._connect() as conn:
            headings = [
                dict(r)
                for r in conn.execute(
                    "SELECT level, text, slug, line_number FROM headings WHERE path = ? ORDER BY line_number;",
                    (norm,),
                ).fetchall()
            ]
            tasks = [
                {
                    "line_number": r["line_number"],
                    "checked": bool(r["checked"]),
                    "status": r["status"],
                    "text": r["text"],
                    "due_date": r["due_date"],
                }
                for r in conn.execute(
                    "SELECT line_number, checked, status, text, due_date FROM tasks WHERE path = ? ORDER BY line_number;",
                    (norm,),
                ).fetchall()
            ]
            return {"path": norm, "headings": headings, "tasks": tasks}

    def get_backlinks(self, rel_path: str) -> dict[str, Any]:
        norm = rel_path.replace("\\", "/").lstrip("/")
        stem = Path(norm).stem
        with self._lock, self._connect() as conn:
            note_row = conn.execute("SELECT title FROM notes WHERE path = ?;", (norm,)).fetchone()
            title = note_row["title"] if note_row else stem

            incoming_rows = conn.execute(
                """
                SELECT l.source_path, n.title AS source_title, l.target_raw, l.heading, l.alias,
                       l.is_embed, l.line_number, l.context
                FROM links l
                JOIN notes n ON n.path = l.source_path
                WHERE (l.resolved_path = ? OR (l.resolved_path IS NULL AND LOWER(l.target_raw) = LOWER(?)))
                  AND l.source_path != ?
                ORDER BY l.source_path, l.line_number;
                """,
                (norm, stem, norm),
            ).fetchall()

            outgoing_rows = conn.execute(
                """
                SELECT target_raw, resolved_path, heading, alias, is_embed, line_number, context
                FROM links
                WHERE source_path = ?
                ORDER BY line_number;
                """,
                (norm,),
            ).fetchall()

            linked_sources = {r["source_path"] for r in incoming_rows}
            unlinked: list[dict[str, Any]] = []
            search_terms = {t for t in (stem, title) if len(t) >= 3}
            if search_terms:
                other_notes = conn.execute(
                    "SELECT path, title, body FROM notes WHERE path != ?;",
                    (norm,),
                ).fetchall()
                for other in other_notes:
                    if other["path"] in linked_sources:
                        continue
                    for idx_line, line in enumerate(other["body"].splitlines(), start=1):
                        if any(re.search(rf"\b{re.escape(term)}\b", line, re.IGNORECASE) for term in search_terms):
                            unlinked.append({
                                "source_path": other["path"],
                                "source_title": other["title"],
                                "line_number": idx_line,
                                "context": line.strip()[:240],
                            })
                            break

            return {
                "path": norm,
                "backlinks": [
                    {
                        "source_path": r["source_path"],
                        "source_title": r["source_title"],
                        "target_raw": r["target_raw"],
                        "heading": r["heading"],
                        "alias": r["alias"],
                        "is_embed": bool(r["is_embed"]),
                        "line_number": r["line_number"],
                        "context": r["context"],
                    }
                    for r in incoming_rows
                ],
                "outgoing": [
                    {
                        "target_raw": r["target_raw"],
                        "resolved_path": r["resolved_path"],
                        "heading": r["heading"],
                        "alias": r["alias"],
                        "is_embed": bool(r["is_embed"]),
                        "line_number": r["line_number"],
                        "context": r["context"],
                    }
                    for r in outgoing_rows
                ],
                "unlinked_mentions": unlinked,
            }

    def get_graph(self, center_path: str | None = None, depth: int = 2) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            note_rows = conn.execute("SELECT path, title, stem FROM notes ORDER BY path;").fetchall()
            nodes_map = {
                r["path"]: {"id": r["path"], "label": r["title"] or r["stem"], "path": r["path"], "exists": True}
                for r in note_rows
            }
            link_rows = conn.execute(
                "SELECT source_path, resolved_path, target_raw, is_embed FROM links;"
            ).fetchall()

            edges: list[dict[str, str]] = []
            seen_edges: set[tuple[str, str]] = set()
            for lr in link_rows:
                src = lr["source_path"]
                dst = lr["resolved_path"]
                if not dst:
                    ext = Path(lr["target_raw"]).suffix.lower()
                    if lr["is_embed"] or ext in MEDIA_EXTENSIONS:
                        continue
                    continue
                if src == dst or src not in nodes_map or dst not in nodes_map:
                    continue
                pair = (src, dst)
                if pair not in seen_edges:
                    seen_edges.add(pair)
                    edges.append({"source": src, "target": dst})

            if center_path and center_path in nodes_map:
                visited = {center_path}
                frontier = {center_path}
                for _ in range(max(1, depth)):
                    nxt: set[str] = set()
                    for e in edges:
                        if e["source"] in frontier and e["target"] not in visited:
                            nxt.add(e["target"])
                        if e["target"] in frontier and e["source"] not in visited:
                            nxt.add(e["source"])
                    visited |= nxt
                    frontier = nxt
                filtered_nodes = [n for pid, n in nodes_map.items() if pid in visited]
                filtered_edges = [e for e in edges if e["source"] in visited and e["target"] in visited]
                return {"nodes": filtered_nodes, "edges": filtered_edges}

            return {"nodes": list(nodes_map.values()), "edges": edges}

    def list_tags(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT tag, COUNT(*) AS count FROM tags GROUP BY tag ORDER BY count DESC, tag ASC;"
            ).fetchall()
            return [{"tag": r["tag"], "count": r["count"]} for r in rows]

    @staticmethod
    def _escape_like(raw: str) -> str:
        return raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    @staticmethod
    def _extract_frontmatter_tags(frontmatter_json: str) -> set[str]:
        try:
            fm = json.loads(frontmatter_json)
        except Exception:
            return set()
        if not isinstance(fm, dict):
            return set()
        raw_fm = fm.get("tags") or fm.get("tag")
        tags: set[str] = set()
        if isinstance(raw_fm, list):
            for t in raw_fm:
                cleaned = str(t).strip().lstrip("#").lower()
                if cleaned:
                    tags.add(cleaned)
        elif isinstance(raw_fm, str):
            for part in re.split(r"[,\s]+", raw_fm):
                cleaned = part.strip().lstrip("#").lower()
                if cleaned:
                    tags.add(cleaned)
        return tags

    def list_tasks(
        self,
        checked: bool | None = None,
        tag: str | None = None,
        folder: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if checked is not None:
            clauses.append("t.checked = ?")
            params.append(1 if checked else 0)
        if folder:
            norm_folder = folder.strip("/").replace("\\", "/")
            clauses.append("t.path LIKE ? ESCAPE '\\'")
            params.append(f"{self._escape_like(norm_folder)}/%")

        clean_tag_low = tag.strip().lstrip("#").lower() if (tag and tag.strip()) else None

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT t.path, n.title AS note_title, n.frontmatter_json,
                       t.line_number, t.checked, t.status, t.text, t.due_date
                FROM tasks t
                JOIN notes n ON n.path = t.path
                {where_sql}
                ORDER BY t.checked ASC, COALESCE(t.due_date, '9999-99-99') ASC, t.path ASC, t.line_number ASC;
                """,
                params,
            ).fetchall()

        results: list[dict[str, Any]] = []
        fm_tag_cache: dict[str, set[str]] = {}
        for r in rows:
            if clean_tag_low:
                p = r["path"]
                if p not in fm_tag_cache:
                    fm_tag_cache[p] = self._extract_frontmatter_tags(r["frontmatter_json"])
                fm_tags = fm_tag_cache[p]
                inline_task_tags = {m.group(1).lower() for m in INLINE_TAG_RE.finditer(r["text"])}
                combined_tags = fm_tags | inline_task_tags
                if not any(tg == clean_tag_low or tg.startswith(f"{clean_tag_low}/") for tg in combined_tags):
                    continue
            results.append({
                "path": r["path"],
                "note_title": r["note_title"],
                "line_number": r["line_number"],
                "checked": bool(r["checked"]),
                "status": r["status"],
                "text": r["text"],
                "due_date": r["due_date"],
            })
        return results

    def get_active_note_hashes(self) -> dict[str, str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT path, sha256 FROM notes;").fetchall()
            return {str(r["path"]): str(r["sha256"]) for r in rows}

    def list_all_notes_for_embedding(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT path, title, sha256, body FROM notes ORDER BY path;").fetchall()
            return [dict(r) for r in rows]

    def list_notes_for_query(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            note_rows = conn.execute(
                "SELECT path, stem, title, mtime_ns, size_bytes, frontmatter_json FROM notes ORDER BY path;"
            ).fetchall()
            tag_rows = conn.execute("SELECT path, tag FROM tags ORDER BY tag;").fetchall()
            task_rows = conn.execute(
                """
                SELECT path,
                       COUNT(*) AS total,
                       SUM(CASE WHEN checked = 0 THEN 1 ELSE 0 END) AS open_cnt,
                       SUM(CASE WHEN checked = 1 THEN 1 ELSE 0 END) AS done_cnt
                FROM tasks
                GROUP BY path;
                """
            ).fetchall()

        tags_by_path: dict[str, list[str]] = {}
        for tr in tag_rows:
            tags_by_path.setdefault(tr["path"], []).append(tr["tag"])

        tasks_by_path: dict[str, tuple[int, int, int]] = {}
        for tkr in task_rows:
            tasks_by_path[tkr["path"]] = (
                int(tkr["total"] or 0),
                int(tkr["open_cnt"] or 0),
                int(tkr["done_cnt"] or 0),
            )

        records: list[dict[str, Any]] = []
        for nr in note_rows:
            p = nr["path"]
            t_total, t_open, t_done = tasks_by_path.get(p, (0, 0, 0))
            fm = json.loads(nr["frontmatter_json"])
            folder = p.rsplit("/", 1)[0] if "/" in p else ""
            records.append({
                "path": p,
                "name": nr["stem"],
                "stem": nr["stem"],
                "folder": folder,
                "title": nr["title"],
                "mtime_ms": int(nr["mtime_ns"] // 1_000_000),
                "size_bytes": int(nr["size_bytes"]),
                "tags": tags_by_path.get(p, []),
                "tasks_total": t_total,
                "tasks_open": t_open,
                "tasks_done": t_done,
                "frontmatter": fm,
            })
        return records

    def search_fts(self, query: str, limit: int = 25) -> list[dict[str, Any]]:
        q = query.strip()
        with self._lock, self._connect() as conn:
            if not q:
                rows = conn.execute(
                    "SELECT path, title, substr(body, 1, 180) AS snippet FROM notes ORDER BY mtime_ns DESC LIMIT ?;",
                    (limit,),
                ).fetchall()
                return [
                    {"path": r["path"], "title": r["title"], "snippet": r["snippet"].strip(), "score": 1.0}
                    for r in rows
                ]

            results_by_path: dict[str, dict[str, Any]] = {}

            # 1. Fuzzy filename / title prefix & substring boost (Quick Switcher feel)
            q_low = q.lower()
            q_norm = re.sub(r"[_\-/]+", " ", q_low).strip()
            q_words = [w for w in q_norm.split() if w]
            meta_rows = conn.execute("SELECT path, stem, title, substr(body, 1, 180) AS preview FROM notes;").fetchall()
            for r in meta_rows:
                path_low = r["path"].lower()
                stem_low = r["stem"].lower()
                stem_norm = re.sub(r"[_\-]+", " ", stem_low)
                title_low = r["title"].lower()
                boost = 0.0
                if stem_low == q_low or stem_norm == q_norm or title_low == q_low:
                    boost = 25.0
                elif stem_low.startswith(q_low) or stem_norm.startswith(q_norm) or title_low.startswith(q_low):
                    boost = 16.0
                elif q_norm and (q_norm in stem_norm or q_low in path_low or q_low in title_low):
                    boost = 12.0
                elif q_words and all(w in stem_norm or w in title_low for w in q_words):
                    boost = 10.0
                if boost > 0:
                    results_by_path[r["path"]] = {
                        "path": r["path"],
                        "title": r["title"],
                        "snippet": r["preview"].replace("\n", " ").strip(),
                        "score": boost,
                    }

            # 2. SQLite FTS5 BM25 query (split on punctuation/hyphens matching unicode61 tokenizer)
            tokens = re.findall(r"\w+", q)
            if tokens:
                fts_sql = """
                    SELECT f.path,
                           f.title,
                           snippet(notes_fts, 2, '<mark>', '</mark>', ' … ', 24) AS snippet,
                           -bm25(notes_fts, 0.0, 5.0, 1.0, 2.5) AS rank_score
                    FROM notes_fts f
                    WHERE notes_fts MATCH ?
                    ORDER BY bm25(notes_fts, 0.0, 5.0, 1.0, 2.5)
                    LIMIT ?;
                """
                fts_expr = " AND ".join(f'"{tok}"*' for tok in tokens)
                fts_rows = conn.execute(fts_sql, (fts_expr, limit)).fetchall()

                # Natural-language question fallback: OR over non-stopword tokens when strict AND returns 0
                if not fts_rows and len(tokens) > 1:
                    stopwords = {
                        "how", "does", "do", "did", "what", "where", "when", "why", "who",
                        "is", "are", "was", "were", "the", "a", "an", "in", "on", "for",
                        "to", "of", "and", "or", "with", "work", "works", "can", "about",
                    }
                    content_tokens = [t for t in tokens if t.lower() not in stopwords and len(t) >= 2]
                    if content_tokens:
                        or_expr = " OR ".join(f'"{tok}"*' for tok in content_tokens)
                        fts_rows = conn.execute(fts_sql, (or_expr, limit)).fetchall()

                for r in fts_rows:
                    existing = results_by_path.get(r["path"])
                    fts_score = max(0.1, float(r["rank_score"] or 0.5))
                    if existing:
                        existing["score"] += fts_score
                        if r["snippet"]:
                            existing["snippet"] = r["snippet"].replace("\n", " ").strip()
                    else:
                        results_by_path[r["path"]] = {
                            "path": r["path"],
                            "title": r["title"],
                            "snippet": (r["snippet"] or "").replace("\n", " ").strip(),
                            "score": fts_score,
                        }

            ranked = sorted(results_by_path.values(), key=lambda item: (-item["score"], item["path"]))
            return ranked[:limit]
