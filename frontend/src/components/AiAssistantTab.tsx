import React, { useEffect, useState } from "react";
import { Bot, Link2, ListChecks, Settings2, Shield, Sparkles } from "lucide-react";
import { aimApi, AiAssistantConfig, WikilinkSuggestion } from "../api/client";
import { MatrixButton } from "./MatrixControls";

export const AiAssistantTab: React.FC<{
  vaultId: string | null;
  activeNotePath: string | null;
  activeNoteEtag: string | null;
  readOnly: boolean;
  onOpenNote: (path: string) => void;
  onAppendTasksToNote: (tasks: string[]) => Promise<void>;
  onNoteMutated: () => Promise<void>;
  onFlushBeforeMutate?: () => Promise<string | null>;
}> = ({
  vaultId,
  activeNotePath,
  activeNoteEtag,
  readOnly,
  onOpenNote,
  onAppendTasksToNote,
  onNoteMutated,
  onFlushBeforeMutate,
}) => {
  const [cfg, setCfg] = useState<AiAssistantConfig>({
    provider: "ollama",
    base_url: "http://127.0.0.1:11434",
    model: "llama3.2",
    keyring_key: "openai-api-key",
  });
  const [authMode, setAuthMode] = useState("local-no-auth");
  const [showSettings, setShowSettings] = useState(false);

  const [busy, setBusy] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [summaryResult, setSummaryResult] = useState<{ mode: string; text: string } | null>(null);
  const [extractedTasks, setExtractedTasks] = useState<string[]>([]);
  const [suggestions, setSuggestions] = useState<WikilinkSuggestion[]>([]);

  const [question, setQuestion] = useState("");
  const [qaResult, setQaResult] = useState<{
    mode: string;
    answer: string;
    citations: Array<{ path: string; title: string; snippet: string }>;
  } | null>(null);

  useEffect(() => {
    if (!vaultId) return;
    aimApi
      .getAiConfig(vaultId)
      .then((res) => {
        setCfg(res.config);
        setAuthMode(res.auth_mode);
      })
      .catch(() => {});
  }, [vaultId]);

  if (!vaultId) {
    return <p className="aim-empty-hint">Mount a vault to activate the AI Shared Brain.</p>;
  }

  const handleSummarize = async () => {
    if (!activeNotePath) return;
    setBusy(true);
    setAiError(null);
    try {
      const res = await aimApi.aiSummarize(vaultId, activeNotePath);
      setSummaryResult({ mode: res.mode, text: res.summary });
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "AI summarize failed");
    } finally {
      setBusy(false);
    }
  };

  const handleExtractTasks = async () => {
    if (!activeNotePath) return;
    setBusy(true);
    setAiError(null);
    try {
      const res = await aimApi.aiExtractTasks(vaultId, activeNotePath);
      setExtractedTasks(res.tasks);
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "AI task extraction failed");
    } finally {
      setBusy(false);
    }
  };

  const handleScanLinks = async () => {
    if (!activeNotePath) return;
    setBusy(true);
    setAiError(null);
    try {
      const res = await aimApi.aiSuggestLinks(vaultId, activeNotePath);
      setSuggestions(res.suggestions);
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "Auto-link scan failed");
    } finally {
      setBusy(false);
    }
  };

  const handleApplyAllLinks = async () => {
    if (!activeNotePath || readOnly || suggestions.length === 0) return;
    setBusy(true);
    setAiError(null);
    try {
      const flushedEtag = onFlushBeforeMutate ? await onFlushBeforeMutate() : null;
      await aimApi.aiApplyLinks(vaultId, {
        path: activeNotePath,
        target_paths: suggestions.map((s) => s.target_path),
        expected_etag: flushedEtag ?? activeNoteEtag ?? undefined,
      });
      setSuggestions([]);
      await onNoteMutated();
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "Applying wikilinks failed");
    } finally {
      setBusy(false);
    }
  };

  const handleAskSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setAiError(null);
    try {
      const res = await aimApi.aiAskVault(vaultId, question.trim());
      setQaResult(res);
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "Vault Q&A failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="aim-inspector-section-list" data-testid="ai-assistant-panel">
      {aiError && <div className="aim-query-error">{aiError}</div>}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <span className="aim-provenance-pill" title="Zero plaintext .env credentials">
          <Shield size={11} />
          <span>AUTH: {authMode.toUpperCase()}</span>
        </span>
        <button
          type="button"
          className="aim-icon-btn"
          title="Configure Local Ollama or aim-vault Broker"
          onClick={() => setShowSettings((s) => !s)}
        >
          <Settings2 size={13} />
        </button>
      </div>

      {showSettings && (
        <div className="aim-ai-settings-card">
          <select
            aria-label="AI Provider"
            className="aim-vault-select"
            value={cfg.provider}
            onChange={(e) =>
              setCfg({ ...cfg, provider: e.target.value as AiAssistantConfig["provider"] })
            }
          >
            <option value="ollama">Local Ollama (127.0.0.1:11434)</option>
            <option value="aim-vault-proxy">aim-vault Capability Proxy Lease</option>
            <option value="openai-compat">OpenAI-Compatible (OS Keyring)</option>
          </select>
          <input
            type="text"
            className="aim-input-field"
            placeholder="Endpoint URL"
            value={cfg.base_url}
            onChange={(e) => setCfg({ ...cfg, base_url: e.target.value })}
          />
          <input
            type="text"
            className="aim-input-field"
            placeholder="Model (e.g. llama3.2)"
            value={cfg.model}
            onChange={(e) => setCfg({ ...cfg, model: e.target.value })}
          />
          {cfg.provider === "openai-compat" && (
            <input
              type="text"
              className="aim-input-field"
              placeholder="OS Keyring Key Name (openai-api-key)"
              value={cfg.keyring_key}
              onChange={(e) => setCfg({ ...cfg, keyring_key: e.target.value })}
            />
          )}
          <MatrixButton
            label="SAVE ENDPOINT"
            variant="primary"
            onClick={async () => {
              try {
                const saved = await aimApi.saveAiConfig(vaultId, cfg);
                setCfg(saved.config);
                setAuthMode(saved.auth_mode);
                setAiError(null);
                setShowSettings(false);
              } catch (err) {
                setAiError(err instanceof Error ? err.message : "Failed to save AI endpoint");
              }
            }}
          />
        </div>
      )}

      {activeNotePath && (
        <section>
          <div className="aim-section-label">
            <Sparkles size={13} />
            <span>ACTIVE NOTE COPILOT</span>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            <MatrixButton
              label="SUMMARIZE"
              variant="outline"
              disabled={busy}
              onClick={handleSummarize}
            />
            <MatrixButton
              label="TASKS"
              variant="outline"
              icon={<ListChecks size={12} />}
              disabled={busy}
              onClick={handleExtractTasks}
            />
            <MatrixButton
              label="AUTO-LINK"
              variant="outline"
              icon={<Link2 size={12} />}
              disabled={busy}
              onClick={handleScanLinks}
            />
          </div>

          {summaryResult && (
            <div className="aim-ai-result-card" data-testid="ai-summary-card">
              <div className="aim-line-badge" style={{ marginBottom: 4 }}>
                {summaryResult.mode.toUpperCase()}
              </div>
              <pre className="aim-ai-pre">{summaryResult.text}</pre>
            </div>
          )}

          {extractedTasks.length > 0 && (
            <div className="aim-ai-result-card">
              <div className="aim-line-badge" style={{ marginBottom: 6 }}>
                EXTRACTED ACTION ITEMS ({extractedTasks.length})
              </div>
              <ul style={{ margin: "0 0 8px 16px", padding: 0, fontSize: 12 }}>
                {extractedTasks.map((t, idx) => (
                  <li key={idx}>{t}</li>
                ))}
              </ul>
              {!readOnly && (
                <MatrixButton
                  label="+ APPEND TASKS TO NOTE"
                  variant="primary"
                  onClick={async () => {
                    await onAppendTasksToNote(extractedTasks);
                    setExtractedTasks([]);
                  }}
                />
              )}
            </div>
          )}

          {suggestions.length > 0 && (
            <div className="aim-ai-result-card" data-testid="ai-autolink-card">
              <div className="aim-line-badge" style={{ marginBottom: 6 }}>
                UNLINKED CONCEPTS ({suggestions.length})
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 5, marginBottom: 8 }}>
                {suggestions.map((s) => (
                  <div key={s.target_path} style={{ fontSize: 11.5 }}>
                    <code>{s.matched_term}</code> → <strong>[[{s.target_stem}]]</strong>
                  </div>
                ))}
              </div>
              {!readOnly && (
                <MatrixButton label="LINK ALL CONCEPTS" variant="primary" onClick={handleApplyAllLinks} />
              )}
            </div>
          )}
        </section>
      )}

      <section>
        <div className="aim-section-label">
          <Bot size={13} />
          <span>ASK VAULT (GROUNDED RAG)</span>
        </div>
        <form onSubmit={handleAskSubmit} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <input
            type="text"
            className="aim-input-field"
            placeholder="Ask a question across your vault…"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <MatrixButton label={busy ? "THINKING…" : "ASK VAULT"} type="submit" disabled={busy} onClick={() => {}} />
        </form>

        {qaResult && (
          <div className="aim-ai-result-card" data-testid="ai-qa-card">
            <div className="aim-line-badge" style={{ marginBottom: 4 }}>
              {qaResult.mode.toUpperCase()}
            </div>
            <pre className="aim-ai-pre">{qaResult.answer}</pre>
            {qaResult.citations.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 5, marginTop: 8 }}>
                {qaResult.citations.map((c) => (
                  <button
                    key={c.path}
                    type="button"
                    className="aim-tag-pill active"
                    onClick={() => onOpenNote(c.path)}
                  >
                    [[{c.title}]]
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
