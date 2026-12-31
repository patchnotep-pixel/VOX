'use strict';
// 꾸미기 화면. 모자는 누르면 바로 쓰고, 스티커는 누르면 붙는다. 붙은 스티커는 손가락으로 끌고, 돌리고, 키운다.
const dress = (() => {
  const $ = id => document.getElementById(id), t = T.t; let tools, tab = 'hats', fingers = new Map(), grab = null, pinch = null;
  const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, x] of Object.entries(props)) k in e ? e[k] = x : e.setAttribute(k, x); e.append(...kids); return e; };
  const isOpen = () => $('dress').classList.contains('open'), v = () => settings.v;
  const coin = () => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); p.setAttribute('d', 'M12 3.5a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM9 12h6M12 9v6'); s.append(p); return s; };
  function draw() {
    const box = $('closet'), top = box.scrollTop, hat = v().hat || 'none';
    for (const b of $('dresstabs').children) b.setAttribute('aria-checked', b.dataset.tab === tab);
    $('dresstabs').style.setProperty('--i', tab === 'hats' ? 0 : 1);
    if (tab === 'hats') box.replaceChildren(el('div', {className: 'wearables hats', role: 'radiogroup', 'aria-label': t('hats')}, ...Object.keys(wear.HATS).map((name, i) => {
      const mine = store.owns('hat', name), cost = store.price('hat', name);
      const b = el('button', {type: 'button', role: 'radio', className: mine ? '' : 'locked', 'aria-checked': name === hat, 'aria-label': mine ? t('hat_' + name) : `${t('hat_' + name)}, ${t('st_cost', cost)}`}, el('i', {className: name === 'none' ? 'bare' : ''}), mine ? el('span', {textContent: t('hat_' + name)}) : el('span', {className: 'price'}, coin(), String(cost)));
      if (i) b.firstChild.style.backgroundPosition = `${(i - 1) % 5 * 25}% ${Math.floor((i - 1) / 5) * 50}%`;
      b.onclick = () => { if (!mine) { close(); store.open('vox'); return; } for (const x of b.parentNode.children) x.setAttribute('aria-checked', x === b); wear.put({hat: name, stickers: wear.keep()}); settings.put('hat', name); face.set('happy'); setTimeout(() => isOpen() && face.set('idle'), 1300); tools.layout(); };
      return b;
    })));
    else box.replaceChildren(el('p', {className: 'how', textContent: t(wear.list.length >= wear.MOST ? 'stickfull' : 'stickhow', wear.MOST)}), ...wear.SETS.flatMap((set, n) => [el('h2', {textContent: t('set_' + set)}), el('div', {className: 'wearables'}, ...wear.STICKERS.slice(n * 10, n * 10 + 10).map((id, i) => {
      const b = el('button', {type: 'button', 'aria-label': t('stick') + ' ' + id}, el('i'));
      b.firstChild.style.backgroundPosition = `${i / 9 * 100}% ${n * 25}%`; b.onclick = () => { if (wear.add(id, face.now) >= 0) save(); else draw(); }; return b;
    }))]));
    box.scrollTop = top; $('bare').hidden = hat === 'none' && !wear.list.length;
  }
  function save() { settings.put('stickers', wear.keep()); $('bare').hidden = (v().hat || 'none') === 'none' && !wear.list.length; }
  function open() {
    draw(); face.posing(true); face.set('idle'); $('dress').classList.add('open'); $('dress').setAttribute('aria-hidden', 'false'); $('closet').scrollTop = 0; document.body.classList.add('deep'); document.body.classList.remove('calm'); tools.layout(); $('dressshut').focus({preventScroll: true});
  }
  function close() {
    if (!isOpen()) return;
    wear.picked = -1; face.posing(false); fingers.clear(); grab = pinch = null; $('dress').classList.remove('open'); $('dress').setAttribute('aria-hidden', 'true'); document.body.classList.remove('deep'); tools.layout(); tools.shield(); tools.rest(); $('more').focus({preventScroll: true});
  }
  // ---------------------------------------------- 손가락
  const two = () => { const [a, b] = [...fingers.values()]; return {d: Math.hypot(a.x - b.x, a.y - b.y), a: Math.atan2(b.y - a.y, b.x - a.x)}; };
  const size = s => Math.max(.3, Math.min(3, s));
  function down(e) {
    if (!isOpen() || e.target.closest('#dress')) return;
    e.preventDefault(); e.stopPropagation(); tools.stir(); fingers.set(e.pointerId, {x: e.clientX, y: e.clientY});
    if (fingers.size === 2 && wear.list[wear.picked]) { const k = wear.list[wear.picked]; pinch = {...two(), s: k.s, r: k.r}; grab = null; return; }
    if (fingers.size > 1) return;
    const p = face.spot(e.clientX, e.clientY), h = wear.hit(p.x, p.y, p.unit); if (!h) { wear.picked = -1; return; }
    if (h.part === 'off') { wear.remove(h.i); save(); return; }
    wear.picked = h.i; const k = wear.list[h.i], c = wear.at(k);
    grab = h.part === 'turn' ? {turn: true, d: Math.hypot(p.x - c.x, p.y - c.y), a: Math.atan2(p.y - c.y, p.x - c.x), s: k.s, r: k.r} : {dx: c.x - p.x, dy: c.y - p.y};
  }
  function move(e) {
    if (!fingers.has(e.pointerId)) return;
    e.preventDefault(); e.stopPropagation(); fingers.set(e.pointerId, {x: e.clientX, y: e.clientY}); const k = wear.list[wear.picked]; if (!k) return;
    if (pinch && fingers.size === 2) { const n = two(); k.s = size(pinch.s * n.d / Math.max(20, pinch.d)); k.r = pinch.r + n.a - pinch.a; return; }
    if (!grab) return;
    const p = face.spot(e.clientX, e.clientY);
    if (grab.turn) { const c = wear.at(k); k.s = size(grab.s * Math.hypot(p.x - c.x, p.y - c.y) / Math.max(10, grab.d)); k.r = grab.r + Math.atan2(p.y - c.y, p.x - c.x) - grab.a; } else wear.moveTo(wear.picked, p.x + grab.dx, p.y + grab.dy);
  }
  function up(e) { if (!fingers.delete(e.pointerId)) return; e.stopPropagation(); if (fingers.size < 2) pinch = null; if (!fingers.size) { grab = null; if (wear.list.length) save(); } }
  function init(x) {
    tools = x; $('dressshut').onclick = close; $('dresstabs').onclick = e => { const b = e.target.closest('button'); if (b && b.dataset.tab !== tab) { tab = b.dataset.tab; $('closet').scrollTop = 0; draw(); } };
    $('bare').onclick = () => { wear.clear(); wear.put({hat: 'none', stickers: ''}); settings.put('hat', 'none'); settings.put('stickers', ''); draw(); tools.layout(); };
    for (const [n, f] of [['pointerdown', down], ['pointermove', move], ['pointerup', up], ['pointercancel', up]]) document.addEventListener(n, f, {capture: true, passive: false});
    document.addEventListener('click', e => { if (isOpen() && !e.target.closest('#dress')) { e.preventDefault(); e.stopPropagation(); } }, true);
    document.addEventListener('touchmove', e => { if (isOpen() && !e.target.closest('#dress')) e.preventDefault(); }, {passive: false});
    addEventListener('keydown', e => { if (!isOpen()) return; if (e.key === 'Escape') close(); else if ((e.key === 'Delete' || e.key === 'Backspace') && wear.picked >= 0) { wear.remove(wear.picked); save(); } });
  }
  return {init, open, close, isOpen, draw: () => isOpen() && !fingers.size && draw()};
})();
