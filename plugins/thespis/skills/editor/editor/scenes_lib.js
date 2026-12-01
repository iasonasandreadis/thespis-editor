// Ready-made scenes for editor/anim.py, from video 035 (approved 2026-12-01): drawn figures for types of people,
// covers popping in one after another, a calendar with days crossed off. editor/tools/scenes.py prepends SPEC (each
// scene's settings, with images as data URIs) and renders them. The caption look: white strokes and text with a round
// black outline. Every frame is a pure function of t (anim_lib.js helpers: clamp, seg, lerp, pop, h, abs, E).
const NS = 'http://www.w3.org/2000/svg';
function svgRoot(root, w, hh) {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('width', w); s.setAttribute('height', hh);
  Object.assign(s.style, {position: 'absolute', left: 0, top: 0, overflow: 'visible'});
  root.appendChild(s); return s;
}
// one stroke drawn with an outline: black underneath, white on top; p = how much of it is drawn (0..1)
function stroke(s, d, p, w = 12) {
  if (p <= 0) return;
  for (const [col, sw] of [['#000', w + 9], ['#fff', w]]) {
    const e = document.createElementNS(NS, 'path');
    e.setAttribute('d', d); e.setAttribute('pathLength', 1);
    Object.assign(e.style, {fill: 'none', stroke: col, strokeWidth: sw, strokeLinecap: 'round', strokeLinejoin: 'round',
      strokeDasharray: 1, strokeDashoffset: 1 - clamp(p)});
    s.appendChild(e);
  }
}
function shape(s, d, o, fill = '#fff') {  // a filled prop (phone, box, crown, bag), faded in
  if (o <= 0) return;
  const e = document.createElementNS(NS, 'path');
  e.setAttribute('d', d);
  Object.assign(e.style, {fill, stroke: '#000', strokeWidth: 6, strokeLinejoin: 'round', opacity: clamp(o), paintOrder: 'stroke'});
  s.appendChild(e);
}
const circ = (x, y, r) => `M ${x - r} ${y} a ${r} ${r} 0 1 0 ${2 * r} 0 a ${r} ${r} 0 1 0 ${-2 * r} 0`;
// A stick figure, from the least to the most (035: the aspiring, determined and locked-in founder):
// kind 1 small, holding a phone; 2 taller, carrying a shipped box; 3 tallest, crown, fist up, money bag.
// kind 0: a plain figure. (cx, by) = centre x and the feet line; q = 0..1 how much is drawn.
function figure(s, kind, cx, by, q) {
  const H = [210, 190, 230, 272][kind], r = [22, 21, 23, 25][kind];
  const hy = by - H + r, neck = hy + r, hip = by - H * 0.42, sh = neck + H * 0.1, L = H * 0.16;
  const st = (i, n) => clamp(q * n - i);  // the i-th of n strokes
  const N = 7;
  stroke(s, circ(cx, hy, r), st(0, N));
  stroke(s, `M ${cx} ${neck} L ${cx} ${hip}`, st(1, N));
  stroke(s, `M ${cx} ${hip} L ${cx - H * 0.13} ${by}`, st(2, N));
  stroke(s, `M ${cx} ${hip} L ${cx + H * 0.13} ${by}`, st(3, N));
  const po = st(6, N);
  if (kind === 1) {   // left arm down, right arm bent up holding a phone in front of the face
    stroke(s, `M ${cx} ${sh} L ${cx - L} ${sh + L * 1.1}`, st(4, N));
    stroke(s, `M ${cx} ${sh} L ${cx + L * 0.9} ${sh + L * 0.55} L ${cx + L * 1.05} ${sh - L * 0.35}`, st(5, N));
    const px = cx + L * 1.05, py = sh - L * 0.35;
    shape(s, `M ${px - 9} ${py - 34} h 22 a 4 4 0 0 1 4 4 v 34 a 4 4 0 0 1 -4 4 h -22 a 4 4 0 0 1 -4 -4 v -34 a 4 4 0 0 1 4 -4 z`, po * 3);
  } else if (kind === 2) {  // both arms forward holding a taped box
    const bx = cx + L * 0.55, byy = sh + L * 0.55;
    stroke(s, `M ${cx} ${sh} L ${bx} ${byy}`, st(4, N));
    stroke(s, `M ${cx} ${sh} L ${bx + 6} ${byy - 10}`, st(5, N));
    shape(s, `M ${bx - 4} ${byy - 34} h 62 v 54 h -62 z`, po * 3, '#fff');
    if (po > 0) stroke(s, `M ${bx + 27} ${byy - 34} v 54`, po * 3, 4);
  } else if (kind === 3) {  // fist up (winner), money bag in the other hand, crown on the head
    stroke(s, `M ${cx} ${sh} L ${cx - L * 0.9} ${sh - L * 0.5} L ${cx - L * 1.0} ${sh - L * 1.35}`, st(4, N));
    stroke(s, `M ${cx} ${sh} L ${cx + L} ${sh + L * 1.0}`, st(5, N));
    const kx = cx, ky = hy - r - 4;
    shape(s, `M ${kx - 24} ${ky} L ${kx - 28} ${ky - 30} L ${kx - 12} ${ky - 14} L ${kx} ${ky - 34} L ${kx + 12} ${ky - 14} L ${kx + 28} ${ky - 30} L ${kx + 24} ${ky} Z`, po * 3, '#FFE100');
    const mx = cx + L * 1.15, my = sh + L * 1.0 + 26;
    shape(s, `M ${mx - 10} ${my - 26} L ${mx + 10} ${my - 26} L ${mx + 6} ${my - 18} C ${mx + 34} ${my - 8}, ${mx + 30} ${my + 24}, ${mx} ${my + 24} C ${mx - 30} ${my + 24}, ${mx - 34} ${my - 8}, ${mx - 6} ${my - 18} Z`, po * 3, '#fff');
    if (po > 0) {
      const tx = document.createElementNS(NS, 'text');
      tx.setAttribute('x', mx); tx.setAttribute('y', my + 8); tx.setAttribute('text-anchor', 'middle');
      Object.assign(tx.style, {fontFamily: 'Captions', fontWeight: 500, fontSize: '28px', fill: '#000', opacity: clamp(po * 3)});
      tx.textContent = '$'; s.appendChild(tx);
    }
  } else {  // arms down
    stroke(s, `M ${cx} ${sh} L ${cx - L} ${sh + L * 1.2}`, st(4, N));
    stroke(s, `M ${cx} ${sh} L ${cx + L} ${sh + L * 1.2}`, st(5, N));
  }
}
const DRAW = 0.42;  // seconds to draw one figure
const SCENES = {};
const KINDS = {
  // figures: [{kind, x, at, pulse}] drawn in at `at` s at x (the spot the creator points to), feet on the box's bottom;
  // `pulse` (optional) makes one pop a little when it's named
  figures: (c) => ({dur: c.dur, draw(t, root, hh) {
    const s = svgRoot(root, 1080, hh);
    c.items.forEach((it) => {
      const H = [210, 190, 230, 272][it.kind || 0], cx = it.x, cy = hh - 14 - H / 2;
      const u = it.pulse == null ? 0 : seg(t, it.pulse, it.pulse + 0.36), k = 1 + 0.2 * Math.sin(Math.PI * u);
      const g = document.createElementNS(NS, 'g');
      g.setAttribute('transform', `translate(${cx} ${cy}) scale(${k}) translate(${-cx} ${-cy})`);
      s.appendChild(g);
      figure(g, it.kind || 0, cx, hh - 14, (t - (it.at || 0)) / DRAW);
    });
  }}),
  // covers (books, apps, posters): images popping in one after another, a row centred on `x` (default the middle)
  covers: (c) => ({dur: c.dur, draw(t, root, hh) {
    const n = c.images.length, ch = c.cover_h || 196, step = c.step || Math.min(104, 900 / Math.max(1, n)),
      w0 = Math.round(ch * 0.68), cx = c.x || 540, x0 = cx - ((n - 1) * step + w0) / 2;
    c.images.forEach((src, i) => {
      const p = pop(t, (c.at || 0) + i * (c.gap || 0.07), 0.24);
      if (p.o <= 0) return;
      root.appendChild(h('img', {position: 'absolute', left: (x0 + i * step) + 'px', top: (hh - ch - 10 + (i % 2) * 6) + 'px',
        height: ch + 'px', opacity: p.o, transform: `scale(${p.s}) rotate(${(i % 2 ? 3 : -3)}deg)`,
        outline: '3px solid #000'}, [], {src}));
    });
  }}),
  // calendar: a month (`month`, `year`, `days`, `first`: weekday of the 1st, 0 = Sunday) with days crossed off one
  // after another from `from` to `to`, `step` s apart
  calendar: (c) => ({dur: c.dur, draw(t, root, hh) {
    const W = 430, H = 300, x0 = (c.x || 540) - W / 2, y0 = hh - H - 8, cw = 56, rh = 38, gx = x0 + (W - 7 * cw) / 2;
    const box = abs(x0, y0, W, H, {background: '#fff', borderRadius: '24px', opacity: clamp(t / 0.1),
      border: '4px solid #000', boxSizing: 'border-box'});
    root.appendChild(box);
    box.appendChild(abs(24, 10, null, null, {fontFamily: 'Captions', fontWeight: 500, fontSize: '34px', color: '#111'},
      [c.month + ' ', h('span', {color: '#9a9a9a'}, [String(c.year || '')])]));
    'SMTWTFS'.split('').forEach((d, i) => box.appendChild(abs(gx - x0 + i * cw, 56, cw, 24, {textAlign: 'center',
      fontFamily: 'Captions', fontSize: '18px', color: '#9a9a9a'}, [d])));
    const s = document.createElementNS(NS, 'svg'); s.setAttribute('width', W); s.setAttribute('height', H);
    Object.assign(s.style, {position: 'absolute', left: 0, top: 0});
    const first = c.first || 0, from = c.from || 1, to = c.to || c.days || 30;
    for (let d = 1; d <= (c.days || 30); d++) {
      const slot = d - 1 + first, col = slot % 7, row = Math.floor(slot / 7), cx = gx - x0 + col * cw + cw / 2, cy = 98 + row * rh;
      box.appendChild(abs(cx - cw / 2, cy - 15, cw, 30, {textAlign: 'center', fontFamily: 'Captions', fontSize: '23px',
        color: '#111', lineHeight: '30px'}, [String(d)]));
      if (d < from || d > to) continue;
      const xa = (t - (0.1 + (d - from) * (c.step || 0.05))) / 0.08;
      if (xa > 0) {
        const r = 13, k = lerp(1.35, 1, E.out(clamp(xa)));
        [[-1, -1, 1, 1], [1, -1, -1, 1]].forEach(([a, b, e, f]) => {
          const l = document.createElementNS(NS, 'line');
          l.setAttribute('x1', cx + a * r * k); l.setAttribute('y1', cy + b * r * k);
          l.setAttribute('x2', cx + e * r * k); l.setAttribute('y2', cy + f * r * k);
          Object.assign(l.style, {stroke: '#E0352B', strokeWidth: 4, strokeLinecap: 'round', opacity: clamp(xa * 3)});
          s.appendChild(l);
        });
      }
    }
    box.appendChild(s);
  }}),
};
for (const [name, c] of Object.entries(SPEC)) SCENES[name] = KINDS[c.type](c);
