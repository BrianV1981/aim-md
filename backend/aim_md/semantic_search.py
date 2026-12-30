"""Optional LanceDB hybrid vector + SQLite FTS5 search with graceful offline fallback."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Callable

import lancedb
import requests

from aim_md.markdown_index import MarkdownIndex


EmbedFn = Callable[[list[str]], list[list[float]]]


class OllamaEmbedder:
    """Local nomic-embed-text provider with batched requests and offline circuit breaker."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout_sec: float = 15.0,
        batch_size: int = 32,
    ) -> None:
        self.base_url = (base_url or os.environ.get("AIM_OLLAMA_URL") or "http://127.0.0.1:11434").rstrip("/")
        self.model = model or os.environ.get("AIM_EMBED_MODEL") or "nomic-embed-text"
        self.timeout_sec = timeout_sec
        self.batch_size = max(1, batch_size)
        self._offline_until: float = 0.0

    def __call__(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        now = time.monotonic()
        if now < self._offline_until:
            raise ConnectionError("Ollama embedding circuit-breaker open (offline cooldown)")

        all_embeddings: list[list[float]] = []
        try:
            for offset in range(0, len(texts), self.batch_size):
                batch = texts[offset : offset + self.batch_size]
                resp = requests.post(
                    f"{self.base_url}/api/embed",
                    json={"model": self.model, "input": batch},
                    timeout=self.timeout_sec,
                )
                resp.raise_for_status()
                data = resp.json()
                embeddings = data.get("embeddings")
                if not isinstance(embeddings, list) or len(embeddings) != len(batch):
                    raise ValueError("Invalid embeddings payload from Ollama")
                all_embeddings.extend(embeddings)
            return all_embeddings
        except Exception as exc:
            self._offline_until = time.monotonic() + 30.0
            raise ConnectionError(f"Embedding provider unavailable: {exc}") from exc


def _split_oversized_block(block: str, budget: int) -> list[str]:
    """Splits a long single-newline table/list or oversized line into <= `budget` slices without dropping text."""
    if len(block) <= budget:
        return [block]
    pieces: list[str] = []
    acc = ""
    for line in block.splitlines():
        if len(line) > budget:
            if acc:
                pieces.append(acc)
                acc = ""
            for pos in range(0, len(line), budget):
                pieces.append(line[pos : pos + budget])
        elif not acc:
            acc = line
        elif len(acc) + 1 + len(line) <= budget:
            acc = f"{acc}\n{line}"
        else:
            pieces.append(acc)
            acc = line
    if acc:
        pieces.append(acc)
    return pieces


def _chunk_markdown(title: str, body: str, max_chars: int = 1200) -> list[str]:
    cleaned = body.strip()
    if not cleaned:
        return [title]
    header = f"# {title}\n"
    budget = max(200, max_chars - len(header))

    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        units.extend(_split_oversized_block(para, budget))

    chunks: list[str] = []
    current = header.rstrip("\n")
    for unit in units:
        if len(current) + len(unit) + 2 <= max_chars and current != header.rstrip("\n"):
            current = f"{current}\n\n{unit}"
        elif current == header.rstrip("\n") and len(header) + len(unit) <= max_chars:
            current = f"{header}{unit}"
        else:
            if current != header.rstrip("\n"):
                chunks.append(current)
            current = f"{header}{unit}"
    if current != header.rstrip("\n"):
        chunks.append(current)
    return chunks or [title]


class SemanticSearchEngine:
    """LanceDB vector index + Reciprocal Rank Fusion over SQLite FTS5."""

    TABLE_NAME = "note_chunks"

    def __init__(
        self,
        vault_root: Path | str,
        markdown_index: MarkdownIndex,
        embed_fn: EmbedFn | None = None,
        read_only: bool = False,
        meta_dir: Path | None = None,
    ) -> None:
        self.root = Path(os.path.realpath(str(Path(vault_root).expanduser())))
        self.read_only = read_only or getattr(markdown_index, "read_only", False)
        base_meta = Path(meta_dir) if meta_dir is not None else markdown_index.meta_dir
        self.lance_dir = base_meta / "lance"
        self.index = markdown_index
        self.embed_fn: EmbedFn = embed_fn or OllamaEmbedder()

    def _open_db(self) -> Any:
        self.lance_dir.mkdir(parents=True, exist_ok=True)
        return lancedb.connect(str(self.lance_dir))

    def has_vector_index(self) -> bool:
        if not self.lance_dir.exists():
            return False
        try:
            db = self._open_db()
            db.open_table(self.TABLE_NAME)
            return True
        except Exception:
            return False

    def remove_note(self, rel_path: str) -> None:
        """Removes all LanceDB vector chunks for a deleted note."""
        if not self.has_vector_index():
            return
        norm = rel_path.replace("\\", "/").lstrip("/")
        escaped = norm.replace("'", "''")
        try:
            db = self._open_db()
            tbl = db.open_table(self.TABLE_NAME)
            tbl.delete(f"path = '{escaped}'")
        except Exception:
            pass

    def upsert_note(self, rel_path: str) -> int:
        """Updates LanceDB vector chunks for a modified note when a vector index already exists."""
        if not self.has_vector_index():
            return 0
        norm = rel_path.replace("\\", "/").lstrip("/")
        all_notes = {n["path"]: n for n in self.index.list_all_notes_for_embedding()}
        note = all_notes.get(norm)
        self.remove_note(norm)
        if note is None:
            return 0
        chunks = _chunk_markdown(note["title"], note["body"])
        records: list[dict[str, Any]] = []
        for idx_c, chunk_text in enumerate(chunks):
            records.append({
                "id": f"{note['path']}#{idx_c}",
                "path": note["path"],
                "title": note["title"],
                "sha256": note["sha256"],
                "chunk_idx": idx_c,
                "snippet": chunk_text.replace("\n", " ")[:220],
            })
        try:
            vectors = self.embed_fn([c for c in chunks])
            for rec, vec in zip(records, vectors):
                rec["vector"] = [float(v) for v in vec]
            db = self._open_db()
            tbl = db.open_table(self.TABLE_NAME)
            tbl.add(records)
            return len(records)
        except Exception:
            return 0

    def index_vault(self) -> int:
        notes = self.index.list_all_notes_for_embedding()
        if not notes:
            if self.has_vector_index():
                try:
                    self._open_db().drop_table(self.TABLE_NAME)
                except Exception:
                    pass
            return 0

        records: list[dict[str, Any]] = []
        texts_to_embed: list[str] = []
        for note in notes:
            chunks = _chunk_markdown(note["title"], note["body"])
            for idx_c, chunk_text in enumerate(chunks):
                records.append({
                    "id": f"{note['path']}#{idx_c}",
                    "path": note["path"],
                    "title": note["title"],
                    "sha256": note["sha256"],
                    "chunk_idx": idx_c,
                    "snippet": chunk_text.replace("\n", " ")[:220],
                })
                texts_to_embed.append(chunk_text)

        vectors = self.embed_fn(texts_to_embed)
        for rec, vec in zip(records, vectors):
            rec["vector"] = [float(v) for v in vec]

        db = self._open_db()
        db.create_table(self.TABLE_NAME, data=records, mode="overwrite")
        return len(records)

    def search(self, query: str, limit: int = 20, allow_semantic: bool = True) -> dict[str, Any]:
        q = query.strip()
        fts_hits = self.index.search_fts(q, limit=max(limit, 25))
        if not q or not allow_semantic:
            return {"mode": "fts5", "results": fts_hits[:limit]}

        active_hashes = self.index.get_active_note_hashes()
        try:
            if not self.has_vector_index():
                self.index_vault()
            if not self.has_vector_index():
                return {"mode": "fts5", "results": fts_hits[:limit]}

            q_vec = self.embed_fn([q])[0]
            db = self._open_db()
            tbl = db.open_table(self.TABLE_NAME)
            raw_vec_hits = tbl.search(q_vec).limit(max(limit * 3, 30)).to_list()
        except Exception:
            return {"mode": "fts5", "results": fts_hits[:limit]}

        # Auto-prune/refresh if stale/deleted paths are encountered in LanceDB
        stale_deleted: set[str] = set()
        for vhit in raw_vec_hits:
            vp = str(vhit.get("path") or "")
            if vp and vp not in active_hashes:
                stale_deleted.add(vp)
        for dead_p in stale_deleted:
            self.remove_note(dead_p)

        # Reciprocal Rank Fusion (RRF) combining FTS5/filename rank + cosine/L2 vector rank
        rrf_k = 60.0
        fused: dict[str, dict[str, Any]] = {}

        for rank_idx, hit in enumerate(fts_hits):
            p = hit["path"]
            if p not in active_hashes:
                continue
            fused[p] = {
                "path": p,
                "title": hit["title"],
                "snippet": hit["snippet"],
                "fts_score": float(hit["score"]),
                "semantic_score": 0.0,
                "score": 1.0 / (rrf_k + rank_idx + 1) + (0.02 if hit["score"] >= 6.0 else 0.0),
            }

        seen_vec_paths: set[str] = set()
        vec_rank = 0
        for vhit in raw_vec_hits:
            p = str(vhit.get("path") or "")
            # CRITICAL (MD-014): Filter against active MarkdownIndex `(path, sha256)` so deleted/ghost notes never appear!
            if not p or p not in active_hashes:
                continue
            hit_sha = str(vhit.get("sha256") or "")
            if hit_sha and active_hashes[p] != hit_sha:
                continue
            dist = float(vhit.get("_distance", 1.0))
            sim = 1.0 / (1.0 + max(0.0, dist))
            if dist > 1.35:
                continue
            if p in seen_vec_paths:
                continue
            seen_vec_paths.add(p)
            vec_rank += 1
            rrf_contrib = 1.0 / (rrf_k + vec_rank)
            if p in fused:
                fused[p]["semantic_score"] = round(sim, 4)
                fused[p]["score"] += rrf_contrib
            else:
                fused[p] = {
                    "path": p,
                    "title": str(vhit.get("title") or Path(p).stem),
                    "snippet": str(vhit.get("snippet") or ""),
                    "fts_score": 0.0,
                    "semantic_score": round(sim, 4),
                    "score": rrf_contrib,
                }

        ordered = sorted(fused.values(), key=lambda item: (-item["score"], item["path"]))
        return {"mode": "hybrid", "results": ordered[:limit]}
