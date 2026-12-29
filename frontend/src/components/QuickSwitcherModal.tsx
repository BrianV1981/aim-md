import React, { useEffect, useRef, useState } from "react";
import { FilePlus2, FileText, Search, Sparkles } from "lucide-react";
import { aimApi, SearchHit } from "../api/client";

export const QuickSwitcherModal: React.FC<{
  open: boolean;
  vaultId: string | null;
  readOnly: boolean;
  onClose: () => void;
  onSelectNote: (path: string) => void;
  onCreateNote: (path: string) => void;
}> = ({ open, vaultId, readOnly, onClose, onSelectNote, onCreateNote }) => {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchHit[]>([]);
  const [mode, setMode] = useState<"hybrid" | "fts5">("fts5");
  const [selectedIdx, setSelectedIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setSelectedIdx(0);
    window.setTimeout(() => inputRef.current?.focus(), 10);
  }, [open]);

  useEffect(() => {
    if (!open || !vaultId) return;
    let cancelled = false;
    const handle = window.setTimeout(async () => {
      try {
        const res = await aimApi.search(vaultId, query, true);
        if (!cancelled) {
          setResults(res.results);
          setMode(res.mode);
          setSelectedIdx(0);
        }
      } catch {
        if (!cancelled) setResults([]);
      }
    }, 110);
    return () => {
      cancelled = true;
      window.clearTimeout(handle);
    };
  }, [open, vaultId, query]);

  if (!open) return null;

  const trimmed = query.trim();
  const canCreate = !readOnly && trimmed.length > 0;
  const normalizedCreatePath = trimmed.toLowerCase().endsWith(".md") ? trimmed : `${trimmed}.md`;

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIdx((i) => Math.min(Math.max(0, results.length - 1), i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIdx((i) => Math.max(0, i - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (e.shiftKey && canCreate) {
        onCreateNote(normalizedCreatePath);
        onClose();
      } else if (results[selectedIdx]) {
        onSelectNote(results[selectedIdx].path);
        onClose();
      } else if (canCreate) {
        onCreateNote(normalizedCreatePath);
        onClose();
      }
    }
  };

  return (
    <div className="aim-modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="aim-omnisearch-modal" onClick={(e) => e.stopPropagation()}>
        <div className="aim-omni-input-row">
          <Search size={17} className="aim-omni-icon" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            placeholder="Quick Switcher & Hybrid Search — filename, full-text, or concept…"
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
          />
          <span className="aim-omni-mode-pill">
            <Sparkles size={11} />
            {mode === "hybrid" ? "HYBRID LANCEDB+FTS5" : "SQLITE FTS5 LOCAL"}
          </span>
        </div>

        <div className="aim-omni-results">
          {results.map((hit, idx) => (
            <button
              key={hit.path}
              type="button"
              className={`aim-omni-item ${idx === selectedIdx ? "selected" : ""}`}
              onMouseEnter={() => setSelectedIdx(idx)}
              onClick={() => {
                onSelectNote(hit.path);
                onClose();
              }}
            >
              <div className="aim-omni-item-top">
                <span className="aim-omni-title">
                  <FileText size={14} />
                  {hit.title}
                </span>
                <span className="aim-omni-path">{hit.path}</span>
              </div>
              {hit.snippet && (
                <div className="aim-omni-snippet">
                  {hit.snippet.replace(/<\/?mark>/g, "")}
                </div>
              )}
            </button>
          ))}

          {canCreate && (
            <button
              type="button"
              className="aim-omni-create"
              onClick={() => {
                onCreateNote(normalizedCreatePath);
                onClose();
              }}
            >
              <FilePlus2 size={15} />
              <span>Create new note "{normalizedCreatePath}" (Shift+Enter)</span>
            </button>
          )}

          {results.length === 0 && !canCreate && (
            <div className="aim-empty-hint" style={{ padding: "20px" }}>
              No matching notes found in vault.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
