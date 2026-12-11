import { useCallback, useEffect, useRef, useState, type PointerEvent as RPointerEvent } from "react";
import { getBlob } from "../lib/api";
import type { Layout } from "../lib/types";

/** The organization's active template as an object URL, with its pixel size. */
export function useTemplateImage() {
  const [url, setUrl] = useState<string | null>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "missing" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const current = useRef<string | null>(null);

  const reload = useCallback(async () => {
    setState((s) => (s === "ready" ? s : "loading"));
    try {
      const blob = await getBlob(`/template-preview?v=${Date.now()}`);
      const next = URL.createObjectURL(blob);
      const img = new Image();
      img.onload = () => setSize({ w: img.naturalWidth, h: img.naturalHeight });
      img.src = next;
      if (current.current) URL.revokeObjectURL(current.current);
      current.current = next;
      setUrl(next);
      setState("ready");
    } catch (e) {
      const status = (e as { status?: number }).status;
      if (status === 404) {
        setUrl(null);
        setState("missing");
      } else {
        setError(e instanceof Error ? e.message : String(e));
        setState("error");
      }
    }
  }, []);

  useEffect(() => {
    void reload();
    return () => {
      if (current.current) URL.revokeObjectURL(current.current);
    };
  }, [reload]);

  return { url, size, state, error, reload };
}

// ReportLab's core fonts, shown with their closest screen faces.
export const FONT_FAMILIES = ["Helvetica", "Helvetica-Bold", "Times-Roman", "Times-Bold", "Courier", "Courier-Bold"] as const;
export function cssFont(family: string): { fontFamily: string; fontWeight: number } {
  const bold = /bold/i.test(family);
  const base = family.startsWith("Times")
    ? '"Times New Roman", Times, serif'
    : family.startsWith("Courier")
      ? '"Courier New", Courier, monospace'
      : "Helvetica, Arial, sans-serif";
  return { fontFamily: base, fontWeight: bold ? 700 : 400 };
}

export type NodeId = "name" | string;

export interface NodeView {
  id: NodeId;
  text: string;
  x: number;
  y: number;
  size: number;
  family: string;
  color: string;
  maxWidth: number;
}

export function nodesFromLayout(layout: Layout, name: string, values: Record<string, string> = {}): NodeView[] {
  const nodes: NodeView[] = [
    {
      id: "name",
      text: name,
      x: layout.name_x,
      y: layout.name_y,
      size: layout.font_size,
      family: layout.font_family,
      color: layout.color,
      maxWidth: layout.max_width,
    },
  ];
  for (const f of layout.extra_fields ?? []) {
    if (!f.visible) continue;
    const text = (values[f.id] ?? f.default_value ?? "").trim();
    if (!text) continue;
    nodes.push({ id: f.id, text, x: f.x, y: f.y, size: f.font_size, family: f.font_family, color: f.color, maxWidth: f.max_width });
  }
  return nodes;
}

/**
 * A certificate drawn the way app/certificate_generator.py draws it: x is the centre and y the
 * baseline, both as ratios of the template, and the font size is a ratio of its width. The
 * frame is a CSS container, so `cqw` turns those ratios straight into lengths.
 */
