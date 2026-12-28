'use strict';
// 스킬(7.0.0). 무엇을 넣고 켤지는 여기서 고르고, 돌리고 지키는 일은 PC가 한다(vox/skills.py, vox/skilled.py).
const skill = (() => {
  const $ = id => document.getElementById(id), t = T.t, box = () => $('skillrows');
  let tools, v = {mine: [], gallery: [], kinds: {}, folder: '', broken: []}, tab = 'mine', sure = '', wait = null, why = '', unfold = new Set(), tries = {}, trying = '';
  const el = (tag, props = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, x] of Object.entries(props)) if (x !== undefined) k === 'on' ? Object.entries(x).forEach(([n, f]) => e.addEventListener(n, f)) : k in e && k !== 'list' ? e[k] = x : e.setAttribute(k, x);
    e.append(...kids.filter(x => x !== null && x !== undefined && x !== '' && x !== false)); return e;
  };
  const icon = d => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.append(p); return s; };
  const DOWN = 'm7 10 5 5 5-5', PLUS = 'M12 5v14M5 12h14', FILE = 'M7 3.5h6.5L18 8v12.5H7zM13 3.5V8h5', TALK = 'M5 6.5h14v9H10l-4 3v-3H5z';
  const send = (what, more = {}) => tools.send({t: what, ...more}), isOpen = () => $('skill').classList.contains('open');
  const label = (name, hint) => el('span', {className: 'label'}, name, hint ? el('small', {textContent: hint}) : null);
  const uses = x => x.kind === 'python' ? t('sk_full') : x.needs.length ? x.needs.map(k => v.kinds[k] || k).join(', ') : t('sk_nothing');
  const said = x => x.say.map(p => `“${p.replace(/\{[a-z0-9_]+\}/g, '…')}”`).join(' · ');
  const ago = s => { const d = Math.max(0, Date.now() / 1000 - s); return d < 90 ? t('justnow') : d < 5400 ? t('minago', Math.round(d / 60)) : d < 129600 ? t('hourago', Math.round(d / 3600)) : new Date(s * 1000).toLocaleDateString(document.documentElement.lang); };
  const flip = (on, name, go, hint) => el('button', {type: 'button', className: 'row switch', role: 'switch', 'aria-checked': on, on: {click: e => { const b = e.currentTarget, now = b.getAttribute('aria-checked') !== 'true'; b.setAttribute('aria-checked', now); go(now); }}}, label(name, hint), el('i'));
  const act = (name, go, mark, cls = 'row') => el('button', {type: 'button', className: cls, on: {click: go}}, el('span', {className: 'label', textContent: name}), mark ? icon(mark) : null);
  function twice(key, name, again, go) {
    const b = act(sure === key ? again : name, () => { if (sure !== key) { sure = key; draw(); setTimeout(() => { if (sure === key) { sure = ''; draw(); } }, 4000); return; } sure = ''; go(); }, null, 'row' + (sure === key ? ' hot' : ''));
    return b;
  }

  // ---------------------------------------------- 내 스킬 하나: 접어 두고, 펴면 권한과 버튼
  function mine(x) {
    const d = el('details', {className: 'fold', 'data-id': x.id},
      el('summary', {className: 'row'}, label(x.name + (x.on ? '' : ` · ${t('off')}`), x.about), icon(DOWN)),
      el('div', {className: 'inside'},
        el('p', {className: 'say', textContent: `${t('sk_say')}: ${said(x)}`}),
        x.blocked ? el('p', {className: 'warn', textContent: t('sk_blocked')}) : null,
        flip(x.on, t('sk_onoff'), on => send('skill-on', {id: x.id, on})),
        x.kind === 'python' ? el('p', {className: 'warn', textContent: t('sk_full2')}) : null,
        ...(x.kind === 'python' ? [] : x.needs.map(k => flip(x.granted.includes(k), v.kinds[k] || k, on => send('skill-grant', {id: x.id, kind: k, on}), t('sk_perm')))),
        el('p', {className: 'meta', textContent: [x.official ? t('sk_official') : t('sk_by', x.author || '?'), 'v' + x.version, x.kind === 'js' ? t('sk_js') : x.kind === 'steps' ? t('sk_stepskind') : 'Python', x.runs.length ? t('sk_lastrun', ago(x.runs[0])) : ''].filter(Boolean).join(' · ')}),
        el('div', {className: 'acts'},
          x.on && !x.blocked && x.say.some(p => !p.includes('{')) ? el('button', {type: 'button', className: 'small', textContent: t('sk_run'), on: {click: () => { close(); send('skill-run', {id: x.id}); }}}) : null,
          el('button', {type: 'button', className: 'small', textContent: trying === x.id ? t('sk_trying') : t('sk_try'), disabled: trying === x.id, on: {click: () => { trying = x.id; delete tries[x.id]; draw(); send('skill-try', {id: x.id}); }}}),
          el('button', {type: 'button', className: 'small', textContent: t('sk_export'), on: {click: () => send('skill-export', {id: x.id})}})),
        tries[x.id] ? el('div', {className: 'tryout' + (tries[x.id].ok ? '' : ' bad'), role: 'status'}, el('p', {className: 'meta', textContent: t('sk_tried')}),
          tries[x.id].plan.length ? el('ol', {className: 'needs'}, ...tries[x.id].plan.map(s => el('li', {textContent: s}))) : el('p', {textContent: t('sk_noplan')}),
          tries[x.id].value ? el('p', {textContent: tries[x.id].value}) : null) : null,
        twice('drop' + x.id, t('sk_remove'), t('sk_removesure'), () => send('skill-drop', {id: x.id}))));
    d.open = unfold.has(x.id); d.addEventListener('toggle', () => { d.open ? unfold.add(x.id) : unfold.delete(x.id); }); return d;
  }
  // 공식 스킬 하나: 추가하기 전에 무엇을 쓰는지 보여 준다
  function offered(x) {
    const asking = wait?.offer === x.id;
    return el('div', {className: 'offer', 'data-id': x.id},
      el('div', {className: 'row'}, label(x.name, x.about), el('button', {type: 'button', className: 'small', textContent: t('sk_add'), 'aria-label': `${t('sk_add')}: ${x.name}`, on: {click: () => { if (!x.needs.length) { send('skill-add', {id: x.id, granted: []}); return; } wait = asking ? null : {offer: x.id}; draw(); }}})),
      asking ? el('div', {className: 'inside'}, el('p', {textContent: t('sk_asks')}), el('ul', {className: 'needs'}, ...x.needs.map(k => el('li', {textContent: v.kinds[k] || k}))), el('p', {className: 'say', textContent: `${t('sk_say')}: ${said(x)}`}),
        el('div', {className: 'acts'}, el('button', {type: 'button', className: 'small go', textContent: t('sk_allow'), on: {click: () => { send('skill-add', {id: x.id, granted: x.needs}); wait = null; }}}), el('button', {type: 'button', className: 'small', textContent: t('cancel'), on: {click: () => { wait = null; draw(); }}}))) : null);
  }
  // 파일로 받은 스킬: 넣기 전에 확인
  function checking() {
    const x = wait.skill;
    return el('section', {className: 'group check'}, el('h2', {textContent: t('sk_check')}),
      el('div', {className: 'inside'}, el('p', {className: 'big', textContent: x.name}), el('p', {textContent: x.about}), el('p', {className: 'meta', textContent: [t('sk_by', x.author || '?'), 'v' + x.version, x.kind === 'js' ? t('sk_js') : t('sk_stepskind')].join(' · ')}),
        el('p', {className: 'say', textContent: `${t('sk_say')}: ${said(x)}`}),
        wait.steps.length ? el('ol', {className: 'needs'}, ...wait.steps.map(s => el('li', {textContent: s}))) : null,
        el('p', {textContent: x.needs.length ? t('sk_asks') : t('sk_nothing')}), x.needs.length ? el('ul', {className: 'needs'}, ...x.needs.map(k => el('li', {textContent: v.kinds[k] || k}))) : null,
        el('div', {className: 'scan' + ((wait.scan || []).some(w => w.level === 'high') ? ' high' : '')}, el('p', {className: 'meta', textContent: t('sk_scan')}),
          (wait.scan || []).length ? el('ul', {className: 'needs'}, ...wait.scan.map(w => el('li', {className: w.level, textContent: w.text}))) : el('p', {className: 'clean', textContent: t('sk_clean')})),
        wait.replace ? el('p', {className: 'warn', textContent: t('sk_replace')}) : null,
        el('div', {className: 'acts'}, el('button', {type: 'button', className: 'small go', textContent: (wait.scan || []).some(w => w.level === 'high') ? t('sk_anyway') : t('sk_allow'), on: {click: () => { send('skill-install', {text: wait.text, granted: x.needs}); wait = null; draw(); }}}), el('button', {type: 'button', className: 'small', textContent: t('cancel'), on: {click: () => { wait = null; draw(); }}}))));
  }

  function draw() {
    if (!isOpen()) return;
    const top = box().scrollTop;
    for (const b of $('skilltabs').children) b.setAttribute('aria-checked', b.dataset.tab === tab);
    $('skilltabs').style.setProperty('--i', tab === 'mine' ? 0 : 1);
    const out = [];
    if (why) out.push(el('p', {className: 'notice', role: 'alert', textContent: why}));
    if (wait?.skill) out.push(checking());
    if (tab === 'mine') {
      out.push(el('section', {className: 'group'}, ...(v.mine.length ? v.mine.map(mine) : [el('p', {className: 'row faint', textContent: t('sk_none')})])));
      out.push(el('section', {className: 'group'}, act(t('sk_import'), () => $('skillfile').click(), FILE), el('div', {className: 'row tall'}, label(t('sk_make'), t('sk_make2')), icon(TALK))));
      if (v.broken.length) out.push(el('section', {className: 'group'}, el('h2', {textContent: t('sk_broken')}), ...v.broken.map(b => el('p', {className: 'row faint', textContent: b}))));
      out.push(el('p', {className: 'foot', textContent: t('sk_folder', v.folder)}));
    } else {
      out.push(el('section', {className: 'group'}, ...(v.gallery.length ? v.gallery.map(offered) : [el('p', {className: 'row faint', textContent: t('sk_allin')})])));
      out.push(el('p', {className: 'foot', textContent: t('sk_free')}));
    }
    box().replaceChildren(...out); box().scrollTop = top;
  }

  // 받은 파일은 글로 읽어서 PC에 보내 확인받는다. 파일은 폰에 그대로 둔다
  async function picked(e) {
    const f = e.target.files?.[0]; e.target.value = '';
    if (!f) return;
    if (f.size > 200000) { why = t('sk_big'); draw(); return; }
    const text = await f.text(); wait = {text}; why = ''; send('skill-check', {text});
  }
  function save(name, text) {
    const a = el('a', {href: URL.createObjectURL(new Blob([text], {type: 'application/json'})), download: name}); document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  function open(where) { tab = where || 'mine'; why = ''; $('skill').classList.add('open'); $('skill').setAttribute('aria-hidden', 'false'); document.body.classList.add('deep'); tools.layout(); $('skillshut').focus({preventScroll: true}); send('skills'); draw(); }
  function close() { if (!isOpen()) return; if ($('skill').contains(document.activeElement)) document.activeElement.blur(); $('skill').classList.remove('open'); $('skill').setAttribute('aria-hidden', 'true'); document.body.classList.remove('deep'); wait = null; sure = ''; tools.layout(); }
  function told(m) {
    if (m.t === 'skills') { v = m; why = ''; draw(); }
    else if (m.t === 'skill-check') { if (m.ok && wait && !wait.skill) { wait = {...wait, skill: m.skill, steps: m.steps || [], replace: m.replace, scan: m.scan || []}; why = ''; } else { wait = null; why = m.why || t('sk_bad'); } draw(); }
    else if (m.t === 'skill-error') { why = m.why; draw(); }
    else if (m.t === 'skill-try') { tries[m.id] = m; trying = ''; unfold.add(m.id); draw(); }
    else if (m.t === 'skill-file') save(m.name, m.text);
  }
  function init(x) {
    tools = x; $('skillshut').onclick = close;
    for (const b of $('skilltabs').children) b.onclick = () => { tab = b.dataset.tab; wait = null; why = ''; draw(); };
    $('skillfile').addEventListener('change', picked);
    addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  }
  return {init, told, open, close, isOpen};
})();
