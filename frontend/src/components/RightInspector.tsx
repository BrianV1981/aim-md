import React, { useState } from "react";
import { ArrowDownLeft, ArrowUpRight, CheckSquare, GitFork, ListTree } from "lucide-react";
import { BacklinksResponse, GraphResponse, HeadingItem, TaskItem } from "../api/client";
import { AiAssistantTab } from "./AiAssistantTab";
import { GraphView } from "./GraphView";
import { MatrixChip } from "./MatrixControls";

export const RightInspector: React.FC<{
  vaultId?: string | null;
  activeNotePath: string | null;
  activeNoteEtag?: string | null;
  headings: HeadingItem[];
  noteTasks: TaskItem[];
  vaultTasks: TaskItem[];
  backlinks: BacklinksResponse | null;
  graph: GraphResponse | null;
  graphLocalMode: boolean;
  themeKey?: string;
  readOnly: boolean;
  onToggleGraphMode: (local: boolean) => void;
  onOpenNote: (path: string) => void;
  onOpenWikilink: (target: string) => void;
  onJumpToLine: (line: number) => void;
  onToggleTask: (path: string, lineNumber: number) => void;
  onAppendTasksToNote?: (tasks: string[]) => Promise<void>;
  onNoteMutated?: () => Promise<void>;
  onFlushBeforeMutate?: () => Promise<string | null>;
}> = ({
  vaultId = null,
  activeNotePath,
  activeNoteEtag = null,
  headings,
  noteTasks,
  vaultTasks,
  backlinks,
  graph,
  graphLocalMode,
  themeKey,
  readOnly,
  onToggleGraphMode,
  onOpenNote,
  onOpenWikilink,
  onJumpToLine,
  onToggleTask,
  onAppendTasksToNote,
  onNoteMutated,
  onFlushBeforeMutate,
}) => {
  const [tab, setTab] = useState<"backlinks" | "outline" | "graph" | "ai">("backlinks");

  const incomingCount = backlinks?.backlinks.length ?? 0;

  return (
    <aside className="aim-right-pane" aria-label="Knowledge Inspector">
      <div className="aim-inspector-tabs" style={{ flexWrap: "wrap" }}>
        <MatrixChip
          label={`LINKS (${incomingCount})`}
          selected={tab === "backlinks"}
          onClick={() => setTab("backlinks")}
        />
        <MatrixChip
          label={`OUTLINE (${headings.length})`}
          selected={tab === "outline"}
          onClick={() => setTab("outline")}
        />
        <MatrixChip label="GRAPH" selected={tab === "graph"} onClick={() => setTab("graph")} />
        <MatrixChip label="AI" selected={tab === "ai"} onClick={() => setTab("ai")} />
      </div>

      <div className="aim-inspector-body">
        {tab === "backlinks" && (
          <div className="aim-inspector-section-list">
            <section>
              <div className="aim-section-label">
                <ArrowDownLeft size={13} />
                <span>LINKED MENTIONS ({incomingCount})</span>
              </div>
              {incomingCount === 0 ? (
                <p className="aim-empty-hint">No incoming [[wikilinks]] to this note yet.</p>
              ) : (
                <div className="aim-backlink-list">
                  {backlinks?.backlinks.map((bl, idx) => (
                    <button
                      key={`${bl.source_path}-${bl.line_number}-${idx}`}
                      type="button"
                      className="aim-backlink-card"
                      onClick={() => onOpenNote(bl.source_path)}
                    >
                      <div className="aim-backlink-source">
                        <span>{bl.source_title || bl.source_path}</span>
                        <span className="aim-line-badge">L{bl.line_number}</span>
                      </div>
                      <div className="aim-backlink-ctx">{bl.context}</div>
                    </button>
                  ))}
                </div>
              )}
            </section>

            <section>
              <div className="aim-section-label">
                <ArrowUpRight size={13} />
                <span>OUTGOING LINKS ({backlinks?.outgoing.length ?? 0})</span>
              </div>
              {(backlinks?.outgoing.length ?? 0) === 0 ? (
                <p className="aim-empty-hint">Add [[Note Name]] in the editor to link concepts.</p>
              ) : (
                <div className="aim-backlink-list">
                  {backlinks?.outgoing.map((out, idx) => (
                    <button
                      key={`${out.target_raw}-${idx}`}
                      type="button"
                      className="aim-backlink-card"
                      onClick={() =>
                        out.resolved_path ? onOpenNote(out.resolved_path) : onOpenWikilink(out.target_raw)
                      }
                    >
                      <div className="aim-backlink-source">
                        <span>[[{out.alias || out.target_raw}]]</span>
                        <span className="aim-line-badge">
                          {out.resolved_path ? "LINKED" : "CREATE"}
                        </span>
                      </div>
                      <div className="aim-backlink-ctx">{out.resolved_path || out.target_raw}</div>
                    </button>
                  ))}
                </div>
              )}
            </section>

            {(backlinks?.unlinked_mentions.length ?? 0) > 0 && (
              <section>
                <div className="aim-section-label">
                  <GitFork size={13} />
                  <span>UNLINKED MENTIONS ({backlinks?.unlinked_mentions.length})</span>
                </div>
                <div className="aim-backlink-list">
                  {backlinks?.unlinked_mentions.map((um, idx) => (
                    <button
                      key={`${um.source_path}-${idx}`}
                      type="button"
                      className="aim-backlink-card"
                      onClick={() => onOpenNote(um.source_path)}
                    >
                      <div className="aim-backlink-source">
                        <span>{um.source_title}</span>
                        <span className="aim-line-badge">L{um.line_number}</span>
                      </div>
                      <div className="aim-backlink-ctx">{um.context}</div>
                    </button>
                  ))}
                </div>
              </section>
            )}
          </div>
        )}

        {tab === "outline" && (
          <div className="aim-inspector-section-list">
            <section>
              <div className="aim-section-label">
                <ListTree size={13} />
                <span>DOCUMENT HEADINGS</span>
              </div>
              {headings.length === 0 ? (
                <p className="aim-empty-hint">No Markdown headings in this note.</p>
              ) : (
                <div className="aim-outline-list">
                  {headings.map((h, idx) => (
                    <button
                      key={`${h.line_number}-${idx}`}
                      type="button"
                      className="aim-outline-item"
                      style={{ paddingLeft: `${(h.level - 1) * 12 + 8}px` }}
                      onClick={() => onJumpToLine(h.line_number)}
                    >
                      <span className="aim-outline-hash">H{h.level}</span>
                      <span>{h.text}</span>
                    </button>
                  ))}
                </div>
              )}
            </section>

            <section>
              <div className="aim-section-label">
                <CheckSquare size={13} />
                <span>NOTE TASKS ({noteTasks.length})</span>
              </div>
              {noteTasks.length === 0 ? (
                <p className="aim-empty-hint">No - [ ] checkboxes in this note.</p>
              ) : (
                <div className="aim-task-list">
                  {noteTasks.map((t) => (
                    <label key={t.line_number} className="aim-task-row">
                      <input
                        type="checkbox"
                        checked={t.checked}
                        disabled={readOnly || !activeNotePath}
                        onChange={() => activeNotePath && onToggleTask(activeNotePath, t.line_number)}
                      />
                      <span className={t.checked ? "aim-task-done" : ""}>{t.text}</span>
                    </label>
                  ))}
                </div>
              )}
            </section>

            {vaultTasks.length > 0 && (
              <section>
                <div className="aim-section-label">
                  <CheckSquare size={13} />
                  <span>VAULT OPEN TASKS ({vaultTasks.filter((t) => !t.checked).length})</span>
                </div>
                <div className="aim-task-list">
                  {vaultTasks
                    .filter((t) => !t.checked)
                    .slice(0, 12)
                    .map((t, idx) => (
                      <div key={`${t.path}-${t.line_number}-${idx}`} className="aim-vault-task-card">
                        <button
                          type="button"
                          className="aim-vault-task-source"
                          onClick={() => t.path && onOpenNote(t.path)}
                        >
                          {t.note_title || t.path}
                        </button>
                        <div className="aim-vault-task-text">{t.text}</div>
                      </div>
                    ))}
                </div>
              </section>
            )}
          </div>
        )}

        {tab === "graph" && (
          <GraphView
            graph={graph}
            activeNotePath={activeNotePath}
            localMode={graphLocalMode}
            themeKey={themeKey}
            onToggleMode={onToggleGraphMode}
            onSelectNode={onOpenNote}
          />
        )}

        {tab === "ai" && (
          <AiAssistantTab
            vaultId={vaultId}
            activeNotePath={activeNotePath}
            activeNoteEtag={activeNoteEtag}
            readOnly={readOnly}
            onOpenNote={onOpenNote}
            onFlushBeforeMutate={onFlushBeforeMutate}
            onAppendTasksToNote={async (tasks) => {
              if (onAppendTasksToNote) await onAppendTasksToNote(tasks);
            }}
            onNoteMutated={async () => {
              if (onNoteMutated) await onNoteMutated();
            }}
          />
        )}
      </div>
    </aside>
  );
};
