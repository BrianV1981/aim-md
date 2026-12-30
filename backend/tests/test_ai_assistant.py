"""TDD test suite for Zero-Trust `aim-vault` SecretBroker & Local AI Vault Assistant."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aim_md.ai_assistant import AiVaultAssistant, SecretBroker
from aim_md.markdown_index import MarkdownIndex
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.vault_fs import VaultFS


def test_secret_broker_resolves_aim_vault_lease_and_keyring_without_plaintext_env(monkeypatch) -> None:
    monkeypatch.setenv("AIM_VAULT_LEASE", "aimv_lease_ephemeral_token_123")
    monkeypatch.setenv("AIM_VAULT_PROXY_URL", "http://127.0.0.1:19400")

    broker = SecretBroker(keyring_getter=lambda svc, name: "kr_secret_abc" if name == "openai-api-key" else None)
    lease_cred = broker.resolve_llm_credentials(provider="aim-vault-proxy")
    assert lease_cred["mode"] == "aim-vault-lease"
    assert lease_cred["token"] == "aimv_lease_ephemeral_token_123"
    assert lease_cred["proxy_url"] == "http://127.0.0.1:19400"

    monkeypatch.delenv("AIM_VAULT_LEASE", raising=False)
    kr_cred = broker.resolve_llm_credentials(provider="openai-compat", keyring_key="openai-api-key")
    assert kr_cred["mode"] == "os-keyring"
    assert kr_cred["token"] == "kr_secret_abc"


def test_ai_assistant_summarize_extract_tasks_autolink_and_rag_qa(tmp_path: Path) -> None:
    vault = tmp_path / "ai_vault"
    vault.mkdir()
    fs = VaultFS(vault)

    fs.write_note(
        "TailscaleSync.md",
        "# Tailscale Sync\nZero-paywall mesh delta synchronization across devices.\n",
    )
    fs.write_note(
        "CallTranscript.md",
        "---\ntitle: Q4 Engineering Call\n---\n"
        "# Q4 Engineering Call\n\n"
        "We reviewed Tailscale Sync performance across mobile nodes.\n"
        "TODO: Benchmark AIMENC1 throughput on Android.\n"
        "Action: Publish static documentation site by Friday.\n",
    )

    idx = MarkdownIndex(vault)
    idx.sync_vault()
    sem = SemanticSearchEngine(vault, idx, embed_fn=lambda _: (_ for _ in ()).throw(ConnectionError("offline")))

    # 1. Offline local deterministic fallback (zero external LLM required!)
    offline_ai = AiVaultAssistant(
        fs,
        idx,
        sem,
        llm_fn=lambda _sys, _usr: (_ for _ in ()).throw(ConnectionError("Ollama offline")),
    )

    summary = offline_ai.summarize_note("CallTranscript.md")
    assert summary["mode"] == "local_extractive"
    assert "Q4 Engineering Call" in summary["summary"]

    extracted = offline_ai.extract_action_items("CallTranscript.md")
    assert len(extracted["tasks"]) >= 2
    assert any("Benchmark AIMENC1" in t for t in extracted["tasks"])

    # Auto-link unlinked mention of "Tailscale Sync" -> [[TailscaleSync|Tailscale Sync]]
    suggestions = offline_ai.suggest_wikilinks("CallTranscript.md")
    assert len(suggestions["suggestions"]) == 1
    assert suggestions["suggestions"][0]["target_path"] == "TailscaleSync.md"

    applied = offline_ai.apply_wikilinks("CallTranscript.md", target_paths=["TailscaleSync.md"])
    assert "[[TailscaleSync|Tailscale Sync]]" in applied["content"]

    # 2. Live LLM-backed RAG Q&A with cited vault notes
    captured_prompts: list[tuple[str, str]] = []

    def mock_llm(system_prompt: str, user_prompt: str) -> str:
        captured_prompts.append((system_prompt, user_prompt))
        return "Based on [[TailscaleSync]], mesh delta sync runs at $0 forever."

    online_ai = AiVaultAssistant(fs, idx, sem, llm_fn=mock_llm)
    qa: dict[str, Any] = online_ai.ask_vault("How does mesh delta sync work?")
    assert qa["mode"] == "llm"
    assert "[[TailscaleSync]]" in qa["answer"]
    assert any(c["path"] == "TailscaleSync.md" for c in qa["citations"])
    assert "TailscaleSync.md" in captured_prompts[0][1]
