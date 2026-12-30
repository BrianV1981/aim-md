"""TDD test suite for LanceDB hybrid semantic search + offline FTS5 fallback."""

from __future__ import annotations

import math
from pathlib import Path

from aim_md.markdown_index import MarkdownIndex
from aim_md.semantic_search import SemanticSearchEngine


def _deterministic_embed(texts: list[str]) -> list[list[float]]:
    """Deterministic 8-dim semantic test embedder mapping conceptual clusters."""
    vectors: list[list[float]] = []
    for t in texts:
        low = t.lower()
        vec = [
            1.0 if any(w in low for w in ("encryption", "aes", "cipher", "aimenc1", "cryptography")) else 0.05,
            1.0 if any(w in low for w in ("calendar", "schedule", "daily", "morning")) else 0.05,
            1.0 if any(w in low for w in ("audio", "recording", "flac", "bookmark")) else 0.05,
            0.1,
            0.1,
            0.1,
            0.1,
            0.1,
        ]
        norm = math.sqrt(sum(v * v for v in vec))
        vectors.append([v / norm for v in vec])
    return vectors


def test_lancedb_hybrid_search_finds_conceptual_matches(tmp_path: Path) -> None:
    vault = tmp_path / "semantic_vault"
    vault.mkdir()
    (vault / "SecuritySpec.md").write_text(
        "# Zero-Trust Storage\nUses AIMENC1 AES-256-GCM authenticated cipher envelopes.\n",
        encoding="utf-8",
    )
    (vault / "MorningRoutine.md").write_text(
        "# Daily Schedule\nReview calendar appointments at 08:00.\n",
        encoding="utf-8",
    )

    idx = MarkdownIndex(vault)
    idx.sync_vault()

    engine = SemanticSearchEngine(vault, idx, embed_fn=_deterministic_embed)
    indexed_chunks = engine.index_vault()
    assert indexed_chunks >= 2
    assert (vault / ".aim-md" / "lance").exists()

    # Query "cryptography" has ZERO exact keyword overlap with SecuritySpec.md,
    # proving LanceDB vector similarity surfaces it in hybrid mode!
    res = engine.search("cryptography", limit=5)
    assert res["mode"] == "hybrid"
    assert len(res["results"]) >= 1
    assert res["results"][0]["path"] == "SecuritySpec.md"


def test_offline_embeddings_gracefully_fallback_to_fts5(tmp_path: Path) -> None:
    vault = tmp_path / "offline_vault"
    vault.mkdir()
    (vault / "OfflineNote.md").write_text(
        "# Tailscale Sync\nWorks completely offline across mesh peers.\n",
        encoding="utf-8",
    )

    idx = MarkdownIndex(vault)
    idx.sync_vault()

    def _offline_embedder(_texts: list[str]) -> list[list[float]]:
        raise ConnectionError("Ollama embedding daemon unreachable")

    engine = SemanticSearchEngine(vault, idx, embed_fn=_offline_embedder)
    res = engine.search("Tailscale mesh", limit=5)
    assert res["mode"] == "fts5"
    assert len(res["results"]) == 1
    assert res["results"][0]["path"] == "OfflineNote.md"
