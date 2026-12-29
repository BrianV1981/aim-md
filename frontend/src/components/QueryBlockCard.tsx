import React, { useCallback, useEffect, useState } from "react";
import { Database, RefreshCw } from "lucide-react";
import { aimApi, QueryExecutionResponse } from "../api/client";

function formatCellValue(val: unknown): React.ReactNode {
  if (val === null || val === undefined || val === "") return "—";
  if (Array.isArray(val)) {
    return (
      <span className="aim-tag-strip">
        {val.map((v, idx) => (
          <span key={idx} className="aim-tag-pill active">
            #{String(v)}
          </span>
        ))}
      </span>
    );
  }
  if (typeof val === "boolean") return val ? "true" : "false";
  return String(val);
}

export const QueryBlockCard: React.FC<{
  vaultId: string;
  queryText: string;
  syntax: "aim-query" | "dataview";
  readOnly?: boolean;
  onOpenNote: (path: string) => void;
  onToggleTask: (path: string, lineNumber: number) => void;
}> = ({ vaultId, queryText, syntax, readOnly = false, onOpenNote, onToggleTask }) => {
  const [data, setData] = useState<QueryExecutionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);

  const runQuery = useCallback(async () => {
    try {
      setError(null);
      const res = await aimApi.executeQuery(vaultId, queryText, syntax);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Query execution failed");
    }
  }, [vaultId, queryText, syntax]);

  useEffect(() => {
    runQuery();
  }, [runQuery, nonce]);

  return (
    <div className="aim-query-card" data-testid="aim-query-card">
      <div className="aim-query-header">
        <span className="aim-query-badge">
          <Database size={12} />
          <span>{syntax.toUpperCase()} · {data?.view?.toUpperCase() || "QUERY"}</span>
        </span>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {data && <span className="aim-line-badge">{data.count} results</span>}
          <button
            type="button"
            className="aim-icon-btn"
            title="Refresh live query"
            onClick={() => setNonce((n) => n + 1)}
          >
            <RefreshCw size={12} />
          </button>
        </div>
      </div>

      {error && <div className="aim-query-error">{error}</div>}

      {!error && data && data.view === "table" && (
        <div className="aim-table-wrap" style={{ marginBottom: 0 }}>
          <table className="aim-preview-table">
            <thead>
              <tr>
                {(data.columns ?? ["title", "path"]).map((col) => (
                  <th key={col}>{col}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(data.rows ?? []).map((row) => (
                <tr key={row.path}>
                  {(data.columns ?? ["title", "path"]).map((col, idx) => (
                    <td key={col}>
                      {col === "title" || col === "path" || idx === 0 ? (
                        <button
                          type="button"
                          className="aim-preview-wikilink"
                          onClick={() => onOpenNote(row.path)}
                        >
                          {String(row[col] ?? row.title)}
                        </button>
                      ) : (
                        formatCellValue(row[col])
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!error && data && data.view === "cards" && (
        <div className="aim-query-cards-grid">
          {(data.rows ?? []).map((row) => (
            <div
              key={row.path}
              className="aim-query-stat-card"
              onClick={() => onOpenNote(row.path)}
            >
              <div className="aim-query-card-title">{row.title}</div>
              <div className="aim-query-card-meta">
                {(data.columns ?? [])
                  .filter((c) => c !== "title")
                  .map((col) => (
                    <div key={col} className="aim-query-kv">
                      <span className="aim-fm-key">{col}:</span>
                      <span>{formatCellValue(row[col])}</span>
                    </div>
                  ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {!error && data && data.view === "list" && (
        <div className="aim-query-list">
          {(data.rows ?? []).map((row) => (
            <div key={row.path} className="aim-preview-bullet">
              <span className="aim-bullet-dot">•</span>
              <button
                type="button"
                className="aim-preview-wikilink"
                onClick={() => onOpenNote(row.path)}
              >
                {row.title}
              </button>
              <span className="aim-omni-path" style={{ marginLeft: 8 }}>
                {row.path}
              </span>
            </div>
          ))}
        </div>
      )}

      {!error && data && data.view === "tasks" && (
        <div className="aim-task-list">
          {(data.tasks ?? []).map((t, idx) => (
            <div key={`${t.path}-${t.line_number}-${idx}`} className="aim-preview-task">
              <input
                type="checkbox"
                checked={t.checked}
                disabled={readOnly || !t.path}
                onChange={() => {
                  if (t.path) {
                    onToggleTask(t.path, t.line_number);
                    window.setTimeout(() => setNonce((n) => n + 1), 150);
                  }
                }}
              />
              <span className={t.checked ? "aim-task-done" : ""}>{t.text}</span>
              {t.path && (
                <button
                  type="button"
                  className="aim-vault-task-source"
                  style={{ marginLeft: "auto" }}
                  onClick={() => t.path && onOpenNote(t.path)}
                >
                  {t.note_title || t.path}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
