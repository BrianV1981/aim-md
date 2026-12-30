import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ExternalLink,
  FileText,
  FolderKanban,
  Link2,
  Maximize2,
  Minus,
  Plus,
  StickyNote,
  Trash2,
} from "lucide-react";
import {
  aimApi,
  CanvasBoardPayload,
  CanvasEdgeItem,
  CanvasNodeItem,
  CanvasSide,
} from "../api/client";
import { MatrixButton } from "./MatrixControls";

const CANVAS_COLOR_MAP: Record<string, string> = {
  "1": "#ef4444",
  "2": "#f97316",
  "3": "#eab308",
  "4": "#10b981",
  "5": "#06b6d4",
  "6": "#a855f7",
};

function resolveCanvasColor(c?: string): string {
  if (!c) return "var(--aim-border-strong, var(--aim-border))";
  return CANVAS_COLOR_MAP[c] || c;
}

function getAnchorPoint(node: CanvasNodeItem, side: CanvasSide): { x: number; y: number } {
  switch (side) {
    case "top":
      return { x: node.x + node.width / 2, y: node.y };
    case "bottom":
      return { x: node.x + node.width / 2, y: node.y + node.height };
    case "left":
      return { x: node.x, y: node.y + node.height / 2 };
    case "right":
    default:
      return { x: node.x + node.width, y: node.y + node.height / 2 };
  }
}

function pickBestSides(from: CanvasNodeItem, to: CanvasNodeItem): { fromSide: CanvasSide; toSide: CanvasSide } {
  const dx = to.x + to.width / 2 - (from.x + from.width / 2);
  const dy = to.y + to.height / 2 - (from.y + from.height / 2);
  if (Math.abs(dx) >= Math.abs(dy)) {
    return dx >= 0 ? { fromSide: "right", toSide: "left" } : { fromSide: "left", toSide: "right" };
  }
  return dy >= 0 ? { fromSide: "bottom", toSide: "top" } : { fromSide: "top", toSide: "bottom" };
}

function buildBezierPath(
  p1: { x: number; y: number },
  s1: CanvasSide,
  p2: { x: number; y: number },
  s2: CanvasSide
): string {
  const dist = Math.max(48, Math.min(180, Math.hypot(p2.x - p1.x, p2.y - p1.y) * 0.45));
  const offset = (p: { x: number; y: number }, s: CanvasSide) => {
    if (s === "right") return { x: p.x + dist, y: p.y };
    if (s === "left") return { x: p.x - dist, y: p.y };
    if (s === "bottom") return { x: p.x, y: p.y + dist };
    return { x: p.x, y: p.y - dist };
  };
  const c1 = offset(p1, s1);
  const c2 = offset(p2, s2);
  return `M ${p1.x} ${p1.y} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${p2.x} ${p2.y}`;
}

function makeId(prefix: string): string {
  return `${prefix}_${Math.random().toString(36).slice(2, 10)}`;
}

