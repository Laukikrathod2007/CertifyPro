/* CertifyPro landing: the still page's small interactions.
   Everything here is an enhancement; the page reads fully without it.
   The scroll film (frames, clock, captions) arrives in Task 5. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* Facades: a grid of windows drawn from the subject (placeholders until the stills arrive). */
  $$('.facade').forEach((el) => {
    const floors = +el.dataset.floors || 5, cols = +el.dataset.cols || 18;
    const lit = el.dataset.lit;
    el.style.gridTemplateColumns = `repeat(${cols}, 1fr)`;
    el.style.gridTemplateRows = `repeat(${floors}, 1fr)`;
    const frag = document.createDocumentFragment();
    for (let f = 0; f < floors; f++) {
      for (let c = 0; c < cols; c++) {
        const w = document.createElement('i');
        const floorFromGround = floors - f; // "2:11" = second floor, column 11
        if (lit === 'all' ? (f * 7 + c * 3) % 5 !== 0 : lit === `${floorFromGround}:${c}`) w.className = 'is-lit';
        frag.appendChild(w);
      }
    }
    el.appendChild(frag);
  });

  /* The band: one window per certificate sent. */
  const NS = 'http://www.w3.org/2000/svg';
  const drawBand = (el) => {
    const n = +el.dataset.count || 480;
    const cols = matchMedia('(max-width: 760px)').matches ? 30 : matchMedia('(max-width: 1100px)').matches ? 30 : +el.dataset.cols || 40;
    const rows = Math.ceil(n / cols), cw = 10, ch = 13, gap = 1.2;
    el.setAttribute('viewBox', `0 0 ${cols * cw} ${rows * ch}`);
    el.style.aspectRatio = `${cols * cw} / ${rows * ch}`;
    el.replaceChildren();
    for (let i = 0; i < n; i++) {
      const r = document.createElementNS(NS, 'rect');
      r.setAttribute('x', (i % cols) * cw); r.setAttribute('y', Math.floor(i / cols) * ch);
      r.setAttribute('width', cw - gap); r.setAttribute('height', ch - gap);
      r.setAttribute('class', 'is-lit');
      el.appendChild(r);
    }
  };
  $$('.band-facade').forEach((el) => { drawBand(el); addEventListener('resize', () => drawBand(el), { passive: true }); });

  /* Entrances: each section's parts rise in order, once. */
  const groups = new Map();
  $$('.rise').forEach((el) => {
    const sec = el.closest('section, footer') || document.body;
    const list = groups.get(sec) || [];
    el.style.setProperty('--i', list.length);
    list.push(el); groups.set(sec, list);
  });
  if ('IntersectionObserver' in window && !reduce) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.12 });
    $$('.rise').forEach((el) => io.observe(el));
  } else {
    $$('.rise').forEach((el) => el.classList.add('is-in'));
  }

  /* Design once: the slider drives the clause and the editor's state. */
  const range = $('#stage-range'), editor = $('.editor'), clause = $('.clause');
  if (range && editor && clause) {
    const clauses = JSON.parse(clause.dataset.clauses);
    const names = $$('.stage-names li');
    const show = (i) => {
      editor.dataset.stage = i;
      names.forEach((li, k) => li.classList.toggle('is-on', k === i));
      range.setAttribute('aria-valuetext', names[i].textContent);
      if (clause.textContent === clauses[i]) return;
      clause.classList.add('is-swap');
      setTimeout(() => { clause.textContent = clauses[i]; clause.classList.remove('is-swap'); }, reduce ? 0 : 200);
    };
    range.addEventListener('input', () => show(+range.value));
    names.forEach((li, k) => li.addEventListener('click', () => { range.value = k; show(k); }));
  }

  /* Send it: minutes from measured numbers (0.25 s per PDF + 1 s between emails). */
  const rec = $('#recipients'), out = $('#recipients-out'), mins = $('#minutes');
  if (rec && out && mins) {
    const fmt = new Intl.NumberFormat('en-IN');
    const calc = () => {
      const n = +rec.value;
      out.textContent = fmt.format(n);
      mins.textContent = Math.max(1, Math.round((n * 1.25) / 60));
    };
    rec.addEventListener('input', calc); calc();
  }

  /* After the email: the list swaps the fragment, the fact and the window's colour. */
  const after = $('.after');
  if (after) {
    const items = $$('.item', after), panels = $$('.after-panel', after), fact = $('.after-fact', after);
    const facts = JSON.parse(fact.dataset.facts);
    items.forEach((btn) => btn.addEventListener('click', () => {
      const k = +btn.dataset.item;
      items.forEach((b) => { const on = b === btn; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', String(on)); });
      panels.forEach((p) => p.classList.toggle('is-on', +p.dataset.item === k));
      fact.textContent = facts[k];
      after.dataset.tone = String(k % 3);
    }));
  }

  /* Your turn: the certificate follows the name as it is typed. Issuing is wired in Task 7. */
  const nameIn = $('#demo-name'), nameOut = $('#demo-preview-name');
  if (nameIn && nameOut) {
    nameIn.addEventListener('input', () => { nameOut.textContent = nameIn.value.trim() || 'Your name'; });
  }
})();
