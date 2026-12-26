'use strict';
// PC에 다녀오기. 일이 생기면 복스가 화면 위로 뛰어 PC로 건너가고, 그동안 그 자리에 진짜 PC 화면이 보인다. 직접 만지는 건 helm.js.
const pc = (() => {
  const $ = id => document.getElementById(id), body = document.body, now = () => performance.now(), clip = (v, a, b) => Math.max(a, Math.min(b, v));
  const cv = $('face'), glass = $('glass'), art = $('art'), pen = art.getContext('2d', {alpha: false}), pill = $('away');
  let io, away = false, mine = false, can = false, big = false, ratio = 16 / 9, spot = null, hoping = false;      // mine: 내가 직접 열어 둔 화면, can: PIN을 다시 확인했는지, hoping: 조종하려고 허락을 기다리는지

  // ------------------------------------------------ 뛰어나가고 돌아오기
  let run = null, next = null;
  function hop(kind) {
    if (run) { next = kind; return; }
    const seat = (() => { const a = face.spot(0, 0), s = 1 / a.unit; return {x: -a.x * s, y: -a.y * s, s}; })(), top = -(seat.y + 330 * seat.s), t0 = now(), me = run = {};
    const put = (dy, sx, sy) => { cv.style.transform = `translateY(${dy.toFixed(1)}px) scale(${sx.toFixed(3)},${sy.toFixed(3)})`; };
    cv.style.transformOrigin = `${seat.x}px ${seat.y + 100 * seat.s}px`; cv.style.transition = 'none';
    if (kind === 'out') { face.set('happy'); face.look(0, -1.1); } else { body.classList.remove('gone'); face.set('surprised'); }
    const end = () => { run = null; cv.style.transform = ''; const n = next; next = null; if (kind === 'out') body.classList.add('gone'); else { cv.style.transition = ''; io.rest(); } if (n && n !== kind) hop(n); };
    (function step() {
      if (run !== me) return;
      const t = (now() - t0) / 1000;
      if (kind === 'out') {
        if (t < .34) { const k = Math.sin(Math.min(1, t / .27) * Math.PI / 2); put(0, 1 + .2 * k, 1 - .3 * k); }
        else if (t < .74) { const u = (t - .34) / .4, k = Math.min(1, u * 4); put(top * u ** 1.7, 1.2 - .42 * k, .7 + .75 * k); }
        else { end(); return; }
      } else if (t < .34) put(top * (1 - (t / .34) ** 1.8), .8, 1.4);
      else if (t < 1.05) { const u = t - .34, k = Math.exp(-u * 7) * Math.cos(u * 17); put(0, 1 + .24 * k, 1 - .36 * k); }
      else { end(); return; }
      requestAnimationFrame(step);
    })();
  }
  function trip(on, see, quick) {
    if (see !== undefined) can = see;
    if (away === on) return;
    away = on; body.toggleAttribute('data-away', on);
    if (on) { label(T.t('crossing')); if (quick) { cv.style.transition = 'none'; body.classList.add('gone'); } else { io.say(T.t('offto')); hop('out'); setTimeout(() => away && io.hushed(T.t('offto')), 1500); } }
    else { hop('in'); if (big && !mine) size(false); }
    show();
  }
  const label = text => { pill.querySelector('span').textContent = text; };

  // ------------------------------------------------ 자리
  const shown = () => away || mine;
  function show() {
    const on = shown();
    body.toggleAttribute('data-pc', on); body.toggleAttribute('data-locked', !can); body.toggleAttribute('data-hoping', hoping); $('pc').setAttribute('aria-hidden', !on);
    $('over').textContent = T.t(helm.held ? 'goon' : away ? 'halt' : 'close'); if (helm.held) label(T.t('waits')); else if (hoping) label(T.t('askpc')); else if (!away) label(T.t('pcview'));
    if (on) link(); else drop();
    io.layout();
  }
  function sit(r, covered) {
    // 남은 자리를 받아 화면을 놓고, 복스가 앉을 자리를 돌려준다
    if (!shown()) return r;
    const flat = innerWidth > innerHeight, foot = 58, room = mine && !away ? (flat ? {...r, left: r.left + r.width * .34, width: r.width * .66} : {...r, height: r.height * .64}) : r;
    const w = clip(Math.min(room.width - 24, (room.height - foot - 14) * ratio), 60, 980), h = w / ratio, tall = h + foot;
    const top = r.top + (mine && !away && !flat ? 10 : Math.max(6, (room.height - tall) / 2)), left = room.left + (room.width - w) / 2;
    const slim = w < 150 || room.height < 170; $('pc').classList.toggle('covered', covered); $('pc').classList.toggle('slim', slim);
    if (!big) Object.assign(glass.style, {left: left + 'px', top: top + 'px', width: w + 'px', height: h + 'px'});
    Object.assign(pill.style, {left: room.left + room.width / 2 + 'px', top: (slim ? r.top + r.height - 50 : top + h + 12) + 'px'});
    spot = {w, h}; if (big) turn(); wide();
    if (away) return r;
    return flat ? {...r, width: r.width * .34} : {...r, top: top + tall, height: Math.max(90, r.top + r.height - top - tall)};
  }

  // ------------------------------------------------ 화면 받기
  let sock = null, fails = 0, timer = 0, asked = 0, chain = Promise.resolve();
  function link() {
    clearTimeout(timer);
    if (sock || !can || !shown() || document.hidden || !io.linked()) return;
    let opened = false; const s = sock = wire.ws('/see'); s.binaryType = 'arraybuffer'; asked = 0;
    s.onopen = () => { opened = true; fails = 0; wide(); };
    s.onmessage = e => {
      if (s !== sock) return;
      if (typeof e.data === 'string') { note(JSON.parse(e.data).off || ''); return; }
      chain = chain.then(async () => {
        const shot = await createImageBitmap(new Blob([e.data], {type: 'image/jpeg'})).catch(() => null);
        if (s === sock && shot) {
          if (art.width !== shot.width || art.height !== shot.height) { art.width = shot.width; art.height = shot.height; }
          pen.drawImage(shot, 0, 0); note(''); glass.classList.add('live');
          if (Math.abs(ratio - shot.width / shot.height) > .01) { ratio = shot.width / shot.height; io.layout(); }
        }
        shot?.close(); if (s.readyState === 1) s.send('{"t":"got"}');
      });
    };
    s.onclose = () => {
      if (s !== sock) return;
      sock = null; glass.classList.remove('live');
      if (!opened && ++fails > 1) { can = false; fails = 0; show(); return; }      // 시간이 지나 PIN을 다시 물을 때
      timer = setTimeout(link, 1200);
    };
  }
  function drop() { clearTimeout(timer); const s = sock; sock = null; s?.close(); glass.classList.remove('live'); note(''); }
  function note(text) { const e = $('off'); if (e.textContent !== text) e.textContent = text; if (text) glass.classList.remove('live'); }
  function wide() {
    // 보이는 크기만큼만 받는다. 확대하면 더 또렷한 걸 달라고 한다
    if (sock?.readyState !== 1 || !spot) return;
    const need = (big ? fit().w * zoom : spot.w) * Math.min(big ? 3 : 2, devicePixelRatio || 1), w = [960, 1280, 1600, 1920, 2560].find(x => x >= need * .92) || 2560;
    if (w !== asked) { asked = w; sock.send(JSON.stringify({t: 'wide', w})); }
  }

  // ------------------------------------------------ 크게 보기: 두 손가락으로 키우고, 끌어서 옮긴다
  let zoom = 1, px = 0, py = 0, turned = false; const hands = new Map();
  let zone = {w: 1, h: 1, x: 0, y: 0}, aim = null, wrote = false;      // zone: 화면을 놓을 자리와 그 가운데가 유리 가운데에서 비낀 만큼. 조종할 때는 단추와 키보드를 피한다
  const frame = () => helm.typing && window.visualViewport ? {w: visualViewport.width, h: visualViewport.height} : turned ? {w: innerHeight, h: innerWidth} : {w: innerWidth, h: innerHeight};
  const fit = () => { const w = (helm.typing ? Math.max : Math.min)(zone.w, zone.h * ratio); return {w, h: w / ratio}; };
  function lay() {
    const f = frame(), c = getComputedStyle($('inset')), [t, r, b, l] = ['Top', 'Right', 'Bottom', 'Left'].map(k => parseFloat(c['padding' + k]) || 0); let L = 0, R = 0, T_ = 0, B = 0;
    if (helm.on) {
      [L, R] = turned ? [t, b] : [l, r]; const flat = f.w > f.h;
      if (helm.typing) { T_ = innerHeight > innerWidth ? t : 0; B = 50; } else if (flat) R += 56; else { T_ = t; B = b + 60; }
    }
    zone = {w: Math.max(40, f.w - L - R), h: Math.max(40, f.h - T_ - B), x: (L - R) / 2, y: (T_ - B) / 2};
  }
  function turn() {
    const typing = helm.typing, wide_ = fit().w * zoom; turned = !typing && innerHeight > innerWidth && ratio > 1; glass.classList.toggle('turn', turned); lay();
    const f = frame(), b = fit(); Object.assign(glass.style, {left: 0, top: (typing ? visualViewport?.offsetTop || 0 : 0) + 'px', width: f.w + 'px', height: f.h + 'px'});
    Object.assign(art.style, {width: b.w + 'px', height: b.h + 'px', left: (f.w - b.w) / 2 + 'px', top: (f.h - b.h) / 2 + 'px', right: 'auto', bottom: 'auto', margin: 0});
    if (typing !== wrote) { zoom = typing ? clip(wide_ / b.w, 1, 6) : 1; if (!typing) px = py = 0; wrote = typing; }      // 글자를 칠 때는 방금 누른 자리를 보여 준다
    if (typing && aim) { px = (.5 - aim[0]) * b.w * zoom; py = (.5 - aim[1]) * b.h * zoom; }
    hold();
  }
  function hold() {
    const b = fit(), mx = Math.max(0, (b.w * zoom - zone.w) / 2), my = Math.max(0, (b.h * zoom - zone.h) / 2);
    px = clip(px, -mx, mx); py = clip(py, -my, my); art.style.transform = `translate(${px + zone.x}px,${py + zone.y}px) scale(${zoom})`;
  }
  function size(on) {
    if (big === on) return;
    big = on; zoom = 1; px = py = 0; aim = null; hands.clear(); if (!on) helm.stop(); body.toggleAttribute('data-big', on); glass.classList.remove('turn'); turned = false; art.style.cssText = '';
    io.layout();
  }
  const local = e => { const f = frame(), x = turned ? e.clientY : e.clientX, y = turned ? innerWidth - e.clientX : e.clientY - (helm.typing ? visualViewport?.offsetTop || 0 : 0); return {x: x - f.w / 2 - zone.x, y: y - f.h / 2 - zone.y}; };
  let moved = 0, downAt = 0, tapAt = 0;
  function by(m, k) { const z = clip(zoom * k, 1, 6); k = z / zoom; px = m.x - (m.x - px) * k; py = m.y - (m.y - py) * k; zoom = z; hold(); }
  glass.addEventListener('pointerdown', e => { if (!big || e.target.closest('button,textarea,#row')) return; if (helm.on) { helm.down(e); return; } glass.setPointerCapture(e.pointerId); hands.set(e.pointerId, local(e)); if (hands.size === 1) { moved = 0; downAt = now(); } });
  glass.addEventListener('pointermove', e => {
    if (helm.on) { helm.move(e); return; }
    const was = hands.get(e.pointerId); if (!was) return;
    const p = local(e), other = [...hands].find(([k]) => k !== e.pointerId)?.[1]; moved += Math.hypot(p.x - was.x, p.y - was.y);
    if (other) { const mid = q => ({x: (q.x + other.x) / 2, y: (q.y + other.y) / 2}), a = mid(was), b = mid(p), far = q => Math.hypot(q.x - other.x, q.y - other.y) || 1; px += b.x - a.x; py += b.y - a.y; by(b, far(p) / far(was)); }
    else { px += p.x - was.x; py += p.y - was.y; hold(); }
    hands.set(e.pointerId, p);
  });
  const lift = e => {
    if (helm.on) { helm.up(e); return; }
    if (!hands.delete(e.pointerId) || hands.size) return;
    if (e.type === 'pointerup' && moved < 10 && now() - downAt < 300) { if (now() - tapAt < 330) { tapAt = 0; const m = local(e); if (zoom > 1.05) { zoom = 1; px = py = 0; hold(); } else by(m, 2.6); } else tapAt = now(); }
    wide();
  };
  glass.addEventListener('pointerup', lift); glass.addEventListener('pointercancel', lift);
  glass.addEventListener('click', e => { if (e.target.closest('#unlock')) { io.audio(); io.pin(); } else if (e.target.closest('#drive')) drive(); else if (e.target.closest('#small')) size(false); else if (!big && can) size(true); });
  glass.addEventListener('wheel', e => { if (big && helm.on) { e.preventDefault(); helm.wheel(e); } else if (big) { e.preventDefault(); by(local(e), Math.exp(-e.deltaY / 300)); wide(); } }, {passive: false});
  // ------------------------------------------------ 직접 조종하기
  const where = (p, force) => { const b = fit(), u = (p.x - px) / (b.w * zoom) + .5, v = (p.y - py) / (b.h * zoom) + .5; return force || u >= 0 && u <= 1 && v >= 0 && v <= 1 ? [clip(u, 0, 1), clip(v, 0, 1)] : null; };
  let proved = -1e9;      // 방금 PIN을 눌렀으면 곧바로 이어서 묻지 않는다
  async function drive() {
    io.audio(); if (helm.on || hoping) return; mine = true; size(false); show();
    if (can && !io.wheel() && now() - proved < 50000) { proved = -1e9; hoping = true; show(); const r = await wire.http('/look', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{"drive":true}'}).catch(() => null), got = r?.ok && await r.json().catch(() => null); hoping = false; if (got) { allow(got); return; } show(); }
    io.pin(true);
  }
  function allow(r = {}) { can = true; fails = 0; proved = r.helm ? -1e9 : now(); hoping = r.helm === 'wait'; show(); if (r.helm === 'on') { if (!helm.on) take(); } else if (r.why) io.say(r.why); }
  function take() { hoping = false; can = true; mine = true; show(); size(true); helm.start(); }
  $('wheel').onclick = drive;
  $('over').onclick = () => { io.audio(); if (helm.held) io.send({t: 'helm-go'}); else if (away) { label(T.t('halting')); io.send({t: 'halt'}); } else { if (hoping) { hoping = false; io.send({t: 'helm-off'}); } mine = false; size(false); show(); } };

  return {
    init(x) {
      io = x;
      helm.init({send: m => { if (sock?.readyState === 1) sock.send(JSON.stringify(m)); }, tell: m => io.send(m), layout: () => io.layout(), close: () => size(false), local, where, by, slide(x, y) { px += x; py += y; hold(); }, scale: () => { const b = fit(); return {w: b.w * zoom, h: b.h * zoom}; }, zoomed: () => zoom > 1.03 || helm.typing, room: () => zone,
        seat: p => { const f = frame(); return {x: f.w / 2 + zone.x + p.x, y: f.h / 2 + zone.y + p.y}; }, aim: s => { aim = s; }, settle: wide});
    }, sit, trip, step: label, away: () => away, isOpen: shown,
    open() { mine = true; show(); if (!can) io.pin(); },
    allow,
    told(m) {
      if (m.note) { helm.note(m.note); return; }
      if ('held' in m) { helm.hold(!!m.held); show(); }
      if (m.on && hoping) take();
      else if (m.on && !helm.on && !io.busy() && !('note' in m)) io.send({t: 'helm-off'});      // 새로 연 페이지거나, 기다리다 그만둔 사이에 허락이 났다
      else if (!m.on && (helm.on || hoping)) { const why = T.t('h_' + (m.why || 'gone')); hoping = false; if (helm.on) { helm.end(); helm.note(why); } else io.say(why); show(); }
    },
    refresh() { if (document.hidden) { helm.stop(); drop(); } else if (shown()) link(); },
    paint() { if (io) show(); },
    reset() { mine = false; can = false; hoping = false; helm.end(); helm.hold(false); size(false); if (away) { away = false; body.removeAttribute('data-away'); } run = next = null; body.classList.remove('gone'); cv.style.transform = cv.style.transition = ''; show(); },
  };
})();
