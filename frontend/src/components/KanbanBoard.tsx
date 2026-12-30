import React, { useCallback, useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Columns3, Plus } from "lucide-react";
import { aimApi, KanbanBoardResponse } from "../api/client";
import { MatrixButton } from "./MatrixControls";
import { useMatrixPulseDispatch } from "../theme/scramble";

export const KanbanBoard: React.FC<{
  vaultId: string;
  notePath: string;
  readOnly?: boolean;
  onBoardMutated: () => void;
}> = ({ vaultId, notePath, readOnly = false, onBoardMutated }) => {
  const pulseMatrix = useMatrixPulseDispatch();
  const [board, setBoard] = useState<KanbanBoardResponse | null>(null);
  const [draftInputs, setDraftInputs] = useState<Record<number, string>>({});
  const [newColTitle, setNewColTitle] = useState("");
  const [addingCol, setAddingCol] = useState(false);
  const [dragCardLine, setDragCardLine] = useState<number | null>(null);
  const [boardError, setBoardError] = useState<string | null>(null);

  const loadBoard = useCallback(async () => {
    try {
      const res = await aimApi.getKanbanBoard(vaultId, notePath);
      setBoard(res);
      setBoardError(null);
    } catch (err) {
      setBoardError(err instanceof Error ? err.message : "Failed to load Kanban board");
    }
  }, [vaultId, notePath]);

  useEffect(() => {
    loadBoard();
  }, [loadBoard]);

  const handleMoveCard = async (cardLine: number, targetColIdx: number) => {
    if (!board || readOnly) return;
    pulseMatrix();
    try {
      const updated = await aimApi.moveKanbanCard(vaultId, {
        path: notePath,
        card_line_number: cardLine,
        target_column_index: targetColIdx,
        expected_etag: board.etag,
      });
      setBoardError(null);
      setBoard(updated);
      onBoardMutated();
    } catch (err) {
      setBoardError(err instanceof Error ? err.message : "Failed to move Kanban card");
    }
  };

  const handleAddCard = async (colIdx: number) => {
    if (!board || readOnly) return;
    const text = (draftInputs[colIdx] || "").trim();
    if (!text) return;
    pulseMatrix();
    try {
      const updated = await aimApi.addKanbanCard(vaultId, {
        path: notePath,
        column_index: colIdx,
        text,
        expected_etag: board.etag,
      });
      setBoardError(null);
      setDraftInputs((prev) => ({ ...prev, [colIdx]: "" }));
      setBoard(updated);
      onBoardMutated();
    } catch (err) {
      setBoardError(err instanceof Error ? err.message : "Failed to add Kanban card");
    }
  };

  const handleToggleCard = async (cardLine: number) => {
    if (!board || readOnly) return;
    pulseMatrix();
    try {
      await aimApi.toggleTask(vaultId, {
        path: notePath,
        line_number: cardLine,
        expected_etag: board.etag,
      });
      setBoardError(null);
      await loadBoard();
      onBoardMutated();
    } catch (err) {
      setBoardError(err instanceof Error ? err.message : "Failed to toggle Kanban task");
    }
  };

  const handleAddColumn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!board || readOnly || !newColTitle.trim()) return;
    try {
      const updated = await aimApi.addKanbanColumn(vaultId, {
        path: notePath,
        title: newColTitle.trim(),
        expected_etag: board.etag,
      });
      setBoardError(null);
      setNewColTitle("");
      setAddingCol(false);
      setBoard(updated);
      onBoardMutated();
    } catch (err) {
      setBoardError(err instanceof Error ? err.message : "Failed to add Kanban column");
    }
  };

  if (!board) {
    return (
      <div className="aim-empty-stage">
        {boardError ? <div className="aim-query-error">{boardError}</div> : "Loading Kanban board…"}
      </div>
    );
  }

  return (
    <div className="aim-kanban-stage" data-testid="kanban-board">
      {boardError && (
        <div className="aim-action-error-banner" style={{ marginBottom: 10 }}>
          <span>{boardError}</span>
        </div>
      )}
      {board.columns.length === 0 ? (
        <div className="aim-empty-stage">
          <Columns3 size={28} color="var(--aim-accent)" />
          <p className="aim-empty-hint">
            Add <code>## Column Name</code> headings and <code>- [ ] Task</code> items, or create your
            first column below:
          </p>
          {!readOnly && (
            <form onSubmit={handleAddColumn} style={{ display: "flex", gap: 8 }}>
              <input
                type="text"
                className="aim-input-field"
                placeholder="e.g. Backlog"
                value={newColTitle}
                onChange={(e) => setNewColTitle(e.target.value)}
              />
              <MatrixButton label="+ COLUMN" type="submit" onClick={() => {}} />
            </form>
          )}
        </div>
      ) : (
        <div className="aim-kanban-columns">
          {board.columns.map((col) => (
            <div
              key={`${col.index}-${col.title}`}
              className="aim-kanban-col"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (dragCardLine !== null) {
                  handleMoveCard(dragCardLine, col.index);
                  setDragCardLine(null);
                }
              }}
            >
              <div className="aim-kanban-col-header">
                <span className="aim-kanban-col-title">{col.title}</span>
                <span className="aim-line-badge">{col.cards.length}</span>
              </div>

              <div className="aim-kanban-cards">
                {col.cards.map((card) => (
                  <div
                    key={card.line_number}
                    className={`aim-kanban-card ${card.checked ? "done" : ""}`}
                    draggable={!readOnly}
                    onDragStart={() => setDragCardLine(card.line_number)}
                    onDragEnd={() => setDragCardLine(null)}
                  >
                    <div className="aim-kanban-card-top">
                      <input
                        type="checkbox"
                        checked={card.checked}
                        disabled={readOnly}
                        onChange={() => handleToggleCard(card.line_number)}
                      />
                      <span className={`aim-kanban-card-text ${card.checked ? "aim-task-done" : ""}`}>
                        {card.text}
                      </span>
                    </div>

                    <div className="aim-kanban-card-footer">
                      <div className="aim-tag-strip">
                        {card.tags.map((tg) => (
                          <span key={tg} className="aim-tag-pill active">
                            #{tg}
                          </span>
                        ))}
                        {card.due_date && <span className="aim-fm-kv">📅 {card.due_date}</span>}
                      </div>

                      {!readOnly && (
                        <div className="aim-kanban-move-btns">
                          <button
                            type="button"
                            className="aim-icon-btn"
                            disabled={col.index === 0}
                            title="Move card left"
                            onClick={() => handleMoveCard(card.line_number, col.index - 1)}
                          >
                            <ArrowLeft size={12} />
                          </button>
                          <button
                            type="button"
                            className="aim-icon-btn"
                            disabled={col.index >= board.columns.length - 1}
                            title="Move card right"
                            onClick={() => handleMoveCard(card.line_number, col.index + 1)}
                          >
                            <ArrowRight size={12} />
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>

              {!readOnly && (
                <form
                  className="aim-kanban-add-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleAddCard(col.index);
                  }}
                >
                  <input
                    type="text"
                    className="aim-input-field"
                    placeholder="+ Add card…"
                    value={draftInputs[col.index] || ""}
                    onChange={(e) =>
                      setDraftInputs((prev) => ({ ...prev, [col.index]: e.target.value }))
                    }
                  />
                </form>
              )}
            </div>
          ))}

          {!readOnly && (
            <div className="aim-kanban-new-col">
              {addingCol ? (
                <form onSubmit={handleAddColumn} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <input
                    type="text"
                    className="aim-input-field"
                    placeholder="Column title…"
                    value={newColTitle}
                    onChange={(e) => setNewColTitle(e.target.value)}
                    autoFocus
                  />
                  <div style={{ display: "flex", gap: 6 }}>
                    <MatrixButton label="ADD" type="submit" onClick={() => {}} />
                    <MatrixButton
                      label="CANCEL"
                      variant="outline"
                      onClick={() => setAddingCol(false)}
                    />
                  </div>
                </form>
              ) : (
                <MatrixButton
                  label="+ ADD COLUMN"
                  variant="outline"
                  icon={<Plus size={13} />}
                  onClick={() => setAddingCol(true)}
                />
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
