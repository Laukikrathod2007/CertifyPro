import { useEffect, useRef } from "react";

/**
 * The CertifyPro logo drawn in characters, as on the landing page: the four faces of the mark are lit like
 * a cube, a warm band sweeps across, and the pointer acts as a light. One still frame under reduced motion.
 */
export function AsciiMark({ className }: { className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const cv = ref.current;
    const ctx = cv?.getContext("2d");
    if (!cv || !ctx) return;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
        const img = new Image();
    img.src = "/assets/logo-light-512.png";
    type Cell = { x: number; y: number; base: number; order: number; g: string };
    let cells: Cell[] = [];
    let cols = 0, rows = 0, cw = 0, ch = 0, fontPx = 9, dpr = 1, t0 = 0, raf = 0, last = 0;
    let px = -999, py = -999, alive = true;
    const font = () => `500 ${fontPx}px "JetBrains Mono", ui-monospace, monospace`;

    const layout = () => {
      const w = cv.clientWidth || 420;
      dpr = Math.min(2, window.devicePixelRatio || 1);
      fontPx = w < 360 ? 6.4 : 8.4;
      ctx.font = font();
      cw = ctx.measureText("M").width;
      ch = fontPx * 1.2;
      cols = Math.floor(w / cw);
      const mc = Math.round(cols * 0.9);
      const mr = Math.round(mc * (img.height / img.width) * (cw / ch));
      rows = mr + 2;
      cv.width = Math.round(w * dpr);
      cv.height = Math.round(rows * ch * dpr);
      cv.style.height = `${rows * ch}px`;
      const off = document.createElement("canvas");
      off.width = mc; off.height = mr;
      const o = off.getContext("2d")!;
      o.drawImage(img, 0, 0, mc, mr);
      const a = o.getImageData(0, 0, mc, mr).data;
      const cov = (x: number, y: number) => a[(y * mc + x) * 4 + 3] / 255;
      const comp = new Int16Array(mc * mr).fill(-1);
      const faces: { n: number; cx: number; cy: number }[] = [];
      for (let y = 0; y < mr; y++) for (let x = 0; x < mc; x++) {
        if (cov(x, y) < 0.5 || comp[y * mc + x] !== -1) continue;
        const id = faces.length, stack: [number, number][] = [[x, y]];
        let n = 0, sx = 0, sy = 0;
        comp[y * mc + x] = id;
        while (stack.length) {
          const [cx, cy] = stack.pop()!;
          n++; sx += cx; sy += cy;
          for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            const nx = cx + dx, ny = cy + dy;
            if (nx < 0 || ny < 0 || nx >= mc || ny >= mr) continue;
            const k = ny * mc + nx;
            if (comp[k] !== -1 || cov(nx, ny) < 0.5) continue;
            comp[k] = id; stack.push([nx, ny]);
          }
        }
        faces.push({ n, cx: sx / n, cy: sy / n });
      }
      const big = faces.filter((f) => f.n > 6);
      const level = new Map<object, number>();
      const role = new Map<object, string>();
      if (big.length) {
        const top = big.reduce((m, f) => (f.cy < m.cy ? f : m), big[0]);
        const rest = big.filter((f) => f !== top);
        const left = rest.length ? rest.reduce((m, f) => (f.cx < m.cx ? f : m), rest[0]) : null;
        level.set(top, 0.98); role.set(top, "top");
        if (left) { level.set(left, 0.6); role.set(left, "left"); }
        rest.filter((f) => f !== left).sort((p, q) => p.cy - q.cy).forEach((f, i) => { level.set(f, i === 0 ? 0.78 : 0.46); role.set(f, "right"); });
      }
      const ox = Math.floor((cols - mc) / 2);
      cells = [];
      for (let y = 0; y < mr; y++) for (let x = 0; x < mc; x++) {
        const c = cov(x, y);
        if (c < 0.2) continue;
        const id = comp[y * mc + x];
        const f = id >= 0 ? faces[id] : null;
        let base = f && level.has(f) ? level.get(f)! : 0.3 * c;
        if (f) base += (0.5 - x / mc) * 0.12 + (0.5 - y / mr) * 0.08;
        const r = f ? role.get(f) : undefined;
        const g = r === "top" ? ((x + y) % 2 ? "\\" : "/") : r === "left" ? "|" : r === "right" ? "/" : "·";
        cells.push({ x: ox + x, y: 1 + y, base, order: (x + y * 1.7) / (mc + mr * 1.7), g });
      }
    };

    const draw = (t: number) => {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cv.width, cv.height);
      ctx.font = font();
      ctx.textBaseline = "top";
      const reveal = reduce ? 2 : Math.min(2, (t - t0) / 1400);
      const span = cols + rows * 1.7;
      const sweep = reduce ? -99 : ((t / 34) % (span + 60)) - 30;
      const buckets: [string, Cell][][] = [[], [], [], [], [], []];
      const hot: [string, Cell][] = [];
      for (const c of cells) {
        if (c.order > reveal) continue;
        let b = c.base;
        if (!reduce) b *= 0.9 + 0.1 * Math.sin(t / 1100 + c.x * 0.21 + c.y * 0.37);
        const d = Math.hypot((c.x - px) * 0.55, c.y - py);
        if (d < 12) b += (1 - d / 12) * 0.35;
        b = Math.max(0.06, Math.min(1, b));
        const g = b < 0.16 ? "." : d < 5 ? "+" : c.g;
        if (Math.abs(c.x + c.y * 1.7 - sweep) < 2.2) { hot.push([g, c]); continue; }
        buckets[Math.min(5, Math.floor(b * 6))].push([g, c]);
      }
      buckets.forEach((list, i) => {
        if (!list.length) return;
        ctx.fillStyle = `rgba(241,236,228,${(0.16 + i * 0.165).toFixed(2)})`;
        for (const [g, c] of list) ctx.fillText(g, c.x * cw, c.y * ch);
      });
      ctx.fillStyle = "#ffc86b";
      for (const [g, c] of hot) ctx.fillText(g, c.x * cw, c.y * ch);
    };

    const loop = (t: number) => {
      raf = 0;
      if (!alive || document.hidden) return;
      if (t - last > 33) { draw(t); last = t; }
      raf = requestAnimationFrame(loop);
    };
    const onMove = (e: PointerEvent) => { const r = cv.getBoundingClientRect(); px = (e.clientX - r.left) / cw; py = (e.clientY - r.top) / ch; };
    const onLeave = () => { px = py = -999; };
    const onVis = () => { if (!raf && !reduce) raf = requestAnimationFrame(loop); };
    let ro: ResizeObserver | null = null;

    img.onload = () => {
      (document.fonts?.ready ?? Promise.resolve()).then(() => {
        if (!alive) return;
        layout();
        t0 = performance.now();
        draw(t0);
        if (reduce) return;
        raf = requestAnimationFrame(loop);
        ro = new ResizeObserver(() => { layout(); draw(performance.now()); });
        ro.observe(cv);
        cv.addEventListener("pointermove", onMove);
        cv.addEventListener("pointerleave", onLeave);
        document.addEventListener("visibilitychange", onVis);
      });
    };
    return () => {
      alive = false;
      if (raf) cancelAnimationFrame(raf);
      ro?.disconnect();
      cv.removeEventListener("pointermove", onMove);
      cv.removeEventListener("pointerleave", onLeave);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, []);

  return <canvas ref={ref} className={className} aria-hidden="true" />;
}
