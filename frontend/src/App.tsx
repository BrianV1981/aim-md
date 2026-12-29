import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CalendarDays,
  CheckSquare,
  Cloud,
  FilePlus2,
  FileText,
  Folder,
  FolderOpen,
  FolderPlus,
  Globe,
  Palette,
  PanelLeft,
  PanelRight,
  Search,
  Trash2,
} from "lucide-react";
import {
  aimApi,
  BacklinksResponse,
  CalendarMonthResponse,
  ConflictHttpError,
  GraphResponse,
  NotePayload,
  TaskItem,
  TreeNode,
  VaultInfo,
} from "./api/client";
import { CalendarWidget } from "./components/CalendarWidget";
import { CodeMirrorEditor } from "./components/CodeMirrorEditor";
import { KanbanBoard } from "./components/KanbanBoard";
import { MarkdownPreview } from "./components/MarkdownPreview";
import {
  CoffeeSupportCard,
  MatrixButton,
  ScrambleText,
  SovereignHeroCard,
  ThemeSwatchGrid,
} from "./components/MatrixControls";
import { PublishModal } from "./components/PublishModal";
import { QuickSwitcherModal } from "./components/QuickSwitcherModal";
import { RightInspector } from "./components/RightInspector";
import { SyncModal } from "./components/SyncModal";
import { TasksModal } from "./components/TasksModal";
import {
  enqueueOfflineDraft,
  listOfflineDrafts,
  OfflineDraftEntry,
  removeOfflineDraft,
} from "./sync/offlineQueue";
import { useMatrixPulse } from "./theme/scramble";
import { AIM_THEMES, AimThemeKey, applyAimTheme, loadStoredTheme } from "./theme/themes";

const RecursiveTree: React.FC<{
  nodes: TreeNode[];
  activePath: string | null;
  collapsedFolders: Record<string, boolean>;
  onToggleFolder: (path: string) => void;
  onSelectFile: (path: string) => void;
  depth?: number;
}> = ({ nodes, activePath, collapsedFolders, onToggleFolder, onSelectFile, depth = 0 }) => {
  return (
    <>
      {nodes.map((node) => {
        if (node.type === "folder") {
          const isCollapsed = Boolean(collapsedFolders[node.path]);
          return (
            <div key={node.path}>
              <button
                type="button"
                className="aim-tree-item"
                style={{ paddingLeft: `${depth * 12 + 8}px` }}
                onClick={() => onToggleFolder(node.path)}
              >
                {isCollapsed ? <Folder size={13} /> : <FolderOpen size={13} />}
                <span>{node.name}</span>
              </button>
              {!isCollapsed && node.children && (
                <RecursiveTree
                  nodes={node.children}
                  activePath={activePath}
                  collapsedFolders={collapsedFolders}
                  onToggleFolder={onToggleFolder}
                  onSelectFile={onSelectFile}
                  depth={depth + 1}
                />
              )}
            </div>
          );
        }
        return (
          <button
            key={node.path}
            type="button"
            className={`aim-tree-item ${activePath === node.path ? "active" : ""}`}
            style={{ paddingLeft: `${depth * 12 + 8}px` }}
            onClick={() => onSelectFile(node.path)}
          >
            <FileText size={13} />
            <span>{node.name.replace(/\.md$/i, "")}</span>
          </button>
        );
      })}
    </>
  );
};

