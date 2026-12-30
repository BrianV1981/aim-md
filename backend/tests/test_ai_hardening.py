"""Regression test suite for Issue #12: SecretBroker precedence (Ollama vs AIM_VAULT_LEASE vs ephemeral_token) & span-safe suggest_wikilinks / apply_wikilinks masking + fallback_reason diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import requests

from aim_md.ai_assistant import AiVaultAssistant, SecretBroker
from aim_md.markdown_index import MarkdownIndex
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.vault_fs import VaultFS


def test_secret_broker_ollama_never_hijacked_by_ambient_lease_and_ephemeral_token_wins(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("AIM_VAULT_LEASE", "aimv_lease_ambient_workstation_token")
    monkeypatch.setenv("AIM_VAULT_PROXY_URL", "http://127.0.0.1:19999")

    broker = SecretBroker(keyring_getter=lambda _svc, key: "kr_tok" if key == "openai-api-key" else None)

    # 1. Explicit `ephemeral_token` ALWAYS wins over ambient AIM_VAULT_LEASE!
    eph = broker.resolve_llm_credentials(provider="aim-vault-proxy", ephemeral_token="eph_req_tok_999")
    assert eph["mode"] == "ephemeral-header"
    assert eph["token"] == "eph_req_tok_999"
    assert eph["proxy_url"] is None

    # 2. `provider="ollama"` ALWAYS uses `local-no-auth` (`proxy_url=None`), NEVER hijacked by AIM_VAULT_LEASE!
    ol = broker.resolve_llm_credentials(provider="ollama")
    assert ol["mode"] == "local-no-auth"
    assert ol["token"] is None
    assert ol["proxy_url"] is None

    # Verify `_invoke_llm` actually posts directly to `http://127.0.0.1:11434/api/chat` even with AIM_VAULT_LEASE set!
    vault = tmp_path / "ollama_vault"
    vault.mkdir()
    fs = VaultFS(vault)
    fs.write_note("Test.md", "# Test\nHello local Ollama.\n")
    idx = MarkdownIndex(vault)
    idx.sync_vault()
    sem = SemanticSearchEngine(vault, idx, embed_fn=lambda _: (_ for _ in ()).throw(ConnectionError("offline")))
    ai = AiVaultAssistant(fs, idx, sem, secret_broker=broker)
    ai.save_config({"provider": "ollama", "base_url": "http://127.0.0.1:11434", "model": "llama3.2"})

    called_urls: list[str] = []

    class _FakeResp:
        status_code = 200

        @staticmethod
        def raise_for_status() -> None:
            return None

        @staticmethod
        def json() -> dict[str, Any]:
            return {"message": {"content": "- Direct local Ollama summary"}}

    def fake_post(url: str, **kwargs: Any) -> _FakeResp:
        called_urls.append(url)
        assert kwargs.get("headers") is None
        return _FakeResp()

    monkeypatch.setattr(requests, "post", fake_post)
    res = ai.summarize_note("Test.md")
    assert res["mode"] == "llm"
    assert called_urls == ["http://127.0.0.1:11434/api/chat"]

    # 3. `openai-compat` prefers OS Keyring before AIM_VAULT_LEASE and never hijacks custom base_url
    oa = broker.resolve_llm_credentials(provider="openai-compat", keyring_key="openai-api-key")
    assert oa["mode"] == "os-keyring"
    assert oa["token"] == "kr_tok"
    assert oa["proxy_url"] is None


def test_apply_wikilinks_preserves_urls_code_spans_callouts_tags_tilde_and_4backtick_fences_and_fallback_reason(
    tmp_path: Path,
) -> None:
    vault = tmp_path / "span_safe_vault"
    vault.mkdir()
    fs = VaultFS(vault)

    fs.write_note("Note.md", "# Note\nCanonical Note target.\n")
    fs.write_note("API.md", "# API\nCanonical API target.\n")

    source_text = (
        "---\n"
        "title: Note & API Audit\n"
        "tags: [note, api]\n"
        "---\n"
        "# Note and API Heading\n"
        "> [!NOTE] Callout Header\n"
        "> Markdown link: [docs](https://host.example/Note/api/v1) and raw https://host.example/API/Note\n"
        "Inline code: `Note` and `` `API` `` plus tags #note and #api.\n"
        "~~~\n"
        "Fenced Note and API inside tilde block\n"
        "~~~\n"
        "````markdown\n"
        "```python\n"
        "# Nested Note and API inside 4-backtick block\n"
        "```\n"
        "````\n"
        "Already linked: [[Note]] and [[API|existing api]].\n"
        "Genuine prose mention of Note alongside genuine API reference.\n"
    )
    fs.write_note("Draft.md", source_text)

    idx = MarkdownIndex(vault)
    idx.sync_vault()
    sem = SemanticSearchEngine(vault, idx, embed_fn=lambda _: (_ for _ in ()).throw(ConnectionError("offline")))

    # Verify fallback_reason is populated and scrubbed of any Bearer/lease tokens when LLM fails
    def failing_llm(_sys: str, _usr: str) -> str:
        raise RuntimeError("Upstream rejected Bearer secret-super-sensitive-token and aimv_lease_secret123")

    ai = AiVaultAssistant(fs, idx, sem, llm_fn=failing_llm)
    sum_fallback = ai.summarize_note("Draft.md")
    assert sum_fallback["mode"] == "local_extractive"
    assert "fallback_reason" in sum_fallback
    assert "secret-super-sensitive-token" not in sum_fallback["fallback_reason"]
    assert "aimv_lease_secret123" not in sum_fallback["fallback_reason"]
    assert "[REDACTED]" in sum_fallback["fallback_reason"]

    # Suggest & apply wikilinks: ONLY the genuine prose mentions on the final line may be mutated!
    suggestions = ai.suggest_wikilinks("Draft.md")["suggestions"]
    by_path = {s["target_path"]: s for s in suggestions}
    assert by_path["Note.md"]["occurrences"] == 1
    assert by_path["API.md"]["occurrences"] == 1

    applied = ai.apply_wikilinks("Draft.md", target_paths=["Note.md", "API.md"])
    assert applied["linked_count"] == 2
    out = applied["content"]

    # Protected regions are 100% untouched:
    assert "title: Note & API Audit\n" in out
    assert "# Note and API Heading\n" in out
    assert "> [!NOTE] Callout Header\n" in out
    assert "[docs](https://host.example/Note/api/v1)" in out
    assert "https://host.example/API/Note" in out
    assert "`Note` and `` `API` ``" in out
    assert "tags #note and #api." in out
    assert "~~~\nFenced Note and API inside tilde block\n~~~\n" in out
    assert "# Nested Note and API inside 4-backtick block\n" in out
    assert "Already linked: [[Note]] and [[API|existing api]].\n" in out

    # Genuine prose mentions on the last line ARE linked cleanly:
    assert "Genuine prose mention of [[Note]] alongside genuine [[API]] reference.\n" in out
