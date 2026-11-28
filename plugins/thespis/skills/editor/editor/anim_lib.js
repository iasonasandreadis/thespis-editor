// Shared motion-graphics helpers for editor/anim.py. Everything is a pure function of time t (seconds).
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const seg = (t, a, b) => clamp((t - a) / (b - a));                 // 0..1 progress of t through [a, b]
const lerp = (a, b, p) => a + (b - a) * p;
const E = {
  out: p => 1 - Math.pow(1 - p, 3),
  inOut: p => p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2,
  back: p => { const c = 1.70158, c3 = c + 1; return 1 + c3 * Math.pow(p - 1, 3) + c * Math.pow(p - 1, 2); },
  elastic: p => p === 0 || p === 1 ? p : Math.pow(2, -10 * p) * Math.sin((p * 10 - .75) * (2 * Math.PI / 3)) + 1,
};
// pop-in (scale + fade) between [a, a+d]; returns {o, s}
const pop = (t, a, d = .28) => { const p = seg(t, a, a + d); return { o: clamp(p * 2.5), s: lerp(.86, 1, E.back(p)) }; };
// fade/scale-out near the end of a scene
const leave = (t, dur, d = .14) => { const p = seg(t, dur - d, dur); return { o: 1 - p, s: 1 - .04 * p }; };

const PAL = {
  ink: '#0E1116', sub: '#5B6472', line: 'rgba(14,17,22,.08)', card: '#FFFFFF', soft: '#F3F5F8',
  blue: '#2F6BFF', violet: '#8B5CF6', green: '#12B76A', red: '#F04438', amber: '#F79009', gold: '#F5B400',
};

function h(tag, style = {}, kids = [], attrs = {}) {
  const e = document.createElement(tag);
  Object.assign(e.style, style);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  for (const k of [].concat(kids)) if (k != null) e.append(k instanceof Node ? k : document.createTextNode(k));
  return e;
}
const abs = (x, y, w, hh, style = {}, kids = []) =>
  h('div', { position: 'absolute', left: x + 'px', top: y + 'px', width: w == null ? 'auto' : w + 'px',
             height: hh == null ? 'auto' : hh + 'px', ...style }, kids);
const tf = (o, s = 1, extra = '') => ({ opacity: o, transform: `scale(${s}) ${extra}` });

function card(x, y, w, hh, style = {}, kids = []) {
  return abs(x, y, w, hh, { background: PAL.card, borderRadius: '30px', boxShadow:
    '0 22px 60px rgba(0,0,0,.34), 0 3px 10px rgba(0,0,0,.18)', border: `1px solid ${PAL.line}`,
    boxSizing: 'border-box', overflow: 'hidden', ...style }, kids);
}
function text(x, y, s, size, weight = 650, color = PAL.ink, style = {}) {
  return abs(x, y, null, null, { fontSize: size + 'px', fontWeight: weight, color, letterSpacing: '-0.025em',
                                 whiteSpace: 'nowrap', lineHeight: 1.1, ...style }, [s]);
}
function pill(x, y, s, bg, fg = '#fff', size = 26, style = {}) {
  return abs(x, y, null, null, { background: bg, color: fg, fontSize: size + 'px', fontWeight: 750,
    padding: `${size * .38}px ${size * .7}px`, borderRadius: '999px', letterSpacing: '0.02em', whiteSpace: 'nowrap',
    lineHeight: 1, ...style }, [s]);
}
// horizontal meter; p = fill 0..1
function meter(x, y, w, p, color, hh = 30, style = {}) {
  return abs(x, y, w, hh, { background: '#E7EAF0', borderRadius: '999px', overflow: 'hidden', ...style }, [
    abs(0, 0, Math.max(0, w * clamp(p)), hh, { background: color, borderRadius: '999px',
      boxShadow: 'inset 0 -4px 0 rgba(0,0,0,.10)' })]);
}
function svg(x, y, size, inner, style = {}) {
  const e = abs(x, y, size, size, style);
  e.innerHTML = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke-linecap="round" ` +
    `stroke-linejoin="round">${inner}</svg>`;
  return e;
}
const ICON = {
  bell: c => `<path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15z" fill="${c}"/><path d="M10 20.5a2 2 0 0 0 4 0" stroke="${c}" stroke-width="2"/>`,
  key: c => `<circle cx="8" cy="12" r="4.2" stroke="${c}" stroke-width="2.6"/><path d="M12 12h9M18 12v3M21 12v2.5" stroke="${c}" stroke-width="2.6"/>`,
  bolt: c => `<path d="M13.5 2 4.5 13.5h6L9.5 22l9-11.5h-6z" fill="${c}"/>`,
  check: c => `<path d="M5 12.5 10 17.5 19 7" stroke="${c}" stroke-width="3.2"/>`,
  x: c => `<path d="M6 6l12 12M18 6 6 18" stroke="${c}" stroke-width="3.2"/>`,
  code: c => `<path d="M8.5 7 3.5 12l5 5M15.5 7l5 5-5 5" stroke="${c}" stroke-width="2.6"/>`,
  chat: c => `<path d="M4 5h16v10H9l-5 4z" fill="${c}"/>`,
  gift: c => `<rect x="3.5" y="9" width="17" height="11.5" rx="2" fill="${c}"/><rect x="2.5" y="6.5" width="19" height="4" rx="1.5" fill="${c}"/>` +
             `<path d="M12 6.5v14" stroke="#fff" stroke-width="2"/><path d="M12 6.5C10 2.5 6 3.5 7.5 6.5M12 6.5c2-4 6-3 4.5 0" stroke="${c}" stroke-width="1.8"/>`,
  send: c => `<path d="M4 12 20 4l-4 16-4-6.5z" fill="${c}"/>`,
};
function cursor(t) { return Math.floor(t * 2.2) % 2 === 0 ? 1 : 0; }   // blinking caret opacity
function typed(s, p) { return s.slice(0, Math.round(s.length * clamp(p))); }

