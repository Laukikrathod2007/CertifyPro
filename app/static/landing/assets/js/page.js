/* CertifyPro landing v4: the ASCII mark, the working panels and the motion. The page reads fine without it. */
(() => {
    const LINKEDIN = "https://www.linkedin.com/in/laukik-rathod-182337311/";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  /* ---------- nav border after scrolling ---------- */
  const nav = $("#nav");
  const onScroll = () => nav.classList.toggle("scrolled", scrollY > 8);
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* ---------- the logo, drawn in characters on a canvas ---------- */
  // Logo.png is sampled into a character grid. Its four faces are found by flood fill and lit like a cube:
  // the top face brightest, the left face in mid-tone, the right bars darker, so the mark reads in 3D.
  // A lit band sweeps across (a certificate being issued), the faces breathe slightly, the pointer acts
  // as a light, and a faint field of dots sits behind it. Drawn once, without motion, under reduced motion.
  const cv = $("#mark");
  if (cv && cv.getContext) {
        const ctx = cv.getContext("2d");
    const img = new Image();
    img.src = "/landing/assets/img/logo-light-512.png";
    let cells = [], dots = [], cols = 0, rows = 0, cw = 0, ch = 0, fontPx = 10, dpr = 1, t0 = 0;
    let px = -999, py = -999, visible = true, raf = 0, last = 0;

    // Desktop: size the art so art + caption is exactly as tall as the text column beside it.
    const fitToText = () => {
      const wrap = cv.closest(".ascii-wrap"), text = document.querySelector(".hero-grid > div:first-child");
      if (!wrap || !text) return;
      wrap.style.width = ""; wrap.style.maxWidth = "";
      if (innerWidth <= 1040) return;
      wrap.style.maxWidth = "none";
      const colW = wrap.clientWidth;
      const cap = wrap.querySelector(".ascii-cap");
      const H = text.offsetHeight - (cap ? cap.offsetHeight + 12 : 0);
      // canvas height is about 0.84 x width + 4 rows of type
      let w = (H - 4 * 9.4 * 1.2) / 0.84;
      if (w < 520) w = (H - 4 * 7.8 * 1.2) / 0.84;
      wrap.style.width = `${Math.round(Math.max(280, Math.min(colW, w)))}px`;
    };
    const layout = () => {
      fitToText();
      const w = cv.clientWidth || 560;
      dpr = Math.min(2, window.devicePixelRatio || 1);
      fontPx = w < 380 ? 6.6 : w < 520 ? 7.8 : 9.4;
      ctx.font = `500 ${fontPx}px "JetBrains Mono", ui-monospace, monospace`;
      cw = ctx.measureText("M").width;
      ch = fontPx * 1.2;
      cols = Math.floor(w / cw);
      const markCols = Math.round(cols * 0.84);
      const markRows = Math.round(markCols * (img.height / img.width) * (cw / ch));
      rows = markRows + 4;
      cv.width = Math.round(w * dpr);
      cv.height = Math.round(rows * ch * dpr);
      cv.style.height = `${rows * ch}px`;

      // sample the alpha of the logo at grid resolution
      const off = document.createElement("canvas");
      off.width = markCols; off.height = markRows;
      const o = off.getContext("2d");
      o.imageSmoothingQuality = "high";
      o.drawImage(img, 0, 0, markCols, markRows);
      const a = o.getImageData(0, 0, markCols, markRows).data;
      const cov = (x, y) => a[(y * markCols + x) * 4 + 3] / 255;

      // flood fill the solid cells into faces
      const comp = new Int16Array(markCols * markRows).fill(-1);
      const faces = [];
      for (let y = 0; y < markRows; y++) for (let x = 0; x < markCols; x++) {
        if (cov(x, y) < 0.5 || comp[y * markCols + x] !== -1) continue;
        const id = faces.length, stack = [[x, y]], face = { n: 0, sx: 0, sy: 0 };
        comp[y * markCols + x] = id;
        while (stack.length) {
          const [cx, cy] = stack.pop();
          face.n++; face.sx += cx; face.sy += cy;
          for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            const nx = cx + dx, ny = cy + dy;
            if (nx < 0 || ny < 0 || nx >= markCols || ny >= markRows) continue;
            const k = ny * markCols + nx;
            if (comp[k] !== -1 || cov(nx, ny) < 0.5) continue;
            comp[k] = id; stack.push([nx, ny]);
          }
        }
        face.cx = face.sx / face.n; face.cy = face.sy / face.n;
        faces.push(face);
      }
      // light the faces: top face brightest, then the left face, then the right bars from top to bottom
      const big = faces.filter((f) => f.n > 6);
      const top = big.reduce((m, f) => (f.cy < m.cy ? f : m), big[0]);
      const rest = big.filter((f) => f !== top);
      const left = rest.reduce((m, f) => (f.cx < m.cx ? f : m), rest[0]);
      const right = rest.filter((f) => f !== left).sort((p, q) => p.cy - q.cy);
      const level = new Map([[top, 0.98], [left, 0.6]]);
      const role = new Map([[top, "top"], [left, "left"]]);
      right.forEach((f, i) => { level.set(f, i === 0 ? 0.78 : 0.46); role.set(f, "right"); });

      const ox = Math.floor((cols - markCols) / 2), oy = 2;
      cells = [];
      for (let y = 0; y < markRows; y++) for (let x = 0; x < markCols; x++) {
        const c = cov(x, y);
        if (c < 0.2) continue;
        const id = comp[y * markCols + x];
        const f = id >= 0 ? faces[id] : null;
        let base = f && level.has(f) ? level.get(f) : 0.3 * c;
        // a soft gradient inside each face, lighter toward the upper left
        if (f) base += (0.5 - x / markCols) * 0.12 + (0.5 - y / markRows) * 0.08;
        const r = f ? role.get(f) : undefined;
        const g = r === "top" ? ((x + y) % 2 ? "\\" : "/") : r === "left" ? "|" : r === "right" ? "/" : "·";
        cells.push({ x: ox + x, y: oy + y, base, order: (x + y * 1.7) / (markCols + markRows * 1.7), g });
      }
      // a sparse dot field around the mark
      dots = [];
      for (let y = 0; y < rows; y += 2) for (let x = (y / 2) % 2; x < cols; x += 3) {
        const mx = x - ox, my = y - oy;
        const inside = mx >= 0 && my >= 0 && mx < markCols && my < markRows && cov(mx, my) > 0.05;
        if (!inside) dots.push({ x, y });
      }
    };

    const draw = (t) => {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cv.width, cv.height);
      ctx.font = `500 ${fontPx}px "JetBrains Mono", ui-monospace, monospace`;
      ctx.textBaseline = "top";
      const still = reduce;
      const reveal = still ? 2 : Math.min(2, (t - t0) / 1500);
      const span = cols + rows * 1.7;
      const sweep = still ? -99 : ((t / 34) % (span + 60)) - 30;
      // dots
      ctx.fillStyle = "rgba(241,236,228,0.09)";
      for (const d of dots) {
        const dd = Math.hypot((d.x - px) * 0.55, d.y - py);
        if (dd < 9) continue;
        ctx.fillText("·", d.x * cw, d.y * ch);
      }
      ctx.fillStyle = "rgba(241,236,228,0.28)";
      for (const d of dots) {
        const dd = Math.hypot((d.x - px) * 0.55, d.y - py);
        if (dd >= 9) continue;
        ctx.fillText("+", d.x * cw, d.y * ch);
      }
      // mark: bucket by colour so fillStyle changes rarely
      const buckets = [[], [], [], [], [], []], hot = [];
      for (const c of cells) {
        if (c.order > reveal) continue;
        let b = c.base;
        if (!still) b *= 0.9 + 0.1 * Math.sin(t / 1100 + c.x * 0.21 + c.y * 0.37);
        const dd = Math.hypot((c.x - px) * 0.55, c.y - py);
        if (dd < 12) b += (1 - dd / 12) * 0.35;
        const s = Math.abs(c.x + c.y * 1.7 - sweep);
        const fresh = reveal < 1.2 && Math.abs(c.order - reveal) < 0.05;
        b = Math.max(0.06, Math.min(1, b));
        const ch_ = b < 0.16 ? "." : dd < 5 ? "+" : c.g;
        if (s < 2.2 || fresh) { hot.push([ch_, c]); continue; }
        buckets[Math.min(5, Math.floor(b * 6))].push([ch_, c]);
      }
      buckets.forEach((list, i) => {
        if (!list.length) return;
        ctx.fillStyle = `rgba(241,236,228,${(0.16 + i * 0.165).toFixed(2)})`;
        for (const [g, c] of list) ctx.fillText(g, c.x * cw, c.y * ch);
      });
      ctx.fillStyle = "#ffc86b";
      for (const [g, c] of hot) ctx.fillText(g, c.x * cw, c.y * ch);
    };

    const loop = (t) => {
      raf = 0;
      if (!visible || document.hidden) return;
      if (t - last > 33) { draw(t); last = t; }
      raf = requestAnimationFrame(loop);
    };
    const start = () => { if (!raf && !reduce) raf = requestAnimationFrame(loop); };

    const init = () => {
      layout();
      t0 = performance.now();
      draw(t0);
      if (reduce) return;
      start();
      let lastW = innerWidth;
      const ro = new ResizeObserver(() => { layout(); draw(performance.now()); });
      const heroText = document.querySelector(".hero-grid > div:first-child");
      if (heroText) ro.observe(heroText);
      addEventListener("resize", () => { if (innerWidth !== lastW) { lastW = innerWidth; layout(); draw(performance.now()); } });
      if ("IntersectionObserver" in window) new IntersectionObserver((es) => { visible = es[0].isIntersecting; if (visible) start(); }).observe(cv);
      document.addEventListener("visibilitychange", start);
      cv.addEventListener("pointermove", (e) => { const r = cv.getBoundingClientRect(); px = (e.clientX - r.left) / cw; py = (e.clientY - r.top) / ch; });
      cv.addEventListener("pointerleave", () => { px = py = -999; });
    };
    const ready = () => (document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve());
    img.onload = () => ready().then(init);
  }

  /* ---------- the product menu ---------- */
  const dd = $("#dd-product");
  if (dd) {
    const btn = $(".nav-btn", dd);
    let closeT = 0;
    const set = (open) => { dd.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open)); };
    btn.addEventListener("click", () => set(!dd.classList.contains("open")));
    dd.addEventListener("mouseenter", () => { clearTimeout(closeT); if (matchMedia("(hover: hover)").matches) set(true); });
    dd.addEventListener("mouseleave", () => { closeT = setTimeout(() => set(false), 160); });
    document.addEventListener("click", (e) => { if (!dd.contains(e.target)) set(false); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && dd.classList.contains("open")) { set(false); btn.focus(); } });
    $$(".mitem", dd).forEach((a) => a.addEventListener("click", () => set(false)));
  }
  const mbtn = $("#menu-btn"), mnav = $("#mnav");
  if (mbtn && mnav) {
    const set = (open) => { mnav.hidden = !open; mbtn.setAttribute("aria-expanded", String(open)); document.body.style.overflow = open ? "hidden" : ""; };
    mbtn.addEventListener("click", () => set(mnav.hidden));
    $$("a", mnav).forEach((a) => a.addEventListener("click", () => set(false)));
    addEventListener("resize", () => { if (innerWidth > 1040 && !mnav.hidden) set(false); });
  }

  const count = $("#ascii-count");
  if (count) {
    let n = 0;
    const target = 480;
    const bump = () => { n = Math.min(target, n + Math.ceil((target - n) / 18)); count.textContent = `${String(n).padStart(3, "0")} certificates`; if (n < target) setTimeout(bump, 40); };
    reduce ? (count.textContent = `${target} certificates`) : setTimeout(bump, 900);
  }

  /* ---------- copy the endpoint ---------- */
  const copy = $("#copy-cmd");
  if (copy) copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(`${location.origin}/api/v1/credentials`); copy.innerHTML = "✓"; setTimeout(() => (copy.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>'), 1400); } catch {}
  });

  /* ---------- hero entrance ---------- */
  const hero = $(".hero");
  requestAnimationFrame(() => requestAnimationFrame(() => hero && hero.classList.add("ready")));

  /* ---------- section entrances ---------- */
  const io = "IntersectionObserver" in window ? new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { rootMargin: "0px 0px -8% 0px", threshold: 0.1 }) : null;
  $$("[data-in]").forEach((el) => (io ? io.observe(el) : el.classList.add("in")));

  /* ---------- batch path: the send bar fills when it comes into view ---------- */
  const bar = $("#batch-bar"), pct = $("#batch-pct"), sent = $("#batch-sent");
  const runBatch = () => {
    let n = 0;
    const go = () => { n = Math.min(480, n + 12); bar.style.width = `${(n / 480) * 100}%`; pct.textContent = `${Math.round((n / 480) * 100)}%`; sent.textContent = n; if (n < 480) setTimeout(go, reduce ? 0 : 45); };
    go();
  };
  if (bar && io) {
    const bo = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { bo.disconnect(); runBatch(); } }), { threshold: 0.6 });
    bo.observe(bar);
  } else if (bar) runBatch();

  /* ---------- automatic path: the form-submit run, typed out ---------- */
  const term = $("#term");
  const script = [
    ["dim", "# form response 1042 · Orbit 2026 registration"],
    ["", '<span class="p">script@forms</span>:~$ POST /api/v1/credentials'],
    ["dim", "  Idempotency-Key: form-response-1042"],
    ["ok", "● certificate rendered · 0.25 s"],
    ["dim", "  └ Laukik Rathod · Achievement, Gold"],
    ["ok", "● email sent · Brevo"],
    ["dim", "  └ laukik.rathod@example.org"],
    ["ok", "✓ verify page live · /verify/e4b37fc9…"],
    ["dim", "  └ 9 s after submit"],
  ];
  if (term) {
    const lines = script.map(([c, h]) => `<div class="ln ${c}">${h}</div>`).join("") + '<div class="ln"><span class="caret"></span></div>';
    term.innerHTML = lines;
    const els = $$(".ln", term);
    const play = () => {
      els.forEach((l) => l.classList.remove("on"));
      els.forEach((l, i) => setTimeout(() => l.classList.add("on"), reduce ? 0 : 350 + i * 420));
    };
    if (io) {
      let looping = null;
      const to = new IntersectionObserver((es) => es.forEach((e) => {
        if (e.isIntersecting && !looping) { play(); if (!reduce) looping = setInterval(play, 9000); }
        else if (!e.isIntersecting && looping) { clearInterval(looping); looping = null; }
      }), { threshold: 0.4 });
      to.observe(term);
    } else els.forEach((l) => l.classList.add("on"));
  }

  /* ---------- the four steps: auto-advance with a progress line, pause on hover ---------- */
  const proof = $("#proof"), tabs = $$(".proof-item"), panels = $$(".stage-panel");
  let current = 0, timer = null;
  const DUR = 7000;
  const show = (i, user) => {
    current = i;
    tabs.forEach((t, j) => { t.setAttribute("aria-selected", String(i === j)); t.style.setProperty("--dur", `${DUR}ms`); });
    panels.forEach((p, j) => p.classList.toggle("on", i === j));
    // restart the progress animation
    const prog = $(".prog", tabs[i]); prog.style.display = "none"; void prog.offsetWidth; prog.style.display = "";
    if (user) restart();
  };
  const restart = () => { clearInterval(timer); if (!reduce) timer = setInterval(() => show((current + 1) % tabs.length), DUR); };
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => show(i, true));
    t.addEventListener("keydown", (e) => {
      const d = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
      if (d) { e.preventDefault(); const k = (i + d + tabs.length) % tabs.length; show(k, true); tabs[k].focus(); }
    });
  });
  if (proof) {
    proof.addEventListener("mouseenter", () => { clearInterval(timer); proof.classList.add("paused"); });
    proof.addEventListener("mouseleave", () => { proof.classList.remove("paused"); restart(); });
    proof.addEventListener("focusin", () => { clearInterval(timer); proof.classList.add("paused"); });
    restart();
  }

  /* ---------- step 1: fit the name the way app/certificate_generator.py does ---------- */
  const W = 1654, BASE = Math.floor(0.047 * W), MAXW = 0.75 * W;
  const ctx = document.createElement("canvas").getContext("2d");
  const fitIn = $("#fit-name"), fitOut = $("#fit-out"), fitSize = $("#fit-size"), fitWidth = $("#fit-width");
  function fit() {
    const name = fitIn.value.trim() || "Recipient Name";
    let size = BASE, w;
    for (;;) { ctx.font = `700 ${size}px Helvetica, Arial, sans-serif`; w = ctx.measureText(name).width; if (w <= MAXW || size <= 10) break; size -= 1; }
    fitOut.textContent = name;
    fitOut.style.fontSize = `${(size / W) * 100}cqw`;
    fitSize.textContent = size < BASE ? `${size} pt, from ${BASE}` : `${size} pt`;
    fitWidth.textContent = `${Math.round((Math.min(w, MAXW) / W) * 100)}% of 75%`;
  }
  if (fitIn) {
    fitIn.addEventListener("input", fit); fit();
    if (!reduce) {
      const names = ["Laukik Rathod", "Anaya Rukmini Venkataraman-Kulkarni", "Dr. Tanmay Bhangale", "Ishaan Raghunathan Mehra"];
      let k = 0, stopped = false;
      const tick = () => { if (stopped) return; if ($("#sp-1").classList.contains("on")) { k = (k + 1) % names.length; fitIn.value = names[k]; fit(); } setTimeout(tick, 2600); };
      setTimeout(tick, 2600);
      ["focus", "input", "pointerdown"].forEach((ev) => fitIn.addEventListener(ev, () => (stopped = true), { once: true }));
    }
  }

  /* ---------- step 4: revoke ---------- */
  const vt = $("#v-toggle");
  if (vt) vt.addEventListener("click", () => {
    const valid = vt.getAttribute("aria-checked") !== "true";
    vt.setAttribute("aria-checked", String(valid));
    vt.setAttribute("aria-label", valid ? "Certificate valid" : "Certificate revoked");
    $("#v-state").textContent = valid ? "Valid" : "Revoked";
    $("#v-scan").innerHTML = valid ? 'Shows <span class="tag ok">Valid</span>' : 'Shows <span class="tag bad">Revoked</span>';
    vt.previousElementSibling.querySelector("b").textContent = valid ? "Certificate is valid" : "Certificate is revoked";
  });

  /* ---------- numbers count up once ---------- */
  const nums = $$("[data-count]");
  if (nums.length && !reduce && io) {
    const co = new IntersectionObserver((es) => es.forEach((e) => {
      if (!e.isIntersecting) return;
      co.unobserve(e.target);
      const el = e.target, to = Number(el.dataset.count), dec = Number(el.dataset.dec || 0), t0 = performance.now();
      const step = (now) => { const p = Math.min(1, (now - t0) / 1100); el.textContent = (to * (1 - Math.pow(1 - p, 3))).toFixed(dec); if (p < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    }), { threshold: 0.6 });
    nums.forEach((n) => { n.textContent = (0).toFixed(Number(n.dataset.dec || 0)); co.observe(n); });
  }

  /* ---------- live check against this server's public API ---------- */
  const form = $("#check-form"), out = $("#check-out");
  if (form) form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const token = $("#check-in").value.trim().split(/[/?#]/).filter(Boolean).pop() || "";
    if (!token) return;
    out.innerHTML = '<div class="check-res"><span class="meta">Checking…</span></div>';
    try {
      const r = await fetch(`/api/v1/verify/${encodeURIComponent(token)}`);
      if (r.status === 404) { out.innerHTML = '<div class="check-res"><span class="tag dim">Not found</span><span>No certificate has that ID.</span></div>'; return; }
      if (!r.ok) throw new Error(String(r.status));
      const d = await r.json(), c = d.credential || {};
      const cls = c.is_revoked ? "bad" : c.is_expired ? "warn" : "ok";
      const issued = c.issued_at ? new Date(c.issued_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
      out.innerHTML = `<div class="check-res"><span class="tag ${cls}">${esc(d.status_label)}</span><span class="who">${esc(d.recipient?.display_name || d.recipient?.name)}</span><span class="meta">${[c.event_name, d.issuer?.name, issued && "issued " + issued].filter(Boolean).map(esc).join(" · ")}</span></div>`;
    } catch {
      out.innerHTML = '<div class="check-res"><span class="meta">Couldn\'t reach the verification service here. Open the link from the certificate\'s QR code instead.</span></div>';
    }
  });

  /* ---------- request access: saved on the server, owner is emailed ---------- */
  const seg = $$("#access-form .seg button");
  seg.forEach((b) => b.addEventListener("click", () => seg.forEach((x) => x.setAttribute("aria-pressed", String(x === b)))));
  const access = $("#access-form");
  if (access) access.addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("#access-error");
    const submit = access.querySelector('button[type="submit"]');
    const field = (id) => $(id).value.trim();
    const say = (text) => { err.textContent = text; err.hidden = !text; };
    const bad = (id) => { $(id).setAttribute("aria-invalid", "true"); $(id).focus(); };
    ["#rq-name", "#rq-email", "#rq-org"].forEach((id) => $(id).removeAttribute("aria-invalid"));
    say("");
    if (field("#rq-name").length < 2) { say("Enter your name."); return bad("#rq-name"); }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(field("#rq-email"))) { say("Enter a valid email address."); return bad("#rq-email"); }
    if (field("#rq-org").length < 2) { say("Enter your organization."); return bad("#rq-org"); }
    const kind = (seg.find((b) => b.getAttribute("aria-pressed") === "true") || seg[0]).dataset.kind;
    const body = {
      name: field("#rq-name"), email: field("#rq-email"), organization: field("#rq-org"), use_case: kind,
      volume: $("#rq-volume").value || null, message: field("#rq-msg") || null, website: access.elements.website.value,
    };
    submit.disabled = true;
    try {
      const res = await fetch("/api/access-requests", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (res.status === 429) { say("Too many requests from this connection. Please try again in a little while."); return; }
      if (!res.ok) {
        let detail = "";
        try { const j = await res.json(); detail = typeof j.detail === "string" ? j.detail : ""; } catch (_) { /* keep the generic message */ }
        say(detail || "Something in the form isn't right. Please check it and try again.");
        return;
      }
      access.hidden = true;
      const done = $("#access-done");
      $("#access-done-text").textContent = `We have your request for ${body.organization}. Check ${body.email} for a confirmation. We'll email you again once we have reviewed it.`;
      done.hidden = false;
      done.scrollIntoView({ block: "center", behavior: "smooth" });
    } catch (_) {
      say("We couldn't reach the server. Check your connection and try again.");
    } finally {
      submit.disabled = false;
    }
  });

  /* ---------- phone: sticky request button once the hero button scrolls away ---------- */
  const mcta = $(".mcta"), heroActs = $(".hero .acts"), accessSec = $("#access");
  if (mcta && heroActs && accessSec && "IntersectionObserver" in window) {
    let heroGone = false, atForm = false;
    const sync = () => mcta.classList.toggle("on", heroGone && !atForm);
    new IntersectionObserver((e) => { heroGone = !e[0].isIntersecting && e[0].boundingClientRect.top < 0; sync(); }).observe(heroActs);
    new IntersectionObserver((e) => { atForm = e[0].isIntersecting; sync(); }, { threshold: 0.12 }).observe(accessSec);
  }

  /* ---------- live status from this server ---------- */
  const status = $("#status");
  if (status) {
    const label = $("span", status);
    fetch("/health", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((h) => {
        const ok = h.status === "ok";
        status.dataset.state = ok ? "ok" : "warn";
        label.textContent = ok ? "All systems normal" : "Degraded";
      })
      .catch(() => { status.dataset.state = "off"; label.textContent = "Status unavailable"; });
  }
})();
