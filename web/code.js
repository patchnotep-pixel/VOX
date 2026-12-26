'use strict';
// Code Mode: 말하는 대로 만든 앱을 바로 보여 준다. 앱은 따로 떨어진 칸(sandbox iframe)에서만 돌아서 VOX에 손댈 수 없다.
const studio = (() => {
  const $ = id => document.getElementById(id), body = document.body;
  let tools, app = null, frame = null, loaded = '', box = null, text = '', cards = new Set(), trying = false;
  const el = (tag, name, txt) => { const e = document.createElement(tag); if (name) e.className = name; if (txt) e.textContent = txt; return e; };
  const isOn = () => body.dataset.side === 'code', isOpen = () => body.hasAttribute('data-stage');
  const tile = title => el('i', 'tile', [...title.replace(/[^\p{L}\p{N}]/gu, '')][0]?.toUpperCase() || 'V');

  // ---------------------------------------------- 만든 앱
  function load(force) {
    if (!app || !force && loaded === app.url) return;
    loaded = app.url; frame?.remove(); bad('');
    frame = el('iframe'); frame.setAttribute('sandbox', 'allow-scripts allow-forms allow-modals allow-pointer-lock'); frame.referrerPolicy = 'no-referrer'; frame.title = app.title; frame.src = wire.url('/' + app.url.replace(/^\//, '')); $('frame').append(frame);
  }
  function show(open) {
    open = open && !!app; if (open) { load(); $('say').blur(); } else wide(false);
    if (open !== isOpen()) { body.toggleAttribute('data-stage', open); tools.layout(); if (!open) chat.down(); }
  }
  function wide(on) { body.toggleAttribute('data-wide', on); $('wide').setAttribute('aria-label', T.t(on ? 'unfull' : 'full')); $('wide').setAttribute('aria-pressed', on); }
  function bad(line, raw = line) { $('bad').hidden = !line; $('bad').dataset.text = raw; $('bad').querySelector('span').textContent = line; }
  function put(a) {
    app = a || null; body.toggleAttribute('data-app', !!app);
    if (!app) { show(false); frame?.remove(); frame = null; loaded = ''; }
    else { $('apptitle').textContent = app.title; $('undo').disabled = !app.back; $('redo').disabled = !app.forth; if (isOpen()) load(); }
    for (const c of cards) c.isConnected ? c.classList.toggle('now', !!app && +c.dataset.v === app.v) : cards.delete(c);
  }
  // 대화 속에 남는 앱 하나. 예전 버전을 누르면 그 버전으로 돌아간다
  function card(x) {
    const c = el('div', 'card'), b = el('button', 'go'), s = el('span', '', x.text), src = el('button', 'src', T.t('code')); b.type = src.type = 'button'; c.dataset.v = x.v;
    s.append(el('small', '', `${T.t('ver', x.v)} · ${T.t('nlines', x.lines)}`)); b.append(tile(x.text), s, el('em', '', T.t('open')));
    b.onclick = () => { tools.audio(); if (app && app.v !== x.v) tools.send({t: 'app-go', v: x.v}); show(true); };
    src.onclick = () => { const had = c.querySelector('.code'); if (had) { had.remove(); return; } card.wait = c; tools.send({t: 'app-code'}); };
    c.append(b, src); cards.add(c); c.classList.toggle('now', !!app && x.v === app.v); return c;
  }

  // ---------------------------------------------- 쓰고 있는 코드
  function writing(m) {
    if (m.start) text = ''; text += m.text; const n = T.t('writing', m.lines || 0);
    if (!box?.isConnected) { box = el('div', 'making'); box.append(el('pre'), el('small')); $('thread').append(box); chat.down(); }
    box.firstChild.textContent = text.split('\n').slice(-9).join('\n'); box.lastChild.textContent = n; $('busy').querySelector('span').textContent = n; body.classList.add('making');
  }
  function test(on) { trying = on; body.classList.toggle('trying', on); if (on) $('busy').querySelector('span').textContent = T.t('trying'); }
  function written() { text = ''; box?.remove(); box = null; body.classList.remove('making'); }

  // ---------------------------------------------- 내 앱 목록
  function sheet(open) { if (open === $('apps').classList.contains('open')) return; body.classList.toggle('deep', open); $('apps').classList.toggle('open', open); $('apps').setAttribute('aria-hidden', !open); if (open) { $('apps').querySelector('.body').scrollTop = 0; tools.send({t: 'apps'}); } tools.layout(); }
  function list(m) {
    $('mine').replaceChildren(...m.items.map(x => {
      const r = el('div', 'one'), b = el('button', 'go'), s = el('span', '', x.title), del = el('button', 'del'); b.type = del.type = 'button';
      s.append(el('small', '', `${T.t('ver', x.v)} · ${new Date(x.when * 1000).toLocaleDateString(document.documentElement.lang, {month: 'long', day: 'numeric'})}`)); b.append(tile(x.title), s); b.setAttribute('aria-current', x.id === m.now);
      del.setAttribute('aria-label', `${T.t('drop2')}: ${x.title}`); del.append(chat.draw('M5 7.5h14M9.5 7.5V5h5v2.5M7 7.5l.8 11.5h8.4L17 7.5'));
      b.onclick = () => { tools.send({t: 'app-open', id: x.id}); sheet(false); };
      del.onclick = () => { if (del.classList.contains('hot')) { tools.send({t: 'app-drop', id: x.id}); return; } del.classList.add('hot'); del.replaceChildren(T.t('sure4')); setTimeout(() => del.isConnected && list(m), 3500); };
      r.append(b, del); return r;
    })); $('noapps').hidden = !!m.items.length;
  }

  function init(t) {
    tools = t;
    $('back').onclick = () => show(false); $('wide').onclick = () => { tools.audio(); wide(!body.hasAttribute('data-wide')); };
    $('undo').onclick = () => tools.send({t: 'app-go', v: app.v - 1}); $('redo').onclick = () => tools.send({t: 'app-go', v: app.v + 1});
    $('fix').onclick = () => { const line = $('bad').dataset.text; bad(''); wide(false); tools.send({t: 'text', text: T.t('fixsay', line)}); };
    $('shelf').onclick = () => { tools.audio(); sheet(true); }; $('appshut').onclick = () => sheet(false); $('newapp').onclick = () => { tools.send({t: 'new'}); sheet(false); };
    addEventListener('keydown', e => { if (e.key === 'Escape') { if ($('apps').classList.contains('open')) sheet(false); else wide(false); } });
    document.addEventListener('pointerdown', e => { if ($('apps').classList.contains('open') && !e.target.closest('#apps')) { sheet(false); e.preventDefault(); e.stopPropagation(); tools.shield(); } }, true);
    addEventListener('message', e => {              // 앱이 보낸 것. 지금 띄운 그 칸에서 온 것만, 정해진 모양만 받는다
      const m = e.data; if (!frame || e.source !== frame.contentWindow || !m || typeof m !== 'object' || !app) return;
      if (m.vox === 'up') frame.classList.add('up');
      else if (trying) { if (m.vox === 'tried' && Array.isArray(m.bad)) { tools.send({t: 'app-tried', id: app.id, v: app.v, bad: m.bad.slice(0, 4).map(x => String(x).slice(0, 240))}); } }          // 복스가 써 보는 동안의 오류는 결과에 모여서 온다
      else if (m.vox === 'error' && typeof m.text === 'string') tools.send({t: 'app-error', id: app.id, v: app.v, text: m.text.slice(0, 300)});
      else if (m.vox === 'data' && m.data && typeof m.data === 'object') { const data = Object.fromEntries(Object.entries(m.data).map(([k, v]) => [String(k), String(v)])); if (JSON.stringify(data).length < 190000) tools.send({t: 'app-data', id: app.id, data}); }
    });
  }
  function told(m) {
    if (m.t === 'hello' || m.t === 'chat') test(false);
    if (m.t === 'hello') { put(m.app); if (m.making) writing({text: m.making, lines: m.making.split('\n').length}); else written(); }
    else if (m.t === 'chat') { written(); put(m.app); if (m.show) show(true); else show(false); }
    else if (m.t === 'app') { test(!!m.trying); if (m.fine) { $('frame').classList.remove('ta'); void $('frame').offsetWidth; $('frame').classList.add('ta'); } put(m.app); if (m.show) show(true); if (m.made) { chat.turn('app', app.title, {text: app.title, v: app.v, lines: app.lines}); tools.talk(true); show(true); } }
    else if (m.t === 'code') writing(m);
    else if (m.t === 'bit' && m.end) written();
    else if (m.t === 'apps') list(m);
    else if (m.t === 'app-bad') bad(m.text, m.raw);
    else if (m.t === 'heard') bad('');
    else if (m.t === 'need-coder') { tools.talk(true); chat.open(T.t('needcoder')); }
    else if (m.t === 'source' && card.wait?.isConnected) { const c = chat.code(m.text); card.wait.append(c); card.wait = null; c.scrollIntoView({block: 'nearest'}); }
  }
  return {init, told, card, show, sheet, isOn, isOpen, get app() { return app; }};
})();
