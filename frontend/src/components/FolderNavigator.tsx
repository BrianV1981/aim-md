import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowUp,
  Check,
  ChevronRight,
  Folder,
  FolderOpen,
  FolderPlus,
  HardDrive,
  Home,
  RefreshCw,
} from "lucide-react";
import { aimApi, FsBrowseResponse, FsDirectoryEntry } from "../api/client";
import { MatrixButton } from "./MatrixControls";

export const FolderNavigator: React.FC<{
  initialPath?: string;
  selectedPath: string;
  jumpRequest?: { path: string; nonce: number } | null;
  onSelectFolder: (folderPath: string, folderName: string) => void;
}> = ({ initialPath, selectedPath, jumpRequest = null, onSelectFolder }) => {
  const [data, setData] = useState<FsBrowseResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [showHidden, setShowHidden] = useState<boolean>(false);
  const [filterQuery, setFilterQuery] = useState<string>("");

  const [creatingFolder, setCreatingFolder] = useState<boolean>(false);
  const [newFolderName, setNewFolderName] = useState<string>("");

  const navigateTo = useCallback(
    async (targetPath?: string, nextHidden?: boolean, emitSelect = true) => {
      setLoading(true);
      setError(null);
      try {
        const res = await aimApi.browseFilesystem(
          targetPath && targetPath.trim() ? targetPath.trim() : undefined,
          nextHidden ?? showHidden
        );
        setData(res);
        setFilterQuery("");
        if (emitSelect) {
          onSelectFolder(res.current_path, res.current_name);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unable to browse directory");
      } finally {
        setLoading(false);
      }
    },
    [showHidden, onSelectFolder]
  );

  useEffect(() => {
    const start = initialPath && initialPath.trim() ? initialPath.trim() : undefined;
    // On initial mount, only auto-select if the caller hasn't typed a path yet
    navigateTo(start, false, !selectedPath.trim());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (jumpRequest && jumpRequest.path.trim()) {
      navigateTo(jumpRequest.path.trim(), showHidden, true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jumpRequest?.nonce]);

  const filteredDirs = useMemo((): FsDirectoryEntry[] => {
    const dirs = data?.directories ?? [];
    const q = filterQuery.trim().toLowerCase();
    if (!q) return dirs;
    return dirs.filter((d) => d.name.toLowerCase().includes(q));
  }, [data, filterQuery]);

  const handleCreateSubfolder = async () => {
    if (!data || !newFolderName.trim()) return;
    setError(null);
    try {
      const created = await aimApi.createHostFolder(data.current_path, newFolderName.trim());
      setNewFolderName("");
      setCreatingFolder(false);
      await navigateTo(created.path, showHidden, true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create folder");
    }
  };

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 8,
        padding: 10,
        borderRadius: 10,
        border: "1px solid var(--aim-border-strong)",
        background: "var(--aim-console)",
      }}
      data-testid="folder-navigator"
    >
      {/* Quick-Jump Roots Strip (Home, Documents, Desktop, Drives / Root) */}
      {data && data.quick_roots.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 5 }}>
          <span
            style={{
              fontFamily: "var(--font-mono)",
              fontSize: 10,
              color: "var(--aim-text-muted)",
              marginRight: 2,
            }}
          >
            LOCATIONS:
          </span>
          {data.quick_roots.map((rt) => {
            const isCurrent =
              data.current_path.toLowerCase() === rt.path.toLowerCase();
            return (
              <button
                key={rt.path}
                type="button"
                className={`aim-tag-pill ${isCurrent ? "active" : ""}`}
                title={rt.path}
                onClick={() => navigateTo(rt.path, showHidden, true)}
                style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
              >
                {rt.kind === "home" ? (
                  <Home size={10} />
                ) : rt.kind === "drive" || rt.kind === "root" ? (
                  <HardDrive size={10} />
                ) : (
                  <Folder size={10} />
                )}
                <span>{rt.label}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* Breadcrumbs + Parent Up + Hidden Toggle + New Folder Action */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 6,
          padding: "5px 8px",
          borderRadius: 7,
          background: "var(--aim-card)",
          border: "1px solid var(--aim-border)",
        }}
      >
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            gap: 3,
            minWidth: 0,
            flex: 1,
          }}
        >
          <button
            type="button"
            className="aim-icon-btn"
            disabled={!data?.parent_path || loading}
            title="Go Up to Parent Directory"
            data-testid="folder-nav-up-btn"
            onClick={() => {
              if (data?.parent_path) navigateTo(data.parent_path, showHidden, true);
            }}
          >
            <ArrowUp size={12} />
          </button>

          {data?.breadcrumbs.map((crumb, idx) => (
            <React.Fragment key={crumb.path}>
              {idx > 0 && (
                <ChevronRight size={11} style={{ opacity: 0.45, flexShrink: 0 }} />
              )}
              <button
                type="button"
                className="aim-btn-ghost"
                style={{
                  padding: "2px 5px",
                  borderRadius: 5,
                  fontFamily: "var(--font-mono)",
                  fontSize: 11,
                  cursor: "pointer",
                }}
                onClick={() => navigateTo(crumb.path, showHidden, true)}
              >
                {crumb.label}
              </button>
            </React.Fragment>
          ))}
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <label
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 4,
              fontSize: 10.5,
              fontFamily: "var(--font-mono)",
              color: "var(--aim-text-secondary)",
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={showHidden}
              onChange={(e) => {
                const next = e.target.checked;
                setShowHidden(next);
                navigateTo(data?.current_path, next, false);
              }}
            />
            <span>Hidden</span>
          </label>

          <button
            type="button"
            className="aim-tag-pill"
            title="Create New Folder Here"
            data-testid="folder-nav-mkdir-toggle"
            onClick={() => setCreatingFolder((v) => !v)}
            style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
          >
            <FolderPlus size={11} />
            <span>+ NEW FOLDER</span>
          </button>

          <button
            type="button"
            className="aim-icon-btn"
            title="Refresh Directory"
            onClick={() => navigateTo(data?.current_path, showHidden, false)}
          >
            <RefreshCw size={11} />
          </button>
        </div>
      </div>

      {/* Inline New Folder Creator (uses div + onKeyDown so it safely nests inside parent <form>) */}
      {creatingFolder && (
        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <input
            type="text"
            className="aim-input-field"
            placeholder="New folder name (e.g. SovereignNotes)"
            aria-label="New Folder Name"
            value={newFolderName}
            onChange={(e) => setNewFolderName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                e.stopPropagation();
                handleCreateSubfolder();
              }
            }}
            autoFocus
          />
          <MatrixButton
            label="CREATE & OPEN"
            variant="primary"
            onClick={handleCreateSubfolder}
          />
        </div>
      )}

      {/* Filter Subfolders */}
      <input
        type="text"
        className="aim-input-field"
        placeholder="Filter folders in current location…"
        value={filterQuery}
        onChange={(e) => setFilterQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
          }
        }}
        style={{ padding: "5px 9px", fontSize: 12 }}
      />

      {error && <div className="aim-query-error">{error}</div>}

      {/* Scrollable Directory List */}
      <div
        style={{
          maxHeight: 210,
          minHeight: 120,
          overflowY: "auto",
          display: "flex",
          flexDirection: "column",
          gap: 3,
          padding: 4,
          borderRadius: 7,
          border: "1px solid var(--aim-border)",
          background: "var(--aim-panel)",
        }}
        role="listbox"
        aria-label="Subfolders"
      >
        {loading && !data ? (
          <div className="aim-empty-hint" style={{ padding: 12 }}>
            Scanning folders…
          </div>
        ) : data?.permission_denied ? (
          <div className="aim-empty-hint" style={{ padding: 12 }}>
            Permission denied by operating system for this folder. Click ↑ to go back up.
          </div>
        ) : filteredDirs.length === 0 ? (
          <div className="aim-empty-hint" style={{ padding: 12 }}>
            {filterQuery
              ? "No subfolders match your filter."
              : "No subfolders inside this directory — this folder itself is selected below."}
          </div>
        ) : (
          filteredDirs.map((dir) => (
            <div
              key={dir.path}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 8,
                padding: "5px 8px",
                borderRadius: 6,
                background:
                  selectedPath.toLowerCase() === dir.path.toLowerCase()
                    ? "var(--aim-card-active)"
                    : "transparent",
                border:
                  selectedPath.toLowerCase() === dir.path.toLowerCase()
                    ? "1px solid var(--aim-accent)"
                    : "1px solid transparent",
              }}
            >
              <button
                type="button"
                data-testid={`folder-entry-${dir.name}`}
                onClick={() => navigateTo(dir.path, showHidden, true)}
                style={{
                  flex: 1,
                  display: "flex",
                  alignItems: "center",
                  gap: 7,
                  background: "none",
                  border: "none",
                  color: "var(--aim-text)",
                  textAlign: "left",
                  cursor: "pointer",
                  fontSize: 12.5,
                  padding: 0,
                  minWidth: 0,
                }}
                title={`Open & select ${dir.path}`}
              >
                {dir.is_vault_candidate ? (
                  <FolderOpen size={14} style={{ color: "var(--aim-accent)", flexShrink: 0 }} />
                ) : (
                  <Folder size={14} style={{ color: "var(--aim-text-secondary)", flexShrink: 0 }} />
                )}
                <span
                  style={{
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                    fontWeight: dir.is_vault_candidate ? 600 : 400,
                  }}
                >
                  {dir.name}
                </span>
              </button>

              <div style={{ display: "flex", alignItems: "center", gap: 4, flexShrink: 0 }}>
                {dir.has_obsidian && (
                  <span className="aim-tag-pill active" style={{ fontSize: 9.5 }}>
                    OBSIDIAN VAULT
                  </span>
                )}
                {!dir.has_obsidian && dir.has_aim_md && (
                  <span className="aim-tag-pill active" style={{ fontSize: 9.5 }}>
                    A.I.M. VAULT
                  </span>
                )}
                {dir.md_count > 0 && (
                  <span className="aim-tag-pill" style={{ fontSize: 9.5 }}>
                    {dir.md_count} .md
                  </span>
                )}
                <button
                  type="button"
                  className="aim-tag-pill"
                  title={`Select ${dir.name} without drilling further`}
                  data-testid={`folder-select-only-${dir.name}`}
                  onClick={() => onSelectFolder(dir.path, dir.name)}
                >
                  SELECT
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Active Current Folder Confirmation Footer */}
      {data && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
            padding: "6px 10px",
            borderRadius: 7,
            background: "var(--aim-card-active)",
            border: "1px solid var(--aim-accent)",
            fontSize: 11.5,
          }}
        >
          <div style={{ minWidth: 0, flex: 1 }}>
            <span
              style={{
                fontFamily: "var(--font-mono)",
                fontWeight: 700,
                color: "var(--aim-accent)",
                marginRight: 6,
              }}
            >
              BROWSING:
            </span>
            <code
              style={{
                fontFamily: "var(--font-mono)",
                wordBreak: "break-all",
              }}
            >
              {data.current_path}
            </code>
            {data.current_hint.md_count > 0 && (
              <span style={{ marginLeft: 8, opacity: 0.85 }}>
                ({data.current_hint.md_count} Markdown files here)
              </span>
            )}
          </div>
          <button
            type="button"
            className="aim-tag-pill active"
            data-testid="folder-use-current-btn"
            onClick={() => onSelectFolder(data.current_path, data.current_name)}
            style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
          >
            <Check size={11} />
            <span>USE THIS FOLDER</span>
          </button>
        </div>
      )}
    </div>
  );
};
