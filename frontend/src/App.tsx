import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowLeftRight,
  ArrowUp,
  BookOpen,
  CalendarDays,
  CheckSquare,
  Cloud,
  EyeOff,
  FilePlus2,
  FileText,
  Folder,
  FolderMinus,
  FolderOpen,
  FolderPlus,
  Globe,
  LayoutGrid,
  LayoutTemplate,
  Lock,
  PanelLeft,
  PanelRight,
  RefreshCw,
  Search,
  Settings,
  Table2,
  Trash2,
} from "lucide-react";
import {
  aimApi,
  ApiHttpError,
  BacklinksResponse,
  buildVaultWsUrl,
  CalendarMonthResponse,
  CanvasSummaryItem,
  ConflictHttpError,
  getTauriDaemonStatus,
  GraphResponse,
  NotePayload,
  TaskItem,
  TauriDaemonStatus,
  TreeNode,
  VaultInfo,
} from "./api/client";
import { CalendarWidget } from "./components/CalendarWidget";
import { CanvasBoard } from "./components/CanvasBoard";
import { CodeMirrorEditor } from "./components/CodeMirrorEditor";
import { FolderNavigator } from "./components/FolderNavigator";
import { KanbanBoard } from "./components/KanbanBoard";
import { MarkdownPreview } from "./components/MarkdownPreview";
import {
  CoffeeSupportCard,
  GlobalScrambleText,
  MatrixButton,
  SovereignHeroCard,
  ThemeSwatchGrid,
} from "./components/MatrixControls";
import { isMediaEmbedTarget, isNonNoteAssetTarget } from "./components/MediaEmbedCard";
import { PublishModal } from "./components/PublishModal";
import { QuickSwitcherModal } from "./components/QuickSwitcherModal";
import { RightInspector } from "./components/RightInspector";
import { SettingsModal, SettingsTabKey } from "./components/SettingsModal";
import { SyncModal } from "./components/SyncModal";
import { TasksModal } from "./components/TasksModal";
import {
  ALL_EXPLORER_WIDGETS,
  ALL_TOPBAR_WIDGETS,
  buildHudPreset,
  clampLeftWidth,
  clampRightWidth,
  ExplorerWidgetId,
  HudLayoutConfig,
  HudPresetKey,
  loadStoredHudLayout,
  moveExplorerWidget,
  saveStoredHudLayout,
} from "./layout/hudLayout";
import {
  enqueueOfflineDraft,
  listOfflineDrafts,
  OfflineDraftEntry,
  removeOfflineDraft,
} from "./sync/offlineQueue";
import { useMatrixPulseDispatch } from "./theme/scramble";
import { AimThemeKey, applyAimTheme, loadStoredTheme } from "./theme/themes";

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
  const pulseMatrix = useMatrixPulseDispatch();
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
    "saved" | "dirty" | "saving" | "conflict" | "readonly" | "offline" | "error"
  >("saved");
  const [saveErrorDetail, setSaveErrorDetail] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [daemonDiag, setDaemonDiag] = useState<TauriDaemonStatus | null>(() => {
    const st = getTauriDaemonStatus();
    return st && !st.healthy ? st : null;
  });
  const [offlineDrafts, setOfflineDrafts] = useState<OfflineDraftEntry[]>([]);
  const [syncModalOpen, setSyncModalOpen] = useState(false);
  const [autoSyncEnabled, setAutoSyncEnabled] = useState(false);
  const [autoSyncIntervalSec, setAutoSyncIntervalSec] = useState(120);
  const [autoSyncState, setAutoSyncState] = useState<"idle" | "syncing" | "attention">("idle");
  const [publishModalOpen, setPublishModalOpen] = useState(false);
  const [conflictData, setConflictData] = useState<{
    serverEtag: string | null;
    serverContent: string | null;
  } | null>(null);

  const [confirmDeleteNoteOpen, setConfirmDeleteNoteOpen] = useState(false);
  const [confirmUnmountVaultOpen, setConfirmUnmountVaultOpen] = useState(false);

  const [hudLayout, setHudLayout] = useState<HudLayoutConfig>(() => loadStoredHudLayout());
  const [hudEditMode, setHudEditMode] = useState<boolean>(false);
  const [settingsModalOpen, setSettingsModalOpen] = useState<boolean>(false);
  const [settingsInitialTab, setSettingsInitialTab] = useState<SettingsTabKey>("appearance");

  const [editorMode, setEditorMode] = useState<"live" | "split" | "read" | "kanban">(
    () => loadStoredHudLayout().defaultEditorMode
  );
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
  const [newVaultModalOpen, setNewVaultModalOpen] = useState(false);
  const [newVaultName, setNewVaultName] = useState("");
  const [newVaultNameManual, setNewVaultNameManual] = useState(false);
  const [newVaultPath, setNewVaultPath] = useState("");
  const [newVaultReadOnly, setNewVaultReadOnly] = useState(false);
  const [vaultFolderJump, setVaultFolderJump] = useState<{ path: string; nonce: number } | null>(
    null
  );

  const [newNoteInputOpen, setNewNoteInputOpen] = useState(false);
  const [newNoteName, setNewNoteName] = useState("");
  const [canvases, setCanvases] = useState<CanvasSummaryItem[]>([]);
  const [activeCanvasPath, setActiveCanvasPath] = useState<string | null>(null);
  const [newCanvasInputOpen, setNewCanvasInputOpen] = useState(false);
  const [newCanvasName, setNewCanvasName] = useState("");

  const [leftCollapsed, setLeftCollapsed] = useState(false);
  const [rightCollapsed, setRightCollapsed] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);

  const latestEtagRef = useRef<string | null>(null);
  const activeVaultIdRef = useRef<string | null>(null);
  const activeNoteRef = useRef<NotePayload | null>(null);
  const draftContentRef = useRef<string>("");
  const saveStateRef = useRef<
    "saved" | "dirty" | "saving" | "conflict" | "readonly" | "offline" | "error"
  >("saved");
  const debounceTimerRef = useRef<number | null>(null);
  const inFlightSavesRef = useRef<Map<string, Promise<NotePayload | null>>>(new Map());
  const notePersistedRef = useRef<Map<string, { etag: string | null; content: string }>>(new Map());
  const offlineFlushLockRef = useRef<boolean>(false);
  const autoSyncLockRef = useRef<boolean>(false);
  const autoSyncDebounceRef = useRef<number | null>(null);
  const autoSyncEnabledRef = useRef<boolean>(false);
  autoSyncEnabledRef.current = autoSyncEnabled;

  const activeVault = useMemo(
    () => vaults.find((v) => v.id === activeVaultId) ?? null,
    [vaults, activeVaultId]
  );
  const activeVaultReadOnlyRef = useRef<boolean>(false);

  activeVaultIdRef.current = activeVaultId;
  activeNoteRef.current = activeNote;
  draftContentRef.current = draftContent;
  saveStateRef.current = saveState;
  activeVaultReadOnlyRef.current = Boolean(activeVault?.read_only);

  const handleDraftChange = useCallback((nextValue: string) => {
    draftContentRef.current = nextValue;
    setDraftContent(nextValue);
  }, []);

  useEffect(() => {
    applyAimTheme(themeKey);
  }, [themeKey]);

  const updateHudLayout = useCallback((updater: (prev: HudLayoutConfig) => HudLayoutConfig) => {
    setHudLayout((prev) => {
      const next = updater(prev);
      saveStoredHudLayout(next);
      return next;
    });
  }, []);

  const applyHudPreset = useCallback((preset: HudPresetKey) => {
    setHudLayout((prev) => {
      const res = buildHudPreset(preset, prev);
      setLeftCollapsed(res.collapseLeft);
      setRightCollapsed(res.collapseRight);
      saveStoredHudLayout(res.layout);
      return res.layout;
    });
  }, []);

  const openSettingsAt = useCallback((tabKey: SettingsTabKey) => {
    setSettingsInitialTab(tabKey);
    setSettingsModalOpen(true);
  }, []);

  const hudLayoutRef = useRef(hudLayout);
  hudLayoutRef.current = hudLayout;

  const startDockResize = useCallback(
    (whichDock: "explorer" | "inspector", sitsOnLeft: boolean, e: React.PointerEvent) => {
      if (!hudEditMode) return;
      e.preventDefault();
      e.stopPropagation();
      const startX = e.clientX;
      const startWidth =
        whichDock === "explorer"
          ? hudLayoutRef.current.leftWidth
          : hudLayoutRef.current.rightWidth;

      const onMove = (ev: PointerEvent) => {
        const delta = sitsOnLeft ? ev.clientX - startX : startX - ev.clientX;
        if (whichDock === "explorer") {
          updateHudLayout((prev) => ({
            ...prev,
            leftWidth: clampLeftWidth(startWidth + delta),
          }));
        } else {
          updateHudLayout((prev) => ({
            ...prev,
            rightWidth: clampRightWidth(startWidth + delta),
          }));
        }
      };

      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };

      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    },
    [hudEditMode, updateHudLayout]
  );

  const refreshVaultSidebars = useCallback(
    async (vaultId: string, centerNotePath?: string | null) => {
      const [treeRes, tagRes, taskRes, calRes, graphRes, canvasRes] = await Promise.all([
        aimApi.getTree(vaultId),
        aimApi.getTags(vaultId),
        aimApi.getTasks(vaultId),
        aimApi.getCalendarMonth(vaultId, calYear, calMonth),
        aimApi.getGraph(vaultId, graphLocalMode && centerNotePath ? centerNotePath : undefined, 2),
        aimApi.listCanvases(vaultId).catch(() => ({ canvases: [] as CanvasSummaryItem[] })),
      ]);
      if (activeVaultIdRef.current === vaultId) {
        setTree(treeRes.tree);
        setAllFiles(treeRes.files);
        setTags(tagRes.tags);
        setVaultTasks(taskRes.tasks);
        setCalData(calRes);
        setGraph(graphRes);
        setCanvases(Array.isArray(canvasRes?.canvases) ? canvasRes.canvases : []);
      }
      return treeRes.files;
    },
    [calYear, calMonth, graphLocalMode]
  );

  const refreshVaultSidebarsRef = useRef(refreshVaultSidebars);
  refreshVaultSidebarsRef.current = refreshVaultSidebars;
  const graphLocalModeRef = useRef(graphLocalMode);
  graphLocalModeRef.current = graphLocalMode;

  const handleToggleGraphMode = useCallback((nextLocal: boolean) => {
    graphLocalModeRef.current = nextLocal;
    setGraphLocalMode(nextLocal);
    const vid = activeVaultIdRef.current;
    if (!vid) return;
    aimApi
      .getGraph(vid, nextLocal && activeNoteRef.current ? activeNoteRef.current.path : undefined, 2)
      .then((gr) => {
        if (activeVaultIdRef.current === vid) {
          setGraph(gr);
        }
      })
      .catch(() => {});
  }, []);

  const saveSnapshot = useCallback(
    (snapshot: {
      vaultId: string;
      path: string;
      content: string;
      expectedEtag: string | null;
      baseContent: string;
      readOnly: boolean;
    }): Promise<NotePayload | null> => {
      if (snapshot.readOnly) return Promise.resolve(null);
      const noteKey = `${snapshot.vaultId}::${snapshot.path}`;
      const prevChain = inFlightSavesRef.current.get(noteKey) ?? Promise.resolve(null);

      const nextChain = prevChain
        .catch(() => null)
        .then(async (): Promise<NotePayload | null> => {
          const persisted = notePersistedRef.current.get(noteKey);
          const effectiveEtag = persisted ? persisted.etag : snapshot.expectedEtag;
          const effectiveBase = persisted ? persisted.content : snapshot.baseContent;
          const isCurrentNote = () =>
            activeVaultIdRef.current === snapshot.vaultId &&
            activeNoteRef.current?.path === snapshot.path;

          if (snapshot.content === effectiveBase) {
            if (isCurrentNote() && saveStateRef.current === "dirty") {
              setSaveState("saved");
            }
            return null;
          }

          if (typeof navigator !== "undefined" && navigator.onLine === false) {
            await enqueueOfflineDraft({
              vaultId: snapshot.vaultId,
              path: snapshot.path,
              draftContent: snapshot.content,
              baseEtag: effectiveEtag,
              baseContent: effectiveBase,
            });
            if (activeVaultIdRef.current === snapshot.vaultId) {
              setOfflineDrafts(await listOfflineDrafts(snapshot.vaultId));
            }
            if (isCurrentNote()) {
              setSaveState("offline");
            }
            return null;
          }

          if (isCurrentNote()) {
            setSaveState("saving");
            setSaveErrorDetail(null);
          }

          try {
            const updated = await aimApi.writeNote(snapshot.vaultId, {
              path: snapshot.path,
              content: snapshot.content,
              expected_etag: effectiveEtag,
            });
            notePersistedRef.current.set(noteKey, {
              etag: updated.etag,
              content: updated.content,
            });
            await removeOfflineDraft(snapshot.vaultId, updated.path);
            if (activeVaultIdRef.current === snapshot.vaultId) {
              setOfflineDrafts(await listOfflineDrafts(snapshot.vaultId));
            }

            // CRITICAL (MD-003): Only apply response to active editor state if user is STILL on this exact note!
            if (isCurrentNote()) {
              latestEtagRef.current = updated.etag;
              activeNoteRef.current = updated;
              setActiveNote(updated);
              setConflictData(null);
              setSaveErrorDetail(null);
              if (draftContentRef.current === updated.content) {
                setSaveState("saved");
              } else {
                setSaveState("dirty");
              }
              if (autoSyncEnabledRef.current) {
                if (autoSyncDebounceRef.current !== null) {
                  window.clearTimeout(autoSyncDebounceRef.current);
                }
                autoSyncDebounceRef.current = window.setTimeout(() => {
                  autoSyncDebounceRef.current = null;
                  window.dispatchEvent(new CustomEvent("aim-md-trigger-autosync"));
                }, 5000);
              }
              Promise.all([
                aimApi.getBacklinks(snapshot.vaultId, updated.path),
                aimApi.getGraph(
                  snapshot.vaultId,
                  graphLocalModeRef.current ? updated.path : undefined,
                  2
                ),
                aimApi.getTasks(snapshot.vaultId),
              ])
                .then(([bl, gr, tasksRes]) => {
                  if (isCurrentNote()) {
                    setBacklinks(bl);
                    setGraph(gr);
                    setVaultTasks(tasksRes.tasks);
                  }
                })
                .catch(() => {});
            }
            return updated;
          } catch (err) {
            if (err instanceof ConflictHttpError) {
              if (isCurrentNote()) {
                setSaveState("conflict");
                setConflictData({
                  serverEtag: err.currentEtag,
                  serverContent: err.currentContent,
                });
              }
            } else if (err instanceof ApiHttpError) {
              // CRITICAL (MD-004): HTTP 4xx/5xx server errors surface `"error"` state and NEVER poison offlineQueue!
              if (isCurrentNote()) {
                setSaveState("error");
                setSaveErrorDetail(err.detail);
              }
            } else {
              // Genuine network failure / offline PWA: preserve original ancestor baseEtag & baseContent!
              await enqueueOfflineDraft({
                vaultId: snapshot.vaultId,
                path: snapshot.path,
                draftContent: snapshot.content,
                baseEtag: effectiveEtag,
                baseContent: effectiveBase,
              });
              if (activeVaultIdRef.current === snapshot.vaultId) {
                setOfflineDrafts(await listOfflineDrafts(snapshot.vaultId));
              }
              if (isCurrentNote()) {
                setSaveState("offline");
              }
            }
            return null;
          }
        });

      const tracked = nextChain.finally(() => {
        if (inFlightSavesRef.current.get(noteKey) === tracked) {
          inFlightSavesRef.current.delete(noteKey);
        }
      });
      inFlightSavesRef.current.set(noteKey, tracked);
      return tracked;
    },
    []
  );

  const flushCurrentDirtyDraft = useCallback(async (): Promise<NotePayload | null> => {
    if (debounceTimerRef.current !== null) {
      window.clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    const vid = activeVaultIdRef.current;
    const note = activeNoteRef.current;
    if (!vid || !note || activeVaultReadOnlyRef.current) return null;
    const noteKey = `${vid}::${note.path}`;
    const persisted = notePersistedRef.current.get(noteKey);
    const baseContent = persisted ? persisted.content : note.content;
    const baseEtag = persisted ? persisted.etag : latestEtagRef.current;
    const currentDraft = draftContentRef.current;
    if (currentDraft === baseContent) {
      const pending = inFlightSavesRef.current.get(noteKey);
      return pending ? await pending : note;
    }
    return await saveSnapshot({
      vaultId: vid,
      path: note.path,
      content: currentDraft,
      expectedEtag: baseEtag,
      baseContent,
      readOnly: activeVaultReadOnlyRef.current,
    });
  }, [saveSnapshot]);

  const openNote = useCallback(
    async (path: string, vaultIdOverride?: string, options?: { skipFlush?: boolean }) => {
      const vid = vaultIdOverride ?? activeVaultIdRef.current;
      if (!vid) return;

      // Flush any unsaved dirty keystrokes on the outgoing note before switching!
      if (!options?.skipFlush) {
        await flushCurrentDirtyDraft();
      }
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current);
        debounceTimerRef.current = null;
      }

      try {
        const note = await aimApi.readNote(vid, path);
        notePersistedRef.current.set(`${vid}::${note.path}`, {
          etag: note.etag,
          content: note.content,
        });
        activeNoteRef.current = note;
        draftContentRef.current = note.content;
        latestEtagRef.current = note.etag;
        setActiveCanvasPath(null);
        setActiveNote(note);
        setDraftContent(note.content);
        setConflictData(null);
        setSaveErrorDetail(null);
        setActionError(null);
        setConfirmDeleteNoteOpen(false);

        const isKanbanFm = Boolean(note.frontmatter?.["kanban"] || note.frontmatter?.["kanban-plugin"]);
        if (isKanbanFm) {
          setEditorMode("kanban");
        } else {
          setEditorMode((prev) => (prev === "kanban" ? hudLayoutRef.current.defaultEditorMode : prev));
        }
        const vaultObj = vaults.find((v) => v.id === vid);
        setSaveState(vaultObj?.read_only ? "readonly" : "saved");

        // Only re-fetch graph on note switch when in local neighborhood mode (global graph is already loaded!)
        const [bl, localGraph] = await Promise.all([
          aimApi.getBacklinks(vid, note.path),
          graphLocalModeRef.current ? aimApi.getGraph(vid, note.path, 2) : Promise.resolve(null),
        ]);
        if (activeVaultIdRef.current === vid && activeNoteRef.current?.path === note.path) {
          setBacklinks(bl);
          if (localGraph) {
            setGraph(localGraph);
          }
        }
      } catch (err) {
        setActionError(err instanceof Error ? err.message : `Failed to open note: ${path}`);
      }
    },
    [vaults, flushCurrentDirtyDraft]
  );

  // Initial vault discovery
  useEffect(() => {
    const st = getTauriDaemonStatus();
    if (st && !st.healthy) {
      setDaemonDiag(st);
    }
    (async () => {
      try {
        const res = await aimApi.listVaults();
        setVaults(res.vaults);
        setActiveVaultId(res.active_vault_id);
        setDaemonDiag(null);
      } catch {
        // offline shell mode (or Tauri daemon startup failure surfaced via daemonDiag)
        const latestStatus = getTauriDaemonStatus();
        if (latestStatus && !latestStatus.healthy) {
          setDaemonDiag(latestStatus);
        }
      }
    })();
  }, []);

  // Load tree & initial note when activeVaultId changes
  useEffect(() => {
    if (!activeVaultId) {
      activeNoteRef.current = null;
      draftContentRef.current = "";
      setActiveNote(null);
      setActiveCanvasPath(null);
      setCanvases([]);
      setDraftContent("");
      setTree([]);
      setAllFiles([]);
      return;
    }
    setActiveCanvasPath(null);
    let cancelled = false;
    (async () => {
      try {
        const files = await refreshVaultSidebars(activeVaultId, null);
        if (cancelled) return;
        if (files.length > 0) {
          const preferred =
            files.find((f) => /^(index|home|readme|welcome)\.md$/i.test(f.split("/").pop() || "")) ||
            files[0];
          await openNote(preferred, activeVaultId, { skipFlush: true });
        } else {
          activeNoteRef.current = null;
          draftContentRef.current = "";
          setActiveNote(null);
          setDraftContent("");
        }
      } catch (err) {
        if (!cancelled) {
          setActionError(err instanceof Error ? err.message : "Failed to load vault contents");
        }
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

  // Live WebSocket filesystem event stream (depends ONLY on activeVaultId with exponential reconnect backoff)
  useEffect(() => {
    if (!activeVaultId || typeof WebSocket === "undefined") return;
    let disposed = false;
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;
    let retryDelayMs = 500;

    const connect = () => {
      if (disposed) return;
      try {
        ws = new WebSocket(buildVaultWsUrl(activeVaultId));
        ws.onopen = () => {
          if (disposed) return;
          retryDelayMs = 500;
          setWsConnected(true);
        };
        ws.onclose = () => {
          setWsConnected(false);
          if (!disposed) {
            retryTimer = window.setTimeout(connect, retryDelayMs);
            retryDelayMs = Math.min(8000, retryDelayMs * 2);
          }
        };
        ws.onerror = () => {
          setWsConnected(false);
        };
        ws.onmessage = (ev) => {
          try {
            const msg = JSON.parse(ev.data);
            if (msg.type === "vault_change") {
              refreshVaultSidebarsRef.current(activeVaultId, activeNoteRef.current?.path).catch(() => {});
              const curNote = activeNoteRef.current;
              if (msg.path && curNote && msg.path === curNote.path && msg.event !== "deleted") {
                const noteKey = `${activeVaultId}::${curNote.path}`;
                if (!inFlightSavesRef.current.has(noteKey)) {
                  aimApi
                    .readNote(activeVaultId, curNote.path)
                    .then((diskNote) => {
                      if (
                        disposed ||
                        activeVaultIdRef.current !== activeVaultId ||
                        activeNoteRef.current?.path !== curNote.path
                      ) {
                        return;
                      }
                      if (diskNote.etag === latestEtagRef.current) return;
                      const persistedContent =
                        notePersistedRef.current.get(noteKey)?.content ?? curNote.content;
                      if (draftContentRef.current === persistedContent) {
                        notePersistedRef.current.set(noteKey, {
                          etag: diskNote.etag,
                          content: diskNote.content,
                        });
                        latestEtagRef.current = diskNote.etag;
                        activeNoteRef.current = diskNote;
                        draftContentRef.current = diskNote.content;
                        setActiveNote(diskNote);
                        setDraftContent(diskNote.content);
                      } else {
                        setSaveState("conflict");
                        setConflictData({
                          serverEtag: diskNote.etag,
                          serverContent: diskNote.content,
                        });
                      }
                    })
                    .catch(() => {});
                }
              }
            }
          } catch {
            // ignore malformed event frames
          }
        };
      } catch {
        setWsConnected(false);
      }
    };

    connect();
    return () => {
      disposed = true;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [activeVaultId]);

  const flushSave = useCallback(
    async (contentToSave: string) => {
      const vid = activeVaultIdRef.current;
      const note = activeNoteRef.current;
      if (!vid || !note || activeVaultReadOnlyRef.current) return;
      const noteKey = `${vid}::${note.path}`;
      const persisted = notePersistedRef.current.get(noteKey);
      await saveSnapshot({
        vaultId: vid,
        path: note.path,
        content: contentToSave,
        expectedEtag: persisted ? persisted.etag : latestEtagRef.current,
        baseContent: persisted ? persisted.content : note.content,
        readOnly: activeVaultReadOnlyRef.current,
      });
    },
    [saveSnapshot]
  );

  // Debounced auto-save on typing (excludes `saveState` from deps to prevent double-PUT 409s; stays active while offline!)
  useEffect(() => {
    const vid = activeVaultId;
    const notePath = activeNote?.path;
    if (!vid || !notePath || activeVault?.read_only) return;
    if (saveStateRef.current === "conflict") return;

    const noteKey = `${vid}::${notePath}`;
    const persistedContent =
      notePersistedRef.current.get(noteKey)?.content ?? activeNoteRef.current?.content ?? "";
    if (draftContent === persistedContent) return;

    if (saveStateRef.current !== "offline") {
      setSaveState("dirty");
    }
    const snapshotVaultId = vid;
    const snapshotPath = notePath;
    const snapshotContent = draftContent;
    const snapshotEtag = notePersistedRef.current.get(noteKey)?.etag ?? latestEtagRef.current;

    const timer = window.setTimeout(() => {
      debounceTimerRef.current = null;
      saveSnapshot({
        vaultId: snapshotVaultId,
        path: snapshotPath,
        content: snapshotContent,
        expectedEtag: snapshotEtag,
        baseContent: persistedContent,
        readOnly: Boolean(activeVault?.read_only),
      });
    }, 550);
    debounceTimerRef.current = timer;
    return () => {
      window.clearTimeout(timer);
      if (debounceTimerRef.current === timer) {
        debounceTimerRef.current = null;
      }
    };
  }, [draftContent, activeVaultId, activeNote?.path, activeVault?.read_only, saveSnapshot]);

  // Flush dirty buffer on tab close / pagehide
  useEffect(() => {
    const onPageHide = () => {
      const vid = activeVaultIdRef.current;
      const note = activeNoteRef.current;
      if (!vid || !note || activeVaultReadOnlyRef.current) return;
      const noteKey = `${vid}::${note.path}`;
      const persisted = notePersistedRef.current.get(noteKey);
      const baseContent = persisted ? persisted.content : note.content;
      const baseEtag = persisted ? persisted.etag : latestEtagRef.current;
      if (draftContentRef.current !== baseContent) {
        enqueueOfflineDraft({
          vaultId: vid,
          path: note.path,
          draftContent: draftContentRef.current,
          baseEtag,
          baseContent,
        }).catch(() => {});
        flushCurrentDirtyDraft().catch(() => {});
      }
    };
    window.addEventListener("pagehide", onPageHide);
    window.addEventListener("beforeunload", onPageHide);
    return () => {
      window.removeEventListener("pagehide", onPageHide);
      window.removeEventListener("beforeunload", onPageHide);
    };
  }, [flushCurrentDirtyDraft]);

  const flushOfflineQueue = useCallback(async () => {
    const vid = activeVaultIdRef.current;
    if (!vid || offlineFlushLockRef.current) return;
    offlineFlushLockRef.current = true;
    try {
      // Ensure any un-debounced keystrokes typed right before reconnect are captured in the queue first!
      const curNote = activeNoteRef.current;
      if (curNote && !activeVaultReadOnlyRef.current) {
        const noteKey = `${vid}::${curNote.path}`;
        const persisted = notePersistedRef.current.get(noteKey);
        const baseContent = persisted ? persisted.content : curNote.content;
        const baseEtag = persisted ? persisted.etag : latestEtagRef.current;
        if (saveStateRef.current === "offline" && draftContentRef.current !== baseContent) {
          if (debounceTimerRef.current !== null) {
            window.clearTimeout(debounceTimerRef.current);
            debounceTimerRef.current = null;
          }
          await enqueueOfflineDraft({
            vaultId: vid,
            path: curNote.path,
            draftContent: draftContentRef.current,
            baseEtag,
            baseContent,
          });
        }
      }

      const queued = await listOfflineDrafts(vid);
      if (queued.length === 0) return;
      for (const item of queued) {
        try {
          const res = await aimApi.mergeOfflineDraft(vid, {
            path: item.path,
            draft_content: item.draftContent,
            base_etag: item.baseEtag,
            base_content: item.baseContent,
            device_id: "pwa-offline",
          });
          await removeOfflineDraft(vid, item.path);
          notePersistedRef.current.set(`${vid}::${res.note.path}`, {
            etag: res.note.etag,
            content: res.note.content,
          });
          if (activeNoteRef.current && activeNoteRef.current.path === item.path) {
            if (draftContentRef.current === item.draftContent) {
              await openNote(res.note.path, vid, { skipFlush: true });
            } else {
              latestEtagRef.current = res.note.etag;
              setSaveState("dirty");
            }
          }
        } catch {
          // Keep failed item in IndexedDB for next retry without aborting sibling items
        }
      }
      const remaining = await listOfflineDrafts(vid);
      setOfflineDrafts(remaining);
      if (remaining.length === 0 && saveStateRef.current === "offline") {
        setSaveState("saved");
      }
      await refreshVaultSidebarsRef.current(vid, activeNoteRef.current?.path);
    } finally {
      offlineFlushLockRef.current = false;
    }
  }, [openNote]);

  useEffect(() => {
    if (!activeVaultId) {
      setAutoSyncEnabled(false);
      setAutoSyncState("idle");
      return;
    }
    listOfflineDrafts(activeVaultId).then(setOfflineDrafts).catch(() => {});
    aimApi
      .getSyncStatus(activeVaultId)
      .then((st) => {
        if (activeVaultIdRef.current === activeVaultId) {
          setAutoSyncEnabled(Boolean(st.target_config?.auto_sync_enabled));
          setAutoSyncIntervalSec(Number(st.target_config?.auto_sync_interval_sec) || 120);
          setAutoSyncState("idle");
        }
      })
      .catch(() => {});
  }, [activeVaultId]);

  const runBackgroundAutoSync = useCallback(async () => {
    const vid = activeVaultIdRef.current;
    if (!vid || activeVaultReadOnlyRef.current || autoSyncLockRef.current) return;
    if (typeof navigator !== "undefined" && navigator.onLine === false) return;
    autoSyncLockRef.current = true;
    setAutoSyncState("syncing");
    try {
      await flushOfflineQueue();
      const res = await aimApi.runSync(vid, {});
      setAutoSyncState("idle");
      const remoteChanges = (res.pulled ?? 0) + (res.merged ?? 0) + (res.conflicts ?? 0);
      if (remoteChanges > 0 && activeVaultIdRef.current === vid) {
        await refreshVaultSidebarsRef.current(vid, activeNoteRef.current?.path);
        const curNote = activeNoteRef.current;
        if (curNote) {
          const noteKey = `${vid}::${curNote.path}`;
          const persisted = notePersistedRef.current.get(noteKey)?.content ?? curNote.content;
          if (draftContentRef.current === persisted) {
            await openNote(curNote.path, vid, { skipFlush: true });
          }
        }
      }
    } catch {
      setAutoSyncState("attention");
    } finally {
      autoSyncLockRef.current = false;
    }
  }, [flushOfflineQueue, openNote]);

  useEffect(() => {
    if (!activeVaultId || !autoSyncEnabled || activeVault?.read_only) return;
    const intervalMs = Math.max(30_000, autoSyncIntervalSec * 1000);
    const timer = window.setInterval(() => {
      runBackgroundAutoSync().catch(() => {});
    }, intervalMs);
    const onSaveTrigger = () => {
      runBackgroundAutoSync().catch(() => {});
    };
    window.addEventListener("aim-md-trigger-autosync", onSaveTrigger);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("aim-md-trigger-autosync", onSaveTrigger);
    };
  }, [activeVaultId, autoSyncEnabled, autoSyncIntervalSec, activeVault?.read_only, runBackgroundAutoSync]);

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
      const cleaned = rawTarget.trim().split("#")[0].split("|")[0].trim().replace(/\\/g, "/");
      if (!cleaned) return;

      const exactCanvas =
        canvases.find((c) => c.path.toLowerCase() === cleaned.toLowerCase()) ||
        canvases.find((c) => c.path.toLowerCase() === `${cleaned.toLowerCase()}.canvas`) ||
        (/\.canvas$/i.test(cleaned)
          ? canvases.find(
              (c) => (c.path.split("/").pop() || "").toLowerCase() === cleaned.toLowerCase()
            )
          : undefined);

      if (exactCanvas) {
        await flushCurrentDirtyDraft();
        setActiveCanvasPath(exactCanvas.path);
        return;
      }

      if (/\.canvas$/i.test(cleaned)) {
        if (activeVault?.read_only) {
          setActionError(`Canvas board not found in read-only vault: ${cleaned}`);
          return;
        }
        try {
          await flushCurrentDirtyDraft();
          const created = await aimApi.writeCanvas(activeVaultId, {
            path: cleaned,
            nodes: [],
            edges: [],
            create_only: true,
          });
          await refreshVaultSidebars(activeVaultId, activeNoteRef.current?.path);
          setActiveCanvasPath(created.path);
        } catch (err) {
          setActionError(err instanceof Error ? err.message : `Failed to create canvas: ${cleaned}`);
        }
        return;
      }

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

      // CRITICAL (MD-026): Never create bogus `<media>.md` files when clicking missing media/binary embeds!
      if (isMediaEmbedTarget(cleaned) || isNonNoteAssetTarget(cleaned)) {
        setActionError(`Attachment not found in vault: ${cleaned}`);
        return;
      }

      if (activeVault?.read_only) return;
      try {
        const newPath = /\.(md|markdown)$/i.test(cleaned) ? cleaned : `${cleaned}.md`;
        const stem = newPath.split("/").pop()?.replace(/\.(md|markdown)$/i, "") || cleaned;
        await aimApi.writeNote(activeVaultId, {
          path: newPath,
          content: `# ${stem}\n\n`,
        });
        await refreshVaultSidebars(activeVaultId, newPath);
        await openNote(newPath);
      } catch (err) {
        setActionError(err instanceof Error ? err.message : `Failed to create note: ${cleaned}`);
      }
    },
    [activeVaultId, allFiles, canvases, activeVault?.read_only, openNote, flushCurrentDirtyDraft, refreshVaultSidebars]
  );

  const openCanvasBoard = async (canvasPath: string) => {
    await flushCurrentDirtyDraft();
    setActionError(null);
    setActiveCanvasPath(canvasPath);
  };

  const handleCreateCanvas = async (rawPath: string) => {
    if (!activeVaultId || activeVault?.read_only) return;
    const trimmed = rawPath.trim().replace(/\\/g, "/");
    if (!trimmed) return;
    const finalPath = /\.canvas$/i.test(trimmed) ? trimmed : `${trimmed}.canvas`;
    try {
      await flushCurrentDirtyDraft();
      const exists = canvases.some((c) => c.path.toLowerCase() === finalPath.toLowerCase());
      if (!exists) {
        await aimApi.writeCanvas(activeVaultId, {
          path: finalPath,
          nodes: [],
          edges: [],
          create_only: true,
        });
        await refreshVaultSidebars(activeVaultId, activeNoteRef.current?.path);
      }
      setNewCanvasName("");
      setNewCanvasInputOpen(false);
      setActiveCanvasPath(finalPath);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : `Failed to create canvas: ${finalPath}`);
    }
  };

  const handleDeleteCanvas = async (canvasPath: string, expectedEtag: string | null) => {
    if (!activeVaultId || activeVault?.read_only) return;
    try {
      await aimApi.deleteCanvas(activeVaultId, canvasPath, expectedEtag);
      setActiveCanvasPath(null);
      await refreshVaultSidebars(activeVaultId, activeNoteRef.current?.path);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : `Failed to delete canvas: ${canvasPath}`);
    }
  };

  const handleCreateNote = async (rawPath: string) => {
    if (!activeVaultId || activeVault?.read_only) return;
    const trimmed = rawPath.trim().replace(/\\/g, "/");
    if (!trimmed) return;
    if (/\.canvas$/i.test(trimmed)) {
      await handleCreateCanvas(trimmed);
      setNewNoteName("");
      setNewNoteInputOpen(false);
      return;
    }
    const finalPath = /\.(md|markdown)$/i.test(trimmed) ? trimmed : `${trimmed}.md`;
    try {
      if (!allFiles.includes(finalPath)) {
        const title = finalPath.split("/").pop()?.replace(/\.(md|markdown)$/i, "") || "Untitled";
        await aimApi.writeNote(activeVaultId, {
          path: finalPath,
          content: `# ${title}\n\n`,
        });
        await refreshVaultSidebars(activeVaultId, finalPath);
      }
      setNewNoteName("");
      setNewNoteInputOpen(false);
      await openNote(finalPath);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : `Failed to create note: ${finalPath}`);
    }
  };

  const handleConfirmDeleteNote = async () => {
    if (!activeVaultId || !activeNote) return;
    setConfirmDeleteNoteOpen(false);
    try {
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current);
        debounceTimerRef.current = null;
      }
      await aimApi.deleteNote(
        activeVaultId,
        activeNote.path,
        latestEtagRef.current ?? undefined
      );
      notePersistedRef.current.delete(`${activeVaultId}::${activeNote.path}`);
      await removeOfflineDraft(activeVaultId, activeNote.path);
      const files = await refreshVaultSidebars(activeVaultId, null);
      if (files[0]) {
        await openNote(files[0], activeVaultId, { skipFlush: true });
      } else {
        activeNoteRef.current = null;
        draftContentRef.current = "";
        setActiveNote(null);
        setDraftContent("");
      }
    } catch (err) {
      setActionError(err instanceof Error ? err.message : `Failed to delete note: ${activeNote.path}`);
    }
  };

  const handleConfirmUnmountVault = async () => {
    if (!activeVaultId) return;
    const removingId = activeVaultId;
    setConfirmUnmountVaultOpen(false);
    try {
      await flushCurrentDirtyDraft();
      const res = await aimApi.removeVault(removingId);
      const list = await aimApi.listVaults();
      setVaults(list.vaults);
      setActiveVaultId(res.active_vault_id ?? list.active_vault_id ?? null);
      setActionError(null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to unmount vault");
    }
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
    } catch (err) {
      if (!activeVault?.read_only) {
        setActionError(err instanceof Error ? err.message : `Failed to open Daily Note ${dateIso}`);
      }
    }
  };

  const handleSelectWeeklyPeriod = async (weekSpec: string, refreshRollup = false) => {
    if (!activeVaultId) return;
    try {
      await flushCurrentDirtyDraft();
      const wkExisting = calData?.weeks?.find((w) => w.period === weekSpec);
      if (wkExisting?.exists && !refreshRollup) {
        await openNote(wkExisting.path, activeVaultId, { skipFlush: true });
        return;
      }
      if (activeVault?.read_only) return;
      const res = await aimApi.openOrCreateWeekly(activeVaultId, weekSpec, refreshRollup);
      await refreshVaultSidebars(activeVaultId, res.note.path);
      await openNote(res.note.path, activeVaultId, { skipFlush: true });
    } catch (err) {
      if (!activeVault?.read_only) {
        setActionError(err instanceof Error ? err.message : `Failed to open Weekly Rollup ${weekSpec}`);
      }
    }
  };

  const handleSelectMonthlyPeriod = async (monthSpec: string, refreshRollup = false) => {
    if (!activeVaultId) return;
    try {
      await flushCurrentDirtyDraft();
      if (
        calData?.monthly_note?.exists &&
        calData.monthly_note.period === monthSpec &&
        !refreshRollup
      ) {
        await openNote(calData.monthly_note.path, activeVaultId, { skipFlush: true });
        return;
      }
      if (activeVault?.read_only) return;
      const res = await aimApi.openOrCreateMonthly(activeVaultId, monthSpec, refreshRollup);
      await refreshVaultSidebars(activeVaultId, res.note.path);
      await openNote(res.note.path, activeVaultId, { skipFlush: true });
    } catch (err) {
      if (!activeVault?.read_only) {
        setActionError(
          err instanceof Error ? err.message : `Failed to open Monthly Rollup ${monthSpec}`
        );
      }
    }
  };

  const activePeriodicInfo = useMemo((): { kind: "weekly" | "monthly"; period: string } | null => {
    if (!activeNote) return null;
    const fmType = String(activeNote.frontmatter?.["period_type"] || "").toLowerCase();
    const fmPeriod = String(activeNote.frontmatter?.["period"] || "").trim();
    if ((fmType === "weekly" || fmType === "monthly") && fmPeriod) {
      return { kind: fmType, period: fmPeriod };
    }
    const baseName = (activeNote.path.split("/").pop() || "").replace(/\.(md|markdown)$/i, "");
    if (/^\d{4}-W\d{2}$/i.test(baseName)) {
      return { kind: "weekly", period: baseName.toUpperCase() };
    }
    if (/^\d{4}-\d{2}$/.test(baseName)) {
      return { kind: "monthly", period: baseName };
    }
    return null;
  }, [activeNote]);

  const handleInsertStarterTable = () => {
    if (!activeNote || activeVault?.read_only) return;
    pulseMatrix();
    const starter =
      "\n| Item | Qty | UnitCost | LineTotal |\n" +
      "| :--- | :---: | ---: | ---: |\n" +
      "| Workstation | 1 | 1200 | <!-- =B1*C1 --> 1200 |\n" +
      "| Storage | 2 | 150 | <!-- =B2*C2 --> 300 |\n" +
      "| **Total** | <!-- =SUM(B1:B2) --> 3 | - | <!-- =SUM(D1:D2) --> 1500 |\n";
    const base = draftContentRef.current;
    const sep = base.endsWith("\n") ? "" : "\n";
    const next = `${base}${sep}${starter}`;
    handleDraftChange(next);
    if (editorMode === "live") {
      setEditorMode("split");
    }
  };

  const handleReplaceMarkdownLines = useCallback(
    (startLine: number, endLine: number, newBlock: string) => {
      if (activeVaultReadOnlyRef.current) return;
      const cur = draftContentRef.current;
      const nl = cur.includes("\r\n") ? "\r\n" : "\n";
      const lines = cur.split(/\r?\n/);
      const replacementLines = newBlock.split(/\r?\n/);
      const sIdx = Math.max(0, startLine - 1);
      const eIdx = Math.min(lines.length, endLine);
      const updated = [...lines.slice(0, sIdx), ...replacementLines, ...lines.slice(eIdx)].join(nl);
      handleDraftChange(updated);
      flushSave(updated).catch(() => {});
    },
    [handleDraftChange, flushSave]
  );

  const handleToggleTask = async (path: string, lineNumber: number) => {
    if (!activeVaultId || activeVault?.read_only) return;
    try {
      if (activeNoteRef.current?.path === path) {
        await flushCurrentDirtyDraft();
      }
      const updated = await aimApi.toggleTask(activeVaultId, {
        path,
        line_number: lineNumber,
        expected_etag: activeNoteRef.current?.path === path ? latestEtagRef.current ?? undefined : undefined,
      });
      if (activeNoteRef.current?.path === path) {
        await openNote(path, activeVaultId, { skipFlush: true });
      }
      await refreshVaultSidebars(activeVaultId, activeNoteRef.current?.path);
      return updated;
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to toggle Markdown task");
      return undefined;
    }
  };

  const handleResolveConflictSaveCopy = async () => {
    if (!activeVaultId || !activeNote) return;
    try {
      await aimApi.saveConflictCopy(activeVaultId, {
        path: activeNote.path,
        content: draftContent,
        device_tag: "pwa",
      });
      await refreshVaultSidebars(activeVaultId, activeNote.path);
      await openNote(activeNote.path, activeVaultId, { skipFlush: true });
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to save conflict copy");
    }
  };

  const handleAddVaultSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newVaultName.trim() || !newVaultPath.trim()) return;
    try {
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
      setNewVaultNameManual(false);
      setNewVaultPath("");
      setNewVaultReadOnly(false);
      setVaultFolderJump(null);
      setNewVaultModalOpen(false);
      setActionError(null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to mount local vault");
    }
  };

  const leftSlotCollapsed = hudLayout.swapDocks ? rightCollapsed : leftCollapsed;
  const rightSlotCollapsed = hudLayout.swapDocks ? leftCollapsed : rightCollapsed;
  const colLeftPx = hudLayout.swapDocks ? hudLayout.rightWidth : hudLayout.leftWidth;
  const colRightPx = hudLayout.swapDocks ? hudLayout.leftWidth : hudLayout.rightWidth;

  const shellStyle = {
    "--aim-col-left": `${colLeftPx}px`,
    "--aim-col-right": `${colRightPx}px`,
    "--aim-editor-font-size": `${hudLayout.editorFontSize}px`,
    "--aim-prose-max-width": hudLayout.fullWidthEditor ? "100%" : "800px",
  } as React.CSSProperties;

  const renderExplorerWidget = (widgetId: ExplorerWidgetId) => {
    if (hudLayout.explorerHidden[widgetId]) return null;
    const idx = hudLayout.explorerOrder.indexOf(widgetId);
    const meta = ALL_EXPLORER_WIDGETS.find((w) => w.id === widgetId);

    let body: React.ReactNode = null;
    if (widgetId === "calendar") {
      body = (
        <CalendarWidget
          year={calYear}
          month={calMonth}
          monthData={calData}
          activeNotePath={activeCanvasPath ? null : activeNote?.path ?? null}
          onChangeMonth={(y, m) => {
            setCalYear(y);
            setCalMonth(m);
          }}
          onSelectDate={handleSelectDailyDate}
          onSelectWeekly={(wk) => handleSelectWeeklyPeriod(wk, false)}
          onSelectMonthly={(mo) => handleSelectMonthlyPeriod(mo, false)}
        />
      );
    } else if (widgetId === "tags") {
      if (tags.length === 0 && !hudEditMode) return null;
      body = (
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
                    try {
                      const res = await aimApi.search(activeVaultId, t.tag, false);
                      if (res.results[0]) openNote(res.results[0].path);
                    } catch (err) {
                      setActionError(err instanceof Error ? err.message : "Tag search failed");
                    }
                  }
                }}
              >
                #{t.tag} ({t.count})
              </button>
            ))}
          </div>
        </div>
      );
    } else if (widgetId === "canvases") {
      if (!(activeVaultId && (canvases.length > 0 || !activeVault?.read_only)) && !hudEditMode) {
        return null;
      }
      body = (
        <div>
          <div className="aim-tree-header">
            <span className="aim-section-label" style={{ marginBottom: 0 }}>
              CANVASES ({canvases.length})
            </span>
            {!activeVault?.read_only && activeVaultId && (
              <button
                type="button"
                className="aim-icon-btn"
                title="New JSON Canvas (.canvas) Board"
                data-testid="new-canvas-btn"
                onClick={() => setNewCanvasInputOpen((o) => !o)}
              >
                <LayoutGrid size={13} />
              </button>
            )}
          </div>

          {newCanvasInputOpen && (
            <form
              style={{ margin: "6px 0", display: "flex", gap: 4 }}
              onSubmit={(e) => {
                e.preventDefault();
                handleCreateCanvas(newCanvasName);
              }}
            >
              <input
                type="text"
                className="aim-input-field"
                placeholder="Boards/Map.canvas"
                value={newCanvasName}
                onChange={(e) => setNewCanvasName(e.target.value)}
                autoFocus
              />
            </form>
          )}

          {canvases.length > 0 && (
            <div className="aim-tree-list" style={{ marginBottom: 6 }}>
              {canvases.map((cv) => (
                <button
                  key={cv.path}
                  type="button"
                  className={`aim-tree-item ${activeCanvasPath === cv.path ? "active" : ""}`}
                  style={{ paddingLeft: "8px" }}
                  onClick={() => openCanvasBoard(cv.path)}
                >
                  <LayoutGrid size={13} />
                  <span>{cv.name}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      );
    } else if (widgetId === "notes") {
      body = (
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
              activePath={activeCanvasPath ? null : activeNote?.path ?? null}
              collapsedFolders={collapsedFolders}
              onToggleFolder={(p) =>
                setCollapsedFolders((prev) => ({ ...prev, [p]: !prev[p] }))
              }
              onSelectFile={(p) => openNote(p)}
            />
          </div>
        </div>
      );
    }

    return (
      <div key={widgetId} className="aim-hud-module-frame" data-hud-widget={widgetId}>
        {hudEditMode && (
          <div className="aim-hud-module-bar">
            <span>{meta?.label.toUpperCase()}</span>
            <div style={{ display: "inline-flex", gap: 3 }}>
              <button
                type="button"
                className="aim-icon-btn"
                style={{ width: 20, height: 20 }}
                disabled={idx === 0}
                title="Move Module Up"
                data-testid={`hud-move-up-${widgetId}`}
                onClick={() =>
                  updateHudLayout((prev) => ({
                    ...prev,
                    explorerOrder: moveExplorerWidget(prev.explorerOrder, widgetId, "up"),
                  }))
                }
              >
                <ArrowUp size={11} />
              </button>
              <button
                type="button"
                className="aim-icon-btn"
                style={{ width: 20, height: 20 }}
                disabled={idx === hudLayout.explorerOrder.length - 1}
                title="Move Module Down"
                data-testid={`hud-move-down-${widgetId}`}
                onClick={() =>
                  updateHudLayout((prev) => ({
                    ...prev,
                    explorerOrder: moveExplorerWidget(prev.explorerOrder, widgetId, "down"),
                  }))
                }
              >
                <ArrowDown size={11} />
              </button>
              <button
                type="button"
                className="aim-icon-btn"
                style={{ width: 20, height: 20 }}
                title="Hide Module"
                data-testid={`hud-hide-${widgetId}`}
                onClick={() =>
                  updateHudLayout((prev) => ({
                    ...prev,
                    explorerHidden: { ...prev.explorerHidden, [widgetId]: true },
                  }))
                }
              >
                <EyeOff size={11} />
              </button>
            </div>
          </div>
        )}
        {body}
      </div>
    );
  };

  const explorerDockNode = !leftCollapsed ? (
    <div className="aim-dock-wrapper">
      <aside className="aim-left-pane" aria-label="Vault Explorer">
        {hudEditMode &&
          ALL_EXPLORER_WIDGETS.some((w) => hudLayout.explorerHidden[w.id]) && (
            <div
              style={{
                padding: 6,
                borderRadius: 8,
                border: "1px dashed var(--aim-warning)",
                fontSize: 10.5,
                fontFamily: "var(--font-mono)",
              }}
            >
              <div style={{ color: "var(--aim-warning)", marginBottom: 4 }}>
                HIDDEN MODULES (CLICK TO RESTORE):
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                {ALL_EXPLORER_WIDGETS.filter((w) => hudLayout.explorerHidden[w.id]).map((w) => (
                  <button
                    key={w.id}
                    type="button"
                    className="aim-tag-pill"
                    onClick={() =>
                      updateHudLayout((prev) => ({
                        ...prev,
                        explorerHidden: { ...prev.explorerHidden, [w.id]: false },
                      }))
                    }
                  >
                    + {w.id.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>
          )}

        {hudLayout.explorerOrder.map((widgetId) => renderExplorerWidget(widgetId))}
      </aside>
      {hudEditMode && (
        <div
          className={`aim-hud-splitter ${hudLayout.swapDocks ? "edge-left" : "edge-right"}`}
          title={`Drag to resize Explorer dock (${hudLayout.leftWidth}px)`}
          onPointerDown={(e) => startDockResize("explorer", !hudLayout.swapDocks, e)}
        />
      )}
    </div>
  ) : null;

  const inspectorDockNode = !rightCollapsed ? (
    <div className="aim-dock-wrapper">
      {hudEditMode && (
        <div
          className={`aim-hud-splitter ${hudLayout.swapDocks ? "edge-right" : "edge-left"}`}
          title={`Drag to resize Inspector dock (${hudLayout.rightWidth}px)`}
          onPointerDown={(e) => startDockResize("inspector", hudLayout.swapDocks, e)}
        />
      )}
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
        themeKey={themeKey}
        readOnly={Boolean(activeVault?.read_only)}
        onToggleGraphMode={handleToggleGraphMode}
        onOpenNote={(p) => openNote(p)}
        onOpenWikilink={handleOpenWikilink}
        onJumpToLine={(line) => setJumpToLine({ line, nonce: Date.now() })}
        onToggleTask={handleToggleTask}
        onFlushBeforeMutate={async () => {
          const flushed = await flushCurrentDirtyDraft();
          return flushed?.etag ?? latestEtagRef.current;
        }}
        onAppendTasksToNote={async (newTasks) => {
          if (!activeVaultId || !activeNoteRef.current || activeVault?.read_only) return;
          try {
            const flushed = await flushCurrentDirtyDraft();
            const baseNote = flushed ?? activeNoteRef.current;
            const block = newTasks.map((t) => `- [ ] ${t}`).join("\n");
            const sep = baseNote.content.endsWith("\n") ? "" : "\n";
            await aimApi.writeNote(activeVaultId, {
              path: baseNote.path,
              content: `${baseNote.content}${sep}\n${block}\n`,
              expected_etag: latestEtagRef.current,
            });
            await openNote(baseNote.path, activeVaultId, { skipFlush: true });
            await refreshVaultSidebars(activeVaultId, baseNote.path);
          } catch (err) {
            setActionError(err instanceof Error ? err.message : "Failed to append extracted tasks");
          }
        }}
        onNoteMutated={async () => {
          if (!activeVaultId || !activeNoteRef.current) return;
          await openNote(activeNoteRef.current.path, activeVaultId, { skipFlush: true });
          await refreshVaultSidebars(activeVaultId, activeNoteRef.current.path);
        }}
      />
    </div>
  ) : null;

  return (
    <div
      className="aim-shell"
      style={shellStyle}
      data-hud-density={hudLayout.density}
      data-hud-edit={hudEditMode ? "true" : "false"}
    >
      {/* Top Command Header */}
      <header className="aim-topbar">
        <div className="aim-brand-group">
          <button
            type="button"
            className="aim-icon-btn"
            onClick={() =>
              hudLayout.swapDocks
                ? setRightCollapsed((c) => !c)
                : setLeftCollapsed((c) => !c)
            }
            title={hudLayout.swapDocks ? "Toggle Left Inspector Dock" : "Toggle Vault Sidebar"}
          >
            <PanelLeft size={14} />
          </button>

          <button
            type="button"
            className="aim-wordmark"
            onClick={() => {
              pulseMatrix();
              openSettingsAt("appearance");
            }}
            title="A.I.M. MD Sovereign Settings & Identity"
          >
            <span className="aim-brand-glyph">M</span>
            <GlobalScrambleText text="A.I.M. MD" scrambleOnMount={true} />
            <span
              className={`aim-status-dot ${wsConnected ? "aim-pulse" : "disconnected"}`}
              title={wsConnected ? "Live Vault Watchdog Connected" : "Vault Watchdog Disconnected"}
            />
          </button>

          {vaults.length > 0 && (
            <select
              aria-label="Active Vault"
              className="aim-vault-select"
              value={activeVaultId ?? ""}
              onChange={async (e) => {
                const nextId = e.target.value;
                pulseMatrix();
                try {
                  await flushCurrentDirtyDraft();
                  await aimApi.activateVault(nextId);
                  setActiveVaultId(nextId);
                } catch (err) {
                  setActionError(err instanceof Error ? err.message : "Failed to switch vault");
                }
              }}
            >
              {vaults.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} {v.read_only ? "(RO)" : ""}
                </option>
              ))}
            </select>
          )}

          {hudLayout.topbarVisible.vaultCreate && (
            <MatrixButton
              label="+ VAULT"
              variant="outline"
              icon={<FolderPlus size={13} />}
              onClick={() => setNewVaultModalOpen(true)}
            />
          )}

          {activeVault && hudLayout.topbarVisible.vaultCreate && (
            <button
              type="button"
              className="aim-icon-btn"
              title="Unmount Active Vault"
              aria-label="Unmount Active Vault"
              onClick={() => setConfirmUnmountVaultOpen(true)}
            >
              <FolderMinus size={13} />
            </button>
          )}
        </div>

        {hudLayout.topbarVisible.search ? (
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
        ) : (
          <div style={{ flex: 1 }} />
        )}

        <div className="aim-topbar-actions">
          {hudLayout.topbarVisible.publish && (
            <MatrixButton
              label="PUBLISH"
              variant="outline"
              icon={<Globe size={13} />}
              disabled={!activeVaultId}
              onClick={() => setPublishModalOpen(true)}
            />
          )}
          {hudLayout.topbarVisible.sync && (
            <MatrixButton
              label={
                offlineDrafts.length > 0
                  ? `SYNC · QUEUED (${offlineDrafts.length})`
                  : autoSyncState === "syncing"
                  ? "SYNCING…"
                  : autoSyncEnabled && autoSyncState === "attention"
                  ? "SYNC · RETRY"
                  : autoSyncEnabled
                  ? "SYNC · AUTO"
                  : "SYNC"
              }
              variant={
                offlineDrafts.length > 0
                  ? "primary"
                  : autoSyncEnabled && autoSyncState === "attention"
                  ? "amber"
                  : "outline"
              }
              icon={<Cloud size={13} />}
              disabled={!activeVaultId}
              onClick={() => setSyncModalOpen(true)}
            />
          )}
          {hudLayout.topbarVisible.tasks && (
            <MatrixButton
              label={`TASKS (${vaultTasks.filter((t) => !t.checked).length})`}
              variant="outline"
              icon={<CheckSquare size={13} />}
              disabled={!activeVaultId}
              onClick={() => setTasksModalOpen(true)}
            />
          )}
          {hudLayout.topbarVisible.today && (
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
          )}

          <button
            type="button"
            className="aim-topbar-icon-action"
            title="Open User Guide"
            aria-label="Open User Guide"
            data-testid="topbar-guide-btn"
            onClick={() => {
              pulseMatrix();
              openSettingsAt("guide");
            }}
          >
            <BookOpen size={14} />
          </button>

          <button
            type="button"
            className={`aim-topbar-icon-action ${hudEditMode ? "hud-unlocked" : ""}`}
            title={hudEditMode ? "Lock HUD Layout" : "Edit HUD Layout"}
            aria-label={hudEditMode ? "Lock HUD Layout" : "Edit HUD Layout"}
            data-testid="topbar-hud-edit-btn"
            onClick={() => {
              pulseMatrix();
              setHudEditMode((u) => !u);
            }}
          >
            <LayoutTemplate size={14} />
          </button>

          <button
            type="button"
            className="aim-topbar-icon-action"
            title="Settings, Themes, Layout & User Guide"
            aria-label="Open Settings"
            data-testid="topbar-settings-btn"
            onClick={() => {
              pulseMatrix();
              openSettingsAt("appearance");
            }}
          >
            <Settings size={15} />
          </button>

          <button
            type="button"
            className="aim-icon-btn"
            onClick={() =>
              hudLayout.swapDocks
                ? setLeftCollapsed((c) => !c)
                : setRightCollapsed((c) => !c)
            }
            title={hudLayout.swapDocks ? "Toggle Right Explorer Dock" : "Toggle Knowledge Inspector"}
          >
            <PanelRight size={14} />
          </button>
        </div>
      </header>

      {/* Game-Style Tactical HUD Layout Edit & Lock Bar */}
      {hudEditMode && (
        <div className="aim-hud-edit-bar" data-testid="hud-edit-banner">
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
            <span style={{ color: "var(--aim-warning)", fontWeight: 700 }}>
              🕹️ HUD EDIT MODE ({hudLayout.leftWidth}px / {hudLayout.rightWidth}px)
            </span>
            <button
              type="button"
              className="aim-tag-pill"
              onClick={() => applyHudPreset("cockpit")}
            >
              COCKPIT
            </button>
            <button
              type="button"
              className="aim-tag-pill"
              onClick={() => applyHudPreset("zen")}
            >
              ZEN WRITER
            </button>
            <button
              type="button"
              className="aim-tag-pill"
              onClick={() => applyHudPreset("architect")}
            >
              ARCHITECT WIDE
            </button>
            <button
              type="button"
              className={`aim-tag-pill ${hudLayout.swapDocks ? "active" : ""}`}
              data-testid="hud-swap-docks-btn"
              onClick={() =>
                updateHudLayout((prev) => ({ ...prev, swapDocks: !prev.swapDocks }))
              }
            >
              <ArrowLeftRight size={10} style={{ marginRight: 3, verticalAlign: "middle" }} />
              SWAP DOCKS
            </button>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
            <span style={{ opacity: 0.75 }}>TOPBAR:</span>
            {ALL_TOPBAR_WIDGETS.map((w) => (
              <button
                key={w.id}
                type="button"
                data-testid={`hud-toggle-topbar-${w.id}`}
                className={`aim-tag-pill ${hudLayout.topbarVisible[w.id] ? "active" : ""}`}
                onClick={() =>
                  updateHudLayout((prev) => ({
                    ...prev,
                    topbarVisible: {
                      ...prev.topbarVisible,
                      [w.id]: !prev.topbarVisible[w.id],
                    },
                  }))
                }
              >
                {hudLayout.topbarVisible[w.id] ? "✓ " : "+ "}
                {w.id.toUpperCase()}
              </button>
            ))}

            <MatrixButton
              label="LOCK HUD"
              variant="primary"
              icon={<Lock size={12} />}
              data-testid="hud-lock-btn"
              onClick={() => setHudEditMode(false)}
            />
          </div>
        </div>
      )}

      {actionError && (
        <div className="aim-action-error-banner" data-testid="ui-error-banner">
          <span>{actionError}</span>
          <MatrixButton label="DISMISS" variant="ghost" onClick={() => setActionError(null)} />
        </div>
      )}

      {daemonDiag && !daemonDiag.healthy && (
        <div
          className="aim-action-error-banner"
          style={{ flexDirection: "column", alignItems: "stretch", gap: 6 }}
          data-testid="tauri-daemon-diagnostic"
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong>
              Local Vault Daemon Startup Error ({daemonDiag.mode} · port {daemonDiag.port}):{" "}
              {daemonDiag.error || "Daemon did not pass health handshake."}
            </strong>
            <MatrixButton label="DISMISS" variant="ghost" onClick={() => setDaemonDiag(null)} />
          </div>
          {daemonDiag.stderr.length > 0 && (
            <pre
              className="aim-ai-pre"
              style={{
                maxHeight: 140,
                overflowY: "auto",
                background: "var(--aim-console)",
                padding: 8,
                borderRadius: 6,
              }}
            >
              {daemonDiag.stderr.join("\n")}
            </pre>
          )}
        </div>
      )}

      {/* 3-Pane Sovereign Cockpit */}
      <div
        className={[
          "aim-workspace",
          hudLayout.swapDocks ? "docks-swapped" : "",
          leftSlotCollapsed ? "left-collapsed" : "",
          rightSlotCollapsed ? "right-collapsed" : "",
        ]
          .filter(Boolean)
          .join(" ")}
      >
        {hudLayout.swapDocks ? inspectorDockNode : explorerDockNode}

        {/* Center Pane: JSON Canvas 1.0 Visual Board, CodeMirror 6 Editor, or Sovereign Welcome Stage */}
        <main className="aim-center-pane">
          {activeCanvasPath && activeVaultId ? (
            <CanvasBoard
              vaultId={activeVaultId}
              canvasPath={activeCanvasPath}
              allNoteFiles={allFiles}
              readOnly={Boolean(activeVault?.read_only)}
              onOpenNote={(p) => openNote(p)}
              onDeleteCanvas={handleDeleteCanvas}
              onCanvasSaved={() => {
                refreshVaultSidebars(activeVaultId, activeNote?.path).catch(() => {});
              }}
            />
          ) : activeNote ? (
            <>
              <div className="aim-note-toolbar">
                <div className="aim-breadcrumb" title={activeNote.path}>
                  {activeNote.path}
                </div>

                <div className="aim-note-controls">
                  <span
                    className={`aim-save-badge ${
                      saveState === "conflict" || saveState === "error" ? "conflict" : ""
                    }`}
                  >
                    {saveState === "readonly" && "READ-ONLY"}
                    {saveState === "saved" && `SAVED · ${activeNote.etag.slice(0, 8)}`}
                    {saveState === "dirty" && "MODIFIED…"}
                    {saveState === "saving" && "SAVING…"}
                    {saveState === "offline" && `OFFLINE QUEUED (${offlineDrafts.length})`}
                    {saveState === "conflict" && "409 ETAG CONFLICT"}
                    {saveState === "error" && "SAVE ERROR"}
                  </span>

                  {!activeVault?.read_only && activePeriodicInfo && (
                    <MatrixButton
                      label="REFRESH ROLLUP"
                      variant="outline"
                      icon={<RefreshCw size={12} />}
                      data-testid="refresh-periodic-rollup-btn"
                      onClick={() => {
                        if (activePeriodicInfo.kind === "weekly") {
                          handleSelectWeeklyPeriod(activePeriodicInfo.period, true);
                        } else {
                          handleSelectMonthlyPeriod(activePeriodicInfo.period, true);
                        }
                      }}
                    />
                  )}

                  {!activeVault?.read_only && (
                    <button
                      type="button"
                      className="aim-icon-btn"
                      title="Insert Formatted GFM Table with Formula"
                      aria-label="Insert Table"
                      data-testid="insert-gfm-table-btn"
                      onClick={handleInsertStarterTable}
                    >
                      <Table2 size={13} />
                    </button>
                  )}

                  <div className="aim-seg-group" role="group" aria-label="Editor View Mode">
                    {(["live", "split", "read", "kanban"] as const).map((m) => (
                      <button
                        key={m}
                        type="button"
                        className={`aim-seg-btn ${editorMode === m ? "active" : ""}`}
                        onClick={async () => {
                          pulseMatrix();
                          if (m === "kanban") {
                            await flushCurrentDirtyDraft();
                          }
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
                      aria-label="Delete Note"
                      onClick={() => setConfirmDeleteNoteOpen(true)}
                    >
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
              </div>

              {saveErrorDetail && saveState === "error" && (
                <div className="aim-conflict-banner" data-testid="save-error-banner">
                  <span>Save rejected by daemon: {saveErrorDetail}</span>
                  <MatrixButton
                    label="RETRY SAVE"
                    variant="outline"
                    onClick={() => flushSave(draftContentRef.current)}
                  />
                </div>
              )}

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
                      onClick={() => openNote(activeNote.path, activeVaultId ?? undefined, { skipFlush: true })}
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
                    onChange={handleDraftChange}
                    onSaveShortcut={() => flushSave(draftContentRef.current)}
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
                    onOpenCanvas={(cp) => handleOpenWikilink(cp)}
                    onToggleTaskLine={(line) => handleToggleTask(activeNote.path, line)}
                    onToggleVaultTask={(p, ln) => handleToggleTask(p, ln)}
                    onReplaceMarkdownLines={handleReplaceMarkdownLines}
                  />
                )}
                {editorMode === "kanban" && activeVaultId && (
                  <KanbanBoard
                    vaultId={activeVaultId}
                    notePath={activeNote.path}
                    readOnly={Boolean(activeVault?.read_only)}
                    onBoardMutated={async () => {
                      await openNote(activeNote.path, activeVaultId, { skipFlush: true });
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

        {hudLayout.swapDocks ? explorerDockNode : inspectorDockNode}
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
        vaultId={activeVaultId}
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
        onSyncCompleted={async (latestCfg) => {
          if (latestCfg) {
            setAutoSyncEnabled(Boolean(latestCfg.auto_sync_enabled));
            setAutoSyncIntervalSec(Number(latestCfg.auto_sync_interval_sec) || 120);
            setAutoSyncState("idle");
          }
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

      {/* Confirm Delete Note Modal */}
      {confirmDeleteNoteOpen && activeNote && (
        <div
          className="aim-modal-backdrop"
          onClick={() => setConfirmDeleteNoteOpen(false)}
          role="dialog"
          aria-modal="true"
          data-testid="confirm-delete-note-modal"
        >
          <div className="aim-dialog-card" onClick={(e) => e.stopPropagation()}>
            <div className="aim-dialog-body">
              <div className="aim-section-label">CONFIRM NOTE DELETION</div>
              <p style={{ margin: 0, fontSize: 13 }}>
                Delete <code>{activeNote.path}</code> from disk? This permanently deletes the Markdown file
                from your vault.
              </p>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <MatrixButton
                  label="CANCEL"
                  variant="outline"
                  onClick={() => setConfirmDeleteNoteOpen(false)}
                />
                <MatrixButton
                  label="DELETE NOTE"
                  variant="amber"
                  data-testid="confirm-delete-note-btn"
                  onClick={handleConfirmDeleteNote}
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Confirm Unmount Vault Modal */}
      {confirmUnmountVaultOpen && activeVault && (
        <div
          className="aim-modal-backdrop"
          onClick={() => setConfirmUnmountVaultOpen(false)}
          role="dialog"
          aria-modal="true"
          data-testid="confirm-unmount-vault-modal"
        >
          <div className="aim-dialog-card" onClick={(e) => e.stopPropagation()}>
            <div className="aim-dialog-body">
              <div className="aim-section-label">UNMOUNT VAULT FROM REGISTRY</div>
              <p style={{ margin: 0, fontSize: 13 }}>
                Unmount <strong>{activeVault.name}</strong>? Your Markdown files on disk are preserved
                untouched; this only removes the vault from the active A.I.M. MD registry.
              </p>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <MatrixButton
                  label="CANCEL"
                  variant="outline"
                  onClick={() => setConfirmUnmountVaultOpen(false)}
                />
                <MatrixButton
                  label="UNMOUNT VAULT"
                  variant="amber"
                  data-testid="confirm-unmount-vault-btn"
                  onClick={handleConfirmUnmountVault}
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Multi-Tab Sovereign Settings, HUD Layout & User Guide Modal */}
      <SettingsModal
        open={settingsModalOpen}
        initialTab={settingsInitialTab}
        themeKey={themeKey}
        hudLayout={hudLayout}
        hudEditMode={hudEditMode}
        activeVault={activeVault}
        openTaskCount={vaultTasks.filter((t) => !t.checked).length}
        onClose={() => setSettingsModalOpen(false)}
        onSelectTheme={setThemeKey}
        onUpdateHudLayout={updateHudLayout}
        onApplyPreset={applyHudPreset}
        onToggleHudEditMode={(next) => setHudEditMode((cur) => (next !== undefined ? next : !cur))}
        onOpenMountVault={() => setNewVaultModalOpen(true)}
        onOpenUnmountVault={() => setConfirmUnmountVaultOpen(true)}
        onOpenSync={() => setSyncModalOpen(true)}
        onOpenTasks={() => setTasksModalOpen(true)}
        onOpenPublish={() => setPublishModalOpen(true)}
      />

      {/* Register Local Vault Modal with Interactive Cross-OS Folder Navigator */}
      {newVaultModalOpen && (
        <div
          className="aim-modal-backdrop"
          onClick={() => setNewVaultModalOpen(false)}
          role="dialog"
          aria-modal="true"
        >
          <div
            className="aim-dialog-card"
            style={{ width: "min(680px, 94vw)", maxHeight: "90vh", overflowY: "auto" }}
            onClick={(e) => e.stopPropagation()}
            data-testid="mount-vault-modal"
          >
            <form className="aim-dialog-body" onSubmit={handleAddVaultSubmit}>
              <div className="aim-section-label">MOUNT LOCAL MARKDOWN VAULT</div>

              <FolderNavigator
                selectedPath={newVaultPath}
                jumpRequest={vaultFolderJump}
                onSelectFolder={(folderPath, folderName) => {
                  setNewVaultPath(folderPath);
                  if (!newVaultNameManual) {
                    const cleanLabel = folderName.replace(/^[\\/]+|[\\/]+$/g, "") || "Vault";
                    setNewVaultName(cleanLabel);
                  }
                }}
              />

              <div style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: 6 }}>
                <input
                  type="text"
                  className="aim-input-field"
                  placeholder="Absolute Directory Path (e.g. ~/Notes or D:\Vaults\Notes)"
                  value={newVaultPath}
                  onChange={(e) => setNewVaultPath(e.target.value)}
                  required
                />
                <MatrixButton
                  label="GO"
                  variant="outline"
                  onClick={() => {
                    if (newVaultPath.trim()) {
                      setVaultFolderJump({ path: newVaultPath.trim(), nonce: Date.now() });
                    }
                  }}
                />
              </div>

              <input
                type="text"
                className="aim-input-field"
                placeholder="Vault Display Name (e.g. Personal Notes)"
                value={newVaultName}
                onChange={(e) => {
                  setNewVaultName(e.target.value);
                  setNewVaultNameManual(Boolean(e.target.value.trim()));
                }}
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