export function CertificateCanvas({
  imageUrl,
  aspect,
  nodes,
  editable,
  selected,
  onSelect,
  onMove,
  showQr = true,
  label,
}: {
  imageUrl: string | null;
  aspect: number;
  nodes: NodeView[];
  editable?: boolean;
  selected?: NodeId | null;
  onSelect?: (id: NodeId) => void;
  onMove?: (id: NodeId, x: number, y: number) => void;
  showQr?: boolean;
  label: string;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const drag = useRef<{ id: NodeId; dx: number; dy: number } | null>(null);
  const [dragging, setDragging] = useState<NodeId | null>(null);

  const toRatio = (clientX: number, clientY: number) => {
    const r = frame.current!.getBoundingClientRect();
    return { x: (clientX - r.left) / r.width, y: (clientY - r.top) / r.height };
  };

  const onDown = (e: RPointerEvent<HTMLDivElement>, n: NodeView) => {
    if (!editable) return;
    e.preventDefault();
    onSelect?.(n.id);
    const p = toRatio(e.clientX, e.clientY);
    drag.current = { id: n.id, dx: p.x - n.x, dy: p.y - n.y };
    setDragging(n.id);
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onMoveEvt = (e: RPointerEvent<HTMLDivElement>) => {
    if (!drag.current) return;
    const p = toRatio(e.clientX, e.clientY);
    const clamp = (v: number) => Math.min(0.98, Math.max(0.02, v));
    onMove?.(drag.current.id, Math.round(clamp(p.x - drag.current.dx) * 1000) / 1000, Math.round(clamp(p.y - drag.current.dy) * 1000) / 1000);
  };
  const onUp = () => {
    drag.current = null;
    setDragging(null);
  };

  return (
    <div ref={frame} className="cert-frame" data-ui style={{ aspectRatio: String(aspect) }} role="img" aria-label={label}>
      {imageUrl ? <img src={imageUrl} alt="" draggable={false} /> : null}
      {nodes.map((n) => {
        const font = cssFont(n.family);
        return (
          <div
            key={n.id}
            className={`cert-node${dragging === n.id ? " dragging" : ""}`}
            data-selected={selected === n.id ? "true" : undefined}
            style={{
              left: `${n.x * 100}%`,
              top: `${n.y * 100}%`,
              fontSize: `${n.size * 100}cqw`,
              color: n.color,
              maxWidth: `${n.maxWidth * 100}cqw`,
              overflow: "hidden",
              textOverflow: "clip",
              ...font,
            }}
            onPointerDown={(e) => onDown(e, n)}
            onPointerMove={onMoveEvt}
            onPointerUp={onUp}
            onPointerCancel={onUp}
            tabIndex={editable ? 0 : undefined}
            role={editable ? "button" : undefined}
            aria-label={editable ? `${n.id === "name" ? "Recipient name" : n.id}: drag to move, or use the arrow keys` : undefined}
            onKeyDown={(e) => {
              if (!editable || !onMove) return;
              const step = e.shiftKey ? 0.01 : 0.002;
              const d: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
              const m = d[e.key];
              if (!m) return;
              e.preventDefault();
              onSelect?.(n.id);
              onMove(n.id, Math.round((n.x + m[0]) * 1000) / 1000, Math.round((n.y + m[1]) * 1000) / 1000);
            }}
          >
            {n.text}
          </div>
        );
      })}
      {showQr ? (
        // Same box as _draw_qr_on_canvas: 11% of the short side, 4% margin, 12pt above the bottom margin.
        <div
          className="cert-qr"
          aria-hidden="true"
          style={(() => {
            const shortOverW = Math.min(1, 1 / aspect);
            const shortOverH = Math.min(aspect, 1);
            return {
              width: `${11 * shortOverW}%`,
              right: `${4 * shortOverW}%`,
              bottom: `${4 * shortOverH + 0.9}%`,
            };
          })()}
        >
          <QrGlyph />
        </div>
      ) : null}
    </div>
  );
}

/** Stand-in for the verification QR that the PDF renderer adds (bottom right, 11% of the short side). */
function QrGlyph() {
  const cells: [number, number][] = [];
  // a fixed scatter so the glyph reads as a code without pretending to encode anything
  const seed = [5, 11, 2, 17, 8, 13, 3, 19, 7, 1, 15, 9];
  for (let y = 0; y < 21; y++)
    for (let x = 0; x < 21; x++) {
      const finder = (x < 8 && y < 8) || (x > 12 && y < 8) || (x < 8 && y > 12);
      if (finder) continue;
      if ((x * seed[y % 12] + y * 7) % 5 < 2) cells.push([x, y]);
    }
  const finder = (ox: number, oy: number) => (
    <g key={`${ox}-${oy}`}>
      <rect x={ox} y={oy} width="7" height="7" fill="currentColor" />
      <rect x={ox + 1} y={oy + 1} width="5" height="5" fill="#fff" />
      <rect x={ox + 2} y={oy + 2} width="3" height="3" fill="currentColor" />
    </g>
  );
  return (
    <svg viewBox="0 0 21 21" shapeRendering="crispEdges">
      {finder(0, 0)}
      {finder(14, 0)}
      {finder(0, 14)}
      {cells.map(([x, y]) => (
        <rect key={`${x}.${y}`} x={x} y={y} width="1" height="1" fill="currentColor" />
      ))}
    </svg>
  );
}
