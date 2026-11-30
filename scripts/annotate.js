// qa-lens overlay: draws red boxes + navy callouts on the live page before a screenshot.
// Usage (in page): window.__qaLensAnnotate([{selector|rect:[x,y,w,h], code, label, primary}])
// rect is in page (document) coordinates.
// Returns {drawn:[...], missing:[...], layout_problems:[...]}.
//
// Callout text must ALWAYS read horizontally. Three guards make sure of it:
//  1. The overlay lives in a Shadow DOM whose host resets every inherited style
//     (`all: initial`), so page CSS such as `div{width:0}`, `writing-mode`,
//     `word-break: break-all` or `letter-spacing` cannot reach it.
//  2. Each callout gets an explicit pixel width computed from the measured text width
//     (never shrink-to-fit against a container), clamped to the viewport.
//  3. After layout every callout is measured; a narrow or very tall box is reported in
//     `layout_problems`, and capture.py refuses to save the image as OK.
(() => {
  const STYLE = {
    red: '#E53935', navy: '#1F4E79', navyBorder: '#0D2B45', white: '#FFFFFF',
    font: '"Leelawadee UI","Noto Sans Thai","Tahoma",system-ui,sans-serif',
  };
  const PAD = 4, GAP = 14, MAX_W = 320, MIN_W = 140, FONT_PX = 14, LINE = 1.45;
  const MAX_LINES = 4;

  // NOTE: no `:host { ... !important }` rule here. An !important :host rule beats the
  // host's own inline !important styles, which once reset the host to position:static /
  // z-index:auto, so fixed bars on the page (z-index 45) painted over our frames.
  const CSS = `
    * { box-sizing: border-box; margin: 0; writing-mode: horizontal-tb; text-orientation: mixed;
        direction: ltr; letter-spacing: normal; word-spacing: normal; text-transform: none;
        text-indent: 0; float: none; transform: none; filter: none; }
    .abs { position: absolute; display: block; }
    .frame { border-radius: 2px; }
    .badge { font: 700 12px/18px ${STYLE.font}; padding: 0 6px; border-radius: 2px;
             background: ${STYLE.red}; color: ${STYLE.white}; white-space: nowrap; }
    .callout { font: 600 ${FONT_PX}px/${LINE} ${STYLE.font}; padding: 8px 12px;
               background: ${STYLE.navy}; color: ${STYLE.white}; border: 2px solid ${STYLE.navyBorder};
               text-align: center; box-shadow: 0 2px 6px rgba(0,0,0,.25);
               white-space: normal; word-break: normal; overflow-wrap: break-word; line-break: auto; }
    .callout.secondary { font-weight: 500; opacity: .82; }
    .measure { position: absolute; left: -99999px; top: 0; visibility: hidden;
               white-space: nowrap; font: 600 ${FONT_PX}px/${LINE} ${STYLE.font}; }
    .line { height: 2px; background: ${STYLE.red}; transform-origin: 0 50%; }
  `;

  window.__qaLensClear = () => {
    document.querySelectorAll('[data-qa-lens]').forEach((n) => n.remove());
  };

  const overlaps = (a, b, m = 4) =>
    a.x < b.x + b.w + m && a.x + a.w + m > b.x && a.y < b.y + b.h + m && a.y + a.h + m > b.y;

  // Page content a callout should not cover: controls, headings, text, images.
  // Text is measured from the text nodes themselves, so a hint in a <span> or <small>
  // counts as much as a heading.
  const contentRects = (view) => {
    const out = [];
    const push = (r) => {
      if (r.width < 3 || r.height < 3) return;
      const x = r.left + window.scrollX, y = r.top + window.scrollY;
      if (r.width * r.height > view.w * view.h * 0.35) return; // big containers are not "content"
      if (x > view.x + view.w || x + r.width < view.x || y > view.y + view.h || y + r.height < view.y) return;
      out.push({ x, y, w: r.width, h: r.height });
    };
    const visible = (el) => {
      const cs = getComputedStyle(el);
      return cs.visibility !== 'hidden' && cs.opacity !== '0' && cs.display !== 'none';
    };
    const sel = 'a,button,input,select,textarea,img,svg,video,canvas,iframe,[role=button],[role=status]';
    for (const n of document.querySelectorAll(sel)) {
      if (!n.closest('[data-qa-lens]') && visible(n)) push(n.getBoundingClientRect());
    }
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
      acceptNode: (t) => (t.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT),
    });
    const range = document.createRange();
    for (let t = walker.nextNode(), i = 0; t && i < 4000; t = walker.nextNode(), i++) {
      const el = t.parentElement;
      if (!el || el.closest('[data-qa-lens],script,style,noscript') || !visible(el)) continue;
      range.selectNodeContents(t);
      for (const r of range.getClientRects()) push(r);
    }
    return out;
  };
  const overlapArea = (a, b) =>
    Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) *
    Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

  window.__qaLensAnnotate = (items, opts = {}) => {
    window.__qaLensClear();
    const de = document.documentElement;
    const docW = Math.max(de.scrollWidth, window.innerWidth);
    const docH = Math.max(de.scrollHeight, window.innerHeight);

    // Host on <html>, not <body>: body transforms/margins/positioning cannot shift it.
    const host = document.createElement('div');
    host.setAttribute('data-qa-lens', 'root');
    host.style.cssText = `all: initial !important; position: absolute !important; left: 0 !important;
      top: 0 !important; width: ${docW}px !important; height: ${docH}px !important;
      z-index: 2147483647 !important; pointer-events: none !important; display: block !important;
      overflow: visible !important;`;
    de.appendChild(host);
    const shadow = host.attachShadow({ mode: 'open' });
    const style = document.createElement('style');
    style.textContent = CSS;
    shadow.appendChild(style);

    const make = (cls, css = {}, text) => {
      const d = document.createElement('div');
      d.className = 'abs ' + cls;
      Object.assign(d.style, css);
      if (text != null) d.textContent = text;
      shadow.appendChild(d);
      return d;
    };
    const measurer = make('measure');
    const textWidth = (t) => { measurer.textContent = t; return measurer.getBoundingClientRect().width; };

    const left = window.scrollX, right = Math.min(docW, window.scrollX + window.innerWidth);
    const viewW = right - left;
    // Vertical limits: the visible viewport, or the whole page for a full-page shot.
    const top = opts.fullPage ? 0 : window.scrollY;
    const bottom = opts.fullPage ? docH : window.scrollY + window.innerHeight;
    const missing = [], problems = [];

    const hs = getComputedStyle(host);
    if (hs.position !== 'absolute' || Number(hs.zIndex) < 2147483000) {
      problems.push({ reason: `overlay could not get on top of the page (position ${hs.position}, z-index ${hs.zIndex})` });
    }
    const content = contentRects({ x: left, y: top, w: viewW, h: bottom - top });

    // Pass 1: resolve every box first, so callouts can avoid all of them.
    const entries = [];
    for (const it of items) {
      let b;
      if (it.rect) {
        const [x, y, w, h] = it.rect; b = { x, y, w, h };
      } else {
        const node = document.querySelector(it.selector);
        if (!node) { missing.push(it.selector); continue; }
        const r = node.getBoundingClientRect();
        if (r.width === 0 && r.height === 0) { missing.push(it.selector + ' (not visible)'); continue; }
        b = { x: r.left + window.scrollX, y: r.top + window.scrollY, w: r.width, h: r.height };
      }
      entries.push({ it, primary: it.primary !== false,
        box: { x: b.x - PAD, y: b.y - PAD, w: b.w + PAD * 2, h: b.h + PAD * 2 } });
    }
    entries.sort((a, b) => (b.primary ? 1 : 0) - (a.primary ? 1 : 0)); // primary gets the best spot

    const obstacles = entries.map((e) => e.box);
    const drawn = [];

    for (const { it, primary, box } of entries) {
      const op = primary ? '1' : '0.65';
      let calloutRect = null;
      make('frame', {
        left: box.x + 'px', top: box.y + 'px', width: box.w + 'px', height: box.h + 'px',
        border: `${primary ? 3 : 2}px ${primary ? 'solid' : 'dashed'} ${STYLE.red}`, opacity: op,
      });

      if (it.code) {
        const bd = make('badge', { opacity: op }, it.code);
        const bw = bd.offsetWidth, bh = bd.offsetHeight;
        const pos = box.x - bw - 4 >= left
          ? { x: box.x - bw - 4, y: box.y }
          : { x: box.x, y: Math.max(0, box.y - bh - 2) };
        bd.style.left = pos.x + 'px'; bd.style.top = pos.y + 'px';
        obstacles.push({ x: pos.x, y: pos.y, w: bw, h: bh });
      }

      if (it.label) {
        const text = (it.code ? it.code + ' · ' : '') + it.label;
        // Guard 2: explicit width from the measured single-line width.
        const chrome = 24 + 4 + 2; // padding + border + rounding slack
        const maxW = Math.max(MIN_W, Math.min(MAX_W, viewW - 16));
        const cwTarget = Math.round(Math.min(maxW, Math.max(MIN_W, textWidth(text) + chrome)));
        const c = make('callout' + (primary ? '' : ' secondary'), { width: cwTarget + 'px' }, text);
        const cw = c.offsetWidth, ch = c.offsetHeight;

        // Candidates around the box (and further out), each scored by how much page
        // content it would cover; frames, badges and other callouts are never covered.
        const clampX = (x) => Math.max(left + 4, Math.min(x, right - cw - 4));
        const clampY = (y) => Math.max(top + 4, Math.min(y, bottom - ch - 4));
        const xs = [clampX(box.x), clampX(box.x + box.w - cw), clampX(box.x + box.w / 2 - cw / 2)];
        const candidates = [
          { x: box.x + box.w + GAP, y: clampY(box.y) },             // right
          { x: box.x - cw - GAP, y: clampY(box.y) },                // left
          ...xs.map((x) => ({ x, y: box.y + box.h + GAP })),        // below
          ...xs.map((x) => ({ x, y: box.y - ch - GAP })),           // above
        ];
        for (let k = 1; k <= 8; k++) {                              // further below / above
          for (const x of xs) {
            candidates.push({ x, y: box.y + box.h + GAP + k * 28 });
            candidates.push({ x, y: box.y - ch - GAP - k * 28 });
          }
        }
        const inView = (p) => p.x >= left && p.x + cw <= right && p.y >= top && p.y + ch <= bottom;
        const rectAt = (p) => ({ x: p.x, y: p.y, w: cw, h: ch });
        const free = (p) => !obstacles.some((o) => overlaps(o, rectAt(p)));
        const cost = (p, i) => {
          const r = rectAt(p);
          const covered = content.reduce((s, o) => s + overlapArea(o, r), 0);
          const dist = Math.hypot(p.x + cw / 2 - (box.x + box.w / 2), p.y + ch / 2 - (box.y + box.h / 2));
          return covered + dist * 0.5 + i; // cover as little as possible, then stay close
        };
        let pos = candidates
          .map((p, i) => ({ p, i }))
          .filter(({ p }) => inView(p) && free(p))
          .sort((a, b) => cost(a.p, a.i) - cost(b.p, b.i))[0]?.p;
        if (!pos) {
          pos = { x: clampX(box.x), y: clampY(box.y + box.h + GAP) };
          for (let i = 0; i < 60 && !free(pos); i++) pos.y = clampY(pos.y + 12);
        }
        c.style.left = pos.x + 'px'; c.style.top = pos.y + 'px';
        if (!free(pos)) {
          problems.push({ code: it.code, reason: 'no free spot: callout overlaps another box; annotate fewer items or use a larger viewport' });
        }
        const rect = { x: pos.x, y: pos.y, w: cw, h: ch };
        obstacles.push(rect);
        calloutRect = rect;

        // Guard 3: verify it really reads horizontally.
        const lines = Math.round((ch - 16 - 4) / (FONT_PX * LINE));
        if (cw < Math.min(MIN_W, viewW - 16) - 1 || lines > MAX_LINES || ch > cw * 1.2) {
          problems.push({ code: it.code, width: cw, height: ch, lines,
            reason: lines > MAX_LINES ? 'label too long: shorten it (max ~60 characters)'
                                      : 'callout too narrow / vertical text' });
        }
        if (pos.x < left || pos.x + cw > right || pos.y < top || pos.y + ch > bottom) {
          problems.push({ code: it.code, reason: 'callout outside the visible area' });
        }

        const fx = Math.max(box.x, Math.min(rect.x + cw / 2, box.x + box.w));
        const fy = Math.max(box.y, Math.min(rect.y + ch / 2, box.y + box.h));
        const cx = Math.max(rect.x, Math.min(fx, rect.x + cw));
        const cy = Math.max(rect.y, Math.min(fy, rect.y + ch));
        const len = Math.hypot(cx - fx, cy - fy);
        if (len > 2) {
          const line = make('line', {
            left: fx + 'px', top: fy - 1 + 'px', width: len + 'px', opacity: primary ? '0.9' : '0.5',
            transform: `rotate(${Math.atan2(cy - fy, cx - fx)}rad)`,
          });
          shadow.insertBefore(line, style.nextSibling); // under frames and callouts
        }
      }
      if (box.y + box.h < top || box.y > bottom || box.x + box.w < left || box.x > right) {
        problems.push({ code: it.code, reason: 'box is outside the captured area' });
      }
      drawn.push({ code: it.code, primary, box, callout: calloutRect });
    }
    measurer.remove();
    return { drawn, missing, layout_problems: problems };
  };
})();
