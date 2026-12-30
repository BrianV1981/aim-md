"""Zero-JS native YAML frontmatter query engine (`aim-query` + Obsidian `dataview` DQL compatibility)."""

from __future__ import annotations

import re
from typing import Any
import yaml

from aim_md.markdown_index import MarkdownIndex


OP_EXPR_RE = re.compile(r"^\s*(>=|<=|!=|==|=|>|<|contains)\s*(.+?)\s*$", re.IGNORECASE)
DQL_KEYWORD_RE = re.compile(r"^(FROM|WHERE|SORT|LIMIT)\b", re.IGNORECASE)
DQL_COND_RE = re.compile(
    r"^\s*([A-Za-z0-9_.\-]+)\s*(>=|<=|!=|==|=|>|<|contains)\s*(.+?)\s*$",
    re.IGNORECASE,
)


def _is_number_not_bool(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _coerce_scalar(raw: Any) -> Any:
    if not isinstance(raw, str):
        return raw
    s = raw.strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none"):
        return None
    if re.match(r"^-?\d+$", s):
        return int(s)
    if re.match(r"^-?\d+\.\d+$", s):
        return float(s)
    return s


def _resolve_field(note: dict[str, Any], field: str) -> Any:
    clean = field.strip()
    aliases = {
        "file.path": "path",
        "file.name": "name",
        "file.folder": "folder",
        "file.mtime": "mtime_ms",
        "file.size": "size_bytes",
        "file.tags": "tags",
    }
    key = aliases.get(clean.lower(), clean)
    if key in note and key != "frontmatter":
        return note[key]
    fm = note.get("frontmatter") or {}
    if key in fm:
        return fm[key]
    key_low = key.lower()
    for fk, fv in fm.items():
        if str(fk).lower() == key_low:
            return fv
    return None


def _compare_values(actual: Any, op: str, expected: Any) -> bool:
    op_low = op.lower()
    if op_low == "contains":
        if isinstance(actual, list):
            return any(str(expected).lower() in str(item).lower() for item in actual)
        if actual is None:
            return False
        return str(expected).lower() in str(actual).lower()

    if op_low in ("=", "=="):
        if isinstance(actual, list):
            return any(str(item).lower() == str(expected).lower() for item in actual)
        # CRITICAL (MD-014): Guard `bool` BEFORE `(int, float)` so `True != 1` and `False != 0`!
        if isinstance(actual, bool) or isinstance(expected, bool):
            if isinstance(actual, bool) and isinstance(expected, bool):
                return actual is expected
            return False
        if _is_number_not_bool(actual) and _is_number_not_bool(expected):
            return float(actual) == float(expected)
        return str(actual).lower() == str(expected).lower() if actual is not None else expected is None

    if op_low == "!=":
        return not _compare_values(actual, "==", expected)

    if actual is None or expected is None or isinstance(actual, bool) or isinstance(expected, bool):
        return False

    try:
        a_num = float(actual)
        b_num = float(expected)
        if op_low == ">":
            return a_num > b_num
        if op_low == ">=":
            return a_num >= b_num
        if op_low == "<":
            return a_num < b_num
        if op_low == "<=":
            return a_num <= b_num
    except (ValueError, TypeError):
        a_str = str(actual)
        b_str = str(expected)
        if op_low == ">":
            return a_str > b_str
        if op_low == ">=":
            return a_str >= b_str
        if op_low == "<":
            return a_str < b_str
        if op_low == "<=":
            return a_str <= b_str

    return False


def _matches_from_source(note: dict[str, Any], from_spec: str) -> bool:
    cleaned = from_spec.strip()
    if not cleaned or cleaned in ('""', "''", "/"):
        return True
    or_parts = [p.strip() for p in re.split(r"\bOR\b", cleaned, flags=re.IGNORECASE) if p.strip()]
    for part in or_parts:
        if part.startswith("#"):
            tag_target = part.lstrip("#").lower()
            if any(
                t.lower() == tag_target or t.lower().startswith(f"{tag_target}/")
                for t in note.get("tags", [])
            ):
                return True
        else:
            folder_target = part.strip("\"'").strip("/").replace("\\", "/").lower()
            path_low = note["path"].lower()
            if not folder_target or path_low.startswith(f"{folder_target}/") or path_low == f"{folder_target}.md":
                return True
    return False


def _split_unquoted_and(where_str: str) -> list[str]:
    """Splits a WHERE clause on top-level `AND` tokens while ignoring quoted string literals."""
    pieces: list[str] = []
    quote_ch: str | None = None
    start = 0
    i = 0
    n = len(where_str)
    while i < n:
        ch = where_str[i]
        if quote_ch is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote_ch:
                quote_ch = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote_ch = ch
            i += 1
            continue
        if (i == 0 or where_str[i - 1].isspace()) and where_str[i : i + 3].upper() == "AND":
            end_pos = i + 3
            if end_pos == n or where_str[end_pos].isspace():
                pieces.append(where_str[start:i])
                start = end_pos
                i = end_pos
                continue
        i += 1
    pieces.append(where_str[start:])
    return pieces


def _split_dql_clauses_quote_safe(rest: str) -> tuple[str, dict[str, str]]:
    """Splits Dataview `FROM`, `WHERE`, `SORT`, `LIMIT` clauses while ignoring keywords inside quotes."""
    quote_ch: str | None = None
    markers: list[tuple[int, int, str]] = []
    i = 0
    n = len(rest)
    while i < n:
        ch = rest[i]
        if quote_ch is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote_ch:
                quote_ch = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote_ch = ch
            i += 1
            continue
        if i == 0 or rest[i - 1].isspace():
            m = DQL_KEYWORD_RE.match(rest[i:])
            if m:
                kw = m.group(1).upper()
                kw_end = i + len(m.group(1))
                if kw_end == n or rest[kw_end].isspace():
                    markers.append((i, kw_end, kw))
                    i = kw_end
                    continue
        i += 1

    if not markers:
        return rest.strip(), {}

    select_part = rest[: markers[0][0]].strip()
    clauses: dict[str, str] = {}
    for idx, (_start_pos, kw_end, kw) in enumerate(markers):
        next_start = markers[idx + 1][0] if idx + 1 < len(markers) else n
        clauses[kw] = rest[kw_end:next_start].strip()
    return select_part, clauses


def _parse_positive_limit(raw_limit: Any) -> int:
    if raw_limit is None or raw_limit == "":
        return 100
    if isinstance(raw_limit, bool):
        raise ValueError(f"Invalid query limit: {raw_limit!r}")
    try:
        parsed = int(raw_limit)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid query limit: {raw_limit!r}") from exc
    if parsed < 1:
        raise ValueError(f"Query limit must be >= 1, got {parsed}")
    return min(500, parsed)


def _total_order_present_sort_key(val: Any) -> tuple[int, Any]:
    """Total-order sort key across bool, numeric, list, and string values (never raises TypeError)."""
    if isinstance(val, bool):
        return (0, 1 if val else 0)
    if isinstance(val, (int, float)):
        return (1, float(val))
    if isinstance(val, list):
        return (2, ", ".join(str(x).lower() for x in val))
    return (2, str(val).lower())


class QueryEngine:
    """Executes safe declarative `aim-query` YAML blocks and Obsidian `dataview` DQL queries."""

    def __init__(self, markdown_index: MarkdownIndex) -> None:
        self.index = markdown_index

    def execute(self, raw_query: str, syntax: str = "aim-query") -> dict[str, Any]:
        stripped = raw_query.strip()
        if not stripped:
            return {"view": "table", "columns": ["title", "path"], "rows": [], "count": 0}

        first_token = stripped.split(None, 1)[0].upper()
        first_line = stripped.splitlines()[0]
        is_dql = syntax.lower() == "dataview" or (
            first_token in ("TABLE", "LIST", "TASK") and ":" not in first_line
        )

        if is_dql:
            spec = self._parse_dataview_dql(stripped)
        else:
            spec = self._parse_aim_yaml(stripped)

        return self._evaluate_spec(spec)

    def _parse_aim_yaml(self, text: str) -> dict[str, Any]:
        try:
            loaded = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid aim-query YAML syntax: {exc}") from exc

        if not isinstance(loaded, dict):
            raise ValueError("aim-query block must be a YAML mapping (e.g. `view: table`).")

        view = str(loaded.get("view") or "table").strip().lower()
        if view not in ("table", "list", "cards", "tasks"):
            view = "table"

        from_source = str(loaded.get("from") or loaded.get("folder") or "").strip()
        tags_filter: list[str] = []
        raw_tag = loaded.get("tag") or loaded.get("tags")
        if isinstance(raw_tag, str) and raw_tag.strip():
            tags_filter.append(raw_tag.strip().lstrip("#"))
        elif isinstance(raw_tag, list):
            tags_filter.extend(str(t).strip().lstrip("#") for t in raw_tag if str(t).strip())

        conditions: list[tuple[str, str, Any]] = []
        raw_where = loaded.get("where")
        if isinstance(raw_where, dict):
            for field, expr in raw_where.items():
                if isinstance(expr, str):
                    m = OP_EXPR_RE.match(expr)
                    if m:
                        conditions.append((str(field), m.group(1), _coerce_scalar(m.group(2))))
                    else:
                        conditions.append((str(field), "==", _coerce_scalar(expr)))
                else:
                    conditions.append((str(field), "==", expr))
        elif isinstance(raw_where, str) and raw_where.strip():
            conditions.extend(self._parse_where_string(raw_where))

        raw_fields = loaded.get("fields") or loaded.get("columns")
        if isinstance(raw_fields, list) and raw_fields:
            fields = [str(f).strip() for f in raw_fields if str(f).strip()]
        else:
            fields = ["title", "tags", "tasks_open", "path"]

        sort_field: str | None = None
        sort_desc = False
        raw_sort = loaded.get("sort")
        if isinstance(raw_sort, str) and raw_sort.strip():
            parts = raw_sort.strip().split()
            sort_field = parts[0]
            sort_desc = len(parts) > 1 and parts[1].lower().startswith("desc")

        limit = _parse_positive_limit(loaded.get("limit"))
        task_status = str(loaded.get("status") or "").strip().lower()

        return {
            "view": view,
            "from": from_source,
            "tags": tags_filter,
            "conditions": conditions,
            "fields": fields,
            "sort_field": sort_field,
            "sort_desc": sort_desc,
            "limit": limit,
            "task_completed": (
                False if task_status in ("open", "todo", "unchecked")
                else (True if task_status in ("done", "completed", "checked") else None)
            ),
        }

    def _parse_where_string(self, where_str: str) -> list[tuple[str, str, Any]]:
        conds: list[tuple[str, str, Any]] = []
        for piece in _split_unquoted_and(where_str):
            token = piece.strip()
            if not token or token.lower() in ("!completed", "completed"):
                continue
            cm = re.match(
                r"^contains\(\s*([A-Za-z0-9_.\-]+)\s*,\s*(.+?)\s*\)$",
                token,
                flags=re.IGNORECASE,
            )
            if cm:
                conds.append((cm.group(1), "contains", _coerce_scalar(cm.group(2))))
                continue
            m = DQL_COND_RE.match(token)
            if m:
                conds.append((m.group(1), m.group(2), _coerce_scalar(m.group(3))))
        return conds

    def _parse_dataview_dql(self, dql: str) -> dict[str, Any]:
        flat = " ".join(line.strip() for line in dql.splitlines() if line.strip())
        head_m = re.match(r"^(TABLE|LIST|TASK)\b(.*)$", flat, flags=re.IGNORECASE)
        if not head_m:
            raise ValueError(f"Unsupported Dataview query: {dql[:80]}")

        verb = head_m.group(1).upper()
        rest = head_m.group(2).strip()
        view = {"TABLE": "table", "LIST": "list", "TASK": "tasks"}[verb]

        select_part, clauses = _split_dql_clauses_quote_safe(rest)

        fields: list[str] = ["title"]
        if verb == "TABLE" and select_part:
            for col_spec in select_part.split(","):
                cleaned_col = re.split(r"\bAS\b", col_spec, flags=re.IGNORECASE)[0].strip()
                if cleaned_col and cleaned_col not in fields:
                    fields.append(cleaned_col)
        elif verb == "TABLE":
            fields = ["title", "tags", "path"]

        where_raw = clauses.get("WHERE", "")
        task_completed: bool | None = None
        if re.search(r"!\s*completed\b", where_raw, flags=re.IGNORECASE):
            task_completed = False
        elif re.search(r"\bcompleted\b", where_raw, flags=re.IGNORECASE):
            task_completed = True

        sort_field: str | None = None
        sort_desc = False
        if "SORT" in clauses:
            sp = clauses["SORT"].split(",")[0].strip().split()
            if sp:
                sort_field = sp[0]
                sort_desc = len(sp) > 1 and sp[1].lower().startswith("desc")

        limit = 100
        if "LIMIT" in clauses:
            tokens = clauses["LIMIT"].split()
            limit = _parse_positive_limit(tokens[0] if tokens else "")

        return {
            "view": view,
            "from": clauses.get("FROM", ""),
            "tags": [],
            "conditions": self._parse_where_string(where_raw) if where_raw else [],
            "fields": fields,
            "sort_field": sort_field,
            "sort_desc": sort_desc,
            "limit": limit,
            "task_completed": task_completed,
        }

    def _evaluate_spec(self, spec: dict[str, Any]) -> dict[str, Any]:
        notes = self.index.list_notes_for_query()
        matched_notes: list[dict[str, Any]] = []

        for note in notes:
            if spec["from"] and not _matches_from_source(note, spec["from"]):
                continue
            if spec["tags"]:
                note_tags_low = {t.lower() for t in note.get("tags", [])}
                if not all(
                    any(nt == req.lower() or nt.startswith(f"{req.lower()}/") for nt in note_tags_low)
                    for req in spec["tags"]
                ):
                    continue
            if not all(
                _compare_values(_resolve_field(note, fld), op, val)
                for fld, op, val in spec["conditions"]
            ):
                continue
            matched_notes.append(note)

        if spec["view"] == "tasks":
            allowed_paths = {n["path"] for n in matched_notes}
            all_tasks = self.index.list_tasks(checked=spec["task_completed"])
            filtered_tasks = [t for t in all_tasks if t["path"] in allowed_paths]
            limited_tasks = filtered_tasks[: spec["limit"]]
            return {
                "view": "tasks",
                "tasks": limited_tasks,
                "count": len(limited_tasks),
            }

        sort_field = spec.get("sort_field")
        if sort_field:
            # Keep `None` values LAST in BOTH `ASC` and `DESC`, with total ordering across mixed types
            present: list[dict[str, Any]] = []
            missing: list[dict[str, Any]] = []
            for n in matched_notes:
                if _resolve_field(n, sort_field) is None:
                    missing.append(n)
                else:
                    present.append(n)
            present.sort(
                key=lambda item: _total_order_present_sort_key(_resolve_field(item, sort_field)),
                reverse=bool(spec.get("sort_desc")),
            )
            matched_notes = present + missing

        limited = matched_notes[: spec["limit"]]
        cols: list[str] = spec["fields"]
        rows: list[dict[str, Any]] = []
        for n in limited:
            row: dict[str, Any] = {"path": n["path"], "title": n["title"]}
            for col in cols:
                row[col] = _resolve_field(n, col)
            rows.append(row)

        return {
            "view": spec["view"],
            "columns": cols,
            "rows": rows,
            "count": len(rows),
        }
