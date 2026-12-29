import React, { useMemo, useState } from "react";
import { CheckSquare, Filter } from "lucide-react";
import { TaskItem } from "../api/client";
import { MatrixButton, MatrixChip } from "./MatrixControls";

export const TasksModal: React.FC<{
  open: boolean;
  tasks: TaskItem[];
  tags: Array<{ tag: string; count: number }>;
  readOnly: boolean;
  onClose: () => void;
  onToggleTask: (path: string, lineNumber: number) => void;
  onOpenNote: (path: string) => void;
}> = ({ open, tasks, tags, readOnly, onClose, onToggleTask, onOpenNote }) => {
  const [statusFilter, setStatusFilter] = useState<"open" | "done" | "all">("open");
  const [tagFilter, setTagFilter] = useState<string>("");
  const [folderFilter, setFolderFilter] = useState<string>("");
  const [textQuery, setTextQuery] = useState<string>("");

  const folders = useMemo(() => {
    const set = new Set<string>();
    for (const t of tasks) {
      if (t.path && t.path.includes("/")) {
        set.add(t.path.split("/")[0]);
      }
    }
    return Array.from(set).sort();
  }, [tasks]);

  const filtered = useMemo(() => {
    return tasks.filter((t) => {
      if (statusFilter === "open" && t.checked) return false;
      if (statusFilter === "done" && !t.checked) return false;
      if (folderFilter && !(t.path || "").startsWith(`${folderFilter}/`)) return false;
      if (tagFilter && !t.text.toLowerCase().includes(`#${tagFilter.toLowerCase()}`)) return false;
      if (
        textQuery.trim() &&
        !t.text.toLowerCase().includes(textQuery.trim().toLowerCase()) &&
        !(t.path || "").toLowerCase().includes(textQuery.trim().toLowerCase())
      ) {
        return false;
      }
      return true;
    });
  }, [tasks, statusFilter, folderFilter, tagFilter, textQuery]);

  if (!open) return null;

  return (
    <div className="aim-modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="aim-dialog-card" style={{ width: "min(760px, 94vw)" }} onClick={(e) => e.stopPropagation()}>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "12px 18px",
            borderBottom: "1px solid var(--aim-border)",
          }}
        >
          <span className="aim-section-label" style={{ marginBottom: 0 }}>
            <CheckSquare size={14} />
            <span>GLOBAL VAULT TASK ROLLUP ({filtered.length})</span>
          </span>
          <MatrixButton label="DONE" variant="primary" onClick={onClose} />
        </div>

        <div className="aim-dialog-body">
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
            <MatrixChip
              label={`OPEN (${tasks.filter((t) => !t.checked).length})`}
              selected={statusFilter === "open"}
              onClick={() => setStatusFilter("open")}
            />
            <MatrixChip
              label={`COMPLETED (${tasks.filter((t) => t.checked).length})`}
              selected={statusFilter === "done"}
              onClick={() => setStatusFilter("done")}
            />
            <MatrixChip
              label={`ALL (${tasks.length})`}
              selected={statusFilter === "all"}
              onClick={() => setStatusFilter("all")}
            />

            {folders.length > 0 && (
              <select
                aria-label="Filter by Folder"
                className="aim-vault-select"
                value={folderFilter}
                onChange={(e) => setFolderFilter(e.target.value)}
              >
                <option value="">All Folders</option>
                {folders.map((f) => (
                  <option key={f} value={f}>
                    {f}/
                  </option>
                ))}
              </select>
            )}

            {tags.length > 0 && (
              <select
                aria-label="Filter by Tag"
                className="aim-vault-select"
                value={tagFilter}
                onChange={(e) => setTagFilter(e.target.value)}
              >
                <option value="">All Inline #tags</option>
                {tags.map((tg) => (
                  <option key={tg.tag} value={tg.tag}>
                    #{tg.tag}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Filter size={14} color="var(--aim-accent)" />
            <input
              type="text"
              className="aim-input-field"
              placeholder="Filter tasks by keyword, due date (YYYY-MM-DD), or note path…"
              value={textQuery}
              onChange={(e) => setTextQuery(e.target.value)}
            />
          </div>

          <div className="aim-rollup-list" data-testid="global-tasks-list">
            {filtered.length === 0 ? (
              <p className="aim-empty-hint">No tasks match the active filters.</p>
            ) : (
              filtered.map((t, idx) => (
                <div key={`${t.path}-${t.line_number}-${idx}`} className="aim-rollup-row">
                  <input
                    type="checkbox"
                    checked={t.checked}
                    disabled={readOnly || !t.path}
                    onChange={() => t.path && onToggleTask(t.path, t.line_number)}
                  />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className={t.checked ? "aim-task-done" : ""}>{t.text}</div>
                    <div style={{ display: "flex", gap: 8, marginTop: 3, alignItems: "center" }}>
                      {t.path && (
                        <button
                          type="button"
                          className="aim-vault-task-source"
                          onClick={() => {
                            if (t.path) {
                              onOpenNote(t.path);
                              onClose();
                            }
                          }}
                        >
                          {t.path}:L{t.line_number}
                        </button>
                      )}
                      {t.due_date && <span className="aim-fm-kv">📅 {t.due_date}</span>}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
