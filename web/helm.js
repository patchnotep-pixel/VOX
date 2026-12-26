'use strict';
// 폰으로 PC 조종하기. 톡 = 클릭, 꾹 = 오른쪽 클릭, 꾹 누른 채 끌기 = 드래그, 두 손가락 = 스크롤, 벌리기 = 확대. 화면의 크기와 자리는 pc.js가 안다.
const helm = (() => {
  const $ = id => document.getElementById(id), body = document.body, now = () => performance.now(), glass = $('glass'), typer = $('typer');
  const HOLD = 400, SLOP = 9, TWICE = 340;
  let io, on = false, held = false;

  // ------------------------------------------------ 보내기. 움직임은 화면이 그려질 때마다 한 번, 누르는 건 바로
  let queue = [], frame = 0;
  const short = a => a.map(v => typeof v === 'number' ? Math.round(v * 1e5) / 1e5 : v);
  function push(...acts) {
    let now_ = false;
    for (const a of acts) {
      const z = queue.at(-1);
      if (a[0] === 'move' && z?.[0] === 'move') queue[queue.length - 1] = a;
      else if (a[0] === 'roll' && z?.[0] === 'roll') { z[1] += a[1]; z[2] += a[2]; }
      else queue.push(a);
      now_ ||= a[0] !== 'move' && a[0] !== 'roll';
    }
    if (now_) flush(); else frame ||= requestAnimationFrame(flush);
  }
  function flush() { cancelAnimationFrame(frame); frame = 0; while (queue.length) io.send({t: 'hand', a: queue.splice(0, 60).map(short)}); }

  // ------------------------------------------------ 손짓
  const hands = new Map(); let what = '', start = null, at = 0, timer = 0, pair = null, last = null, coast = 0, speed = [];
  const far = (a, b) => Math.hypot(a.x - b.x, a.y - b.y), other = id => [...hands].find(([k]) => k !== id)?.[1];
  function ring(p, kind) { const r = $('touch'); r.className = ''; if (!p) return; void r.offsetWidth; const s = io.seat(p); r.style.left = s.x + 'px'; r.style.top = s.y + 'px'; r.className = kind; }
  function down(e) {
    e.preventDefault(); cancelAnimationFrame(coast); coast = 0; tip(false);
    try { glass.setPointerCapture(e.pointerId); } catch { /* 벌써 뗐다 */ }
    const p = io.local(e);
    if (e.pointerType === 'mouse') { const s = io.where(p); if (s) { hands.set(e.pointerId, p); what = 'mouse'; push(['down', ...s, ['left', 'middle', 'right'][e.button] || 'left']); } return; }
    hands.set(e.pointerId, p);
    if (hands.size === 1) { what = 'press'; start = p; at = now(); clearTimeout(timer); timer = setTimeout(arm, HOLD); }
    else if (hands.size === 2 && what !== 'drag') { clearTimeout(timer); ring(null); const o = other(e.pointerId); what = 'two'; at = now(); pair = {x: (p.x + o.x) / 2, y: (p.y + o.y) / 2, far: far(p, o)}; speed = []; }
  }
  function arm() { const s = what === 'press' && io.where(start); if (!s) return; what = 'armed'; push(['move', ...s]); ring(start, 'hold'); }
  function move(e) {
    const p = io.local(e), was = hands.get(e.pointerId);
    if (e.pointerType === 'mouse') { const s = io.where(p, !!was); if (s) push(['move', ...s]); return; }
    if (!was) return;
    hands.set(e.pointerId, p);
    if (what === 'press') { if (far(p, start) < SLOP) return; clearTimeout(timer); what = io.zoomed() ? 'pan' : 'hover'; }
    if (what === 'armed') { if (far(p, start) < SLOP) return; what = 'drag'; ring(null); push(['down', ...io.where(start, true), 'left']); edge(); }
    if (what === 'pan') io.slide(p.x - was.x, p.y - was.y);
    else if (what === 'hover' || what === 'drag') push(['move', ...io.where(p, true)]);
    else if (hands.size === 2) both(p, was, other(e.pointerId));
  }
  function both(p, was, o) {
    const mid = q => ({x: (q.x + o.x) / 2, y: (q.y + o.y) / 2}), a = mid(was), b = mid(p);
    if (what === 'two') {
      const wide = Math.abs(far(p, o) - pair.far), gone = far(b, pair);
      if (wide > 24 && wide > gone * 1.2) what = 'pinch';
      else if (gone > 8) { what = 'scroll'; pair.up = Math.abs(b.y - pair.y) > Math.abs(b.x - pair.x) * 1.4; push(['move', ...io.where(pair, true)]); }
      else return;
    }
    if (what === 'pinch') { io.slide(b.x - a.x, b.y - a.y); io.by(b, far(p, o) / (far(was, o) || 1)); }
    else if (what === 'scroll') { const s = io.scale(), dx = pair.up ? 0 : (a.x - b.x) / s.w, dy = (a.y - b.y) / s.h; speed.push([now(), dx, dy]); push(['roll', dx, dy]); }
  }
  function up(e) {
    const p = hands.get(e.pointerId) && io.local(e), lost = e.type !== 'pointerup'; if (!p) return;
    hands.delete(e.pointerId);
    if (what === 'mouse') { push(['up', ...io.where(p, true), ['left', 'middle', 'right'][e.button] || 'left']); what = ''; return; }
    if (hands.size) { if (what === 'scroll') glide(); if (what !== 'drag') what = what === 'two' && now() - at < 300 && !lost ? 'both' : 'done'; return; }
    clearTimeout(timer);
    if (what === 'press' && !lost) tap(start);
    else if (what === 'armed') { ring(null); const s = io.where(start, true); if (!lost) push(['click', ...s, 'right']); }
    else if (what === 'drag') push(['up', ...io.where(p, true), 'left']);
    else if (what === 'both') { const s = io.where(pair); if (s) { ring(pair, 'tap'); push(['click', ...s, 'right']); } }
    what = ''; io.settle();
  }
  function tap(p) {      // 이어서 치면 같은 자리로 보내야 PC가 더블 클릭으로 안다
    let s = io.where(p); if (!s) return;
    if (last && now() - last.at < TWICE && far(p, last.p) < 34) s = last.s;
    last = {at: now(), p, s}; io.aim(s); push(['click', ...s, 'left']); ring(p, 'tap');
  }
  function glide() {     // 손을 떼도 조금 더 미끄러진다
    const t = now(), near = speed.filter(v => t - v[0] < 90), span = Math.max(30, t - (near[0]?.[0] || t)) / 1000; let vx = near.reduce((n, v) => n + v[1], 0) / span, vy = near.reduce((n, v) => n + v[2], 0) / span, before = t;
    if (Math.hypot(vx, vy) < .3) { push(['still']); return; }
    vx = Math.max(-6, Math.min(6, vx)); vy = Math.max(-6, Math.min(6, vy));
    (function step() { const n = now(), dt = Math.min(.05, (n - before) / 1000); before = n; push(['roll', vx * dt, vy * dt]); const k = Math.exp(-dt * 3.4); vx *= k; vy *= k; if (on && Math.hypot(vx, vy) > .04) coast = requestAnimationFrame(step); else { coast = 0; push(['still']); } })();
  }
  function edge() {      // 확대한 채로 끌다가 가장자리에 닿으면 화면이 따라 움직인다
    const p = [...hands.values()][0]; if (what !== 'drag' || !p) return;
    if (io.zoomed()) { const a = io.room(), over = (v, most) => Math.abs(v) > most / 2 - 30 ? -Math.sign(v) * 6 : 0, dx = over(p.x, a.w), dy = over(p.y, a.h); if (dx || dy) { io.slide(dx, dy); push(['move', ...io.where(p, true)]); } }
    requestAnimationFrame(edge);
  }
  function wheel(e) { const s = io.scale(), k = e.deltaMode ? 32 : 1; if (e.ctrlKey) io.by(io.local(e), Math.exp(-e.deltaY / 120)); else push(['roll', e.deltaX * k / s.w, e.deltaY * k / s.h]); }

  // ------------------------------------------------ 글자. 숨은 칸에 치는 것을 앞서 보낸 것과 견줘 달라진 만큼만 보낸다. 받침이 더 붙을 수 있는 한글 한 글자는 잠깐 붙들어 둔다
  const FILL = '\u200b'.repeat(12), JAMO = 'ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔㅁㄴㅇㄹㅎㅗㅓㅏㅣㅋㅌㅊㅍㅠㅜㅡㅃㅉㄸㄲㅆㅒㅖ', QWER = 'qwertyuiopasdfghjklzxcvbnmqwertop', mods = new Set();
  let sent = FILL, open = false, late = 0, shown = '';
  const units = t => [...t].length;
  function fresh() { typer.value = sent = FILL; }
  function read(all) {
    clearTimeout(late); const v = typer.value, tail = v.at(-1) || '';
    if (mods.size) { const c = [...v.slice(sent.length)].at(-1), k = c && (JAMO.includes(c) ? QWER[JAMO.indexOf(c)] : c.toLowerCase()); if (k) { key(k); return; } }
    const wait = !all && /[\u3131-\u318e\uac00-\ud7a3]/.test(tail), want = wait ? v.slice(0, -1) : v; let i = 0; const most = Math.min(want.length, sent.length);
    while (i < most && want[i] === sent[i]) i++;
    if (i && /[\ud800-\udbff]/.test(want[i - 1])) i--;
    const cut = units(sent.slice(i)), add = want.slice(i).replaceAll('\u200b', '');
    if (cut || add) push(['text', add, Math.min(200, cut)]);
    sent = want; echo((v.replaceAll('\u200b', '').split('\n').at(-1) || '').slice(-26));
    if (wait) late = setTimeout(() => read(true), 420);
    else if (/\n$/.test(v) || v.length < FILL.length || v.length > 240) fresh();
  }
  function echo(text) { if (text === shown) return; shown = text; $('echo').textContent = text; }
  function key(name) {
    if (typer.value !== sent && !mods.size) read(true);
    push(['keys', [...mods, name].join('+')]); mods.clear(); fresh(); echo(''); marks();
  }
  function marks() { for (const b of document.querySelectorAll('#row [data-mod]')) b.classList.toggle('on', mods.has(b.dataset.mod)); }
  typer.addEventListener('input', () => read(false));
  typer.addEventListener('keydown', e => {
    const plain = {Enter: 'enter', Tab: 'tab', Escape: 'esc', ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down', Home: 'home', End: 'end', PageUp: 'pageup', PageDown: 'pagedown', Delete: 'delete'}[e.key];
    if (e.isComposing) return;
    if (plain) { e.preventDefault(); if (e.shiftKey) mods.add('shift'); if (e.ctrlKey || e.metaKey) mods.add('ctrl'); if (e.altKey) mods.add('alt'); key(plain); }
    else if ((e.ctrlKey || e.metaKey) && /^Key[A-Z]$/.test(e.code)) { e.preventDefault(); mods.add('ctrl'); if (e.shiftKey) mods.add('shift'); key(e.code[3].toLowerCase()); }
  });
  typer.addEventListener('focus', () => { open = true; body.setAttribute('data-typing', ''); fresh(); echo(''); io.layout(); });
  typer.addEventListener('blur', () => { if (!open) return; if (typer.value !== sent) read(true); open = false; mods.clear(); marks(); body.removeAttribute('data-typing'); io.layout(); });
  for (const e of ['pointerdown', 'mousedown', 'touchstart']) $('row').addEventListener(e, x => { if (e !== 'touchstart' && x.target.closest('button')) x.preventDefault(); }, {passive: e === 'touchstart'});
  let again = 0; const once = b => { if (b.dataset.mod) { if (typer.value !== sent) read(true); mods.has(b.dataset.mod) ? mods.delete(b.dataset.mod) : mods.add(b.dataset.mod); marks(); } else if (b.dataset.key) key(b.dataset.key); else if (b.id === 'hidekeys') typer.blur(); };
  $('row').addEventListener('pointerdown', e => { const b = e.target.closest('button'); if (!b) return; clearTimeout(again); if (/^(left|right|up|down)$/.test(b.dataset.key)) again = setTimeout(function more() { b.dataset.more = 1; key(b.dataset.key); again = setTimeout(more, 70); }, 420); });
  for (const e of ['pointerup', 'pointercancel', 'pointerleave']) $('row').addEventListener(e, () => clearTimeout(again));
  $('row').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.more) { delete b.dataset.more; return; } once(b); });

  // ------------------------------------------------ 옆 단추들
  $('deck').addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return; tip(false);
    if (b.id === 'keysup') { open = true; body.setAttribute('data-typing', ''); io.layout(); typer.focus({preventScroll: true}); }
    else if (b.id === 'letgo') { stop(); io.close(); } else if (b.dataset.key) key(b.dataset.key);
  });
  $('goon').onclick = () => io.tell({t: 'helm-go'});
  let hush = 0; function note(text, ms = 3200) { const e = $('toast'); clearTimeout(hush); e.textContent = text; e.classList.toggle('on', !!text); if (text) hush = setTimeout(() => e.classList.remove('on'), ms); }
  let seen = 0; function tip(show) { $('how').classList.toggle('on', show); }

  function start_() { if (on) return; on = true; body.setAttribute('data-helm', ''); fresh(); io.layout(); if (seen++ < 1) { tip(true); setTimeout(() => tip(false), 7000); } }
  function end() { if (!on) return; on = false; held = false; typer.blur(); hands.clear(); clearTimeout(timer); cancelAnimationFrame(coast); coast = 0; queue = []; what = ''; ring(null); tip(false); body.removeAttribute('data-helm'); body.removeAttribute('data-typing'); open = false; io.layout(); }
  function stop() { if (!on) return; flush(); io.tell({t: 'helm-off'}); end(); }
  return {
    init(x) { io = x; glass.addEventListener('contextmenu', e => { if (on) e.preventDefault(); }); glass.addEventListener('touchstart', e => { if (on && !e.target.closest('button,textarea')) e.preventDefault(); }, {passive: false}); },
    start: start_, end, stop, down, move, up, wheel, note, get on() { return on; }, get typing() { return open; },
    hold(v) { held = v; body.toggleAttribute('data-held', v); }, get held() { return held; },
  };
})();