// ---- v2 helpers: deterministic randomness, particles, battery, shards, glitch ----
function rng(seed) { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
// burst of n particles from (x, y) starting at t0; deterministic per seed
function burst(t, t0, x, y, n, colors, seed = 1, spread = 220, life = .7, size = 12, gravity = 380) {
  const p = (t - t0) / life; if (p <= 0 || p >= 1) return [];
  const r = rng(seed), out = [], dt = t - t0;
  for (let i = 0; i < n; i++) {
    const a = r() * Math.PI * 2, v = spread * (.4 + r() * .8), c = colors[i % colors.length], sz = size * (.5 + r());
    const px = x + Math.cos(a) * v * dt, py = y + Math.sin(a) * v * dt + .5 * gravity * dt * dt;
    out.push(abs(px - sz / 2, py - sz / 2, sz, sz * (r() > .5 ? 1 : .45), { background: c, borderRadius: r() > .6 ? '50%' : '3px',
      opacity: 1 - p * p, transform: `rotate(${r() * 360 + dt * 500}deg)` }));
  }
  return out;
}
// battery: level 0..1, x,y top-left, w,h body size; bites = [{x: 0..1, r}] removed chunks (from the top edge)
function battery(x, y, w, hh, level, color, label = '', style = {}, bites = []) {
  const lv = clamp(level), col = lv < .25 ? PAL.red : color;
  const mask = bites.length ? 'radial-gradient(circle at 0 0, transparent 0, #000 0)' : '';
  const fill = abs(10, 10 + (hh - 20) * (1 - lv), w - 20, (hh - 20) * lv, { background: col, borderRadius: '12px',
    boxShadow: 'inset 0 -8px 0 rgba(0,0,0,.12)' });
  const bodyKids = [fill];
  bites.forEach(b => bodyKids.push(abs(b.x * w - b.r, -b.r + (hh - 20) * (1 - lv) + 10, b.r * 2, b.r * 2,
    { background: '#fff', borderRadius: '50%' })));
  return abs(x, y, w + 18, hh, style, [
    abs(0, 0, w, hh, { border: `6px solid ${PAL.ink}`, borderRadius: '22px', boxSizing: 'border-box', background: '#fff',
      overflow: 'hidden' }, bodyKids),
    abs(w - 2, hh * .32, 16, hh * .36, { background: PAL.ink, borderRadius: '0 8px 8px 0' }),
    label ? abs(0, hh + 10, w, null, { textAlign: 'center', fontSize: '26px', fontWeight: 800, color: PAL.ink }, [label]) : null]);
}
// shatter a rectangle into triangular shards flying outward after t0
function shards(t, t0, x, y, w, hh, color, seed = 7, cols = 5, rows = 3) {
  const out = [], r = rng(seed), dt = Math.max(0, t - t0);
  for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) for (let k = 0; k < 2; k++) {
    const cx = (i + .5) / cols, cy = (j + .5) / rows, a = Math.atan2(cy - .5, cx - .5) + (r() - .5);
    const v = 300 + r() * 400, rot = (r() - .5) * 720;
    const poly = k ? `${i / cols * 100}% ${j / rows * 100}%, ${(i + 1) / cols * 100}% ${j / rows * 100}%, ${(i + 1) / cols * 100}% ${(j + 1) / rows * 100}%`
                   : `${i / cols * 100}% ${j / rows * 100}%, ${(i + 1) / cols * 100}% ${(j + 1) / rows * 100}%, ${i / cols * 100}% ${(j + 1) / rows * 100}%`;
    out.push(abs(x + Math.cos(a) * v * dt, y + Math.sin(a) * v * dt + 600 * dt * dt, w, hh, {
      background: color, clipPath: `polygon(${poly})`, opacity: clamp(1 - dt * 1.6),
      transform: `rotate(${rot * dt}deg)`, transformOrigin: `${cx * 100}% ${cy * 100}%` }));
  }
  return out;
}
// RGB-split glitch text
function glitch(x, y, s, size, t, amt) {
  const j = Math.sin(t * 73) * amt, k = Math.cos(t * 51) * amt;
  const base = { fontSize: size + 'px', fontWeight: 900, letterSpacing: '-0.03em', whiteSpace: 'nowrap', lineHeight: 1 };
  return abs(x, y, null, null, {}, [
    abs(j * 10, k * 3, null, null, { ...base, color: '#FF2D55', mixBlendMode: 'multiply', opacity: amt > .02 ? .9 : 0 }, [s]),
    abs(-j * 10, -k * 3, null, null, { ...base, color: '#00C2FF', mixBlendMode: 'multiply', opacity: amt > .02 ? .9 : 0 }, [s]),
    h('div', { ...base, color: PAL.ink, position: 'relative',
      clipPath: amt > .02 ? `inset(${(Math.sin(t * 97) * .5 + .5) * 40}% 0 ${(Math.cos(t * 83) * .5 + .5) * 30}% 0)` : 'none' }, [s]),
    amt > .02 ? null : null]);
}
