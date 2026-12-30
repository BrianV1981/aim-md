"""Zero-Trust `aim-vault` SecretBroker & Local AI Vault Assistant (Ollama / OpenAI-compat / Offline Fallback)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

import keyring
import requests

from aim_md.markdown_index import FRONTMATTER_RE, MarkdownIndex
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.sync_engine import validate_outbound_http_url
from aim_md.vault_fs import VaultFS

KEYRING_KEY_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


LlmFn = Callable[[str, str], str]
KeyringGetter = Callable[[str, str], str | None]

ACTION_LINE_RE = re.compile(
    r"^\s*(?:[-*+]|\d+\.)?\s*(?:TODO|ACTION|NEXT|FOLLOW[- ]?UP)\s*[:\-]\s*(.+)$",
    re.IGNORECASE,
)


class SecretBroker:
    """Zero-plaintext-`.env` credential broker integrating `aim-vault` leases and OS Keyring."""

    def __init__(self, keyring_getter: KeyringGetter | None = None) -> None:
        self._keyring_getter = keyring_getter or keyring.get_password

    def resolve_llm_credentials(
        self,
        provider: str = "ollama",
        keyring_key: str = "openai-api-key",
        ephemeral_token: str | None = None,
    ) -> dict[str, str | None]:
        # 1. Active aim-vault ephemeral capability proxy lease (`aimv_lease_...`)
        lease = os.environ.get("AIM_VAULT_LEASE", "").strip()
        proxy_url = os.environ.get("AIM_VAULT_PROXY_URL", "").strip() or None
        if lease and (provider == "aim-vault-proxy" or lease.startswith("aimv_lease_")):
            return {
                "mode": "aim-vault-lease",
                "token": lease,
                "proxy_url": proxy_url,
            }

        # 2. In-memory request-scoped token (never persisted to disk)
        if ephemeral_token and ephemeral_token.strip():
            return {
                "mode": "ephemeral-header",
                "token": ephemeral_token.strip(),
                "proxy_url": None,
            }

        # 3. Local zero-auth Ollama
        if provider.lower() == "ollama":
            return {
                "mode": "local-no-auth",
                "token": None,
                "proxy_url": None,
            }

        # 4. OS Keyring (`aim-system` / `aim-md` services via joshua_os aim_vault contract)
        clean_key = (keyring_key or "").strip()
        if not KEYRING_KEY_RE.match(clean_key):
            return {"mode": "unconfigured", "token": None, "proxy_url": None}
        for service_name in ("aim-system", "aim-md"):
            try:
                secret = self._keyring_getter(service_name, clean_key)
                if secret and secret.strip():
                    return {
                        "mode": "os-keyring",
                        "token": secret.strip(),
                        "proxy_url": None,
                    }
            except Exception:
                continue

        return {"mode": "unconfigured", "token": None, "proxy_url": None}


class AiVaultAssistant:
    """Grounded vault AI assistant supporting local Ollama, `aim-vault`-brokered endpoints, and air-gapped fallback."""

    def __init__(
        self,
        vault_fs: VaultFS,
        markdown_index: MarkdownIndex,
        semantic_search: SemanticSearchEngine,
        llm_fn: LlmFn | None = None,
        secret_broker: SecretBroker | None = None,
    ) -> None:
        self.fs = vault_fs
        self.index = markdown_index
        self.semantic = semantic_search
        self._custom_llm_fn = llm_fn
        self.broker = secret_broker or SecretBroker()
        self.config_path = self.fs.root / ".aim-md" / "ai_config.json"

    def load_config(self) -> dict[str, Any]:
        default_cfg = {
            "provider": "ollama",
            "base_url": os.environ.get("AIM_OLLAMA_URL") or "http://127.0.0.1:11434",
            "model": os.environ.get("AIM_LLM_MODEL") or "llama3.2",
            "keyring_key": "openai-api-key",
        }
        if not self.config_path.is_file():
            return default_cfg
        try:
            saved = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                return {**default_cfg, **{k: v for k, v in saved.items() if k in default_cfg}}
        except Exception:
            pass
        return default_cfg

    def save_config(self, cfg: dict[str, Any]) -> dict[str, Any]:
        """Persists ONLY non-secret endpoint/model configuration."""
        current = self.load_config()
        raw_base = str(cfg.get("base_url") or current["base_url"]).strip()
        validated_base = validate_outbound_http_url(raw_base)
        raw_kr = str(cfg.get("keyring_key") or current["keyring_key"]).strip()
        if not KEYRING_KEY_RE.match(raw_kr):
            raise ValueError("Invalid keyring_key identifier.")
        safe = {
            "provider": str(cfg.get("provider") or current["provider"]),
            "base_url": validated_base,
            "model": str(cfg.get("model") or current["model"]),
            "keyring_key": raw_kr,
        }
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(safe, indent=2), encoding="utf-8")
        return safe

    def _invoke_llm(
        self,
        system_prompt: str,
        user_prompt: str,
        ephemeral_token: str | None = None,
    ) -> str:
        if self._custom_llm_fn is not None:
            return self._custom_llm_fn(system_prompt, user_prompt)

        cfg = self.load_config()
        provider = cfg["provider"].lower()
        creds = self.broker.resolve_llm_credentials(
            provider=provider,
            keyring_key=cfg["keyring_key"],
            ephemeral_token=ephemeral_token,
        )
        base_url = validate_outbound_http_url(creds["proxy_url"] or cfg["base_url"])

        if provider == "ollama":
            resp = requests.post(
                f"{base_url}/api/chat",
                json={
                    "model": cfg["model"],
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=12.0,
                allow_redirects=False,
            )
            resp.raise_for_status()
            data = resp.json()
            return str((data.get("message") or {}).get("content") or "").strip()

        parsed_base = urlsplit(base_url)
        host_low = (parsed_base.hostname or "").strip("[]").lower()
        is_loopback = host_low in ("127.0.0.1", "localhost", "::1")
        if creds["mode"] == "os-keyring" and parsed_base.scheme.lower() != "https" and not is_loopback:
            raise ValueError("Refusing to transmit OS Keyring credential over non-HTTPS remote URL.")

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if creds["token"]:
            headers["Authorization"] = f"Bearer {creds['token']}"

        chat_url = base_url if base_url.endswith("/chat/completions") else f"{base_url}/v1/chat/completions"
        resp = requests.post(
            chat_url,
            headers=headers,
            json={
                "model": cfg["model"],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
            },
            timeout=15.0,
            allow_redirects=False,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("Empty completion response from LLM endpoint.")
        return str((choices[0].get("message") or {}).get("content") or "").strip()

    def summarize_note(self, rel_path: str, ephemeral_token: str | None = None) -> dict[str, Any]:
        doc = self.fs.read_note(rel_path)
        meta = self.index.get_note_metadata(doc.path) or {"title": Path(doc.path).stem, "tags": []}
        outline = self.index.get_outline(doc.path)

        try:
            answer = self._invoke_llm(
                "You are a concise sovereign Markdown vault assistant. Summarize the note in 3-5 crisp bullet points.",
                f"Note: {doc.path}\n\n{doc.content[:6000]}",
                ephemeral_token=ephemeral_token,
            )
            if answer:
                return {"path": doc.path, "mode": "llm", "summary": answer}
        except Exception:
            pass

        # Air-gapped deterministic extractive summary fallback
        body = FRONTMATTER_RE.sub("", doc.content).strip()
        prose_lines = [
            ln.strip()
            for ln in body.splitlines()
            if ln.strip() and not ln.strip().startswith(("#", "```", "~~~", "---"))
        ]
        headings = [h["text"] for h in outline["headings"]]
        tasks = outline["tasks"]
        done_cnt = sum(1 for t in tasks if t["checked"])

        bullets = [f"- **Title:** {meta['title']} (`{doc.path}`)"]
        if headings:
            bullets.append(f"- **Sections:** {', '.join(headings[:6])}")
        if tasks:
            bullets.append(f"- **Tasks:** {done_cnt}/{len(tasks)} completed")
        for ln in prose_lines[:3]:
            bullets.append(f"- {ln[:180]}")

        return {
            "path": doc.path,
            "mode": "local_extractive",
            "summary": "\n".join(bullets),
        }

    def extract_action_items(self, rel_path: str, ephemeral_token: str | None = None) -> dict[str, Any]:
        doc = self.fs.read_note(rel_path)
        outline = self.index.get_outline(doc.path)
        existing_texts = {t["text"].lower() for t in outline["tasks"]}

        try:
            raw_llm = self._invoke_llm(
                "Extract concrete action items from the note. Output ONLY one plain task description per line without checkboxes.",
                doc.content[:6000],
                ephemeral_token=ephemeral_token,
            )
            llm_tasks = [
                re.sub(r"^\s*[-*+]\s*(?:\[[ xX]\]\s*)?", "", ln).strip()
                for ln in raw_llm.splitlines()
                if ln.strip()
            ]
            filtered = [t for t in llm_tasks if t and t.lower() not in existing_texts]
            if filtered:
                return {"path": doc.path, "mode": "llm", "tasks": filtered[:12]}
        except Exception:
            pass

        body = FRONTMATTER_RE.sub("", doc.content)
        candidates: list[str] = []
        for ln in body.splitlines():
            m = ACTION_LINE_RE.match(ln)
            if m:
                item = m.group(1).strip()
                if item and item.lower() not in existing_texts and item not in candidates:
                    candidates.append(item)

        return {"path": doc.path, "mode": "local_extractive", "tasks": candidates}

    def suggest_wikilinks(self, rel_path: str) -> dict[str, Any]:
        doc = self.fs.read_note(rel_path)
        all_notes = self.index.list_notes_for_query()

        fm_match = FRONTMATTER_RE.match(doc.content)
        body = doc.content[fm_match.end() :] if fm_match else doc.content
        # Mask existing [[...]] links and code blocks before scanning
        scrubbed = re.sub(r"`{3,}[\s\S]*?`{3,}", " ", body)
        scrubbed = re.sub(r"!?\[\[[^\]]+\]\]", " ", scrubbed)

        suggestions: list[dict[str, Any]] = []
        for other in all_notes:
            if other["path"] == doc.path:
                continue
            terms = []
            if len(other["title"]) >= 3:
                terms.append(other["title"])
            if len(other["stem"]) >= 3 and other["stem"].lower() != other["title"].lower():
                terms.append(other["stem"])

            for term in terms:
                matches = list(re.finditer(rf"\b{re.escape(term)}\b", scrubbed, flags=re.IGNORECASE))
                if matches:
                    suggestions.append({
                        "target_path": other["path"],
                        "target_stem": other["stem"],
                        "target_title": other["title"],
                        "matched_term": matches[0].group(0),
                        "occurrences": len(matches),
                    })
                    break

        return {"path": doc.path, "suggestions": suggestions}

    def apply_wikilinks(
        self,
        rel_path: str,
        target_paths: list[str],
        expected_etag: str | None = None,
    ) -> dict[str, Any]:
        doc = self.fs.read_note(rel_path)
        suggested = {
            s["target_path"]: s for s in self.suggest_wikilinks(doc.path)["suggestions"]
        }

        fm_match = FRONTMATTER_RE.match(doc.content)
        prefix = doc.content[: fm_match.end()] if fm_match else ""
        body = doc.content[fm_match.end() :] if fm_match else doc.content

        linked_count = 0
        for tp in target_paths:
            info = suggested.get(tp)
            if not info:
                continue
            term = info["matched_term"]
            stem = info["target_stem"]

            # Replace first unlinked occurrence outside headings and existing [[...]]
            lines = body.splitlines(keepends=True)
            in_fence = False
            for idx_l, line in enumerate(lines):
                if line.lstrip().startswith(("```", "~~~")):
                    in_fence = not in_fence
                    continue
                if in_fence or line.lstrip().startswith("#"):
                    continue
                # Split around existing [[...]] spans so we never nest wikilinks
                segments = re.split(r"(!?\[\[[^\]]+\]\])", line)
                replaced_here = False
                for s_idx in range(0, len(segments), 2):
                    def _repl(m: re.Match[str]) -> str:
                        found = m.group(0)
                        if found == stem:
                            return f"[[{stem}]]"
                        return f"[[{stem}|{found}]]"

                    new_seg, n = re.subn(
                        rf"\b{re.escape(term)}\b",
                        _repl,
                        segments[s_idx],
                        count=1,
                        flags=re.IGNORECASE,
                    )
                    if n > 0:
                        segments[s_idx] = new_seg
                        replaced_here = True
                        linked_count += 1
                        break
                if replaced_here:
                    lines[idx_l] = "".join(segments)
                    break
            body = "".join(lines)

        updated_content = prefix + body
        updated = self.fs.write_note(
            doc.path,
            updated_content,
            expected_etag=expected_etag if expected_etag is not None else doc.etag,
        )
        self.index.index_file(updated.path)
        return {**updated.to_dict(), "linked_count": linked_count}

    def ask_vault(
        self,
        question: str,
        limit: int = 5,
        ephemeral_token: str | None = None,
    ) -> dict[str, Any]:
        search_res = self.semantic.search(question, limit=limit, allow_semantic=True)
        citations: list[dict[str, str]] = []
        context_blocks: list[str] = []

        for hit in search_res["results"][:limit]:
            try:
                note_doc = self.fs.read_note(hit["path"])
                excerpt = FRONTMATTER_RE.sub("", note_doc.content).strip()[:1200]
            except Exception:
                excerpt = hit.get("snippet") or ""
            citations.append({
                "path": hit["path"],
                "title": hit["title"],
                "snippet": (hit.get("snippet") or excerpt[:180]).replace("<mark>", "").replace("</mark>", ""),
            })
            context_blocks.append(f"### [[{hit['path']}]] ({hit['title']})\n{excerpt}")

        joined_context = "\n\n".join(context_blocks) if context_blocks else "(No matching notes found)"
        try:
            answer = self._invoke_llm(
                "Answer the user's question grounded strictly in the provided vault excerpts. Cite sources using [[NoteName]].",
                f"Question: {question}\n\nVault Context:\n{joined_context}",
                ephemeral_token=ephemeral_token,
            )
            if answer:
                return {"mode": "llm", "answer": answer, "citations": citations}
        except Exception:
            pass

        if not citations:
            fallback = "No matching notes were found in the active vault for that query."
        else:
            lines = [f"Top vault matches for **{question}** (offline extractive mode):"]
            for c in citations:
                lines.append(f"- **[[{c['path']}]]** ({c['title']}): {c['snippet']}")
            fallback = "\n".join(lines)

        return {"mode": "local_extractive", "answer": fallback, "citations": citations}