export const CanvasBoard: React.FC<{
  vaultId: string;
  canvasPath: string;
  allNoteFiles: string[];
  readOnly: boolean;
  onOpenNote: (notePath: string) => void;
  onDeleteCanvas: (canvasPath: string, etag: string | null) => void;
  onCanvasSaved?: () => void;
}> = ({
  vaultId,
  canvasPath,
  allNoteFiles,
  readOnly,
  onOpenNote,
  onDeleteCanvas,
  onCanvasSaved,
}) => {
  const [board, setBoard] = useState<CanvasBoardPayload | null>(null);
  const [nodes, setNodes] = useState<CanvasNodeItem[]>([]);
  const [edges, setEdges] = useState<CanvasEdgeItem[]>([]);
  const [saveStatus, setSaveStatus] = useState<"loading" | "saved" | "dirty" | "saving" | "error">("loading");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 80, y: 60 });
  const [zoom, setZoom] = useState<number>(1);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [connectingFromId, setConnectingFromId] = useState<string | null>(null);
  const [edgeLabelDraft, setEdgeLabelDraft] = useState<string>("");

  const [notePickerOpen, setNotePickerOpen] = useState<boolean>(false);
  const [linkPromptOpen, setLinkPromptOpen] = useState<boolean>(false);
  const [linkUrlInput, setLinkUrlInput] = useState<string>("https://");

  const etagRef = useRef<string | null>(null);
  const saveTimerRef = useRef<number | null>(null);
  const latestDataRef = useRef<{ nodes: CanvasNodeItem[]; edges: CanvasEdgeItem[] }>({
    nodes: [],
    edges: [],
  });
  const dragRef = useRef<
    | { kind: "pan"; startX: number; startY: number; origX: number; origY: number }
    | { kind: "node"; nodeId: string; startX: number; startY: number; origX: number; origY: number }
    | { kind: "resize"; nodeId: string; startX: number; startY: number; origW: number; origH: number }
    | null
  >(null);

  useEffect(() => {
    let cancelled = false;
    setSaveStatus("loading");
    setErrorMsg(null);
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
    setConnectingFromId(null);
    aimApi
      .readCanvas(vaultId, canvasPath)
      .then((res) => {
        if (cancelled) return;
        etagRef.current = res.etag;
        latestDataRef.current = { nodes: res.nodes, edges: res.edges };
        setBoard(res);
        setNodes(res.nodes);
        setEdges(res.edges);
        setSaveStatus("saved");
      })
      .catch((err) => {
        if (cancelled) return;
        setErrorMsg(err instanceof Error ? err.message : "Failed to load canvas board");
        setSaveStatus("error");
      });
    return () => {
      cancelled = true;
      if (saveTimerRef.current !== null) {
        window.clearTimeout(saveTimerRef.current);
        saveTimerRef.current = null;
      }
    };
  }, [vaultId, canvasPath]);

  const persistCanvasNow = useCallback(
    async (nextNodes: CanvasNodeItem[], nextEdges: CanvasEdgeItem[]) => {
      if (readOnly) return;
      setSaveStatus("saving");
      setErrorMsg(null);
      try {
        const res = await aimApi.writeCanvas(vaultId, {
          path: canvasPath,
          nodes: nextNodes,
          edges: nextEdges,
          expected_etag: etagRef.current,
        });
        etagRef.current = res.etag;
        setBoard(res);
        setSaveStatus("saved");
        onCanvasSaved?.();
      } catch (err) {
        setSaveStatus("error");
        setErrorMsg(err instanceof Error ? err.message : "Failed to save .canvas board");
      }
    },
    [vaultId, canvasPath, readOnly, onCanvasSaved]
  );

  const schedulePersist = useCallback(
    (nextNodes: CanvasNodeItem[], nextEdges: CanvasEdgeItem[]) => {
      latestDataRef.current = { nodes: nextNodes, edges: nextEdges };
      if (readOnly) return;
      setSaveStatus("dirty");
      if (saveTimerRef.current !== null) {
        window.clearTimeout(saveTimerRef.current);
      }
      saveTimerRef.current = window.setTimeout(() => {
        saveTimerRef.current = null;
        persistCanvasNow(latestDataRef.current.nodes, latestDataRef.current.edges);
      }, 450);
    },
    [persistCanvasNow, readOnly]
  );

  const updateNodesAndEdges = useCallback(
    (nextNodes: CanvasNodeItem[], nextEdges: CanvasEdgeItem[]) => {
      setNodes(nextNodes);
      setEdges(nextEdges);
      schedulePersist(nextNodes, nextEdges);
    },
    [schedulePersist]
  );

  const addTextCard = () => {
    if (readOnly) return;
    const count = nodes.length;
    const created: CanvasNodeItem = {
      id: makeId("text"),
      type: "text",
      x: Math.round((-pan.x + 120 + (count % 4) * 60) / zoom),
      y: Math.round((-pan.y + 90 + (count % 4) * 50) / zoom),
      width: 270,
      height: 150,
      text: "## Idea Card\nWrite Markdown notes or wire arrows.",
      color: "4",
    };
    const next = [...nodes, created];
    setSelectedNodeId(created.id);
    updateNodesAndEdges(next, edges);
  };

  const addGroupZone = () => {
    if (readOnly) return;
    const created: CanvasNodeItem = {
      id: makeId("group"),
      type: "group",
      x: Math.round((-pan.x + 60) / zoom),
      y: Math.round((-pan.y + 50) / zoom),
      width: 560,
      height: 360,
      label: "Architecture Zone",
      color: "5",
    };
    // Put groups behind regular cards
    const next = [created, ...nodes];
    setSelectedNodeId(created.id);
    updateNodesAndEdges(next, edges);
  };

  const addFileNode = (noteRelPath: string) => {
    if (readOnly || !noteRelPath) return;
    const created: CanvasNodeItem = {
      id: makeId("file"),
      type: "file",
      x: Math.round((-pan.x + 180) / zoom),
      y: Math.round((-pan.y + 120) / zoom),
      width: 280,
      height: 170,
      file: noteRelPath,
      color: "1",
    };
    const next = [...nodes, created];
    setSelectedNodeId(created.id);
    setNotePickerOpen(false);
    updateNodesAndEdges(next, edges);
  };

  const addLinkNode = (e: React.FormEvent) => {
    e.preventDefault();
    if (readOnly) return;
    const clean = linkUrlInput.trim();
    if (!/^https?:\/\/|^mailto:/i.test(clean)) {
      setErrorMsg("Link node URL must start with https://, http://, or mailto:");
      return;
    }
    const created: CanvasNodeItem = {
      id: makeId("link"),
      type: "link",
      x: Math.round((-pan.x + 220) / zoom),
      y: Math.round((-pan.y + 150) / zoom),
      width: 280,
      height: 110,
      url: clean,
      color: "6",
    };
    const next = [...nodes, created];
    setSelectedNodeId(created.id);
    setLinkPromptOpen(false);
    updateNodesAndEdges(next, edges);
  };

  const handleNodeClick = (node: CanvasNodeItem, e: React.MouseEvent) => {
    e.stopPropagation();
    if (connectingFromId && connectingFromId !== node.id && !readOnly) {
      const src = nodes.find((n) => n.id === connectingFromId);
      if (src) {
        const sides = pickBestSides(src, node);
        const newEdge: CanvasEdgeItem = {
          id: makeId("edge"),
          fromNode: src.id,
          fromSide: sides.fromSide,
          toNode: node.id,
          toSide: sides.toSide,
          toEnd: "arrow",
          label: edgeLabelDraft.trim() || undefined,
        };
        const nextEdges = [...edges, newEdge];
        setConnectingFromId(null);
        setEdgeLabelDraft("");
        setSelectedEdgeId(newEdge.id);
        setSelectedNodeId(null);
        updateNodesAndEdges(nodes, nextEdges);
        return;
      }
    }
    setSelectedNodeId(node.id);
    setSelectedEdgeId(null);
  };

  const deleteSelected = () => {
    if (readOnly) return;
    if (selectedNodeId) {
      const nextNodes = nodes.filter((n) => n.id !== selectedNodeId);
      const nextEdges = edges.filter(
        (ed) => ed.fromNode !== selectedNodeId && ed.toNode !== selectedNodeId
      );
      setSelectedNodeId(null);
      updateNodesAndEdges(nextNodes, nextEdges);
    } else if (selectedEdgeId) {
      const nextEdges = edges.filter((ed) => ed.id !== selectedEdgeId);
      setSelectedEdgeId(null);
      updateNodesAndEdges(nodes, nextEdges);
    }
  };

  const setNodeColor = (colorCode: string) => {
    if (readOnly || !selectedNodeId) return;
    const next = nodes.map((n) => (n.id === selectedNodeId ? { ...n, color: colorCode } : n));
    updateNodesAndEdges(next, edges);
  };

  const fitView = () => {
    if (nodes.length === 0) {
      setPan({ x: 80, y: 60 });
      setZoom(1);
      return;
    }
    const minX = Math.min(...nodes.map((n) => n.x));
    const minY = Math.min(...nodes.map((n) => n.y));
    setPan({ x: Math.round(-minX + 60), y: Math.round(-minY + 60) });
    setZoom(1);
  };

  const handlePointerMove = (e: React.PointerEvent) => {
    const active = dragRef.current;
    if (!active) return;
    if (active.kind === "pan") {
      setPan({
        x: active.origX + (e.clientX - active.startX),
        y: active.origY + (e.clientY - active.startY),
      });
      return;
    }
    if (readOnly) return;
    const dx = Math.round((e.clientX - active.startX) / zoom);
    const dy = Math.round((e.clientY - active.startY) / zoom);
    if (active.kind === "node") {
      const next = nodes.map((n) =>
        n.id === active.nodeId ? { ...n, x: active.origX + dx, y: active.origY + dy } : n
      );
      setNodes(next);
      latestDataRef.current = { nodes: next, edges };
    } else if (active.kind === "resize") {
      const next = nodes.map((n) =>
        n.id === active.nodeId
          ? {
              ...n,
              width: Math.max(120, active.origW + dx),
              height: Math.max(70, active.origH + dy),
            }
          : n
      );
      setNodes(next);
      latestDataRef.current = { nodes: next, edges };
    }
  };

  const handlePointerUp = () => {
    const finished = dragRef.current;
    dragRef.current = null;
    if (finished && (finished.kind === "node" || finished.kind === "resize") && !readOnly) {
      schedulePersist(latestDataRef.current.nodes, latestDataRef.current.edges);
    }
  };

  const nodeMap = useMemo(() => {
    const m = new Map<string, CanvasNodeItem>();
    for (const n of nodes) m.set(n.id, n);
    return m;
  }, [nodes]);

  // Render groups first so cards float cleanly on top
  const orderedNodes = useMemo(
    () => [
      ...nodes.filter((n) => n.type === "group"),
      ...nodes.filter((n) => n.type !== "group"),
    ],
    [nodes]
  );

  return (
    <div
      style={{ display: "flex", flexDirection: "column", height: "100%", minHeight: 0 }}
      data-testid="canvas-board-view"
    >
      {/* Top Canvas Toolbar */}
      <div className="aim-note-toolbar" style={{ flexWrap: "wrap", gap: 8 }}>
        <div className="aim-breadcrumb" title={canvasPath}>
          🎨 {canvasPath} <span style={{ opacity: 0.6 }}>· JSON CANVAS 1.0</span>
        </div>

        <div className="aim-note-controls" style={{ flexWrap: "wrap", gap: 6 }}>
          <span className={`aim-save-badge ${saveStatus === "error" ? "conflict" : ""}`}>
            {readOnly
              ? "READ-ONLY"
              : saveStatus === "loading"
              ? "LOADING…"
              : saveStatus === "saving"
              ? "SAVING…"
              : saveStatus === "dirty"
              ? "MODIFIED…"
              : saveStatus === "error"
              ? "SAVE ERROR"
              : `SAVED · ${(etagRef.current || "").slice(0, 8)}`}
          </span>

          {!readOnly && (
            <>
              <MatrixButton
                label="+ TEXT"
                variant="primary"
                icon={<StickyNote size={12} />}
                onClick={addTextCard}
              />
              <MatrixButton
                label="+ NOTE"
                variant="outline"
                icon={<FileText size={12} />}
                onClick={() => setNotePickerOpen((o) => !o)}
              />
              <MatrixButton
                label="+ LINK"
                variant="outline"
                icon={<ExternalLink size={12} />}
                onClick={() => setLinkPromptOpen((o) => !o)}
              />
              <MatrixButton
                label="+ GROUP"
                variant="outline"
                icon={<FolderKanban size={12} />}
                onClick={addGroupZone}
              />
            </>
          )}

          <div className="aim-seg-group" role="group" aria-label="Canvas Zoom">
            <button
              type="button"
              className="aim-seg-btn"
              title="Zoom Out"
              onClick={() => setZoom((z) => Math.max(0.35, Number((z - 0.15).toFixed(2))))}
            >
              <Minus size={11} />
            </button>
            <button type="button" className="aim-seg-btn" onClick={() => setZoom(1)}>
              {Math.round(zoom * 100)}%
            </button>
            <button
              type="button"
              className="aim-seg-btn"
              title="Zoom In"
              onClick={() => setZoom((z) => Math.min(2.2, Number((z + 0.15).toFixed(2))))}
            >
              <Plus size={11} />
            </button>
            <button type="button" className="aim-seg-btn" title="Fit Canvas" onClick={fitView}>
              <Maximize2 size={11} />
            </button>
          </div>

          {!readOnly && (
            <button
              type="button"
              className="aim-icon-btn"
              title="Delete Canvas Board"
              aria-label="Delete Canvas Board"
              onClick={() => onDeleteCanvas(canvasPath, etagRef.current)}
            >
              <Trash2 size={13} />
            </button>
          )}
        </div>
      </div>

      {/* Contextual Selection / Edge-Wiring / Picker Bar */}
      {(selectedNodeId || selectedEdgeId || connectingFromId || notePickerOpen || linkPromptOpen) &&
        !readOnly && (
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              gap: 8,
              padding: "6px 14px",
              borderBottom: "1px solid var(--aim-border)",
              background: "var(--aim-surface)",
              fontSize: 12,
            }}
          >
            {notePickerOpen && (
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span>Embed Note:</span>
                <select
                  className="aim-input-field"
                  aria-label="Select Vault Note for Canvas"
                  defaultValue=""
                  onChange={(e) => {
                    if (e.target.value) addFileNode(e.target.value);
                  }}
                >
                  <option value="" disabled>
                    Choose a .md note…
                  </option>
                  {allNoteFiles.map((f) => (
                    <option key={f} value={f}>
                      {f}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {linkPromptOpen && (
              <form onSubmit={addLinkNode} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <input
                  type="url"
                  className="aim-input-field"
                  placeholder="https://example.com"
                  value={linkUrlInput}
                  onChange={(e) => setLinkUrlInput(e.target.value)}
                  style={{ width: 240 }}
                />
                <MatrixButton label="ADD URL" variant="primary" type="submit" onClick={() => {}} />
              </form>
            )}

            {selectedNodeId && (
              <>
                <span style={{ fontFamily: "var(--aim-font-mono)", opacity: 0.8 }}>
                  NODE: {selectedNodeId}
                </span>
                <div style={{ display: "flex", gap: 4, alignItems: "center" }}>
                  {Object.entries(CANVAS_COLOR_MAP).map(([code, hex]) => (
                    <button
                      key={code}
                      type="button"
                      title={`Canvas Color ${code}`}
                      onClick={() => setNodeColor(code)}
                      style={{
                        width: 16,
                        height: 16,
                        borderRadius: "50%",
                        background: hex,
                        border: "1px solid rgba(255,255,255,0.4)",
                        cursor: "pointer",
                      }}
                    />
                  ))}
                </div>
                <input
                  type="text"
                  className="aim-input-field"
                  placeholder="Optional arrow label…"
                  value={edgeLabelDraft}
                  onChange={(e) => setEdgeLabelDraft(e.target.value)}
                  style={{ width: 150 }}
                />
                <MatrixButton
                  label={connectingFromId === selectedNodeId ? "CLICK TARGET NODE…" : "CONNECT →"}
                  variant={connectingFromId === selectedNodeId ? "amber" : "outline"}
                  icon={<Link2 size={12} />}
                  onClick={() =>
                    setConnectingFromId((cur) => (cur === selectedNodeId ? null : selectedNodeId))
                  }
                />
                <MatrixButton
                  label="DELETE NODE"
                  variant="amber"
                  icon={<Trash2 size={12} />}
                  onClick={deleteSelected}
                />
              </>
            )}

            {selectedEdgeId && (
              <>
                <span style={{ fontFamily: "var(--aim-font-mono)" }}>EDGE: {selectedEdgeId}</span>
                <MatrixButton
                  label="DELETE EDGE"
                  variant="amber"
                  icon={<Trash2 size={12} />}
                  onClick={deleteSelected}
                />
              </>
            )}
          </div>
        )}

      {errorMsg && (
        <div className="aim-action-error-banner">
          <span>{errorMsg}</span>
          <MatrixButton label="DISMISS" variant="ghost" onClick={() => setErrorMsg(null)} />
        </div>
      )}

      {/* Infinite Pan & Zoom Viewport */}
      <div
        onPointerDown={(e) => {
          if (e.button !== 0) return;
          setSelectedNodeId(null);
          setSelectedEdgeId(null);
          if (connectingFromId) setConnectingFromId(null);
          dragRef.current = {
            kind: "pan",
            startX: e.clientX,
            startY: e.clientY,
            origX: pan.x,
            origY: pan.y,
          };
        }}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onWheel={(e) => {
          if (e.ctrlKey || e.metaKey) {
            e.preventDefault();
            const delta = e.deltaY < 0 ? 0.1 : -0.1;
            setZoom((z) => Math.min(2.2, Math.max(0.35, Number((z + delta).toFixed(2)))));
          }
        }}
        style={{
          position: "relative",
          flex: 1,
          overflow: "hidden",
          cursor: connectingFromId ? "crosshair" : "grab",
          backgroundImage:
            "radial-gradient(circle, var(--aim-border) 1px, transparent 1px)",
          backgroundSize: `${Math.max(12, Math.round(24 * zoom))}px ${Math.max(
            12,
            Math.round(24 * zoom)
          )}px`,
          backgroundPosition: `${pan.x}px ${pan.y}px`,
        }}
        data-testid="canvas-viewport"
      >
        {nodes.length === 0 && saveStatus !== "loading" && (
          <div
            style={{
              position: "absolute",
              inset: 0,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              pointerEvents: "none",
              opacity: 0.7,
              fontSize: 13,
            }}
          >
            Empty JSON Canvas 1.0 board — click + TEXT, + NOTE, + LINK, or + GROUP above to build.
          </div>
        )}

        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
            transformOrigin: "0 0",
            width: 4000,
            height: 4000,
          }}
        >
          {/* SVG Directed Bezier Edges Layer */}
          <svg
            width={4000}
            height={4000}
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              overflow: "visible",
              pointerEvents: "none",
            }}
          >
            <defs>
              <marker
                id="aim-canvas-arrow"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="7"
                markerHeight="7"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--aim-accent)" />
              </marker>
            </defs>
            {edges.map((ed) => {
              const src = nodeMap.get(ed.fromNode);
              const dst = nodeMap.get(ed.toNode);
              if (!src || !dst) return null;
              const autoSides = pickBestSides(src, dst);
              const s1 = ed.fromSide || autoSides.fromSide;
              const s2 = ed.toSide || autoSides.toSide;
              const p1 = getAnchorPoint(src, s1);
              const p2 = getAnchorPoint(dst, s2);
              const dPath = buildBezierPath(p1, s1, p2, s2);
              const isSel = selectedEdgeId === ed.id;
              const stroke = isSel ? "var(--aim-amber, #f59e0b)" : resolveCanvasColor(ed.color || "4");
              const midX = (p1.x + p2.x) / 2;
              const midY = (p1.y + p2.y) / 2;

              return (
                <g key={ed.id} style={{ pointerEvents: "auto", cursor: "pointer" }}>
                  <path
                    d={dPath}
                    fill="none"
                    stroke="transparent"
                    strokeWidth={14}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      setSelectedEdgeId(ed.id);
                      setSelectedNodeId(null);
                    }}
                  />
                  <path
                    d={dPath}
                    fill="none"
                    stroke={stroke}
                    strokeWidth={isSel ? 3 : 2}
                    markerEnd={ed.toEnd === "none" ? undefined : "url(#aim-canvas-arrow)"}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      setSelectedEdgeId(ed.id);
                      setSelectedNodeId(null);
                    }}
                  />
                  {ed.label && (
                    <g
                      transform={`translate(${midX}, ${midY})`}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        setSelectedEdgeId(ed.id);
                        setSelectedNodeId(null);
                      }}
                    >
                      <rect
                        x={-Math.max(28, ed.label.length * 3.8)}
                        y={-11}
                        width={Math.max(56, ed.label.length * 7.6)}
                        height={20}
                        rx={4}
                        fill="var(--aim-console)"
                        stroke={stroke}
                      />
                      <text
                        x={0}
                        y={3}
                        textAnchor="middle"
                        fill="var(--aim-text)"
                        fontSize={11}
                        fontFamily="var(--aim-font-mono)"
                      >
                        {ed.label}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}
          </svg>

          {/* Interactive Nodes Layer */}
          {orderedNodes.map((node) => {
            const isSelected = selectedNodeId === node.id;
            const accent = resolveCanvasColor(node.color);
            const isGroup = node.type === "group";
            const filePreview = node.file ? board?.file_previews?.[node.file] : undefined;

            return (
              <div
                key={node.id}
                data-testid={`canvas-node-${node.id}`}
                onClick={(e) => handleNodeClick(node, e)}
                onPointerDown={(e) => e.stopPropagation()}
                style={{
                  position: "absolute",
                  left: node.x,
                  top: node.y,
                  width: node.width,
                  height: node.height,
                  borderRadius: 10,
                  border: `${isSelected ? 2 : 1}px ${isGroup ? "dashed" : "solid"} ${
                    isSelected ? "var(--aim-accent)" : accent
                  }`,
                  background: isGroup
                    ? "rgba(16, 185, 129, 0.05)"
                    : "var(--aim-surface)",
                  boxShadow: isGroup ? "none" : "0 8px 24px rgba(0,0,0,0.28)",
                  display: "flex",
                  flexDirection: "column",
                  overflow: "hidden",
                }}
              >
                {/* Drag Header Bar */}
                <div
                  onPointerDown={(e) => {
                    e.stopPropagation();
                    if (connectingFromId && connectingFromId !== node.id) {
                      return;
                    }
                    setSelectedNodeId(node.id);
                    setSelectedEdgeId(null);
                    if (readOnly) return;
                    dragRef.current = {
                      kind: "node",
                      nodeId: node.id,
                      startX: e.clientX,
                      startY: e.clientY,
                      origX: node.x,
                      origY: node.y,
                    };
                  }}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: "5px 9px",
                    fontSize: 11,
                    fontFamily: "var(--aim-font-mono)",
                    background: isGroup ? "rgba(0,0,0,0.18)" : "var(--aim-console)",
                    borderBottom: `1px solid ${accent}`,
                    cursor: readOnly ? "default" : "move",
                    userSelect: "none",
                  }}
                >
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {node.type === "group" && (node.label || "GROUP")}
                    {node.type === "text" && "TEXT CARD"}
                    {node.type === "file" && `📄 ${node.file}`}
                    {node.type === "link" && "🔗 EXTERNAL LINK"}
                  </span>
                  {node.type === "file" && node.file && (
                    <button
                      type="button"
                      className="aim-preview-wikilink"
                      style={{ fontSize: 10, padding: "1px 5px" }}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        if (node.file) onOpenNote(node.file);
                      }}
                    >
                      OPEN
                    </button>
                  )}
                </div>

                {/* Node Body */}
                <div style={{ flex: 1, padding: 8, overflow: "auto", minHeight: 0 }}>
                  {node.type === "text" && (
                    <textarea
                      aria-label={`Canvas text card ${node.id}`}
                      value={node.text || ""}
                      readOnly={readOnly}
                      onChange={(e) => {
                        const val = e.target.value;
                        const next = nodes.map((n) => (n.id === node.id ? { ...n, text: val } : n));
                        updateNodesAndEdges(next, edges);
                      }}
                      style={{
                        width: "100%",
                        height: "100%",
                        resize: "none",
                        border: "none",
                        outline: "none",
                        background: "transparent",
                        color: "var(--aim-text)",
                        fontFamily: "var(--aim-font-sans)",
                        fontSize: 12.5,
                        lineHeight: 1.45,
                      }}
                    />
                  )}

                  {node.type === "group" && !readOnly && (
                    <input
                      type="text"
                      aria-label={`Group label ${node.id}`}
                      className="aim-input-field"
                      value={node.label || ""}
                      placeholder="Group label…"
                      onChange={(e) => {
                        const val = e.target.value;
                        const next = nodes.map((n) => (n.id === node.id ? { ...n, label: val } : n));
                        updateNodesAndEdges(next, edges);
                      }}
                      style={{ background: "rgba(0,0,0,0.25)", fontSize: 12 }}
                    />
                  )}

                  {node.type === "file" && (
                    <div style={{ fontSize: 12, lineHeight: 1.45 }}>
                      <div style={{ fontWeight: 600, marginBottom: 4 }}>
                        {filePreview?.title || node.file}
                      </div>
                      <div
                        style={{
                          whiteSpace: "pre-wrap",
                          opacity: 0.82,
                          fontSize: 11.5,
                          fontFamily: "var(--aim-font-mono)",
                        }}
                      >
                        {filePreview?.excerpt || "Click OPEN to view full Markdown note."}
                      </div>
                    </div>
                  )}

                  {node.type === "link" && node.url && (
                    <div style={{ fontSize: 12, wordBreak: "break-all" }}>
                      <a
                        href={node.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{ color: "var(--aim-accent)" }}
                      >
                        {node.url}
                      </a>
                    </div>
                  )}
                </div>

                {/* Bottom-Right Resize Handle */}
                {!readOnly && (
                  <div
                    title="Drag to resize"
                    onPointerDown={(e) => {
                      e.stopPropagation();
                      setSelectedNodeId(node.id);
                      dragRef.current = {
                        kind: "resize",
                        nodeId: node.id,
                        startX: e.clientX,
                        startY: e.clientY,
                        origW: node.width,
                        origH: node.height,
                      };
                    }}
                    style={{
                      position: "absolute",
                      right: 0,
                      bottom: 0,
                      width: 14,
                      height: 14,
                      cursor: "nwse-resize",
                      background:
                        "linear-gradient(135deg, transparent 50%, var(--aim-border) 50%)",
                    }}
                  />
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
