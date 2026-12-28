'use strict';
// 알람과 루틴. 적어 두고 울리는 일은 PC가 하고, 여기서는 보여 주고 고친다. 울릴 때는 종소리를 PC와 같은 박자로 낸다: 둘 다 PC 시계의 4초마다 처음으로 돌아간다.
const alarm = (() => {
  const $ = id => document.getElementById(id), t = T.t, LAP = 4;
  let tools, v = {items: [], missed: []}, off = 0, tab = 'alarms', at = null, sure = '', ringing = null, tune = null, bell = null;
  const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, x] of Object.entries(props)) if (x !== undefined) k in e && k !== 'list' ? e[k] = x : e.setAttribute(k, x); e.append(...kids.filter(x => x !== null && x !== undefined && x !== false)); return e; };
  const icon = d => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.append(p); return s; };
  const CHECK = 'm5 12.5 4.5 4.5L19 7.500', PLUS = 'M12 5v14M5 12h14', CROSS = 'M7 7l10 10M17 7 7 17', PLAY = 'M8 5.500v13l10.500-6.500z', isOpen = () => $('alarm').classList.contains('open'), send = (what, more = {}) => tools.send({t: what, ...more});
  const ko = () => document.documentElement.lang === 'ko', now = () => Date.now() + off, two = n => String(n).padStart(2, '0');
  const twice = (key, label, go, cls) => el('button', {type: 'button', className: cls + (sure === key ? ' hot' : ''), textContent: t(sure === key ? 'mailsure' : label), onclick: () => { if (sure !== key) { sure = key; draw(); setTimeout(() => { if (sure === key) { sure = ''; draw(); } }, 4000); } else { sure = ''; go(); } }});

  // ---------------------------------------------- 때를 글로
  const clock = ([h, m]) => new Date(2024, 0, 1, h, m).toLocaleTimeString(document.documentElement.lang, {hour: 'numeric', minute: '2-digit'});
  const NAMES = () => [...Array(7)].map((_, i) => new Date(2024, 0, 1 + i).toLocaleDateString(document.documentElement.lang, {weekday: 'short'}));
  function days(list) { const k = list.join(''); return !list.length ? '' : k === '0123456' ? t('everyday') : k === '01234' ? t('weekdays') : k === '56' ? t('weekends') : list.map(d => NAMES()[d]).join(ko() ? '·' : ', '); }
  function span(ms) { const s = Math.max(0, Math.round(ms / 1000)), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`; }
  function day(ms) { const d = new Date(ms), n = new Date(now()), a = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(n.getFullYear(), n.getMonth(), n.getDate())) / 864e5); return a <= 0 ? t('today') : a === 1 ? t('tomorrow') : d.toLocaleDateString(document.documentElement.lang, a < 7 ? {weekday: 'long'} : {month: 'long', day: 'numeric'}); }
  const every = s => t('everyn', s % 3600 ? t('nmin', Math.round(s / 60)) : t('nhour', s / 3600));
  const going = x => x.kind === 'timer' || x.again;

  // ---------------------------------------------- 알람 목록
  const swap = x => el('button', {type: 'button', className: 'switch flip', role: 'switch', 'aria-checked': x.on, 'aria-label': x.name || t('alarm'), onclick: e => { const on = !x.on; x.on = on; e.currentTarget.setAttribute('aria-checked', on); e.currentTarget.closest('.row').classList.toggle('dim', !on); send('alarm-on', {id: x.id, on}); }}, el('i'));
  const running = x => el('div', {className: 'card count', 'data-id': x.id}, el('span', {textContent: x.again ? t('againsoon') : x.name || t('timer')}), el('output', {textContent: span(x.at - now())}), el('b', {}, el('i')), el('button', {type: 'button', className: 'pill', textContent: t('cancel'), onclick: () => send('alarm-drop', {id: x.id})}));
  function alarms() {
    const list = v.items.filter(x => ['alarm', 'note'].includes(x.kind) && !x.again), clocks = v.items.filter(going);
    return [v.missed.length ? el('div', {className: 'card missed'}, ...v.missed.map(x => el('p', {textContent: t('missed', `${day(x.at)} ${clock([new Date(x.at).getHours(), new Date(x.at).getMinutes()])}${x.name ? ' · ' + x.name : ''}`)})), el('button', {type: 'button', className: 'pill', textContent: t('seen'), onclick: () => send('alarm-seen')})) : null,
      ...clocks.map(running), el('section', {className: 'quick'}, el('h2', {textContent: t('timer')}), el('div', {}, ...[1, 3, 5, 10, 30, 60].map(n => el('button', {type: 'button', textContent: n < 60 ? t('nmin', n) : t('nhour', 1), onclick: () => { tools.audio(); send('timer', {seconds: n * 60}); }})))),
      el('button', {type: 'button', className: 'write', onclick: () => edit({kind: 'alarm', time: null, days: [], name: '', steps: [], on: true})}, icon(PLUS), el('span', {textContent: t('newalarm')})),
      list.length ? el('div', {className: 'group list'}, ...list.map(x => el('div', {className: 'row item' + (x.on ? '' : ' dim')}, el('button', {type: 'button', className: 'label', onclick: () => edit(x)}, el('strong', {className: 'big', textContent: x.every ? every(x.every) : clock(x.time || [new Date(x.at).getHours(), new Date(x.at).getMinutes()])}),
        el('small', {textContent: [x.every ? '' : x.days.length ? days(x.days) : x.on && x.at ? day(x.at) : t('once'), x.name].filter(Boolean).join(' · ') + (x.steps.length ? ' → ' + x.steps.join(', ') : '')})), swap(x)))) : null, el('p', {className: 'how', textContent: t('alarmhow')})];
  }

  // ---------------------------------------------- 루틴 목록
  const IDEAS = () => [[t('idea1'), t('idea1s')], [t('idea2'), t('idea2s')], [t('idea3'), t('idea3s')]].map(([phrase, s]) => ({kind: 'routine', phrase, steps: s.split('|'), time: null, days: [], on: true}));
  function routines() {
    const list = v.items.filter(x => x.kind === 'routine' && !x.again), card = (x, idea) => el('div', {className: 'row item' + (x.on ? '' : ' dim')}, el('button', {type: 'button', className: 'label', onclick: () => edit({...x})}, el('strong', {textContent: x.phrase ? `“${x.phrase}”` : x.name}),
      el('small', {textContent: [x.time ? `${x.days.length ? days(x.days) : x.at ? day(x.at) : ''} ${clock(x.time)}`.trim() : x.at ? `${day(x.at)} ${clock([new Date(x.at).getHours(), new Date(x.at).getMinutes()])}` : '', x.when ? t('rt_w_' + x.when) : '', x.steps.join(' → ')].filter(Boolean).join(' · ')})), idea ? icon(PLUS) : el('button', {type: 'button', className: 'play', 'aria-label': t('runit'), onclick: () => { tools.audio(); close(); send('routine', {id: x.id}); }}, icon(PLAY)));
    const log = (v.log || []).slice(0, 10), at2 = ms => `${day(ms)} ${clock([new Date(ms).getHours(), new Date(ms).getMinutes()])}`;
    return [el('div', {className: 'group'}, el('button', {type: 'button', className: 'row switch', id: 'rtpause', role: 'switch', 'aria-checked': !!v.paused, onclick: () => send('routines-pause', {on: !v.paused})}, el('span', {className: 'label', textContent: t('rt_pause')}), el('i'))),
      v.paused ? el('p', {className: 'notice', role: 'status', textContent: t('rt_paused')}) : null,
      el('button', {type: 'button', className: 'write', onclick: () => edit({kind: 'routine', phrase: '', steps: [], time: null, days: [], on: true, when: ''})}, icon(PLUS), el('span', {textContent: t('newroutine')})), list.length ? el('div', {className: 'group list'}, ...list.map(x => card(x))) : null,
      el('p', {className: 'how', textContent: t('routinehow')}), list.length < 3 ? el('section', {className: 'group'}, el('h2', {textContent: t('ideas')}), ...IDEAS().filter(i => !list.some(x => x.phrase === i.phrase)).map(x => card(x, true))) : null,
      log.length ? el('section', {className: 'group runlog'}, el('h2', {textContent: t('rt_log')}), ...log.map(x => el('div', {className: 'row'}, el('span', {className: 'label'}, el('span', {textContent: x.name || t('routine')}), el('small', {textContent: [at2(x.at), t('rt_h_' + x.how), x.result === 'run' ? '' : t('rt_r_' + x.result)].filter(Boolean).join(' · ')}))))) : null];
  }

  // ---------------------------------------------- 고치기
  function edit(x) { const n = new Date(now() + 36e5); at = {...x, days: [...x.days], steps: [...x.steps], timed: !!(x.time || x.kind === 'routine' && x.at), time: x.time || (x.at && !x.every ? [new Date(x.at).getHours(), new Date(x.at).getMinutes()] : x.kind === 'alarm' ? [7, 0] : [n.getHours(), 0])}; draw(true); }
  function steps() {
    const box = el('div', {className: 'group steps'}, el('h2', {textContent: t(at.kind === 'routine' ? 'todos' : 'aftersteps')}));
    at.steps.forEach((s, i) => box.append(el('div', {className: 'row'}, el('b', {textContent: i + 1}), el('input', {type: 'text', maxLength: 200, value: s, 'aria-label': `${t('todos')} ${i + 1}`, enterKeyHint: 'next', autocomplete: 'off', oninput: e => { at.steps[i] = e.target.value; ready(); }, onkeydown: e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); more(); } }}), el('button', {type: 'button', className: 'off', 'aria-label': t('drop'), onclick: () => { at.steps.splice(i, 1); draw(); ready(); }}, icon(CROSS)))));
    if (at.steps.length < 12) box.append(el('button', {type: 'button', className: 'row add', onclick: more}, el('span', {className: 'label', textContent: t('addstep')}), icon(PLUS)));
    return box;
  }
  function more() { if (at.steps.length < 12) { at.steps.push(''); draw(); const all = $('clocks').querySelectorAll('.steps input'); all[all.length - 1]?.focus(); } }
  const whole = () => ({...at, steps: at.steps.map(s => s.trim()).filter(Boolean), phrase: (at.phrase || '').trim(), name: (at.name || '').trim()});
  const fine = x => x.kind !== 'routine' || x.steps.length && (x.phrase || at.timed || x.when);
  function ready() { const b = $('clocks').querySelector('.save'); if (b) b.disabled = !fine(whole()); }
  function save() {
    const x = whole(); if (!fine(x)) return; const routine = x.kind === 'routine';
    send('alarm-set', {item: {id: x.id, kind: x.kind, name: routine ? x.phrase || x.name || x.steps[0].slice(0, 60) : x.name, time: x.every || routine && !at.timed ? null : x.time, days: at.timed || !routine ? x.days : [], steps: x.steps, phrase: x.phrase, when: routine ? at.when || '' : '', on: true}}); at = null; draw(true);
  }
  function editing() {
    const routine = at.kind === 'routine', when = () => el('div', {className: 'group'}, el('label', {className: 'row time'}, el('span', {className: 'label', textContent: t('time')}), el('input', {type: 'time', value: `${two(at.time[0])}:${two(at.time[1])}`, required: true, oninput: e => { const [h, m] = e.target.value.split(':').map(Number); if (e.target.value) at.time = [h, m]; }})),
      el('div', {className: 'row week', role: 'group', 'aria-label': t('repeat')}, ...NAMES().map((n, d) => el('button', {type: 'button', textContent: n, 'aria-pressed': at.days.includes(d), onclick: e => { at.days = at.days.includes(d) ? at.days.filter(q => q !== d) : [...at.days, d].sort(); e.currentTarget.setAttribute('aria-pressed', at.days.includes(d)); }}))));
    return [routine ? el('div', {className: 'group'}, el('h2', {textContent: t('phrase')}), el('div', {className: 'row'}, el('input', {type: 'text', className: 'say', maxLength: 40, value: at.phrase || '', placeholder: t('phraseph'), 'aria-label': t('phrase'), autocomplete: 'off', oninput: e => { at.phrase = e.target.value; ready(); }}))) : at.every ? el('div', {className: 'group'}, el('div', {className: 'row'}, el('span', {className: 'label', textContent: every(at.every)}))) : when(),
      routine ? null : el('div', {className: 'group'}, el('div', {className: 'row'}, el('span', {className: 'label', textContent: t('alarmname')}), el('input', {type: 'text', maxLength: 60, value: at.name || '', placeholder: t('alarmnameph'), 'aria-label': t('alarmname'), autocomplete: 'off', oninput: e => { at.name = e.target.value; }}))),
      routine ? el('div', {className: 'group cue', role: 'radiogroup', 'aria-label': t('rt_when')}, el('h2', {textContent: t('rt_when')}), ...['', 'start', 'phone', 'download'].map(c => el('button', {type: 'button', className: 'row', role: 'radio', 'aria-checked': (at.when || '') === c, onclick: () => { at.when = c; draw(); ready(); }}, el('span', {className: 'label', textContent: t('rt_w_' + (c || 'none'))}), (at.when || '') === c ? icon(CHECK) : null))) : null,
      at.kind === 'note' ? null : steps(), routine ? el('div', {className: 'group'}, el('button', {type: 'button', className: 'row switch', role: 'switch', 'aria-checked': at.timed, onclick: () => { at.timed = !at.timed; draw(); }}, el('span', {className: 'label', textContent: t('timedtoo')}), el('i'))) : null, routine && at.timed ? when() : null,
      el('button', {type: 'button', className: 'write save', disabled: !fine(whole()), textContent: t('save'), onclick: save}), at.id ? el('div', {className: 'acts'}, twice('del', 'delete', () => { send('alarm-drop', {id: at.id}); at = null; draw(true); }, 'pill')) : null];
  }

  function draw(top = false) {
    if (!isOpen()) return; const box = $('clocks'), y = box.scrollTop;
    $('alarmback').hidden = !at; $('alarmtabs').hidden = !!at; $('alarmtabs').style.setProperty('--i', tab === 'alarms' ? 0 : 1); $('alarmtitle').textContent = t(!at ? 'alarms' : at.kind === 'routine' ? 'routine' : 'alarm');
    for (const b of $('alarmtabs').children) b.setAttribute('aria-checked', b.dataset.tab === tab);
    box.replaceChildren(...(at ? editing() : tab === 'alarms' ? alarms() : routines()).filter(Boolean)); box.scrollTop = top ? 0 : y; count();
  }

  // ---------------------------------------------- 남은 시간. 타이머가 돌면 첫 화면 위에도 작게 보인다
  function count() {
    const some = v.items.filter(x => going(x) && x.at > now() - 900), first = some[0];
    $('left').hidden = !first; if (first) $('left').querySelector('span').textContent = span(first.at - now());
    for (const c of document.querySelectorAll('#clocks .count')) { const x = some.find(x => x.id === c.dataset.id); if (!x) continue; c.querySelector('output').textContent = span(x.at - now()); c.querySelector('i').style.transform = `scaleX(${Math.max(0, Math.min(1, (x.at - now()) / 1000 / (x.long || 1)))})`; }
    clearTimeout(count.next); if (some.length && !document.hidden) count.next = setTimeout(count, 1000 - (now() - first.at) % 1000 % 1000 || 1000);
  }

  // ---------------------------------------------- 울리기
  async function ring(m) {
    off = m.now - Date.now();
    if (!m.on) { quiet(); if (!ringing) return; ringing = null; document.body.removeAttribute('data-ring'); $('ring').setAttribute('aria-hidden', 'true'); face.toll(null); tools.layout(); face.set(m.how === 'off' ? 'happy' : 'tired'); setTimeout(() => tools.rest(), 1600); return; }
    if (!ringing || ringing.id !== m.id) { close(); tools.clear(); }
    ringing = m; $('ringtime').textContent = m.kind === 'timer' ? t('timesup') : m.clock; $('ringline').textContent = m.line; $('ringlater').textContent = t(m.kind === 'alarm' ? 'fivemore' : 'fivelater'); $('ringoff').textContent = t(m.kind === 'alarm' ? 'imup' : 'gotit');
    document.body.setAttribute('data-ring', m.soft ? 'soft' : 'loud'); $('ring').setAttribute('aria-hidden', 'false'); face.toll({off, soft: m.soft}); tools.layout(); $('ringoff').focus({preventScroll: true}); play(m);
  }
  async function play(m) {
    quiet(); const c = tools.audio(), me = tune = {parts: []}; if (!bell) bell = fetch('bell.mp3').then(r => r.arrayBuffer()).catch(() => null);
    const raw = await bell, [clip, line] = raw ? await Promise.all([c.decodeAudioData(raw.slice(0)).catch(() => null), wire.http('/ring', {cache: 'no-store'}).then(r => r.ok && r.status === 200 ? r.arrayBuffer() : null).then(b => b && c.decodeAudioData(b)).catch(() => null)]) : []; if (!clip || tune !== me) return;
    const part = (buffer, when, from, long, loud) => { const n = c.createBufferSource(), g = c.createGain(); n.buffer = buffer; g.gain.value = loud; n.connect(g); g.connect(tools.out()); n.start(when, from, long); me.parts.push(n); n.onended = () => { me.parts = me.parts.filter(x => x !== n); }; };
    if (m.soft) { part(clip, c.currentTime + .05, 2, 2, .7); if (line) part(line, c.currentTime + 2.2, 0, 30, 1); return; }
    // PC와 같은 차례: 종 한 바퀴, 말, 종 세 바퀴, 말…  지금이 몇 바퀴째인지는 울리기 시작한 때로 안다
    const base = Math.floor(m.from / 1000 / LAP), laps = line ? Math.ceil((line.duration + .12) / LAP) : 0, cycle = laps + 3; let next = Math.floor(now() / 1000 / LAP);
    const plan = () => {
      if (tune !== me) return; const here = now() / 1000;
      while (next * LAP < here + 1.5) {
        const n = next - base - 1, talk = laps && n >= 0 && n % cycle < laps, late = Math.max(0, here - next * LAP), when = c.currentTime + Math.max(0, next * LAP - here), grow = Math.min(1, .3 + .1 * Math.max(0, n + 1));
        if (late < LAP - .1 && c.state === 'running') { part(clip, when, late, LAP - late, talk ? .12 : grow); if (talk && n % cycle === 0 && late < .5) part(line, when + .12, late, 60, Math.min(1, .6 + grow * .4)); } next++;
      }
      me.timer = setTimeout(plan, 400);
    }; plan();
  }
  function quiet() { const was = tune; tune = null; if (was) { clearTimeout(was.timer); for (const n of was.parts) try { n.stop(); } catch {} } }

  function open(where, make) { tab = where || 'alarms'; at = null; $('alarm').classList.add('open'); $('alarm').setAttribute('aria-hidden', 'false'); document.body.classList.add('deep'); tools.layout(); $('alarmshut').focus({preventScroll: true}); send('alarms'); if (make) edit({kind: 'routine', phrase: typeof make === 'string' ? make : '', steps: [], time: null, days: [], on: true}); else draw(true); }
  function close() { if (!isOpen()) return; if ($('alarm').contains(document.activeElement)) document.activeElement.blur(); $('alarm').classList.remove('open'); $('alarm').setAttribute('aria-hidden', 'true'); document.body.classList.remove('deep'); at = null; tools.layout(); }
  function told(m) {
    if (m.t === 'alarms') { v = m; off = m.now - Date.now(); document.body.toggleAttribute('data-missed', v.missed.length > 0); if (!at) draw(); else if (at.id && !v.items.some(x => x.id === at.id)) { at = null; draw(true); } count(); }
    else if (m.t === 'alarm-open') open(m.tab, m.new);
    else if (m.t === 'ring') ring(m);
  }
  function init(x) {
    tools = x; $('alarmshut').onclick = close; $('alarmback').onclick = () => { at = null; draw(true); }; $('left').onclick = () => open();
    $('alarmtabs').onclick = e => { const b = e.target.closest('button'); if (b) { tab = b.dataset.tab; draw(true); } };
    $('ringoff').onclick = () => { tools.audio(); send('ring-off'); quiet(); }; $('ringlater').onclick = () => { tools.audio(); send('ring-later', {minutes: 5}); quiet(); };
    $('ring').addEventListener('pointerdown', () => { const c = tools.audio(); if (ringing && !tune?.parts.length && c) setTimeout(() => ringing && !tune?.parts.length && play(ringing), 250); });      // 소리는 화면을 한 번 만져야 나는 폰이 있다
    addEventListener('keydown', e => { if (e.key === 'Escape') { if (at) { at = null; draw(true); } else close(); } });
    document.addEventListener('pointerdown', e => { if (isOpen() && !e.target.closest('#alarm')) { close(); e.preventDefault(); e.stopPropagation(); tools.shield(); } }, true);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) { if (isOpen()) send('alarms'); count(); } });
  }
  return {init, told, open, close, isOpen, draw, quiet: () => { quiet(); if (ringing) { ringing = null; document.body.removeAttribute('data-ring'); face.toll(null); } }, get ringing() { return ringing; }};
})();
