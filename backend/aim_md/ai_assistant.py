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

from aim_md.markdown_index import (
    FRONTMATTER_RE,
    MULTI_INLINE_CODE_RE,
    MarkdownIndex,
    is_commonmark_fence_close,
    is_commonmark_fence_open,
)
from aim_md.semantic_search import SemanticSearchEngine
from aim_md.sync_engine import validate_outbound_http_url
from aim_md.vault_fs import VaultFS, atomic_write_bytes


KEYRING_KEY_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
HEADING_LINE_RE = re.compile(r"^[ \t]*#{1,6}[ \t]+")
SECRET_REDACT_RE = re.compile(
    r"(Bearer\s+\S+|aimv_lease_[A-Za-z0-9_.\-]+|sk-[A-Za-z0-9_\-]{8,})",
    re.IGNORECASE,
)

PROTECTED_SPAN_PATTERNS: tuple[re.Pattern[str], ...] = (
    MULTI_INLINE_CODE_RE,
    re.compile(r"!?\[\[[^\]]+\]\]"),
    re.compile(r"!?\[[^\]]*\]\([^)]+\)"),
    re.compile(r"<[^>]+>"),
    re.compile(r"https?://\S+", re.IGNORECASE),
    re.compile(r"\[![A-Za-z0-9_\-]+\][+-]?"),
    re.compile(r"(?:(?<=^)|(?<=[\s(\[{]))#[A-Za-z][A-Za-z0-9_/\-]*"),
)


LlmFn = Callable[[str, str], str]
KeyringGetter = Callable[[str, str], str | None]

ACTION_LINE_RE = re.compile(
    r"^\s*(?:[-*+]|\d+\.)?\s*(?:TODO|ACTION|NEXT|FOLLOW[- ]?UP)\s*[:\-]\s*(.+)$",
    re.IGNORECASE,
)


def _mask_protected_inline_spans(raw_line: str) -> str:
    """Replaces inline code, wikilinks, Markdown links/URLs, HTML tags, `[!CALLOUT]` markers, and `#tags` with same-length spaces."""
    masked = raw_line
    for pattern in PROTECTED_SPAN_PATTERNS:
        masked = pattern.sub(lambda m: " " * len(m.group(0)), masked)
    return masked


