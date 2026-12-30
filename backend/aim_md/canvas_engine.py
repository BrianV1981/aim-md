"""Native Open JSON Canvas 1.0 (`.canvas`) storage, validation & ETag-guarded board engine.

Implements the open JSON Canvas 1.0 specification (https://jsoncanvas.org/spec/1.0/)
on plain `.canvas` files on disk with strict `VaultFS` path containment, SHA-256 ETag
optimistic concurrency, safe URL scheme filtering, and live Markdown note previews.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any
import uuid

from aim_md.markdown_index import MarkdownIndex
from aim_md.vault_fs import (
    BLOCKED_DIR_SEGMENTS,
    HIDDEN_SKIP_DIRS,
    ConcurrencyConflictError,
    NoteNotFoundError,
    PathContainmentError,
    VaultFS,
    atomic_write_bytes,
    compute_etag,
    normalize_etag,
)


VALID_CANVAS_NODE_TYPES = frozenset({"text", "file", "link", "group"})
VALID_CANVAS_SIDES = frozenset({"top", "right", "bottom", "left"})
VALID_CANVAS_ENDS = frozenset({"none", "arrow"})
ALLOWED_LINK_SCHEMES = ("https://", "http://", "mailto:")
MAX_CANVAS_NODES = 2000
MAX_CANVAS_EDGES = 4000


def _clean_finite_int(value: Any, field_name: str, default: int = 0) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Canvas field '{field_name}' must be a finite number.")
    if not math.isfinite(float(value)):
        raise ValueError(f"Canvas field '{field_name}' must be finite.")
    return int(round(float(value)))


def _validate_safe_link_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise ValueError("Canvas 'link' node requires a non-empty 'url'.")
    lower = cleaned.lower()
    if not any(lower.startswith(scheme) for scheme in ALLOWED_LINK_SCHEMES):
        raise ValueError("Canvas 'link' node URL must use http://, https://, or mailto:.")
    return cleaned


class CanvasEngine:
    """Atomic, containment-guarded CRUD & validation engine for JSON Canvas 1.0 `.canvas` boards."""

    def __init__(self, vault_fs: VaultFS, markdown_index: MarkdownIndex) -> None:
        self.fs = vault_fs
        self.index = markdown_index

    @staticmethod
    def _ensure_canvas_extension(rel_path: str, resolved: Path) -> None:
        if resolved.suffix.lower() != ".canvas":
            raise PathContainmentError(f"Canvas operations require a .canvas extension: {rel_path}")
        if resolved.name.startswith("."):
            raise PathContainmentError(f"Hidden dotfile rejected for canvas: {rel_path}")

    def _resolve_canvas_path(self, rel_path: str, allow_missing: bool = False) -> Path:
        resolved = self.fs.resolve_safe_path(rel_path, allow_missing=allow_missing)
        self._ensure_canvas_extension(rel_path, resolved)
        rel_parts = resolved.relative_to(self.fs.root).parts
        for seg in rel_parts[:-1]:
            if seg.startswith(".") or seg.lower() in BLOCKED_DIR_SEGMENTS:
                raise PathContainmentError(f"Hidden or protected directory rejected for canvas: {rel_path}")
        return resolved

    def normalize_and_validate_canvas(self, payload: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        if not isinstance(payload, dict):
            raise ValueError("JSON Canvas root must be a JSON object.")

        raw_nodes = payload.get("nodes", [])
        raw_edges = payload.get("edges", [])
        if raw_nodes is None:
            raw_nodes = []
        if raw_edges is None:
            raw_edges = []
        if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
            raise ValueError("JSON Canvas 'nodes' and 'edges' must be arrays.")
        if len(raw_nodes) > MAX_CANVAS_NODES:
            raise ValueError(f"Canvas exceeds maximum node limit ({MAX_CANVAS_NODES}).")
        if len(raw_edges) > MAX_CANVAS_EDGES:
            raise ValueError(f"Canvas exceeds maximum edge limit ({MAX_CANVAS_EDGES}).")

        seen_node_ids: set[str] = set()
        clean_nodes: list[dict[str, Any]] = []

        for idx, raw_node in enumerate(raw_nodes):
            if not isinstance(raw_node, dict):
                raise ValueError(f"Canvas node #{idx} must be an object.")
            node_id = str(raw_node.get("id") or "").strip() or uuid.uuid4().hex[:16]
            if node_id in seen_node_ids:
                raise ValueError(f"Duplicate canvas node id: {node_id!r}")
            seen_node_ids.add(node_id)

            ntype = str(raw_node.get("type") or "").strip().lower()
            if ntype not in VALID_CANVAS_NODE_TYPES:
                raise ValueError(
                    f"Unsupported canvas node type {ntype!r}; expected text, file, link, or group."
                )

            x = _clean_finite_int(raw_node.get("x"), "x", default=0)
            y = _clean_finite_int(raw_node.get("y"), "y", default=0)
            width = max(60, _clean_finite_int(raw_node.get("width"), "width", default=260))
            height = max(40, _clean_finite_int(raw_node.get("height"), "height", default=140))

            node_out: dict[str, Any] = {
                "id": node_id,
                "type": ntype,
                "x": x,
                "y": y,
                "width": width,
                "height": height,
            }

            color = raw_node.get("color")
            if color is not None and str(color).strip():
                node_out["color"] = str(color).strip()[:32]

            if ntype == "text":
                node_out["text"] = str(raw_node.get("text") or "")
            elif ntype == "file":
                raw_file = str(raw_node.get("file") or "").strip()
                if not raw_file:
                    raise ValueError(f"Canvas 'file' node {node_id!r} requires a 'file' path.")
                safe_target = self.fs.resolve_safe_path(raw_file, allow_missing=True)
                node_out["file"] = self.fs.to_rel_posix(safe_target)
                subpath = raw_node.get("subpath")
                if subpath is not None and str(subpath).strip():
                    sub_str = str(subpath).strip()
                    node_out["subpath"] = sub_str if sub_str.startswith("#") else f"#{sub_str}"
            elif ntype == "link":
                node_out["url"] = _validate_safe_link_url(str(raw_node.get("url") or ""))
            elif ntype == "group":
                label = raw_node.get("label")
                if label is not None:
                    node_out["label"] = str(label)[:200]
                bg = raw_node.get("background")
                if bg is not None and str(bg).strip():
                    safe_bg = self.fs.resolve_safe_path(str(bg).strip(), allow_missing=True)
                    node_out["background"] = self.fs.to_rel_posix(safe_bg)
                bg_style = raw_node.get("backgroundStyle")
                if bg_style in ("cover", "ratio", "repeat"):
                    node_out["backgroundStyle"] = bg_style

            clean_nodes.append(node_out)

        seen_edge_ids: set[str] = set()
        clean_edges: list[dict[str, Any]] = []

        for idx, raw_edge in enumerate(raw_edges):
            if not isinstance(raw_edge, dict):
                raise ValueError(f"Canvas edge #{idx} must be an object.")
            edge_id = str(raw_edge.get("id") or "").strip() or uuid.uuid4().hex[:16]
            if edge_id in seen_edge_ids:
                raise ValueError(f"Duplicate canvas edge id: {edge_id!r}")
            seen_edge_ids.add(edge_id)

            from_node = str(raw_edge.get("fromNode") or "").strip()
            to_node = str(raw_edge.get("toNode") or "").strip()
            if from_node not in seen_node_ids or to_node not in seen_node_ids:
                raise ValueError(
                    f"Canvas edge {edge_id!r} references unknown endpoint ({from_node!r} -> {to_node!r})."
                )

            edge_out: dict[str, Any] = {
                "id": edge_id,
                "fromNode": from_node,
                "toNode": to_node,
            }

            from_side = raw_edge.get("fromSide")
            if from_side is not None and str(from_side).strip():
                fs_clean = str(from_side).strip().lower()
                if fs_clean not in VALID_CANVAS_SIDES:
                    raise ValueError(f"Invalid edge fromSide: {from_side!r}")
                edge_out["fromSide"] = fs_clean

            to_side = raw_edge.get("toSide")
            if to_side is not None and str(to_side).strip():
                ts_clean = str(to_side).strip().lower()
                if ts_clean not in VALID_CANVAS_SIDES:
                    raise ValueError(f"Invalid edge toSide: {to_side!r}")
                edge_out["toSide"] = ts_clean

            from_end = raw_edge.get("fromEnd")
            if from_end is not None and str(from_end).strip():
                fe_clean = str(from_end).strip().lower()
                if fe_clean not in VALID_CANVAS_ENDS:
                    raise ValueError(f"Invalid edge fromEnd: {from_end!r}")
                edge_out["fromEnd"] = fe_clean

            to_end = raw_edge.get("toEnd")
            if to_end is not None and str(to_end).strip():
                te_clean = str(to_end).strip().lower()
                if te_clean not in VALID_CANVAS_ENDS:
                    raise ValueError(f"Invalid edge toEnd: {to_end!r}")
                edge_out["toEnd"] = te_clean
            else:
                edge_out["toEnd"] = "arrow"

            color = raw_edge.get("color")
            if color is not None and str(color).strip():
                edge_out["color"] = str(color).strip()[:32]

            label = raw_edge.get("label")
            if label is not None and str(label).strip():
                edge_out["label"] = str(label).strip()[:200]

            clean_edges.append(edge_out)

        return {"nodes": clean_nodes, "edges": clean_edges}

    def _build_file_previews(self, nodes: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        previews: dict[str, dict[str, Any]] = {}
        for node in nodes:
            if node.get("type") != "file":
                continue
            file_rel = str(node.get("file") or "")
            if not file_rel or file_rel in previews:
                continue
            try:
                target = self.fs.resolve_safe_path(file_rel, allow_missing=False)
                if not target.is_file():
                    previews[file_rel] = {"exists": False, "title": Path(file_rel).stem, "excerpt": ""}
                    continue
                if target.suffix.lower() in (".md", ".markdown"):
                    doc = self.fs.read_note(file_rel)
                    meta = self.index.get_note_metadata(doc.path)
                    title = meta["title"] if meta else Path(doc.path).stem
                    lines = [
                        ln.strip()
                        for ln in doc.content.splitlines()
                        if ln.strip() and not ln.strip().startswith("---")
                    ]
                    excerpt = "\n".join(lines[:5])
                    previews[file_rel] = {
                        "exists": True,
                        "kind": "note",
                        "title": title,
                        "excerpt": excerpt[:360],
                    }
                else:
                    previews[file_rel] = {
                        "exists": True,
                        "kind": "asset",
                        "title": target.name,
                        "excerpt": f"Vault asset ({target.suffix.lower()})",
                    }
            except Exception:
                previews[file_rel] = {"exists": False, "title": Path(file_rel).stem, "excerpt": ""}
        return previews

    def list_canvases(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for dirpath, dirnames, filenames in os.walk(self.fs.root):
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d.lower() not in HIDDEN_SKIP_DIRS and not d.startswith(".")
            )
            cur = Path(dirpath)
            for fname in sorted(filenames):
                if fname.startswith(".") or not fname.lower().endswith(".canvas"):
                    continue
                resolved = Path(os.path.realpath(str(cur / fname)))
                try:
                    rel_obj = resolved.relative_to(self.fs.root)
                except ValueError:
                    continue
                if any(p.startswith(".") or p.lower() in BLOCKED_DIR_SEGMENTS for p in rel_obj.parts[:-1]):
                    continue
                if not resolved.is_file():
                    continue
                rel_posix = rel_obj.as_posix()
                try:
                    raw = resolved.read_bytes()
                    stat = resolved.stat()
                    parsed = json.loads(raw.decode("utf-8")) if raw.strip() else {"nodes": [], "edges": []}
                    nodes = parsed.get("nodes", []) if isinstance(parsed, dict) else []
                    edges = parsed.get("edges", []) if isinstance(parsed, dict) else []
                    items.append(
                        {
                            "path": rel_posix,
                            "name": resolved.stem,
                            "node_count": len(nodes) if isinstance(nodes, list) else 0,
                            "edge_count": len(edges) if isinstance(edges, list) else 0,
                            "mtime_ms": int(stat.st_mtime * 1000),
                            "size_bytes": len(raw),
                        }
                    )
                except Exception:
                    stat = resolved.stat()
                    items.append(
                        {
                            "path": rel_posix,
                            "name": resolved.stem,
                            "node_count": 0,
                            "edge_count": 0,
                            "mtime_ms": int(stat.st_mtime * 1000),
                            "size_bytes": int(stat.st_size),
                        }
                    )
        items.sort(key=lambda entry: entry["path"].lower())
        return items

    def read_canvas(self, rel_path: str) -> dict[str, Any]:
        target = self._resolve_canvas_path(rel_path, allow_missing=False)
        if not target.is_file():
            raise NoteNotFoundError(f"Canvas not found: {rel_path}")
        raw = target.read_bytes()
        stat = target.stat()
        etag = compute_etag(raw)
        rel_posix = self.fs.to_rel_posix(target)
        if not raw.strip():
            normalized: dict[str, list[dict[str, Any]]] = {"nodes": [], "edges": []}
        else:
            try:
                decoded = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                raise ValueError(f"Invalid JSON in canvas {rel_posix}: {exc}") from exc
            normalized = self.normalize_and_validate_canvas(decoded)

        return {
            "path": rel_posix,
            "name": target.stem,
            "etag": etag,
            "mtime_ms": int(stat.st_mtime * 1000),
            "size_bytes": len(raw),
            "nodes": normalized["nodes"],
            "edges": normalized["edges"],
            "file_previews": self._build_file_previews(normalized["nodes"]),
        }

    def write_canvas(
        self,
        rel_path: str,
        canvas_data: dict[str, Any],
        expected_etag: str | None = None,
        create_only: bool = False,
    ) -> dict[str, Any]:
        self.fs._ensure_writable()
        target = self._resolve_canvas_path(rel_path, allow_missing=True)
        normalized = self.normalize_and_validate_canvas(canvas_data)
        norm_expected = normalize_etag(expected_etag)
        serialized_text = json.dumps(normalized, indent=2, ensure_ascii=False) + "\n"
        payload = serialized_text.encode("utf-8")

        with self.fs.write_lock():
            exists = target.exists()
            if exists and target.is_dir():
                raise PathContainmentError(f"Cannot overwrite directory with canvas: {rel_path}")
            if create_only and exists:
                existing_bytes = target.read_bytes()
                raise ConcurrencyConflictError(
                    f"Canvas already exists: {rel_path}",
                    current_etag=compute_etag(existing_bytes),
                    current_content=existing_bytes.decode("utf-8", errors="replace"),
                )
            if norm_expected is not None:
                if exists:
                    existing_bytes = target.read_bytes()
                    current_etag = compute_etag(existing_bytes)
                    if current_etag != norm_expected:
                        raise ConcurrencyConflictError(
                            f"ETag mismatch on canvas {rel_path}",
                            current_etag=current_etag,
                            current_content=existing_bytes.decode("utf-8", errors="replace"),
                        )
                elif norm_expected != "":
                    raise ConcurrencyConflictError(
                        f"Expected existing ETag on missing canvas {rel_path}",
                        current_etag=None,
                        current_content=None,
                    )

            atomic_write_bytes(target, payload)
            stat = target.stat()
            rel_posix = self.fs.to_rel_posix(target)
            new_etag = compute_etag(payload)
            self.fs._record_self_write(rel_posix, new_etag)

        return {
            "path": rel_posix,
            "name": target.stem,
            "etag": new_etag,
            "mtime_ms": int(stat.st_mtime * 1000),
            "size_bytes": len(payload),
            "nodes": normalized["nodes"],
            "edges": normalized["edges"],
            "file_previews": self._build_file_previews(normalized["nodes"]),
        }

    def delete_canvas(self, rel_path: str, expected_etag: str | None = None) -> str:
        self.fs._ensure_writable()
        with self.fs.write_lock():
            target = self._resolve_canvas_path(rel_path, allow_missing=False)
            if not target.is_file():
                raise NoteNotFoundError(f"Canvas not found: {rel_path}")
            canonical_rel = self.fs.to_rel_posix(target)
            norm_expected = normalize_etag(expected_etag)
            if norm_expected is not None:
                existing_bytes = target.read_bytes()
                current_etag = compute_etag(existing_bytes)
                if current_etag != norm_expected:
                    raise ConcurrencyConflictError(
                        f"ETag mismatch before deleting canvas {rel_path}",
                        current_etag=current_etag,
                        current_content=existing_bytes.decode("utf-8", errors="replace"),
                    )
            target.unlink()
            return canonical_rel

    def add_node(
        self,
        rel_path: str,
        node_spec: dict[str, Any],
        expected_etag: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        with self.fs.write_lock():
            try:
                board = self.read_canvas(rel_path)
                etag = expected_etag if expected_etag is not None else board["etag"]
                nodes = list(board["nodes"])
                edges = list(board["edges"])
            except NoteNotFoundError:
                etag = expected_etag
                nodes = []
                edges = []

            new_id = str(node_spec.get("id") or "").strip() or uuid.uuid4().hex[:12]
            candidate = {**node_spec, "id": new_id}
            nodes.append(candidate)
            saved = self.write_canvas(rel_path, {"nodes": nodes, "edges": edges}, expected_etag=etag)
            return saved, new_id

    def add_edge(
        self,
        rel_path: str,
        edge_spec: dict[str, Any],
        expected_etag: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        with self.fs.write_lock():
            board = self.read_canvas(rel_path)
            etag = expected_etag if expected_etag is not None else board["etag"]
            nodes = list(board["nodes"])
            edges = list(board["edges"])
            new_id = str(edge_spec.get("id") or "").strip() or uuid.uuid4().hex[:12]
            edges.append({**edge_spec, "id": new_id})
            saved = self.write_canvas(rel_path, {"nodes": nodes, "edges": edges}, expected_etag=etag)
            return saved, new_id
