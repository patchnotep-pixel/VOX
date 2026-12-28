'use strict';
// 기억 관리(7.0.0). 복스가 기억하는 것과 지난 대화를 찾고, 고치고, 하나씩 지우고, 파일로 받는다. 기억은 PC의 memory.db에만 있다.
const mind = (() => {
  const $ = id => document.getElementById(id), t = T.t, box = () => $('mindrows');
  let tools, tab = 'facts', q = '', items = [], more = false, edit = 0, why = '', note = '', timer = 0;
  const el = (tag, props = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, x] of Object.entries(props)) if (x !== undefined) k === 'on' ? Object.entries(x).forEach(([n, f]) => e.addEventListener(n, f)) : k in e ? e[k] = x : e.setAttribute(k, x);
    e.append(...kids.filter(x => x !== null && x !== undefined && x !== '' && x !== false)); return e;
  };
  const NS = 'http://www.w3.org/2000/svg', X = 'M7 7l10 10M17 7 7 17', PEN = 'M4.5 19.5l1-4.2L15.8 5a1.9 1.9 0 0 1 2.7 0l.5.5a1.9 1.9 0 0 1 0 2.7L8.7 18.5z';
  const icon = d => { const s = document.createElementNS(NS, 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); s.append(p); return s; };
  const lang = () => document.documentElement.lang || 'en';
  const when = s => new Date(s * 1000).toLocaleString(lang(), {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'});
  const isOpen = () => $('mind').classList.contains('open');
  const send = (what, more = {}) => tools.send({t: what, kind: tab, q, ...more});

  function fact(f) {
    if (edit === f.id) {
      const input = el('input', {type: 'text', maxLength: 300, value: f.text, 'aria-label': t('mi_edit')});
      const save = e => { e.preventDefault(); const v = input.value.trim(); edit = 0; if (v && v !== f.text) send('mind-edit', {id: f.id, text: v}); else draw(); };
      setTimeout(() => { input.focus(); input.select(); }, 30);
      return el('form', {className: 'row mrow editing', on: {submit: save}}, input, el('button', {type: 'submit', className: 'small', textContent: t('mi_save')}),
        el('button', {type: 'button', className: 'small', textContent: t('cancel'), on: {click: () => { edit = 0; draw(); }}}));
    }
    return el('div', {className: 'row mrow'}, el('span', {className: 'label'}, el('span', {textContent: f.text}), el('small', {textContent: when(f.at)})),
      el('button', {type: 'button', className: 'mi', 'aria-label': `${t('mi_edit')}: ${f.text}`, on: {click: () => { edit = f.id; draw(); }}}, icon(PEN)),
      el('button', {type: 'button', className: 'mi', 'aria-label': `${t('drop')}: ${f.text}`, on: {click: () => send('mind-drop', {id: f.id})}}, icon(X)));
  }
  function talkRow(x) {
    return el('div', {className: 'row mrow talkrow'}, el('span', {className: 'label'}, el('small', {textContent: when(x.at)}),
      el('span', {className: 'you', textContent: x.user}), el('span', {className: 'vox', textContent: x.vox})),
      el('button', {type: 'button', className: 'mi', 'aria-label': `${t('drop')}: ${x.user}`, on: {click: () => send('mind-drop', {id: x.id})}}, icon(X)));
  }
  function draw() {
    if (!isOpen()) return;
    const top = box().scrollTop;
    for (const b of $('mindtabs').children) b.setAttribute('aria-checked', b.dataset.tab === tab);
    $('mindtabs').style.setProperty('--i', tab === 'facts' ? 0 : 1);
    const out = [];
    if (why) out.push(el('p', {className: 'notice', role: 'alert', textContent: why}));
    if (note) out.push(el('p', {className: 'notice', role: 'status', textContent: note}));
    const find = el('input', {type: 'text', id: 'mindq', maxLength: 80, value: q, placeholder: t('mi_find'), 'aria-label': t('mi_find'), enterKeyHint: 'search'});
    find.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { q = find.value.trim(); send('mind'); }, 300); });
    out.push(el('form', {className: 'row mfind', on: {submit: e => { e.preventDefault(); q = find.value.trim(); send('mind'); }}}, icon('M10.5 17a6.5 6.5 0 1 1 0-13 6.5 6.5 0 0 1 0 13zM15.3 15.3 20 20'), find));
    if (tab === 'facts') {
      const add = el('input', {type: 'text', maxLength: 300, placeholder: t('mi_addph'), 'aria-label': t('mi_add')});
      out.push(el('form', {className: 'row madd', on: {submit: e => { e.preventDefault(); const v = add.value.trim(); if (v) { q = ''; send('mind-add', {text: v}); } }}}, add, el('button', {type: 'submit', className: 'small', textContent: t('mi_add')})));
    }
    const list = items.map(tab === 'facts' ? fact : talkRow);
    out.push(list.length ? el('section', {className: 'group mlist'}, ...list) : el('p', {className: 'empty', textContent: q ? t('mi_none') : tab === 'facts' ? t('nofacts') : t('mi_notalk')}));
    if (more) out.push(el('button', {type: 'button', className: 'row mmore', textContent: t('mi_more'), on: {click: () => send('mind', {before: items[items.length - 1].id})}}));
    out.push(el('section', {className: 'group'}, el('button', {type: 'button', className: 'row', id: 'mindsave', on: {click: () => tools.send({t: 'mind-export'})}}, el('span', {className: 'label', textContent: t('mi_export')}), icon('M12 4v11M7.5 10.5 12 15l4.5-4.5M5 19h14'))),
      el('p', {className: 'foot', textContent: t('mi_local')}));
    const keep = document.activeElement && document.activeElement.id === 'mindq', at = keep ? document.activeElement.selectionStart : 0;
    box().replaceChildren(...out); box().scrollTop = top;
    if (keep) { const f = $('mindq'); f.focus({preventScroll: true}); f.setSelectionRange(at, at); }
  }
  function save(data) {
    const d = new Date(), name = `vox-memories-${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}.json`;
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 1)], {type: 'application/json'})), a = el('a', {href: url, download: name});
    document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 60000);
    note = t('mi_saved').replace('{f}', data.facts.length).replace('{t}', data.talks.length); draw();
  }
  function open() {
    tab = 'facts'; q = ''; items = []; more = false; edit = 0; why = note = '';
    $('mind').classList.add('open'); $('mind').setAttribute('aria-hidden', 'false'); document.body.classList.add('deep'); tools.layout(); $('mindshut').focus({preventScroll: true}); send('mind'); draw();
  }
  function close() {
    if (!isOpen()) return; if ($('mind').contains(document.activeElement)) document.activeElement.blur();
    $('mind').classList.remove('open'); $('mind').setAttribute('aria-hidden', 'true'); document.body.classList.remove('deep'); edit = 0; tools.layout();
  }
  function told(m) {
    if (m.t === 'mind') { if (m.kind !== tab) return; items = m.add ? items.concat(m.items) : m.items; more = m.more; why = ''; draw(); }
    else if (m.t === 'mind-error') { why = m.why; draw(); }
    else if (m.t === 'mind-file') save(m.data);
  }
  function init(x) {
    tools = x; $('mindshut').onclick = close;
    for (const b of $('mindtabs').children) b.onclick = () => { if (tab === b.dataset.tab) return; tab = b.dataset.tab; items = []; more = false; edit = 0; why = note = ''; send('mind'); draw(); };
    addEventListener('keydown', e => { if (e.key !== 'Escape' || !isOpen()) return; if (edit) { edit = 0; draw(); } else close(); });
  }
  return {init, told, open, close, isOpen};
})();