export const App: React.FC = () => {
  const { globalTick, pulseMatrix } = useMatrixPulse();
  const [themeKey, setThemeKey] = useState<AimThemeKey>(() => loadStoredTheme());

  const [vaults, setVaults] = useState<VaultInfo[]>([]);
  const [activeVaultId, setActiveVaultId] = useState<string | null>(null);
  const [tree, setTree] = useState<TreeNode[]>([]);
  const [allFiles, setAllFiles] = useState<string[]>([]);
  const [collapsedFolders, setCollapsedFolders] = useState<Record<string, boolean>>({});
  const [tags, setTags] = useState<Array<{ tag: string; count: number }>>([]);
  const [selectedTag, setSelectedTag] = useState<string | null>(null);

  const [activeNote, setActiveNote] = useState<NotePayload | null>(null);
  const [draftContent, setDraftContent] = useState("");
  const [saveState, setSaveState] = useState<
    "saved" | "dirty" | "saving" | "conflict" | "readonly" | "offline"
  >("saved");
  const [offlineDrafts, setOfflineDrafts] = useState<OfflineDraftEntry[]>([]);
  const [syncModalOpen, setSyncModalOpen] = useState(false);
  const [publishModalOpen, setPublishModalOpen] = useState(false);
  const [conflictData, setConflictData] = useState<{
    serverEtag: string | null;
    serverContent: string | null;
  } | null>(null);

  const [editorMode, setEditorMode] = useState<"live" | "split" | "read" | "kanban">("live");
  const [tasksModalOpen, setTasksModalOpen] = useState(false);
  const [jumpToLine, setJumpToLine] = useState<{ line: number; nonce: number } | null>(null);

  const [backlinks, setBacklinks] = useState<BacklinksResponse | null>(null);
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [graphLocalMode, setGraphLocalMode] = useState(false);
  const [vaultTasks, setVaultTasks] = useState<TaskItem[]>([]);

  const now = useMemo(() => new Date(), []);
  const [calYear, setCalYear] = useState(now.getFullYear());
  const [calMonth, setCalMonth] = useState(now.getMonth() + 1);
  const [calData, setCalData] = useState<CalendarMonthResponse | null>(null);

  const [quickOpen, setQuickOpen] = useState(false);
  const [themeModalOpen, setThemeModalOpen] = useState(false);
  const [newVaultModalOpen, setNewVaultModalOpen] = useState(false);
  const [newVaultName, setNewVaultName] = useState("");
  const [newVaultPath, setNewVaultPath] = useState("");
  const [newVaultReadOnly, setNewVaultReadOnly] = useState(false);

  const [newNoteInputOpen, setNewNoteInputOpen] = useState(false);
  const [newNoteName, setNewNoteName] = useState("");

  const [leftCollapsed, setLeftCollapsed] = useState(false);
  const [rightCollapsed, setRightCollapsed] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);

  const latestEtagRef = useRef<string | null>(null);
  const activeVault = useMemo(
    () => vaults.find((v) => v.id === activeVaultId) ?? null,
    [vaults, activeVaultId]
  );

  useEffect(() => {
    applyAimTheme(themeKey);
  }, [themeKey]);

  const refreshVaultSidebars = useCallback(
    async (vaultId: string, centerNotePath?: string | null) => {
      const [treeRes, tagRes, taskRes, calRes, graphRes] = await Promise.all([
        aimApi.getTree(vaultId),
        aimApi.getTags(vaultId),
        aimApi.getTasks(vaultId),
        aimApi.getCalendarMonth(vaultId, calYear, calMonth),
        aimApi.getGraph(vaultId, graphLocalMode && centerNotePath ? centerNotePath : undefined, 2),
      ]);
      setTree(treeRes.tree);
      setAllFiles(treeRes.files);
      setTags(tagRes.tags);
      setVaultTasks(taskRes.tasks);
      setCalData(calRes);
      setGraph(graphRes);
      return treeRes.files;
    },
    [calYear, calMonth, graphLocalMode]
  );

  const openNote = useCallback(
    async (path: string, vaultIdOverride?: string) => {
      const vid = vaultIdOverride ?? activeVaultId;
      if (!vid) return;
      const note = await aimApi.readNote(vid, path);
      setActiveNote(note);
      setDraftContent(note.content);
      latestEtagRef.current = note.etag;
      setConflictData(null);
      const isKanbanFm = Boolean(note.frontmatter?.["kanban"] || note.frontmatter?.["kanban-plugin"]);
      if (isKanbanFm) {
        setEditorMode("kanban");
      } else {
        setEditorMode((prev) => (prev === "kanban" ? "live" : prev));
      }
      const vaultObj = vaults.find((v) => v.id === vid);
      setSaveState(vaultObj?.read_only ? "readonly" : "saved");

      const [bl, gr] = await Promise.all([
        aimApi.getBacklinks(vid, note.path),
        aimApi.getGraph(vid, graphLocalMode ? note.path : undefined, 2),
      ]);
      setBacklinks(bl);
      setGraph(gr);
    },
    [activeVaultId, vaults, graphLocalMode]
  );

  // Initial vault discovery
  useEffect(() => {
    (async () => {
      try {
        const res = await aimApi.listVaults();
        setVaults(res.vaults);
        setActiveVaultId(res.active_vault_id);
      } catch {
        // offline shell mode
      }
    })();
  }, []);

  // Load tree & initial note when activeVaultId changes
  useEffect(() => {
    if (!activeVaultId) return;
    let cancelled = false;
    (async () => {
      try {
        const files = await refreshVaultSidebars(activeVaultId, null);
        if (cancelled) return;
        if (files.length > 0) {
          const preferred =
            files.find((f) => /^(index|home|readme|welcome)\.md$/i.test(f.split("/").pop() || "")) ||
            files[0];
          await openNote(preferred, activeVaultId);
        } else {
          setActiveNote(null);
          setDraftContent("");
        }
      } catch {
        // ignore
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeVaultId]);

  // Refresh calendar month when year/month changes
  useEffect(() => {
    if (!activeVaultId) return;
    aimApi.getCalendarMonth(activeVaultId, calYear, calMonth).then(setCalData).catch(() => {});
  }, [activeVaultId, calYear, calMonth]);

  // Refresh graph when toggling local vs global
  useEffect(() => {
    if (!activeVaultId) return;
    aimApi
      .getGraph(activeVaultId, graphLocalMode && activeNote ? activeNote.path : undefined, 2)
      .then(setGraph)
      .catch(() => {});
  }, [activeVaultId, graphLocalMode, activeNote]);

  // Live WebSocket filesystem event stream
  useEffect(() => {
    if (!activeVaultId || typeof WebSocket === "undefined") return;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(`${proto}//${window.location.host}/ws/vaults/${activeVaultId}`);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onerror = () => setWsConnected(false);
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "vault_change") {
            refreshVaultSidebars(activeVaultId, activeNote?.path);
          }
        } catch {
          // ignore
        }
      };
    } catch {
      setWsConnected(false);
    }
    return () => {
      ws?.close();
    };
  }, [activeVaultId, activeNote?.path, refreshVaultSidebars]);

  const flushSave = useCallback(
    async (contentToSave: string) => {
      if (!activeVaultId || !activeNote || activeVault?.read_only) return;
      if (contentToSave === activeNote.content) {
        setSaveState("saved");
        return;
      }
      setSaveState("saving");
      try {
        const updated = await aimApi.writeNote(activeVaultId, {
          path: activeNote.path,
          content: contentToSave,
          expected_etag: latestEtagRef.current,
        });
        latestEtagRef.current = updated.etag;
        setActiveNote(updated);
        setSaveState("saved");
        setConflictData(null);
        await removeOfflineDraft(activeVaultId, updated.path);
        setOfflineDrafts(await listOfflineDrafts(activeVaultId));
        const [bl, gr, tasksRes] = await Promise.all([
          aimApi.getBacklinks(activeVaultId, updated.path),
          aimApi.getGraph(activeVaultId, graphLocalMode ? updated.path : undefined, 2),
          aimApi.getTasks(activeVaultId),
        ]);
        setBacklinks(bl);
        setGraph(gr);
        setVaultTasks(tasksRes.tasks);
      } catch (err) {
        if (err instanceof ConflictHttpError) {
          setSaveState("conflict");
          setConflictData({
            serverEtag: err.currentEtag,
            serverContent: err.currentContent,
          });
        } else {
          // Network unreachable / mobile PWA offline: persist draft in IndexedDB with ancestor base!
          await enqueueOfflineDraft({
            vaultId: activeVaultId,
            path: activeNote.path,
            draftContent: contentToSave,
            baseEtag: latestEtagRef.current,
            baseContent: activeNote.content,
          });
          setOfflineDrafts(await listOfflineDrafts(activeVaultId));
          setSaveState("offline");
        }
      }
    },
    [activeVaultId, activeNote, activeVault?.read_only, graphLocalMode]
  );

  // Debounced auto-save on typing
  useEffect(() => {
    if (!activeNote || activeVault?.read_only) return;
    if (draftContent === activeNote.content || saveState === "conflict" || saveState === "offline") return;
    setSaveState("dirty");
    const timer = window.setTimeout(() => {
      flushSave(draftContent);
    }, 550);
    return () => window.clearTimeout(timer);
  }, [draftContent, activeNote, activeVault?.read_only, saveState, flushSave]);

  const flushOfflineQueue = useCallback(async () => {
    if (!activeVaultId) return;
    const queued = await listOfflineDrafts(activeVaultId);
    if (queued.length === 0) return;
    for (const item of queued) {
      const res = await aimApi.mergeOfflineDraft(activeVaultId, {
        path: item.path,
        draft_content: item.draftContent,
        base_etag: item.baseEtag,
        base_content: item.baseContent,
        device_id: "pwa-offline",
      });
      await removeOfflineDraft(activeVaultId, item.path);
      if (activeNote && activeNote.path === item.path) {
        await openNote(res.note.path);
      }
    }
    setOfflineDrafts(await listOfflineDrafts(activeVaultId));
    await refreshVaultSidebars(activeVaultId, activeNote?.path);
  }, [activeVaultId, activeNote, openNote, refreshVaultSidebars]);

  useEffect(() => {
    if (!activeVaultId) return;
    listOfflineDrafts(activeVaultId).then(setOfflineDrafts).catch(() => {});
  }, [activeVaultId]);

  useEffect(() => {
    const onOnline = () => {
      flushOfflineQueue().catch(() => {});
    };
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, [flushOfflineQueue]);

  // Global Ctrl+K / Cmd+K Quick Switcher hotkey
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        pulseMatrix();
        setQuickOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pulseMatrix]);

  const handleOpenWikilink = useCallback(
    async (rawTarget: string) => {
      if (!activeVaultId) return;
      const cleaned = rawTarget.trim().replace(/\\/g, "/");
      const exactMatch =
        allFiles.find((f) => f.toLowerCase() === cleaned.toLowerCase()) ||
        allFiles.find((f) => f.toLowerCase() === `${cleaned.toLowerCase()}.md`) ||
        allFiles.find(
          (f) => (f.split("/").pop() || "").replace(/\.md$/i, "").toLowerCase() === cleaned.toLowerCase()
        );

      if (exactMatch) {
        await openNote(exactMatch);
        return;
      }
      if (activeVault?.read_only) return;
      const newPath = cleaned.toLowerCase().endsWith(".md") ? cleaned : `${cleaned}.md`;
      const stem = newPath.split("/").pop()?.replace(/\.md$/i, "") || cleaned;
      await aimApi.writeNote(activeVaultId, {
        path: newPath,
        content: `# ${stem}\n\n`,
      });
      await refreshVaultSidebars(activeVaultId, newPath);
      await openNote(newPath);
    },
    [activeVaultId, allFiles, activeVault?.read_only, openNote, refreshVaultSidebars]
  );

  const handleCreateNote = async (rawPath: string) => {
    if (!activeVaultId || activeVault?.read_only) return;
    const trimmed = rawPath.trim().replace(/\\/g, "/");
    if (!trimmed) return;
    const finalPath = trimmed.toLowerCase().endsWith(".md") ? trimmed : `${trimmed}.md`;
    if (!allFiles.includes(finalPath)) {
      const title = finalPath.split("/").pop()?.replace(/\.md$/i, "") || "Untitled";
      await aimApi.writeNote(activeVaultId, {
        path: finalPath,
        content: `# ${title}\n\n`,
      });
      await refreshVaultSidebars(activeVaultId, finalPath);
    }
    setNewNoteName("");
    setNewNoteInputOpen(false);
    await openNote(finalPath);
  };

  const handleSelectDailyDate = async (dateIso: string) => {
    if (!activeVaultId) return;
    try {
      const existing = calData?.days?.[dateIso];
      if (existing) {
        await openNote(existing.path);
        return;
      }
      if (activeVault?.read_only) return;
      const res = await aimApi.openOrCreateDaily(activeVaultId, dateIso);
      await refreshVaultSidebars(activeVaultId, res.note.path);
      await openNote(res.note.path);
    } catch {
      // ignore if read-only and missing
    }
  };

  const handleToggleTask = async (path: string, lineNumber: number) => {
    if (!activeVaultId || activeVault?.read_only) return;
    const updated = await aimApi.toggleTask(activeVaultId, {
      path,
      line_number: lineNumber,
      expected_etag: activeNote?.path === path ? latestEtagRef.current ?? undefined : undefined,
    });
    if (activeNote?.path === path) {
      await openNote(path);
    }
    await refreshVaultSidebars(activeVaultId, activeNote?.path);
    return updated;
  };

  const handleResolveConflictSaveCopy = async () => {
    if (!activeVaultId || !activeNote) return;
    await aimApi.saveConflictCopy(activeVaultId, {
      path: activeNote.path,
      content: draftContent,
      device_tag: "pwa",
    });
    await refreshVaultSidebars(activeVaultId, activeNote.path);
    await openNote(activeNote.path);
  };

  const handleAddVaultSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newVaultName.trim() || !newVaultPath.trim()) return;
    const res = await aimApi.registerVault({
      name: newVaultName.trim(),
      path: newVaultPath.trim(),
      read_only: newVaultReadOnly,
      activate: true,
    });
    const list = await aimApi.listVaults();
    setVaults(list.vaults);
    setActiveVaultId(res.active_vault_id);
    setNewVaultName("");
    setNewVaultPath("");
    setNewVaultReadOnly(false);
    setNewVaultModalOpen(false);
  };

  return (
    <div className="aim-shell">
      {/* Top Command Header */}
      <header className="aim-topbar">
        <div className="aim-brand-group">
          <button
            type="button"
            className="aim-icon-btn"
            onClick={() => setLeftCollapsed((c) => !c)}
            title="Toggle Vault Sidebar"
          >
            <PanelLeft size={14} />
          </button>

          <button
            type="button"
            className="aim-wordmark"
            onClick={() => {
              pulseMatrix();
              setThemeModalOpen(true);
            }}
            title="A.I.M. MD Sovereign Identity & Themes"
          >
            <span className="aim-brand-glyph">M</span>
            <ScrambleText text="A.I.M. MD" triggerKey={globalTick} scrambleOnMount={true} />
            <span className={`aim-status-dot ${wsConnected ? "aim-pulse" : ""}`} />
          </button>

          {vaults.length > 0 && (
            <select
              aria-label="Active Vault"
              className="aim-vault-select"
              value={activeVaultId ?? ""}
              onChange={async (e) => {
                const nextId = e.target.value;
                pulseMatrix();
                await aimApi.activateVault(nextId);
                setActiveVaultId(nextId);
              }}
            >
              {vaults.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} {v.read_only ? "(RO)" : ""}
                </option>
              ))}
            </select>
          )}

          <MatrixButton
            label="+ VAULT"
            variant="outline"
            icon={<FolderPlus size={13} />}
            onClick={() => setNewVaultModalOpen(true)}
          />
        </div>

        <button
          type="button"
          className="aim-search-trigger"
          onClick={() => {
            pulseMatrix();
            setQuickOpen(true);
          }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
            <Search size={14} />
            <span>Quick Switcher & Hybrid Search…</span>
          </span>
          <span className="aim-kbd">Ctrl+K</span>
        </button>

        <div className="aim-topbar-actions">
          <MatrixButton
            label="PUBLISH"
            variant="outline"
            icon={<Globe size={13} />}
            disabled={!activeVaultId}
            onClick={() => setPublishModalOpen(true)}
          />
          <MatrixButton
            label={
              offlineDrafts.length > 0 ? `SYNC · QUEUED (${offlineDrafts.length})` : "SYNC"
            }
            variant={offlineDrafts.length > 0 ? "primary" : "outline"}
            icon={<Cloud size={13} />}
            disabled={!activeVaultId}
            onClick={() => setSyncModalOpen(true)}
          />
          <MatrixButton
            label={`TASKS (${vaultTasks.filter((t) => !t.checked).length})`}
            variant="outline"
            icon={<CheckSquare size={13} />}
            disabled={!activeVaultId}
            onClick={() => setTasksModalOpen(true)}
          />
          <MatrixButton
            label="TODAY"
            variant="outline"
            icon={<CalendarDays size={13} />}
            disabled={!activeVaultId}
            onClick={() => {
              const d = new Date();
              const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
                d.getDate()
              ).padStart(2, "0")}`;
              handleSelectDailyDate(iso);
            }}
          />
          <MatrixButton
            label={AIM_THEMES[themeKey].label.toUpperCase()}
            variant="outline"
            icon={<Palette size={13} />}
            onClick={() => setThemeModalOpen(true)}
          />
          <button
            type="button"
            className="aim-icon-btn"
            onClick={() => setRightCollapsed((c) => !c)}
            title="Toggle Knowledge Inspector"
          >
            <PanelRight size={14} />
          </button>
        </div>
      </header>

      {/* 3-Pane Sovereign Cockpit */}
      <div
        className={[
          "aim-workspace",
          leftCollapsed ? "left-collapsed" : "",
          rightCollapsed ? "right-collapsed" : "",
        ]
          .filter(Boolean)
          .join(" ")}
      >
        {/* Left Pane: Calendar + Tags + Vault Tree */}
        {!leftCollapsed && (
          <aside className="aim-left-pane" aria-label="Vault Explorer">
            <CalendarWidget
              year={calYear}
              month={calMonth}
              monthData={calData}
              activeNotePath={activeNote?.path ?? null}
              onChangeMonth={(y, m) => {
                setCalYear(y);
                setCalMonth(m);
              }}
              onSelectDate={handleSelectDailyDate}
            />

            {tags.length > 0 && (
              <div>
                <div className="aim-section-label">TAGS ({tags.length})</div>
                <div className="aim-tag-strip">
                  {tags.slice(0, 14).map((t) => (
                    <button
                      key={t.tag}
                      type="button"
                      className={`aim-tag-pill ${selectedTag === t.tag ? "active" : ""}`}
                      onClick={async () => {
                        if (!activeVaultId) return;
                        if (selectedTag === t.tag) {
                          setSelectedTag(null);
                        } else {
                          setSelectedTag(t.tag);
                          const res = await aimApi.search(activeVaultId, t.tag, false);
                          if (res.results[0]) openNote(res.results[0].path);
                        }
                      }}
                    >
                      #{t.tag} ({t.count})
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div>
              <div className="aim-tree-header">
                <span className="aim-section-label" style={{ marginBottom: 0 }}>
                  NOTES ({allFiles.length})
                </span>
                {!activeVault?.read_only && activeVaultId && (
                  <button
                    type="button"
                    className="aim-icon-btn"
                    title="New Markdown Note"
                    onClick={() => setNewNoteInputOpen((o) => !o)}
                  >
                    <FilePlus2 size={13} />
                  </button>
                )}
              </div>

              {newNoteInputOpen && (
                <form
                  style={{ margin: "6px 0", display: "flex", gap: 4 }}
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleCreateNote(newNoteName);
                  }}
                >
                  <input
                    type="text"
                    className="aim-input-field"
                    placeholder="Folder/Note.md"
                    value={newNoteName}
                    onChange={(e) => setNewNoteName(e.target.value)}
                    autoFocus
                  />
                </form>
              )}

              <div className="aim-tree-list">
                <RecursiveTree
                  nodes={tree}
                  activePath={activeNote?.path ?? null}
                  collapsedFolders={collapsedFolders}
                  onToggleFolder={(p) =>
                    setCollapsedFolders((prev) => ({ ...prev, [p]: !prev[p] }))
                  }
                  onSelectFile={(p) => openNote(p)}
                />
              </div>
            </div>
          </aside>
        )}

        {/* Center Pane: CodeMirror 6 Live-Preview Editor or Sovereign Welcome Stage */}
        <main className="aim-center-pane">
          {activeNote ? (
            <>
              <div className="aim-note-toolbar">
                <div className="aim-breadcrumb" title={activeNote.path}>
                  {activeNote.path}
                </div>

                <div className="aim-note-controls">
                  <span className={`aim-save-badge ${saveState === "conflict" ? "conflict" : ""}`}>
                    {saveState === "readonly" && "READ-ONLY"}
                    {saveState === "saved" && `SAVED · ${activeNote.etag.slice(0, 8)}`}
                    {saveState === "dirty" && "MODIFIED…"}
                    {saveState === "saving" && "SAVING…"}
                    {saveState === "offline" && `OFFLINE QUEUED (${offlineDrafts.length})`}
                    {saveState === "conflict" && "409 ETAG CONFLICT"}
                  </span>

                  <div className="aim-seg-group" role="group" aria-label="Editor View Mode">
                    {(["live", "split", "read", "kanban"] as const).map((m) => (
                      <button
                        key={m}
                        type="button"
                        className={`aim-seg-btn ${editorMode === m ? "active" : ""}`}
                        onClick={() => {
                          pulseMatrix();
                          setEditorMode(m);
                        }}
                      >
                        {m.toUpperCase()}
                      </button>
                    ))}
                  </div>

                  {!activeVault?.read_only && (
                    <button
                      type="button"
                      className="aim-icon-btn"
                      title="Delete Note"
                      onClick={async () => {
                        if (!activeVaultId) return;
                        await aimApi.deleteNote(activeVaultId, activeNote.path, latestEtagRef.current ?? undefined);
                        const files = await refreshVaultSidebars(activeVaultId, null);
                        if (files[0]) openNote(files[0]);
                        else setActiveNote(null);
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
              </div>

              {conflictData && (
                <div className="aim-conflict-banner">
                  <span>
                    External edit detected on disk (SHA-256 ETag mismatch). Zero bytes were overwritten.
                  </span>
                  <div style={{ display: "flex", gap: 8 }}>
                    <MatrixButton
                      label="SAVE CONFLICT COPY"
                      variant="primary"
                      onClick={handleResolveConflictSaveCopy}
                    />
                    <MatrixButton
                      label="RELOAD DISK"
                      variant="outline"
                      onClick={() => openNote(activeNote.path)}
                    />
                  </div>
                </div>
              )}

              {(Object.keys(activeNote.frontmatter).length > 0 || activeNote.tags.length > 0) && (
                <div className="aim-frontmatter-bar">
                  {Object.entries(activeNote.frontmatter)
                    .filter(([k]) => k !== "tags" && k !== "tag")
                    .map(([k, v]) => (
                      <span key={k} className="aim-fm-kv">
                        <span className="aim-fm-key">{k}:</span>
                        <span>{typeof v === "object" ? JSON.stringify(v) : String(v)}</span>
                      </span>
                    ))}
                  {activeNote.tags.map((tg) => (
                    <span key={tg} className="aim-tag-pill active">
                      #{tg}
                    </span>
                  ))}
                </div>
              )}

              <div className={`aim-editor-split mode-${editorMode}`}>
                {(editorMode === "live" || editorMode === "split") && (
                  <CodeMirrorEditor
                    notePath={activeNote.path}
                    value={draftContent}
                    readOnly={Boolean(activeVault?.read_only)}
                    jumpToLine={jumpToLine}
                    onChange={setDraftContent}
                    onSaveShortcut={() => flushSave(draftContent)}
                    onOpenWikilink={handleOpenWikilink}
                  />
                )}
                {(editorMode === "read" || editorMode === "split") && (
                  <MarkdownPreview
                    content={draftContent}
                    vaultId={activeVaultId}
                    notePath={activeNote.path}
                    readOnly={Boolean(activeVault?.read_only)}
                    onOpenWikilink={handleOpenWikilink}
                    onOpenNote={(p) => openNote(p)}
                    onToggleTaskLine={(line) => handleToggleTask(activeNote.path, line)}
                    onToggleVaultTask={(p, ln) => handleToggleTask(p, ln)}
                  />
                )}
                {editorMode === "kanban" && activeVaultId && (
                  <KanbanBoard
                    vaultId={activeVaultId}
                    notePath={activeNote.path}
                    readOnly={Boolean(activeVault?.read_only)}
                    onBoardMutated={async () => {
                      await openNote(activeNote.path);
                      await refreshVaultSidebars(activeVaultId, activeNote.path);
                    }}
                  />
                )}
              </div>
            </>
          ) : (
            <div className="aim-empty-stage">
              <SovereignHeroCard />
              <div style={{ width: "100%" }}>
                <div className="aim-section-label">6 CANONICAL A.I.M. THEMES</div>
                <ThemeSwatchGrid activeTheme={themeKey} onSelectTheme={setThemeKey} />
              </div>
              <div style={{ width: "100%" }}>
                <CoffeeSupportCard />
              </div>
            </div>
          )}
        </main>

        {/* Right Pane: Backlinks, Outline, Force Graph & AI Assistant */}
        {!rightCollapsed && (
          <RightInspector
            vaultId={activeVaultId}
            activeNotePath={activeNote?.path ?? null}
            activeNoteEtag={activeNote?.etag ?? null}
            headings={activeNote?.headings ?? []}
            noteTasks={activeNote?.tasks ?? []}
            vaultTasks={vaultTasks}
            backlinks={backlinks}
            graph={graph}
            graphLocalMode={graphLocalMode}
            readOnly={Boolean(activeVault?.read_only)}
            onToggleGraphMode={setGraphLocalMode}
            onOpenNote={(p) => openNote(p)}
            onOpenWikilink={handleOpenWikilink}
            onJumpToLine={(line) => setJumpToLine({ line, nonce: Date.now() })}
            onToggleTask={handleToggleTask}
            onAppendTasksToNote={async (newTasks) => {
              if (!activeVaultId || !activeNote || activeVault?.read_only) return;
              const block = newTasks.map((t) => `- [ ] ${t}`).join("\n");
              const sep = activeNote.content.endsWith("\n") ? "" : "\n";
              await aimApi.writeNote(activeVaultId, {
                path: activeNote.path,
                content: `${activeNote.content}${sep}\n${block}\n`,
                expected_etag: latestEtagRef.current,
              });
              await openNote(activeNote.path);
              await refreshVaultSidebars(activeVaultId, activeNote.path);
            }}
            onNoteMutated={async () => {
              if (!activeVaultId || !activeNote) return;
              await openNote(activeNote.path);
              await refreshVaultSidebars(activeVaultId, activeNote.path);
            }}
          />
        )}
      </div>

      {/* Ctrl+K Quick Switcher & Hybrid Omnisearch */}
      <QuickSwitcherModal
        open={quickOpen}
        vaultId={activeVaultId}
        readOnly={Boolean(activeVault?.read_only)}
        onClose={() => setQuickOpen(false)}
        onSelectNote={(p) => openNote(p)}
        onCreateNote={handleCreateNote}
      />

      {/* Global Task Rollup Modal */}
      <TasksModal
        open={tasksModalOpen}
        tasks={vaultTasks}
        tags={tags}
        readOnly={Boolean(activeVault?.read_only)}
        onClose={() => setTasksModalOpen(false)}
        onToggleTask={handleToggleTask}
        onOpenNote={(p) => openNote(p)}
      />

      {/* Zero-Paywall Multi-Device Sync Modal */}
      <SyncModal
        open={syncModalOpen}
        vaultId={activeVaultId}
        offlineDrafts={offlineDrafts}
        onClose={() => setSyncModalOpen(false)}
        onFlushOfflineQueue={flushOfflineQueue}
        onSyncCompleted={async () => {
          if (!activeVaultId) return;
          await refreshVaultSidebars(activeVaultId, activeNote?.path);
          if (activeNote) await openNote(activeNote.path);
        }}
      />

      {/* Free Static Site Publisher Modal */}
      <PublishModal
        open={publishModalOpen}
        vaultId={activeVaultId}
        defaultTheme={themeKey}
        onClose={() => setPublishModalOpen(false)}
      />

      {/* Sovereign Hero, 6-Theme Switcher & Buy Me a Coffee Modal */}
      {themeModalOpen && (
        <div
          className="aim-modal-backdrop"
          onClick={() => setThemeModalOpen(false)}
          role="dialog"
          aria-modal="true"
        >
          <div className="aim-dialog-card" onClick={(e) => e.stopPropagation()}>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "10px 18px",
                borderBottom: "1px solid var(--aim-border)",
              }}
            >
              <span className="aim-section-label" style={{ marginBottom: 0 }}>
                A.I.M. MD · SOVEREIGN APPEARANCE & IDENTITY
              </span>
              <MatrixButton label="DONE" variant="primary" onClick={() => setThemeModalOpen(false)} />
            </div>
            <div className="aim-dialog-body">
              <SovereignHeroCard compact />
              <div>
                <div className="aim-section-label">SELECT INTERFACE THEME (6 CANONICAL PALETTES)</div>
                <ThemeSwatchGrid activeTheme={themeKey} onSelectTheme={setThemeKey} />
              </div>
              <CoffeeSupportCard />
            </div>
          </div>
        </div>
      )}

      {/* Register Local Vault Modal */}
      {newVaultModalOpen && (
        <div
          className="aim-modal-backdrop"
          onClick={() => setNewVaultModalOpen(false)}
          role="dialog"
          aria-modal="true"
        >
          <div className="aim-dialog-card" onClick={(e) => e.stopPropagation()}>
            <form className="aim-dialog-body" onSubmit={handleAddVaultSubmit}>
              <div className="aim-section-label">MOUNT LOCAL MARKDOWN VAULT</div>
              <input
                type="text"
                className="aim-input-field"
                placeholder="Vault Display Name (e.g. Personal Notes)"
                value={newVaultName}
                onChange={(e) => setNewVaultName(e.target.value)}
                required
              />
              <input
                type="text"
                className="aim-input-field"
                placeholder="Absolute Directory Path (e.g. C:\Users\you\Notes)"
                value={newVaultPath}
                onChange={(e) => setNewVaultPath(e.target.value)}
                required
              />
              <label className="aim-task-row">
                <input
                  type="checkbox"
                  checked={newVaultReadOnly}
                  onChange={(e) => setNewVaultReadOnly(e.target.checked)}
                />
                <span>Mount in strict Read-Only mode (never modify files on disk)</span>
              </label>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <MatrixButton
                  label="CANCEL"
                  variant="outline"
                  onClick={() => setNewVaultModalOpen(false)}
                />
                <MatrixButton label="MOUNT VAULT" variant="primary" type="submit" onClick={() => {}} />
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
