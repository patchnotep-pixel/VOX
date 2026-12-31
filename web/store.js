'use strict';
// 스토어(7.0.0). VOX 칸은 복스포인트로 눈 색, 손 색, 모자를 산다. 스킬 칸은 다른 사람이 올린 스킬이고 그리는 것은 skill.js다.
const store = (() => {
  const $ = id => document.getElementById(id), t = T.t;
  let tools, tab = 'vox', v = null, sure = '', note = '', timer = null, shop = {have: 0, owned: [], price: {}};
  const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, x] of Object.entries(props)) k in e ? e[k] = x : e.setAttribute(k, x); e.append(...kids.filter(k => k !== null && k !== undefined)); return e; };
  const isOpen = () => $('store').classList.contains('open');
  const send = (what, more = {}) => tools.send({t: what, ...more});
  const owns = (kind, name) => !shop.price[`${kind}:${name}`] || shop.owned.includes(`${kind}:${name}`);
  const num = n => Number(n || 0).toLocaleString(document.documentElement.lang);
  const COIN = 'M12 3.5a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM9 12h6M12 9v6', CHECK = 'm6 12.500 4 4 8-9', LOCK = 'M7 11V8.500a5 5 0 0 1 10 0V11M6 11h12v9H6z';
  const icon = d => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); const p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', d); s.append(p); return s; };

  // 산 것 목록은 설정과 함께도 온다. 옷장과 설정에서 잠긴 것을 보여 줄 때 쓴다
  function know(x) { if (x && Array.isArray(x.owned)) { shop = {have: x.have || 0, owned: x.owned, price: x.price || {}}; if (isOpen() && tab === 'vox') draw(); } }

  // ---------------------------------------------- 친한 정도와 포인트
  function bond() {
    const pct = v.span ? Math.min(100, Math.round(v.into / v.span * 100)) : 100, bar = el('div', {className: 'bar', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': pct, 'aria-label': t('st_level', v.level)}, el('i'));
    bar.firstChild.style.setProperty('--w', pct + '%');
    return el('section', {className: 'bond'},
      el('div', {className: 'have'}, icon(COIN), el('b', {textContent: num(v.have)}), el('small', {textContent: t('st_points')})),
      el('div', {className: 'lv'}, el('b', {textContent: t('st_level', v.level)}), el('span', {textContent: v.title})), bar,
      el('p', {className: 'next', textContent: v.span ? t('st_next', num(v.span - v.into)) : t('st_top')}),
      el('p', {className: 'today', textContent: [t('st_today', num(v.today)), v.streak > 1 ? t('st_streak', v.streak) : ''].filter(Boolean).join(' · ')}));
  }
  function how() {
    const e = v.earn || {}, line = (k, key) => e[k] ? el('li', {textContent: t(key, e[k][0]).replace('{}', e[k][1])}) : null;
    return el('details', {className: 'how'}, el('summary', {textContent: t('st_how')}),
      el('ul', {}, line('talk', 'st_e_talk'), line('visit', 'st_e_visit'), line('boop', 'st_e_boop'), line('dance', 'st_e_dance'), line('badge', 'st_e_badge')));
  }

  // ---------------------------------------------- 물건
  function look(x) {
    if (x.kind === 'hat') { const names = Object.keys(wear.HATS), i = names.indexOf(x.name) - 1, b = el('i', {className: 'hat'}); if (i >= 0) b.style.backgroundPosition = `${i % 5 * 25}% ${Math.floor(i / 5) * 50}%`; return b; }
    const name = x.kind === 'paws' && x.name === 'eyes' ? (v.wearing.eyes || 'blue') : x.name;
    return el('i', {className: `${x.kind === 'eyes' ? 'eye' : 'paw'} ${name}`});
  }
  function item(x) {
    const key = `${x.kind}:${x.name}`, short = !x.owned && v.have < x.price, asking = sure === key;
    const tag = x.on ? el('span', {className: 'tag on'}, icon(CHECK), t('st_on')) : x.owned ? el('span', {className: 'tag', textContent: t('st_owned')})
      : el('span', {className: 'tag price' + (short ? ' short' : '')}, icon(short ? LOCK : COIN), asking ? t('st_sure', num(x.price)) : num(x.price));
    const b = el('button', {type: 'button', className: 'ware' + (x.on ? ' on' : '') + (asking ? ' hot' : '') + (short ? ' short' : ''), 'aria-pressed': x.on, 'aria-label': `${x.label}, ${x.on ? t('st_on') : x.owned ? t('st_owned') : t('st_cost', num(x.price))}`},
      look(x), el('span', {className: 'name', textContent: x.label}), tag);
    b.onclick = () => {
      if (x.owned) { if (x.on && x.kind === 'hat') send('store-wear', {kind: 'hat', name: 'none'}); else if (!x.on) send('store-wear', {kind: x.kind, name: x.name}); return; }
      if (short) { note = t('st_need', num(x.price - v.have)); draw(); return; }
      if (!asking) { sure = key; draw(); clearTimeout(timer); timer = setTimeout(() => { if (sure === key) { sure = ''; draw(); } }, 4000); return; }
      sure = ''; send('store-buy', {kind: x.kind, name: x.name});
    };
    return b;
  }
  function shelf(kind, title, extra = []) {
    const list = [...extra, ...v.items.filter(x => x.kind === kind)];
    return el('section', {className: 'group'}, el('h2', {textContent: t(title)}), el('div', {className: 'wares'}, ...list.map(item)));
  }

  function draw() {
    if (!isOpen()) return;
    for (const b of $('storetabs').children) b.setAttribute('aria-checked', b.dataset.tab === tab);
    $('storetabs').style.setProperty('--i', tab === 'vox' ? 0 : 1);
    if (tab !== 'vox') return;
    const box = $('storebody'), top = box.scrollTop, out = [];
    if (note) out.push(el('p', {className: 'notice', role: 'status', textContent: note}));
    if (!v) out.push(el('p', {className: 'row faint', textContent: t('mk_loading')}));
    else {
      const same = {kind: 'paws', name: 'eyes', price: 0, label: t('st_same'), owned: true, on: v.wearing.paws === 'eyes'};
      out.push(bond(), how(), shelf('eyes', 'st_eyes'), shelf('paws', 'st_paws', [same]), shelf('hat', 'st_hats'), el('p', {className: 'foot', textContent: t('st_foot')}));
    }
    box.replaceChildren(...out); box.scrollTop = top;
  }
  function pick(next) {
    tab = next; sure = ''; note = '';
    if (tab === 'skill') { draw(); skill.market(true); } else { skill.market(false); send('store'); draw(); }
  }
  function open(where) {
    $('store').classList.add('open'); $('store').setAttribute('aria-hidden', 'false'); document.body.classList.add('deep'); tools.layout(); $('storeshut').focus({preventScroll: true});
    $('storebody').scrollTop = 0; pick(where || 'vox');
  }
  function close() {
    if (!isOpen()) return; if ($('store').contains(document.activeElement)) document.activeElement.blur();
    skill.market(false); $('store').classList.remove('open'); $('store').setAttribute('aria-hidden', 'true'); document.body.classList.remove('deep'); sure = ''; tools.layout();
  }
  function told(m) {
    if (m.t !== 'store') return;
    v = m; note = m.note || ''; know({have: m.have, owned: m.items.filter(x => x.owned && x.price).map(x => `${x.kind}:${x.name}`), price: Object.fromEntries(m.items.map(x => [`${x.kind}:${x.name}`, x.price]))});
    if (m.note) $('storebody').scrollTop = 0;
    draw();
  }
  function init(x) {
    tools = x; $('storeshut').onclick = close;
    for (const b of $('storetabs').children) b.onclick = () => { if (b.dataset.tab !== tab) pick(b.dataset.tab); };
    addEventListener('keydown', e => { if (e.key === 'Escape' && isOpen() && tab === 'vox') close(); });
  }
  const price = (kind, name) => shop.price[`${kind}:${name}`] || 0;
  return {init, told, open, close, isOpen, know, owns, price, get tab() { return tab; }};
})();
