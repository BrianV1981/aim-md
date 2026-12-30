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
    """Local nomic-embed-text provider with fast offline circuit breaker."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout_sec: float = 2.0,
    ) -> None:
        self.base_url = (base_url or os.environ.get("AIM_OLLAMA_URL") or "http://127.0.0.1:11434").rstrip("/")
        self.model = model or os.environ.get("AIM_EMBED_MODEL") or "nomic-embed-text"
        self.timeout_sec = timeout_sec
        self._offline_until: float = 0.0

    def __call__(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        now = time.monotonic()
        if now < self._offline_until:
            raise ConnectionError("Ollama embedding circuit-breaker open (offline cooldown)")

        try:
            resp = requests.post(
                f"{self.base_url}/api/embed",
                json={"model": self.model, "input": texts},
                timeout=self.timeout_sec,
            )
            resp.raise_for_status()
            data = resp.json()
            embeddings = data.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(texts):
                raise ValueError("Invalid embeddings payload from Ollama")
            return embeddings
        except Exception as exc:
            self._offline_until = time.monotonic() + 30.0
            raise ConnectionError(f"Embedding provider unavailable: {exc}") from exc


def _chunk_markdown(title: str, body: str, max_chars: int = 1200) -> list[str]:
    cleaned = body.strip()
    if not cleaned:
        return [title]
    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = f"# {title}\n"
    for para in paragraphs:
        if len(current) + len(para) + 2 <= max_chars:
            current = f"{current}\n{para}".strip()
        else:
            if current:
                chunks.append(current)
            current = f"# {title}\n{para[:max_chars]}"
    if current:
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

    def index_vault(self) -> int:
        notes = self.index.list_all_notes_for_embedding()
        if not notes:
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

        try:
            if not self.has_vector_index():
                self.index_vault()
            if not self.has_vector_index():
                return {"mode": "fts5", "results": fts_hits[:limit]}

            q_vec = self.embed_fn([q])[0]
            db = self._open_db()
            tbl = db.open_table(self.TABLE_NAME)
            raw_vec_hits = tbl.search(q_vec).limit(max(limit * 2, 20)).to_list()
        except Exception:
            return {"mode": "fts5", "results": fts_hits[:limit]}

        # Reciprocal Rank Fusion (RRF) combining FTS5/filename rank + cosine/L2 vector rank
        rrf_k = 60.0
        fused: dict[str, dict[str, Any]] = {}

        for rank_idx, hit in enumerate(fts_hits):
            p = hit["path"]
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
            dist = float(vhit.get("_distance", 1.0))
            sim = 1.0 / (1.0 + max(0.0, dist))
            # Filter out weak noise when L2 distance is large
            if dist > 1.35:
                continue
            p = str(vhit["path"])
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
