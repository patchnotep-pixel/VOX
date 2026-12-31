'use strict';
// 스킬(7.0.0). 무엇을 넣고 켤지는 여기서 고르고, 돌리고 지키는 일은 PC가 한다(vox/skills.py, vox/skilled.py).
const skill = (() => {
  const $ = id => document.getElementById(id), t = T.t, box = () => $(host === 'store' ? 'storebody' : 'skillrows');
  let host = 'skill';                       // 마켓은 스토어의 스킬 칸에 그린다
  let tools, v = {mine: [], gallery: [], kinds: {}, folder: '', broken: []}, tab = 'mine', sure = '', wait = null, why = '', unfold = new Set(), tries = {}, trying = '';
  let mk = {items: [], more: false, signed: false, mine: [], hidden: [], q: '', sort: 'top', page: 0, loaded: false}, look = null, rate = {stars: 0, text: ''}, note = '', flagging = false, timer = 0, toTop = false;
  const el = (tag, props = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, x] of Object.entries(props)) if (x !== undefined) k === 'on' ? Object.entries(x).forEach(([n, f]) => e.addEventListener(n, f)) : k in e && k !== 'list' ? e[k] = x : e.setAttribute(k, x);
    e.append(...kids.filter(x => x !== null && x !== undefined && x !== '' && x !== false)); return e;
  };
  const icon = d => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.append(p); return s; };
  const BACK = 'M15 6l-6 6 6 6', FIND = 'M10.5 17a6.5 6.5 0 1 1 0-13 6.5 6.5 0 0 1 0 13zM15.3 15.3 20 20', MAILI = 'M4 6.5h16v11H4zM4.5 7l7.5 6 7.5-6';
  const DOWN = 'm7 10 5 5 5-5', PLUS = 'M12 5v14M5 12h14', FILE = 'M7 3.5h6.5L18 8v12.5H7zM13 3.5V8h5', TALK = 'M5 6.5h14v9H10l-4 3v-3H5z';
  const send = (what, more = {}) => tools.send({t: what, ...more}), isOpen = () => host === 'store' ? store.isOpen() : $('skill').classList.contains('open');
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
          el('button', {type: 'button', className: 'small', textContent: t('sk_export'), on: {click: () => send('skill-export', {id: x.id})}}),
          !x.official && x.kind !== 'python' ? el('button', {type: 'button', className: 'small', textContent: mk.mine.includes(x.id) ? t('mk_unshare') : t('mk_share'), on: {click: () => { note = ''; send(mk.mine.includes(x.id) ? 'market-unshare' : 'market-share', {id: x.id}); }}}) : null),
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
    if (host === 'skill') { for (const b of $('skilltabs').children) b.setAttribute('aria-checked', b.dataset.tab === tab); $('skilltabs').style.setProperty('--i', ['mine', 'gallery'].indexOf(tab)); }
    const out = [];
    if (why) out.push(el('p', {className: 'notice', role: 'alert', textContent: why}));
    if (note && !(tab === 'market' && look)) out.push(el('p', {className: 'notice', role: 'status', textContent: note}));
    if (wait?.skill) out.push(checking());
    if (tab === 'mine') {
      out.push(el('section', {className: 'group'}, ...(v.mine.length ? v.mine.map(mine) : [el('p', {className: 'row faint', textContent: t('sk_none')})])));
      out.push(el('section', {className: 'group'}, act(t('sk_import'), () => $('skillfile').click(), FILE), el('div', {className: 'row tall'}, label(t('sk_make'), t('sk_make2')), icon(TALK))));
      if (v.broken.length) out.push(el('section', {className: 'group'}, el('h2', {textContent: t('sk_broken')}), ...v.broken.map(b => el('p', {className: 'row faint', textContent: b}))));
      out.push(el('p', {className: 'foot', textContent: t('sk_folder', v.folder)}));
    } else if (tab === 'market') {
      out.push(...(look ? shown() : shop()));
    } else {
      out.push(el('section', {className: 'group'}, ...(v.gallery.length ? v.gallery.map(offered) : [el('p', {className: 'row faint', textContent: t('sk_allin')})])));
      out.push(el('p', {className: 'foot', textContent: t('sk_free')}));
    }
    const keep = document.activeElement && document.activeElement.id === 'mktq', at = keep ? document.activeElement.selectionStart : 0;
    box().replaceChildren(...out); box().scrollTop = toTop ? 0 : top; toTop = false;
    if (keep) { const f = $('mktq'); f.focus({preventScroll: true}); f.setSelectionRange(at, at); }
  }

  // ---------------------------------------------- 마켓: 다른 사람이 올린 스킬. 넣기 전에는 파일로 받을 때와 같은 확인을 거친다
  const have = id => v.mine.some(s => s.id === id), kindName = k => k === 'js' ? t('sk_js') : t('sk_stepskind');
  const starLine = x => x.votes ? `★ ${x.stars.toFixed(1)} (${x.votes})` : t('mk_nostars');
  const meta = x => [t('mk_by', x.by || '?'), starLine(x), t('mk_gets', x.gets), kindName(x.kind)].join(' · ');
  const ask = (more = {}) => send('market', {q: mk.q, sort: mk.sort, page: 0, ...more});
  const toMail = () => el('section', {className: 'group'}, el('p', {className: 'row faint', textContent: t('mk_signin')}), act(t('mk_tomail'), () => { close(); tools.mail(); }, MAILI));
  function shop() {
    const out = [], find = el('input', {type: 'text', id: 'mktq', maxLength: 40, value: mk.q, placeholder: t('mk_find'), 'aria-label': t('mk_find'), enterKeyHint: 'search'});
    find.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { mk.q = find.value.trim(); ask(); }, 350); });
    out.push(el('form', {className: 'row mfind', on: {submit: e => { e.preventDefault(); clearTimeout(timer); mk.q = find.value.trim(); ask(); }}}, icon(FIND), find));
    const order = el('div', {className: 'parts mksort', role: 'radiogroup', 'aria-label': t('mk_sort')}, ...['top', 'new', 'gets'].map(k => el('button', {type: 'button', role: 'radio', 'aria-checked': mk.sort === k, textContent: t(k === 'gets' ? 'mk_most' : 'mk_' + k), on: {click: () => { if (mk.sort === k) return; mk.sort = k; draw(); ask(); }}})));
    order.style.setProperty('--i', ['top', 'new', 'gets'].indexOf(mk.sort)); out.push(order);
    if (!mk.loaded) out.push(el('p', {className: 'row faint', textContent: t('mk_loading')}));
    else if (!mk.items.length) out.push(el('p', {className: 'empty', textContent: mk.q ? t('mk_none') : t('mk_empty')}));
    else out.push(el('section', {className: 'group mklist'}, ...mk.items.map(x => el('button', {type: 'button', className: 'row mkt', 'data-id': x.id, on: {click: () => { look = {item: x, reviews: [], wait: true}; rate = {stars: 0, text: ''}; flagging = false; note = ''; toTop = true; draw(); send('market-get', {id: x.id}); }}},
      el('span', {className: 'label'}, x.name, el('small', {textContent: x.about}), el('small', {className: 'meta', textContent: meta(x)})), have(x.id) ? el('span', {className: 'got', textContent: t('mk_have')}) : icon('m9 6 6 6-6 6')))));
    if (mk.more) out.push(el('button', {type: 'button', className: 'row mmore', textContent: t('mi_more'), on: {click: () => send('market', {q: mk.q, sort: mk.sort, page: mk.page + 1})}}));
    out.push(mk.signed ? el('p', {className: 'foot', textContent: t('mk_foot')}) : toMail());
    return out;
  }
  function shown() {
    const x = look.item, out = [act(t('mk_back'), () => { look = null; note = ''; toTop = true; draw(); }, BACK, 'row mkback')];
    if (note) out.push(el('p', {className: 'notice', role: 'status', textContent: note}));
    const high = (x.scan || []).some(w => w.level === 'high'), mine = look.reviews.find(r => r.mine);
    out.push(el('section', {className: 'group mkshow'}, el('div', {className: 'inside'},
      el('p', {className: 'big', textContent: x.name}), el('p', {textContent: x.about}), el('p', {className: 'meta', textContent: [meta(x), 'v' + x.version].join(' · ')}),
      x.hidden ? el('p', {className: 'warn', textContent: t('mk_hidden')}) : null, x.broken ? el('p', {className: 'warn', textContent: x.broken}) : null,
      x.say?.length ? el('p', {className: 'say', textContent: `${t('sk_say')}: ${said(x)}`}) : null,
      x.steps?.length ? el('ol', {className: 'needs'}, ...x.steps.map(s => el('li', {textContent: s}))) : null,
      look.wait ? null : el('p', {textContent: x.needs?.length ? t('sk_asks') : t('sk_nothing')}), x.needs?.length ? el('ul', {className: 'needs'}, ...x.needs.map(k => el('li', {textContent: v.kinds[k] || k}))) : null,
      look.wait || x.broken ? null : el('div', {className: 'scan' + (high ? ' high' : '')}, el('p', {className: 'meta', textContent: t('sk_scan')}),
        (x.scan || []).length ? el('ul', {className: 'needs'}, ...x.scan.map(w => el('li', {className: w.level, textContent: w.text}))) : el('p', {className: 'clean', textContent: t('sk_clean')})),
      el('div', {className: 'acts'}, x.mine ? twice('unshare' + x.id, t('mk_unshare'), t('mk_unsure'), () => send('market-unshare', {id: x.id}))
        : have(x.id) ? el('button', {type: 'button', className: 'small', disabled: true, textContent: t('mk_have')})
        : el('button', {type: 'button', className: 'small go', disabled: !!(look.wait || x.broken || x.hidden), textContent: t('mk_take'), on: {click: () => { note = ''; send('market-take', {id: x.id}); }}})))));
    if (!look.wait && !x.mine && !x.hidden) {
      if (!x.signed) out.push(toMail());
      else {
        const text = el('textarea', {maxLength: 300, rows: 2, value: rate.text, placeholder: t('mk_review'), 'aria-label': t('mk_review')});
        text.addEventListener('input', () => { rate.text = text.value; });
        out.push(el('section', {className: 'group mkrate'}, el('h2', {textContent: mine ? t('mk_yours') : t('mk_rate')}),
          el('div', {className: 'stars', role: 'radiogroup', 'aria-label': t('mk_rate')}, ...[1, 2, 3, 4, 5].map(n => el('button', {type: 'button', role: 'radio', 'aria-checked': rate.stars === n, 'aria-label': t('mk_nstars', n), className: rate.stars >= n ? 'on' : '', textContent: '★', on: {click: () => { rate.stars = n; draw(); }}}))),
          text, el('div', {className: 'acts'}, el('button', {type: 'button', className: 'small go', disabled: !rate.stars, textContent: t('mk_send'), on: {click: () => send('market-rate', {id: x.id, stars: rate.stars, text: rate.text})}}),
            mine ? el('button', {type: 'button', className: 'small', textContent: t('mk_unrate'), on: {click: () => { rate = {stars: 0, text: ''}; send('market-unrate', {id: x.id}); }}}) : null)));
        out.push(el('section', {className: 'group mkflag'}, x.flagged ? el('p', {className: 'row faint', textContent: t('mk_flagged')})
          : flagging ? el('div', {className: 'inside'}, el('p', {textContent: t('mk_whyq')}), el('div', {className: 'acts'}, ...['harm', 'broken', 'spam', 'rude', 'other'].map(k => el('button', {type: 'button', className: 'small', textContent: t('mk_w_' + k), on: {click: () => { flagging = false; send('market-report', {id: x.id, why: k}); }}})),
              el('button', {type: 'button', className: 'small', textContent: t('cancel'), on: {click: () => { flagging = false; draw(); }}})))
          : act(t('mk_report'), () => { flagging = true; draw(); }, 'M5 21V4h11l-1.5 4L16 12H5')));
      }
    }
    if (look.reviews.length) out.push(el('section', {className: 'group mkrevs'}, el('h2', {textContent: t('mk_reviews', look.reviews.length)}),
      ...look.reviews.map(r => el('div', {className: 'row mkrev'}, el('span', {className: 'label'}, el('b', {textContent: r.name || '?'}), el('small', {className: 'meta', textContent: `${'★'.repeat(r.stars)}${'☆'.repeat(5 - r.stars)} · ${ago(r.at)}`}), r.text ? el('span', {textContent: r.text}) : null)))));
    else if (!look.wait) out.push(el('p', {className: 'empty', textContent: t('mk_norev')}));
    return out;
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

  function open(where) { host = 'skill'; tab = where || 'mine'; why = ''; note = ''; look = null; ask(); $('skill').classList.add('open'); $('skill').setAttribute('aria-hidden', 'false'); document.body.classList.add('deep'); tools.layout(); $('skillshut').focus({preventScroll: true}); send('skills'); draw(); }
  function close() { if (host === 'store') { store.close(); return; } if (!isOpen()) return; if ($('skill').contains(document.activeElement)) document.activeElement.blur(); $('skill').classList.remove('open'); $('skill').setAttribute('aria-hidden', 'true'); document.body.classList.remove('deep'); wait = null; sure = ''; tools.layout(); }
  function told(m) {
    if (m.t === 'skills') { v = m; why = ''; draw(); }
    else if (m.t === 'skill-check') { if (m.ok && (m.text || wait && !wait.skill)) { wait = {...(wait || {}), text: m.text || wait.text, skill: m.skill, steps: m.steps || [], replace: m.replace, scan: m.scan || []}; why = ''; toTop = true; } else { wait = null; why = m.why || t('sk_bad'); } draw(); }
    else if (m.t === 'market') { const add = m.page > 0 && mk.loaded; mk = {...m, items: add ? [...mk.items, ...m.items] : m.items, loaded: true}; draw(); }
    else if (m.t === 'market-skill') { if (look && look.item.id === m.item.id) { const mine = m.reviews.find(r => r.mine); look = {item: m.item, reviews: m.reviews}; if (mine && !rate.stars) rate = {stars: mine.stars, text: mine.text}; draw(); } }
    else if (m.t === 'market-done') { note = m.text || ''; if (m.what === 'shared' || m.what === 'unshared') { if (m.what === 'unshared' && look?.item.id === m.id) look = null; ask(); } if (m.what === 'no' && look?.wait) look.wait = false; toTop = true; draw(); }
    else if (m.t === 'skill-error') { why = m.why; draw(); }
    else if (m.t === 'skill-try') { tries[m.id] = m; trying = ''; unfold.add(m.id); draw(); }
    else if (m.t === 'skill-file') save(m.name, m.text);
  }
  function init(x) {
    tools = x; $('skillshut').onclick = close;
    for (const b of $('skilltabs').children) b.onclick = () => { tab = b.dataset.tab; wait = null; why = ''; note = ''; look = null; draw(); if (tab === 'market') ask(); };
    $('skillfile').addEventListener('change', picked);
    addEventListener('keydown', e => { if (e.key !== 'Escape' || !isOpen()) return; if (look && tab === 'market') { look = null; draw(); } else close(); });
  }
  // 스토어가 스킬 칸을 열고 닫을 때 부른다
  function market(on) {
    if (on) { host = 'store'; tab = 'market'; look = null; note = ''; why = ''; wait = null; toTop = true; ask(); send('skills'); draw(); }
    else if (host === 'store') { host = 'skill'; tab = 'mine'; look = null; wait = null; note = ''; }
  }
  return {init, told, open, close, isOpen, market};
})();
