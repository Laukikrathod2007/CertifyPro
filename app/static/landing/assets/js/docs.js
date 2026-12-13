/* CertifyPro docs: on-page TOC, scroll-spy, search, code tabs, copy buttons, mobile menu. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const sections = $$(".doc-sec");
  const sideLinks = $$(".docs-side nav a");

  /* "On this page": the h3s of the section in view */
  const toc = $("#toc");
  const slug = (t) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  sections.forEach((sec) => $$("h3", sec).forEach((h) => { if (!h.id) h.id = `${sec.id}-${slug(h.textContent)}`; }));
  const fillToc = (sec) => {
    const hs = $$("h3", sec);
    toc.innerHTML = hs.length ? hs.map((h) => `<a href="#${h.id}">${h.textContent}</a>`).join("") : `<a href="#${sec.id}">${$("h1, h2", sec).textContent.trim()}</a>`;
  };

  /* scroll-spy: the section whose top is nearest above the reading line */
  let current = null;
  const spy = () => {
    const line = Math.min(320, innerHeight * 0.35);
    let best = sections[0];
    for (const s of sections) { if (s.hidden) continue; if (s.getBoundingClientRect().top - line <= 0) best = s; }
    if (best === current) return;
    current = best;
    sideLinks.forEach((a) => a.classList.toggle("on", a.getAttribute("href") === `#${best.id}`));
    fillToc(best);
  };
  addEventListener("scroll", () => requestAnimationFrame(spy), { passive: true });
  spy();
  addEventListener("load", () => { current = null; spy(); });
  addEventListener("hashchange", () => setTimeout(() => { current = null; spy(); }, 50));

  /* search: filter sections and their nav links by text */
  const q = $("#docs-q"), none = $("#no-results");
  if (q) {
    q.addEventListener("input", () => {
      const term = q.value.trim().toLowerCase();
      let shown = 0;
      sections.forEach((s) => {
        const hit = !term || s.textContent.toLowerCase().includes(term);
        s.hidden = !hit;
        if (hit) shown++;
        const link = sideLinks.find((a) => a.getAttribute("href") === `#${s.id}`);
        if (link) link.hidden = !hit;
      });
      $$(".docs-side .label").forEach((label) => {
        let n = label.nextElementSibling, any = false;
        while (n && n.tagName === "A") { if (!n.hidden) any = true; n = n.nextElementSibling; }
        label.hidden = !any;
      });
      none.hidden = shown > 0;
      current = null; spy();
    });
    addEventListener("keydown", (e) => {
      const t = e.target;
      if (e.key === "/" && !["INPUT", "TEXTAREA"].includes(t.tagName)) { e.preventDefault(); q.focus(); }
      if (e.key === "Escape" && t === q) { q.value = ""; q.dispatchEvent(new Event("input")); q.blur(); }
    });
  }

  /* code tabs */
  $$("[data-tabs]").forEach((box) => {
    const tabs = $$('[role="tab"]', box), panes = $$("pre[data-tab]", box);
    tabs.forEach((t, i) => t.addEventListener("click", () => {
      tabs.forEach((x, j) => x.setAttribute("aria-selected", String(i === j)));
      panes.forEach((p, j) => (p.hidden = i !== j));
    }));
  });

  /* copy buttons copy the visible code block */
  $$(".code .copy").forEach((b) => b.addEventListener("click", async () => {
    const box = b.closest(".code");
    const pre = $$("pre", box).find((p) => !p.hidden);
    try {
      await navigator.clipboard.writeText(pre.innerText);
      b.textContent = "Copied"; setTimeout(() => (b.textContent = "Copy"), 1400);
    } catch { b.textContent = "Select text"; }
  }));

  /* mobile menu */
  const btn = $("#docs-menu"), side = $("#docs-side");
  if (btn) {
    const set = (open) => { side.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open)); document.body.style.overflow = open ? "hidden" : ""; };
    btn.addEventListener("click", () => set(!side.classList.contains("open")));
    sideLinks.forEach((a) => a.addEventListener("click", () => set(false)));
  }
})();