def _mask_body_prose_lines(body: str) -> list[tuple[str, str, str]]:
    """Splits `body` into `(stripped_raw_line, eol, masked_prose_or_empty)` tuples respecting CommonMark fences & headings."""
    entries: list[tuple[str, str, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for raw_with_eol in body.splitlines(keepends=True):
        if raw_with_eol.endswith("\r\n"):
            eol = "\r\n"
            stripped = raw_with_eol[:-2]
        elif raw_with_eol.endswith("\n"):
            eol = "\n"
            stripped = raw_with_eol[:-1]
        else:
            eol = ""
            stripped = raw_with_eol

        if not in_fence:
            opened = is_commonmark_fence_open(stripped)
            if opened is not None:
                in_fence = True
                fence_char, fence_len = opened
                entries.append((stripped, eol, ""))
                continue
            if HEADING_LINE_RE.match(stripped):
                entries.append((stripped, eol, ""))
                continue
            entries.append((stripped, eol, _mask_protected_inline_spans(stripped)))
        else:
            entries.append((stripped, eol, ""))
            if is_commonmark_fence_close(stripped, fence_char, fence_len):
                in_fence = False
                fence_char = ""
                fence_len = 0

    return entries


def _format_scrubbed_fallback_reason(exc: Exception) -> str:
    if isinstance(exc, (requests.ConnectionError, requests.Timeout, ConnectionError, TimeoutError)):
        return "offline"
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"http_{exc.response.status_code}"
    scrubbed = SECRET_REDACT_RE.sub("[REDACTED]", str(exc)).strip()
    return f"error: {scrubbed[:160]}" if scrubbed else "error"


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
        prov_low = (provider or "ollama").strip().lower()

        # 1. Explicit per-request ephemeral token ALWAYS wins (never persisted to disk)
        if ephemeral_token and ephemeral_token.strip():
            return {
                "mode": "ephemeral-header",
                "token": ephemeral_token.strip(),
                "proxy_url": None,
            }

        # 2. Local zero-auth Ollama ALWAYS uses direct local endpoint (never hijacked by ambient AIM_VAULT_LEASE!)
        if prov_low == "ollama":
            return {
                "mode": "local-no-auth",
                "token": None,
                "proxy_url": None,
            }

        lease = os.environ.get("AIM_VAULT_LEASE", "").strip()
        proxy_url = os.environ.get("AIM_VAULT_PROXY_URL", "").strip() or None

        # 3. Explicit `aim-vault-proxy` provider uses AIM_VAULT_LEASE + AIM_VAULT_PROXY_URL
        if prov_low == "aim-vault-proxy":
            if lease:
                return {
                    "mode": "aim-vault-lease",
                    "token": lease,
                    "proxy_url": proxy_url,
                }
            return {"mode": "unconfigured", "token": None, "proxy_url": None}

        # 4. `openai-compat` / custom providers: prefer OS Keyring first, then AIM_VAULT_LEASE without hijacking custom base_url
        clean_key = (keyring_key or "").strip()
        if KEYRING_KEY_RE.match(clean_key):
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

        if lease:
            return {
                "mode": "aim-vault-lease",
                "token": lease,
                "proxy_url": None,
            }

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
        self.config_path = self.index.meta_dir / "ai_config.json"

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
        self.fs._ensure_writable()
        atomic_write_bytes(self.config_path, json.dumps(safe, indent=2).encode("utf-8"))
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
        provider = cfg["provider"].strip().lower()
        creds = self.broker.resolve_llm_credentials(
            provider=provider,
            keyring_key=cfg["keyring_key"],
            ephemeral_token=ephemeral_token,
        )
        target_base = (
            creds["proxy_url"]
            if (provider == "aim-vault-proxy" and creds.get("proxy_url"))
            else cfg["base_url"]
        )
        base_url = validate_outbound_http_url(str(target_base))

        if provider == "ollama":
            ollama_headers: dict[str, str] = {}
            if creds["token"]:
                ollama_headers["Authorization"] = f"Bearer {creds['token']}"
            resp = requests.post(
                f"{base_url}/api/chat",
                headers=ollama_headers or None,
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

        headers = {"Content-Type": "application/json"}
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
        fallback_reason = "empty_response"

        try:
            answer = self._invoke_llm(
                "You are a concise sovereign Markdown vault assistant. Summarize the note in 3-5 crisp bullet points.",
                f"Note: {doc.path}\n\n{doc.content[:6000]}",
                ephemeral_token=ephemeral_token,
            )
            if answer:
                return {"path": doc.path, "mode": "llm", "summary": answer}
        except Exception as exc:
            fallback_reason = _format_scrubbed_fallback_reason(exc)

        body = FRONTMATTER_RE.sub("", doc.content).strip()
        prose_lines = [
            stripped
            for stripped, _eol, masked in _mask_body_prose_lines(body)
            if masked.strip() and not stripped.strip().startswith("---")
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
            bullets.append(f"- {ln.strip()[:180]}")

        return {
            "path": doc.path,
            "mode": "local_extractive",
            "fallback_reason": fallback_reason,
            "summary": "\n".join(bullets),
        }

    def extract_action_items(self, rel_path: str, ephemeral_token: str | None = None) -> dict[str, Any]:
        doc = self.fs.read_note(rel_path)
        outline = self.index.get_outline(doc.path)
        existing_texts = {t["text"].lower() for t in outline["tasks"]}
        fallback_reason = "empty_response"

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
        except Exception as exc:
            fallback_reason = _format_scrubbed_fallback_reason(exc)

        body = FRONTMATTER_RE.sub("", doc.content)
        candidates: list[str] = []
        for stripped, _eol, masked in _mask_body_prose_lines(body):
            if not masked.strip():
                continue
            m = ACTION_LINE_RE.match(stripped)
            if m:
                item = m.group(1).strip()
                if item and item.lower() not in existing_texts and item not in candidates:
                    candidates.append(item)

        return {
            "path": doc.path,
            "mode": "local_extractive",
            "fallback_reason": fallback_reason,
            "tasks": candidates,
        }

    @staticmethod
    def _scan_unlinked_terms_in_body(
        doc_path: str,
        body: str,
        all_notes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        masked_prose = "\n".join(masked for _raw, _eol, masked in _mask_body_prose_lines(body) if masked)
        raw_prose = "\n".join(raw for raw, _eol, masked in _mask_body_prose_lines(body) if masked)

        suggestions: list[dict[str, Any]] = []
        for other in all_notes:
            if other["path"] == doc_path:
                continue
            terms: list[str] = []
            if len(other["title"]) >= 3:
                terms.append(other["title"])
            if len(other["stem"]) >= 3 and other["stem"].lower() != other["title"].lower():
                terms.append(other["stem"])

            for term in terms:
                matches = list(re.finditer(rf"\b{re.escape(term)}\b", masked_prose, flags=re.IGNORECASE))
                if matches:
                    first_m = matches[0]
                    matched_exact = raw_prose[first_m.start() : first_m.end()]
                    suggestions.append({
                        "target_path": other["path"],
                        "target_stem": other["stem"],
                        "target_title": other["title"],
                        "matched_term": matched_exact,
                        "occurrences": len(matches),
                    })
                    break
        return suggestions

    def suggest_wikilinks(self, rel_path: str) -> dict[str, Any]:
        doc = self.fs.read_note(rel_path)
        all_notes = self.index.list_notes_for_query()
        fm_match = FRONTMATTER_RE.match(doc.content)
        body = doc.content[fm_match.end() :] if fm_match else doc.content
        suggestions = self._scan_unlinked_terms_in_body(doc.path, body, all_notes)
        return {"path": doc.path, "suggestions": suggestions}

    def apply_wikilinks(
        self,
        rel_path: str,
        target_paths: list[str],
        expected_etag: str | None = None,
    ) -> dict[str, Any]:
        with self.fs.write_lock():
            doc = self.fs.read_note(rel_path)
            all_notes = self.index.list_notes_for_query()
            fm_match = FRONTMATTER_RE.match(doc.content)
            prefix = doc.content[: fm_match.end()] if fm_match else ""
            body = doc.content[fm_match.end() :] if fm_match else doc.content

            suggested = {
                s["target_path"]: s for s in self._scan_unlinked_terms_in_body(doc.path, body, all_notes)
            }

            linked_count = 0
            for tp in target_paths:
                info = suggested.get(tp)
                if not info:
                    continue
                term = info["matched_term"]
                stem = info["target_stem"]
                term_re = re.compile(rf"\b{re.escape(term)}\b", flags=re.IGNORECASE)

                line_entries = _mask_body_prose_lines(body)
                rebuilt_lines: list[str] = []
                replaced = False

                for stripped, eol, masked in line_entries:
                    if not replaced and masked:
                        m = term_re.search(masked)
                        if m is not None:
                            start, end = m.span()
                            found = stripped[start:end]
                            wikilink_str = f"[[{stem}]]" if found == stem else f"[[{stem}|{found}]]"
                            rebuilt_lines.append(f"{stripped[:start]}{wikilink_str}{stripped[end:]}{eol}")
                            replaced = True
                            linked_count += 1
                            continue
                    rebuilt_lines.append(f"{stripped}{eol}")

                body = "".join(rebuilt_lines)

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
        fallback_reason = "empty_response"
        try:
            answer = self._invoke_llm(
                "Answer the user's question grounded strictly in the provided vault excerpts. Cite sources using [[NoteName]].",
                f"Question: {question}\n\nVault Context:\n{joined_context}",
                ephemeral_token=ephemeral_token,
            )
            if answer:
                return {"mode": "llm", "answer": answer, "citations": citations}
        except Exception as exc:
            fallback_reason = _format_scrubbed_fallback_reason(exc)

        if not citations:
            fallback = "No matching notes were found in the active vault for that query."
        else:
            lines = [f"Top vault matches for **{question}** (offline extractive mode):"]
            for c in citations:
                lines.append(f"- **[[{c['path']}]]** ({c['title']}): {c['snippet']}")
            fallback = "\n".join(lines)

        return {
            "mode": "local_extractive",
            "fallback_reason": fallback_reason,
            "answer": fallback,
            "citations": citations,
        }
