'use strict';
// 설정 화면. 값은 PC에 저장되고, 바꾸는 즉시 적용된다.
const settings = (() => {
  const $ = id => document.getElementById(id), t = T.t, box = () => $('rows');
  let tunes = false, tools, v = {}, repo = '', version = '', facts = null, status = null, modelName = '', opened = new Set(), pin = '', bad = false, asking = '', timer = 0;
  let acts = null, locked = [], safeAsk = null, lockWhy = '', safeWhy = '', skillNames = {}, devices = [];      // 7.0.0 안전: 한 일 기록, 잠근 폴더, PIN을 물어보는 중인 것
  const el = (tag, props = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, x] of Object.entries(props)) k === 'on' ? Object.entries(x).forEach(([n, f]) => e.addEventListener(n, f)) : k in e && k !== 'list' ? e[k] = x : e.setAttribute(k, x);
    e.append(...kids.filter(x => x !== null && x !== undefined && x !== '')); return e;
  };
  const icon = d => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.append(p); return s; };
  const STAR = 'm12 3.6 2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z', GO = 'm9.5 6.5 5.5 5.5-5.5 5.5', OUT = 'M9 6.5h8.5V15M17.5 6.5l-11 11', X = 'M7 7l10 10M17 7 7 17', DOWN = 'm7 10 5 5 5-5';
  const set = (key, value) => { v[key] = value; tools.send({t: 'set', key, value}); tools.apply(v); };
  const words = (label, hint) => el('span', {className: 'label'}, t(label), hint ? el('small', {textContent: t(hint)}) : null);

  // ---------------------------------------------- 줄 모양들
  const toggle = (key, label, hint) => el('button', {type: 'button', className: 'row switch', role: 'switch', 'aria-checked': v[key], on: {click: e => { const b = e.currentTarget, on = !v[key]; b.setAttribute('aria-checked', on); set(key, on); }}}, words(label, hint), el('i'));
  const pickOne = (key, label, list) => {
    const s = el('select', {'aria-label': t(label), on: {change: e => set(key, typeof v[key] === 'number' ? +e.target.value : e.target.value)}}, ...list.map(([value, name]) => el('option', {value, textContent: name})));
    s.value = v[key]; return el('label', {className: 'row'}, words(label), el('span', {className: 'pick'}, s, icon(DOWN)));
  };
  // 누르면 PC를 기다리지 않고 폰에 받아 둔 소리로 바로 들려준다
  let singing = '';
  const VOICES = ['F', 'M'].flatMap(k => [1, 2, 3, 4, 5].map(n => k + n)), clip = k => `voice-${v.lang}-${k}.mp3`;
  const called = k => `${t(k[0] === 'F' ? 'woman' : 'man')} ${k[1]}`;
  const voices = () => el('div', {className: 'row tall', role: 'radiogroup', 'aria-label': t('who')}, words('who', 'whohear'), el('div', {className: 'voices'}, ...VOICES.map(k => el('button', {type: 'button', role: 'radio', 'data-k': k, className: singing === k ? 'playing' : '', 'aria-checked': v.voice === k, on: {click: e => {
    const me = e.currentTarget; for (const b of me.parentNode.children) b.setAttribute('aria-checked', b === me);
    if (v.voice !== k) set('voice', k);
    tools.demo(clip(k), on => { singing = on ? k : ''; for (const b of box().querySelectorAll('.voices button')) b.classList.toggle('playing', b.dataset.k === singing); });
  }}}, called(k), el('i', {}, el('b'), el('b'), el('b'))))));
  const parts = (key, label, list) => {
    const at = value => bar.style.setProperty('--i', Math.max(0, list.findIndex(x => x[0] === value))), bar = el('div', {className: 'parts'}, ...list.map(([value, name]) =>
      el('button', {type: 'button', role: 'radio', 'aria-checked': v[key] === value, textContent: name, on: {click: e => { for (const b of bar.children) b.setAttribute('aria-checked', b === e.currentTarget); at(value); if (v[key] !== value) set(key, value); if (key === 'lang') tools.tapes(VOICES.map(clip)); }}})));
    bar.style.setProperty('--n', list.length); at(v[key]); return el('div', {className: 'row tall', role: 'radiogroup', 'aria-label': t(label)}, words(label), bar);
  };
  const slide = (key, label, min, max, step) => {
    const num = el('output', {textContent: v[key] + '%'}), fill = e => e.style.setProperty('--v', (e.value - min) / (max - min));
    const bar = el('input', {type: 'range', min, max, step, value: v[key], 'aria-label': t(label),
      on: {input: e => { num.textContent = e.target.value + '%'; fill(bar); if (key === 'volume') tools.apply({...v, volume: +e.target.value}); }, change: e => set(key, +e.target.value)}});
    fill(bar); return el('label', {className: 'row tall'}, el('span', {className: 'label'}, t(label), num), bar);
  };
  const write = (key, label, hint, max, big) => {
    const keep = e => { const x = e.target.value.replace(/\s+/g, ' ').trim(); if (x !== v[key]) set(key, x); };
    const f = el(big ? 'textarea' : 'input', {maxLength: max, value: v[key], placeholder: t(hint), 'aria-label': t(label), autocomplete: 'off', on: {change: keep, keydown: e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); e.target.blur(); } }}});
    if (big) f.rows = 2; else f.type = 'text'; f.setAttribute('enterkeyhint', 'done');
    return el('label', {className: big ? 'row tall' : 'row'}, words(label), f);
  };
  const act = (label, go, mark, name = 'row') => el('button', {type: 'button', className: name, on: {click: go}}, typeof label === 'string' ? el('span', {className: 'label', textContent: t(label)}) : label, mark ? icon(mark) : null);
  const link = (label, href, mark = OUT, name = 'row') => el('a', {className: name, href, target: '_blank', rel: 'noopener'}, el('span', {className: 'label', textContent: t(label)}), icon(mark));
  // 되돌리기 어려운 것은 두 번 눌러야 한다
  function twice(label, sure, go, after) {
    let armed = 0; const b = act(label, () => {
      const s = b.querySelector('.label');
      if (!armed) { s.textContent = t(sure); b.classList.add('hot'); armed = setTimeout(() => { armed = 0; s.textContent = t(label); b.classList.remove('hot'); }, 4000); return; }
      clearTimeout(armed); armed = 0; b.classList.remove('hot'); s.textContent = t(after || label); go(); if (after) setTimeout(() => { s.textContent = t(label); }, 2500);
    }); return b;
  }
  function fold(key, label, fill) {
    const d = el('details', {className: 'fold'}, el('summary', {className: 'row'}, words(label), icon(DOWN)), fill());
    d.open = opened.has(key); d.addEventListener('toggle', () => { d.open ? opened.add(key) : opened.delete(key); }); return d;
  }
  const group = (title, ...rows) => el('section', {className: 'group'}, title ? el('h2', {textContent: t(title)}) : null, ...rows);

  // ---------------------------------------------- GitHub
  function starRow() {
    if (repo) return [link('star', repo, STAR, 'row star')];
    const out = [act('star', () => { asking = asking === 'repo' ? '' : 'repo'; bad = false; draw(); if (asking) box().querySelector('.repo input')?.focus(); }, STAR, 'row star')];
    if (asking === 'repo') out.push(el('form', {className: 'repo', on: {submit: e => { e.preventDefault(); const x = e.target.querySelector('input').value.trim(); if (x) { bad = false; tools.send({t: 'repo', url: x}); } }}},
      el('p', {textContent: t(bad ? 'repobad' : 'norepo'), role: 'status'}), el('div', {className: 'row'}, el('input', {type: 'text', inputMode: 'url', placeholder: 'github.com/…/VOX', 'aria-label': 'GitHub', autocapitalize: 'off', autocomplete: 'off', spellcheck: false}), el('button', {className: 'small', textContent: t('save')}))));
    return out;
  }
  function pinRow() {
    if (pin === true) return [el('p', {className: 'row big', role: 'status', textContent: t('pinset')})];
    const out = [act('newpin', () => { asking = asking === 'pin' ? '' : 'pin'; pin = ''; draw(); if (asking) box().querySelector('.newpin input')?.focus(); }, DOWN)];
    if (asking === 'pin') out.push(el('form', {className: 'repo newpin', on: {submit: e => { e.preventDefault(); const [now, next] = [...e.target.querySelectorAll('input')].map(i => i.value.trim()); if (now && next) tools.send({t: 'new-pin', now, pin: next}); }}},
      el('p', {textContent: pin || t('pinask'), role: 'status'}),
      el('div', {className: 'row'}, el('input', {type: 'password', inputMode: 'numeric', pattern: '[0-9]*', maxLength: 8, placeholder: t('pinnow'), 'aria-label': t('pinnow'), autocomplete: 'off'})),
      el('div', {className: 'row'}, el('input', {type: 'text', inputMode: 'numeric', pattern: '[0-9]*', maxLength: 8, placeholder: t('pinph'), 'aria-label': t('newpin'), autocomplete: 'off'}), el('button', {className: 'small', textContent: t('save')}))));
    return out;
  }
  const memory = () => el('div', {className: 'inside'}, ...(facts || []).map(f => el('div', {className: 'fact'}, el('span', {textContent: f}), el('button', {type: 'button', 'aria-label': `${t('drop')}: ${f}`, on: {click: () => tools.send({t: 'unlearn', text: f})}}, icon(X)))),
    facts && !facts.length ? el('p', {textContent: t('nofacts')}) : null,
    el('form', {className: 'row', on: {submit: e => { e.preventDefault(); const i = e.target.querySelector('input'); if (i.value.trim()) tools.send({t: 'learn', text: i.value}); i.value = ''; }}}, el('input', {type: 'text', maxLength: 300, placeholder: t('factph'), 'aria-label': t('factph'), autocomplete: 'off'}), el('button', {className: 'small', textContent: t('add')})));

  // ---------------------------------------------- 안전(7.0.0). 더 풀 때는 PC가 PIN을 물어본다
  const KINDS = ['look', 'files', 'change', 'apps', 'hands', 'terminal'];
  const kindRow = k => parts('p_' + k, 'k_' + k, [['on', t('m_on')], ['ask', t('m_ask')], ['off', t('m_off')]]);
  function pinAsk() {
    if (!safeAsk) return [];
    const go = e => { e.preventDefault(); const p = e.target.querySelector('input').value.trim(); if (!p) return; const a = safeAsk;
      tools.send(a.key === 'log' ? {t: 'safe-log-clear', pin: p} : a.key === 'device' ? {t: 'safe-device', id: a.id, chat: false, pin: p} : a.key === 'unlock' ? {t: 'safe-unlock', path: a.path, pin: p} : {t: 'safe-set', key: a.key, value: a.value, pin: p}); e.target.querySelector('input').value = ''; };
    return [el('form', {className: 'repo newpin safepin', on: {submit: go}}, el('p', {textContent: safeAsk.why || t('pinsafe'), role: 'status'}),
      el('div', {className: 'row'}, el('input', {type: 'password', inputMode: 'numeric', pattern: '[0-9]*', maxLength: 8, placeholder: 'PIN', 'aria-label': 'PIN', autocomplete: 'off'}), el('button', {className: 'small', textContent: t('pinok')}), el('button', {type: 'button', className: 'small', textContent: t('cancel'), on: {click: () => { safeAsk = null; draw(); }}})))];
  }
  const ago = s => new Date(s * 1000).toLocaleString(v.lang, {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'});
  const whoName = w => w.startsWith('skill:') ? `${t('who_skill')} ${skillNames[w.slice(6)] || w.slice(6)}` : t('who_' + (['phone', 'pc', 'routine'].includes(w) ? w : 'phone'));
  const logFill = () => el('div', {className: 'inside actlog'}, ...(acts || []).slice(0, 80).map(r => el('div', {className: 'act ' + r.result}, el('span', {textContent: r.what}), el('small', {textContent: `${ago(r.at)} · ${whoName(r.who)} · ${t('r_' + r.result)}${r.note ? ' · ' + r.note : ''}`}))),
    acts && !acts.length ? el('p', {textContent: t('lognone')}) : null, acts && acts.length ? twice('logclear', 'logsure', () => tools.send({t: 'safe-log-clear'})) : null);
  const devFill = () => el('div', {className: 'inside'}, ...devices.map(d => { const bar = el('div', {className: 'parts'}, ...[[false, t('dev_all')], [true, t('dev_chat')]].map(([chat, name]) =>
      el('button', {type: 'button', role: 'radio', 'aria-checked': d.chat === chat, textContent: name, disabled: d.me && chat, on: {click: () => { if (d.chat !== chat) tools.send({t: 'safe-device', id: d.id, chat}); }}})));
    bar.style.setProperty('--n', 2); bar.style.setProperty('--i', d.chat ? 1 : 0);
    return el('div', {className: 'row tall dev', role: 'radiogroup', 'aria-label': d.label}, el('span', {className: 'label'}, d.label, el('small', {textContent: (d.me ? t('dev_me') + ' · ' : '') + (d.last ? ago(d.last) : '')})), bar); }),
    el('p', {className: 'row faint', textContent: t('dev_hint')}));
  const lockFill = () => el('div', {className: 'inside'}, ...locked.map(f => el('div', {className: 'fact'}, el('span', {textContent: f.name}), el('button', {type: 'button', 'aria-label': `${t('unlock')}: ${f.name}`, on: {click: () => tools.send({t: 'safe-unlock', path: f.path})}}, icon(X)))),
    !locked.length ? el('p', {textContent: t('lockednone')}) : null, lockWhy ? el('p', {className: 'warn', role: 'alert', textContent: lockWhy}) : null,
    el('form', {className: 'row', on: {submit: e => { e.preventDefault(); const i = e.target.querySelector('input'); if (i.value.trim()) { lockWhy = ''; tools.send({t: 'safe-lock', path: i.value.trim()}); } i.value = ''; }}}, el('input', {type: 'text', maxLength: 300, placeholder: t('lockedph'), 'aria-label': t('lockedph'), autocomplete: 'off', autocapitalize: 'off'}), el('button', {className: 'small', textContent: t('lock')})));

  function draw() {
    if (!v.lang) return;
    const top = box().scrollTop, sec = n => n ? t('sec', n) : t('off');
    box().replaceChildren(
      group('', parts('lang', 'language', [['en', 'English'], ['ko', '한국어']]), ...starRow()),
      group('s_look', el('div', {className: 'row tall', role: 'radiogroup', 'aria-label': t('eyes')}, words('eyes'), el('div', {className: 'dye'}, ...['blue', 'mint', 'violet', 'pink', 'amber', 'white', 'ruby', 'lime', 'sunset', 'gold', 'ice', 'galaxy'].filter(c => store.owns('eyes', c)).map(c => el('button', {type: 'button', role: 'radio', className: c, 'aria-checked': v.eyes === c, 'aria-label': t(c), on: {click: e => { for (const b of e.currentTarget.parentNode.children) b.setAttribute('aria-checked', b === e.currentTarget); face.blink(); set('eyes', c); }}}, el('i'))))),
        act('dress', () => { close(); dress.open(); }, GO), parts('motion', 'motion', ['calm', 'normal', 'lively'].map(x => [x, t(x)])), parts('text', 'text', ['small', 'normal', 'large', 'huge'].map(x => [x, t(x)])), toggle('hands', 'hands'), toggle('trip', 'trip', 'trip2'), ...(tunes ? [toggle('groove', 'groove', 'groove2'), toggle('snap', 'snap', 'snap2')] : []), toggle('news', 'news', 'news2'), toggle('captions', 'captions'), toggle('screen', 'screen'),
        pickOne('doze', 'doze', [2, 4, 10, 30, 0].map(n => [n, n ? t('min', n) : t('never')]))),
      group('s_voice', voices(), toggle('natural', 'natural', 'natural2'), slide('speed', 'speed', 70, 150, 5), slide('volume', 'volume', 0, 150, 5), toggle('chimes', 'chimes')),
      group('s_listen', toggle('wake', 'wake', 'wake2'), pickOne('follow', 'follow', [0, 5, 8, 15, 30].map(n => [n, sec(n)])), parts('pause', 'pause', ['short', 'normal', 'long'].map(x => [x, t(x)])), toggle('laugh', 'laugh')),
      group('s_answer', parts('length', 'length', ['short', 'normal', 'long'].map(x => [x, t(x)])), parts('mood', 'mood', ['calm', 'normal', 'wild'].map(x => [x, t(x)])), write('name', 'name', 'nameph', 30), write('style', 'style', 'styleph', 300, true)),
      group('s_work', toggle('autotask', 'autotask'), toggle('askall', 'askall', 'askall2'), pickOne('search', 'search', [['google', 'Google'], ['naver', 'Naver'], ['duckduckgo', 'DuckDuckGo'], ['bing', 'Bing']])),
      group('s_hands', ...pinAsk(), safeWhy ? el('p', {className: 'row warn', role: 'alert', textContent: safeWhy}) : null, toggle('handsoff', 'handsoff', 'handsoff2'), ...KINDS.map(kindRow), parts('p_power', 'k_power', [['ask', t('m_ask')], ['off', t('m_off')]]), toggle('pyskills', 'pyskills', 'pyskills2'),
        fold('devices', 'devices', devFill), fold('locked', 'locked', lockFill), fold('actlog', 'actlog', logFill), el('p', {className: 'row faint', textContent: t('handshint')})),
      group('s_memory', toggle('remember', 'remember'), fold('facts', 'facts', memory), twice('erase', 'sure', () => tools.send({t: 'forget-all'}), 'erased')),
      group('s_chat', act(el('span', {className: 'label'}, t('chatmodel'), el('small', {textContent: modelName})), () => { close(); tools.models(); }, GO)),
      group('s_bell', ...(bells.rows({el, act, words, toggle, DOWN, fold: x => { asking = asking === x ? '' : x; draw(); }, unfolded: x => asking === x}) || [])),
      group('s_safe', pickOne('stay', 'stay', [[1, t('h1')], [24, t('h24')], [168, t('h168')]]), ...pinRow(), act('leave', () => wire.http('/leave', {method: 'POST'}).finally(() => { if (wire.far) wire.keep({token: ''}); location.reload(); })), twice('leaveall', 'sure2', () => tools.send({t: 'leave-all'}))),
      group('s_pc', pickOne('rest', 'rest', [5, 10, 30, 0].map(n => [n, n ? t('min', n) : t('norest')])), fold('status', 'status', () => el('div', {className: 'inside'}, ...(status || []).map(x => el('p', {textContent: x}))))),
      group('s_about', fold('examples', 'examples', () => el('div', {className: 'inside'}, ...T.examples().map(x => el('button', {type: 'button', className: 'try', textContent: x, on: {click: () => { close(); tools.run(x); }}})))),
        repo ? link('source', repo) : null, repo ? link('issue', repo + '/issues') : null, twice('reset', 'sure3', () => tools.send({t: 'defaults'}), 'wasreset'), el('p', {className: 'row faint'}, el('span', {textContent: t('version')}), el('span', {textContent: version}))));
    box().scrollTop = top;
  }

  // ---------------------------------------------- 열고 닫기
  const isOpen = () => $('settings').classList.contains('open');
  function open() {
    draw(); tools.tapes(VOICES.map(clip)); $('settings').classList.add('open'); $('settings').setAttribute('aria-hidden', 'false'); box().scrollTop = 0; document.body.classList.add('deep'); tools.layout(); $('shut').focus({preventScroll: true});
    tools.send({t: 'facts'}); tools.send({t: 'status'}); tools.send({t: 'safe-log'}); safeAsk = null; lockWhy = safeWhy = ''; clearInterval(timer); timer = setInterval(() => opened.has('status') && !document.hidden && tools.send({t: 'status'}), 5000);
  }
  function close() {
    if (!isOpen()) return;
    if ($('settings').contains(document.activeElement)) document.activeElement.blur();       // 쓰던 글을 저장하고 닫는다
    $('settings').classList.remove('open'); $('settings').setAttribute('aria-hidden', 'true'); document.body.classList.remove('deep'); tools.layout(); clearInterval(timer); pin = asking = ''; $('more').focus({preventScroll: true});
  }
  function told(m) {
    if (m.t === 'hello') { version = m.version; modelName = m.model; }
    if (m.t === 'models') modelName = m.current;
    if (m.t === 'chat' && m.model !== undefined) modelName = m.model;
    if (m.settings) {
      const before = JSON.stringify([v, repo]), lang = v.lang; v = m.settings; tunes = m.tunes === true; repo = m.repo; T.use(v.lang); tools.apply(v);
      if (repo && asking === 'repo') asking = '';
      // 쓰고 있는 칸이 날아가지 않게, 언어나 값이 PC에서 달라졌을 때만 다시 그린다
      if (isOpen() && JSON.stringify([v, repo]) !== before || isOpen() && lang !== v.lang || isOpen() && drawn !== v.lang + repo) draw();
      drawn = v.lang + repo;
    }
    if (m.t === 'facts') { facts = m.items; const d = box().querySelector('.fold'); if (isOpen() && d) d.querySelector('.inside').replaceWith(memory()); }
    if (m.t === 'status') { status = m.rows; if (isOpen()) draw2(); }
    if (m.t === 'pin') { pin = m.ok || m.why; if (m.ok) asking = ''; draw(); if (!m.ok) box().querySelector('.newpin input')?.focus(); }
    if (m.t === 'repo-bad') { bad = true; draw(); box().querySelector('.repo input')?.focus(); }
    if (m.t === 'safe') {
      if (m.pin) { safeAsk = {key: m.key, value: m.value ?? safeAsk?.value, path: m.path ?? safeAsk?.path, id: m.id ?? safeAsk?.id, why: m.why}; if (isOpen()) { draw(); box().querySelector('.safepin input')?.focus(); } }
      else { if (m.ok || ['unlock', 'log', 'device'].includes(m.key) || m.key === safeAsk?.key) safeAsk = null; lockWhy = m.key === 'lock' && !m.ok ? m.why || '' : ''; safeWhy = m.key !== 'lock' && !m.ok ? m.why || '' : ''; if (isOpen()) draw(); }
    }
    if (m.t === 'safe-log') { acts = m.rows; locked = m.locked || []; skillNames = m.names || {}; devices = m.devices || []; if (isOpen()) draw(); }
  }
  let drawn = '';
  function draw2() { const d = [...box().querySelectorAll('.fold')][1]; d?.querySelector('.inside').replaceChildren(...status.map(x => el('p', {textContent: x}))); }
  function init(x) {
    tools = x; $('shut').onclick = close;
    addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
    document.addEventListener('pointerdown', e => { if (isOpen() && !e.target.closest('#settings')) { close(); e.preventDefault(); e.stopPropagation(); tools.shield(); } }, true);
  }
  return {init, told, open, close, isOpen, put: set, redraw: () => { if (isOpen()) draw(); }, get v() { return v; }};
})();
