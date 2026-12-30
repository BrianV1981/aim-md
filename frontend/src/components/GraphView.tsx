import React, { useEffect, useMemo, useRef, useState } from "react";
import { GraphResponse } from "../api/client";

interface SimNode {
  id: string;
  label: string;
  path: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  degree: number;
}

const MAX_PAIR_BUDGET = 120_000;
const MAX_NEIGHBOR_WINDOW = 64;

export const GraphView: React.FC<{
  graph: GraphResponse | null;
  activeNotePath: string | null;
  localMode: boolean;
  themeKey?: string;
  onToggleMode: (local: boolean) => void;
  onSelectNode: (path: string) => void;
}> = ({ graph, activeNotePath, localMode, themeKey, onToggleMode, onSelectNode }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);

  const layout = useMemo(() => {
    const rawNodes = graph?.nodes ?? [];
    const rawEdges = graph?.edges ?? [];
    const width = 320;
    const height = 300;
    const cx = width / 2;
    const cy = height / 2;

    const degreeMap = new Map<string, number>();
    for (const e of rawEdges) {
      degreeMap.set(e.source, (degreeMap.get(e.source) ?? 0) + 1);
      degreeMap.set(e.target, (degreeMap.get(e.target) ?? 0) + 1);
    }

    const nodes: SimNode[] = rawNodes.map((n, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(1, rawNodes.length);
      const radius = n.id === activeNotePath ? 0 : Math.min(width, height) * 0.34;
      return {
        id: n.id,
        label: n.label,
        path: n.path,
        x: cx + Math.cos(angle) * radius,
        y: cy + Math.sin(angle) * radius,
        vx: 0,
        vy: 0,
        degree: degreeMap.get(n.id) ?? 0,
      };
    });

    const byId = new Map(nodes.map((n) => [n.id, n]));
    const useWindowedRepulsion = nodes.length > 250;
    const pairsPerIter = useWindowedRepulsion
      ? Math.max(1, nodes.length * MAX_NEIGHBOR_WINDOW)
      : Math.max(1, (nodes.length * (nodes.length - 1)) / 2);
    const iterations = Math.max(12, Math.min(72, Math.floor(MAX_PAIR_BUDGET / pairsPerIter)));

    for (let iter = 0; iter < iterations; iter++) {
      for (let i = 0; i < nodes.length; i++) {
        const jLimit = useWindowedRepulsion
          ? Math.min(nodes.length, i + 1 + MAX_NEIGHBOR_WINDOW)
          : nodes.length;
        for (let j = i + 1; j < jLimit; j++) {
          const a = nodes[i];
          const b = nodes[j];
          let dx = b.x - a.x;
          let dy = b.y - a.y;
          const distSq = Math.max(64, dx * dx + dy * dy);
          const force = 2200 / distSq;
          const dist = Math.sqrt(distSq);
          dx /= dist;
          dy /= dist;
          a.vx -= dx * force;
          a.vy -= dy * force;
          b.vx += dx * force;
          b.vy += dy * force;
        }
      }

      for (const edge of rawEdges) {
        const src = byId.get(edge.source);
        const dst = byId.get(edge.target);
        if (!src || !dst) continue;
        const dx = dst.x - src.x;
        const dy = dst.y - src.y;
        const dist = Math.max(1, Math.hypot(dx, dy));
        const targetLen = 104;
        const pull = (dist - targetLen) * 0.035;
        const ux = (dx / dist) * pull;
        const uy = (dy / dist) * pull;
        src.vx += ux;
        src.vy += uy;
        dst.vx -= ux;
        dst.vy -= uy;
      }

      for (const n of nodes) {
        if (n.id === activeNotePath && localMode) {
          n.x = cx;
          n.y = cy;
          n.vx = 0;
          n.vy = 0;
          continue;
        }
        n.vx += (cx - n.x) * 0.012;
        n.vy += (cy - n.y) * 0.012;
        n.x = Math.max(26, Math.min(width - 26, n.x + n.vx * 0.5));
        n.y = Math.max(24, Math.min(height - 24, n.y + n.vy * 0.5));
        n.vx *= 0.72;
        n.vy *= 0.72;
      }
    }

    return { nodes, edges: rawEdges, width, height };
  }, [graph, activeNotePath, localMode]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const styles = getComputedStyle(document.documentElement);
    const accent = styles.getPropertyValue("--aim-accent").trim() || "#00FFA3";
    const secondary = styles.getPropertyValue("--aim-accent-secondary").trim() || "#00B8FF";
    const textCol = styles.getPropertyValue("--aim-text").trim() || "#F3F4F6";
    const mutedCol = styles.getPropertyValue("--aim-text-muted").trim() || "#6B7280";

    const dpr = window.devicePixelRatio || 1;
    canvas.width = layout.width * dpr;
    canvas.height = layout.height * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, layout.width, layout.height);

    ctx.save();
    const cx = layout.width / 2;
    const cy = layout.height / 2;
    ctx.translate(cx, cy);
    ctx.scale(zoom, zoom);
    ctx.translate(-cx, -cy);

    const nodeMap = new Map(layout.nodes.map((n) => [n.id, n]));

    for (const e of layout.edges) {
      const a = nodeMap.get(e.source);
      const b = nodeMap.get(e.target);
      if (!a || !b) continue;
      const highlighted =
        hoveredId === a.id || hoveredId === b.id || activeNotePath === a.id || activeNotePath === b.id;
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.strokeStyle = highlighted ? accent : mutedCol;
      ctx.globalAlpha = highlighted ? 0.65 : 0.25;
      ctx.lineWidth = highlighted ? 1.5 : 1;
      ctx.stroke();
    }

    ctx.globalAlpha = 1;
    for (const n of layout.nodes) {
      const isActive = n.id === activeNotePath;
      const isHovered = n.id === hoveredId;
      const radius = isActive ? 7 : Math.min(8, 4 + n.degree * 0.6);

      ctx.beginPath();
      ctx.arc(n.x, n.y, radius, 0, Math.PI * 2);
      ctx.fillStyle = isActive ? accent : isHovered ? secondary : textCol;
      ctx.fill();

      if (isActive || isHovered) {
        ctx.beginPath();
        ctx.arc(n.x, n.y, radius + 4, 0, Math.PI * 2);
        ctx.strokeStyle = isActive ? accent : secondary;
        ctx.globalAlpha = 0.45;
        ctx.lineWidth = 1.5;
        ctx.stroke();
        ctx.globalAlpha = 1;
      }

      ctx.font = `${isActive ? "600" : "500"} 10px 'Inter', sans-serif`;
      ctx.fillStyle = isActive ? accent : textCol;
      ctx.textAlign = "center";
      const shortLabel = n.label.length > 20 ? `${n.label.slice(0, 18)}…` : n.label;
      ctx.fillText(shortLabel, n.x, n.y + radius + 12);
    }

    ctx.restore();
  }, [layout, activeNotePath, hoveredId, zoom, themeKey]);

  const hitTestNode = (evt: React.MouseEvent<HTMLCanvasElement>): SimNode | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const scaleX = layout.width / rect.width;
    const scaleY = layout.height / rect.height;
    const rawX = (evt.clientX - rect.left) * scaleX;
    const rawY = (evt.clientY - rect.top) * scaleY;
    const cx = layout.width / 2;
    const cy = layout.height / 2;
    const x = (rawX - cx) / zoom + cx;
    const y = (rawY - cy) / zoom + cy;

    for (const n of layout.nodes) {
      if (Math.hypot(n.x - x, n.y - y) <= 12) {
        return n;
      }
    }
    return null;
  };

  return (
    <div className="aim-graph-panel">
      <div className="aim-graph-toolbar">
        <div className="aim-seg-group">
          <button
            type="button"
            className={`aim-seg-btn ${localMode ? "active" : ""}`}
            onClick={() => onToggleMode(true)}
          >
            Local
          </button>
          <button
            type="button"
            className={`aim-seg-btn ${!localMode ? "active" : ""}`}
            onClick={() => onToggleMode(false)}
          >
            Global
          </button>
        </div>
        <div className="aim-graph-zoom">
          <button type="button" className="aim-icon-btn" onClick={() => setZoom((z) => Math.max(0.6, z - 0.2))}>
            −
          </button>
          <span>{Math.round(zoom * 100)}%</span>
          <button type="button" className="aim-icon-btn" onClick={() => setZoom((z) => Math.min(2.2, z + 0.2))}>
            +
          </button>
        </div>
      </div>

      <canvas
        ref={canvasRef}
        className="aim-graph-canvas"
        data-testid="graph-canvas"
        style={{ width: "100%", height: "300px" }}
        onMouseMove={(e) => setHoveredId(hitTestNode(e)?.id ?? null)}
        onMouseLeave={() => setHoveredId(null)}
        onClick={(e) => {
          const hit = hitTestNode(e);
          if (hit) onSelectNode(hit.path);
        }}
      />

      <div className="aim-graph-stats">
        <span>{layout.nodes.length} notes</span>
        <span>·</span>
        <span>{layout.edges.length} links</span>
      </div>
    </div>
  );
};
