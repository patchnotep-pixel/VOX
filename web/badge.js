'use strict';
// 배지(7.0.0). 무엇을 세고 언제 주는지는 PC가 정한다(vox/badges.py). 여기서는 모아 보여 주고, 새로 받으면 잠깐 띄운다.
const badge = (() => {
  const $ = id => document.getElementById(id), t = T.t, box = () => $('badgerows'), NS = 'http://www.w3.org/2000/svg';
  let tools, v = {items: [], cats: {}, count: {got: 0, all: 0, new: 0, quiet: false}}, look = '', sure = false, why = '', queue = [], showing = null, timer = 0;
  const el = (tag, props = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, x] of Object.entries(props)) if (x !== undefined) k === 'on' ? Object.entries(x).forEach(([n, f]) => e.addEventListener(n, f)) : k === 'css' ? Object.entries(x).forEach(([n, y]) => e.style.setProperty(n, y)) : k in e ? e[k] = x : e.setAttribute(k, x);
    e.append(...kids.filter(x => x !== null && x !== undefined && x !== '' && x !== false)); return e;
  };
  const sv = (tag, a = {}) => { const e = document.createElementNS(NS, tag); for (const [k, x] of Object.entries(a)) e.setAttribute(k, x); return e; };

  // 무늬. 24칸 판에 그린 선. 숫자가 붙는 것은 달력에 숫자를 적는다
  const G = {
    hello: 'M5 5.5h14v10H10.5L6 19v-3.5H5zM9.3 11.4c1.5 1.4 3.9 1.4 5.4 0M9.5 8.6h.01M14.5 8.6h.01',
    chatty: 'M3.8 5h10.5v7.2H8.2l-3 2.5v-2.5H3.8zM17.3 8.5h2.9V16H19v2.5l-3-2.5h-4.8v-1.2',
    bestie: 'M12 19.2s-7.2-4.4-7.2-9.7A4 4 0 0 1 12 7.2a4 4 0 0 1 7.2 2.3c0 5.3-7.2 9.7-7.2 9.7z',
    voice: 'M12 3.8a2.6 2.6 0 0 1 2.6 2.6v5a2.6 2.6 0 0 1-5.2 0v-5A2.6 2.6 0 0 1 12 3.8zM6.8 11.3a5.2 5.2 0 0 0 10.4 0M12 16.5v3.7',
    cal: 'M4.8 6.5h14.4v13H4.8zM4.8 10h14.4M8.7 4v4M15.3 4v4',
    errand: 'M7 4.3 17.2 12l-4.7.9 2.8 5.4-2.3 1.2-2.8-5.4L7 17.5z',
    hands: 'M13.2 3.3 5.8 13.4h5.6l-1 7.3 7.8-10.6h-5.7z',
    parcel: 'M4.3 7.8 12 3.8l7.7 4v8.4L12 20.2l-7.7-4zM4.3 7.8 12 11.9l7.7-4.1M12 11.9v8.3M8.2 5.8l7.6 4',
    alarm: 'M12 8.3V13l3.2 2M20 13a8 8 0 1 1-16 0 8 8 0 0 1 16 0zM5.2 3.8 2.9 6M18.8 3.8 21.1 6',
    app: 'm8.6 7.2-4.9 4.8 4.9 4.8M15.4 7.2l4.9 4.8-4.9 4.8M13.2 5l-2.4 14',
    skill: 'M12 3.6 14.2 9l5.8.4-4.5 3.7 1.4 5.7L12 15.7l-4.9 3.1 1.4-5.7L4 9.4 9.8 9z',
    skills50: 'M4.6 18.2h14.8M5.3 15.6 4.2 7.6l4.4 3.6L12 5l3.4 6.2 4.4-3.6-1.1 8z',
    gallery: 'M4.5 4.5h6v6h-6zM13.5 4.5h6v6h-6zM4.5 13.5h6v6h-6zM13.5 13.5h6v6h-6z',
    smith: 'M13.6 4.2l6.2 6.2-2.2 2.2-6.2-6.2zM12.5 8.3 4.3 16.5l3.2 3.2 8.2-8.2M10 3.8l3.6.4',
    swap: 'M4.8 9h13.4l-3.6-3.6M19.2 15H5.8l3.6 3.6',
    safe: 'M8.2 12.6V6.8a1.5 1.5 0 0 1 3 0v4.6M11.2 11V5.4a1.5 1.5 0 0 1 3 0V11M14.2 11.2V7.3a1.5 1.5 0 0 1 3 0v6.2c0 3.9-2.6 6.8-6.1 6.8-2.6 0-4.3-1.5-5.6-4l-1.8-3.6a1.5 1.5 0 0 1 2.6-1.5l1.9 2.6',
    vault: 'M6.8 10.8h10.4v9H6.8zM9 10.8V8a3 3 0 0 1 6 0v2.8M12 14.3v2.2',
    gate: 'M12 3.5 19 6.2v5.4c0 4.4-3 7.6-7 9-4-1.4-7-4.6-7-9V6.2zM8.9 12l2.2 2.2 4.1-4.2',
    look: 'M3.3 12S6.4 6.3 12 6.3 20.7 12 20.7 12 17.6 17.7 12 17.7 3.3 12 3.3 12zM12 14.6a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2z',
    closet: 'M4.3 17.8h15.4M6.5 17.5c0-6.2 2.3-11 7.1-11 2.4 0 3.8 1.6 4.4 3.6M17.6 17.5c0-2.8-.7-4.8-2.3-5.8M20.6 12.1a1.9 1.9 0 1 1-3.8 0 1.9 1.9 0 0 1 3.8 0z',
    owl: 'M18.8 14.6A7.4 7.4 0 1 1 9.4 5.2a5.9 5.9 0 0 0 9.4 9.4zM17 4.5v2.6M15.7 5.8h2.6',
    bird: 'M3.8 17.8h16.4M7.4 17.8a4.6 4.6 0 0 1 9.2 0M12 6.3v2.6M5.5 9.8l1.8 1.8M18.5 9.8l-1.8 1.8M3.3 14h1.6M19.1 14h1.6',
    boop: 'M12 3.8v3M12 17.2v3M3.8 12h3M17.2 12h3M6.2 6.2l2.1 2.1M15.7 15.7l2.1 2.1M6.2 17.8l2.1-2.1M15.7 8.3l2.1-2.1M12 10.4a1.6 1.6 0 1 1 0 3.2 1.6 1.6 0 0 1 0-3.2z',
    dance: 'M9 17.4V6.2l10-2.1v11.3M9 17.4a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM19 15.4a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z',
    legend: 'M8 4.3h8v5.2a4 4 0 0 1-8 0zM8 6.3H5.4a2.6 2.6 0 0 0 2.8 3.9M16 6.3h2.6a2.6 2.6 0 0 1-2.8 3.9M12 13.5v3M9.3 16.5h5.4v3H9.3z',
    secret: 'M9.4 9.2a2.6 2.6 0 1 1 3.8 2.3c-.8.4-1.2 1-1.2 1.9v.4M12 16.8h.01'
  };
  const DAYS = {days3: '3', days7: '7', days30: '30'};

  // 메달 하나. 받은 것은 갈래 빛깔, 못 받은 것은 회색, 숨긴 것은 물음표
  const TINT = {blue: 'blue', pink: 'pink', mint: 'mint', violet: 'violet', amber: 'pink', white: 'violet', ruby: 'pink', lime: 'mint', sunset: 'pink', gold: 'pink', ice: 'blue', galaxy: 'violet'};
  function medal(b, size = 58) {
    if (b.gift) {                       /* 선물 배지는 그림이다. 색은 복스 눈 색을 따른다 */
      const i = el('img', {src: `tester-${TINT[document.body.dataset.eyes] || 'blue'}.webp`, alt: '', className: 'medal got art', draggable: false, css: {width: size + 'px', height: size + 'px'}});
      i.setAttribute('aria-hidden', 'true'); return i;
    }
    const got = !!b.got, hidden = b.secret && !got, s = sv('svg', {viewBox: '0 0 64 64', width: size, height: size, 'aria-hidden': 'true', class: 'medal' + (got ? ' got' : '')}), c = got ? b.cat : 'none';
    s.style.setProperty('width', size + 'px'); s.style.setProperty('height', size + 'px');      /* 시트의 아이콘 크기 규칙(21px)을 이긴다 */
    s.append(sv('circle', {cx: 32, cy: 32, r: 30, fill: `url(#bo-${c})`}), sv('circle', {cx: 32, cy: 32, r: 24.6, fill: `url(#bi-${c})`}), sv('circle', {cx: 32, cy: 32, r: 24.6, fill: 'none', stroke: 'rgba(0,0,0,.22)', 'stroke-width': 1.2}));
    if (got) s.append(sv('path', {d: 'M12.6 25.5A20.6 20.6 0 0 1 27 11.9', fill: 'none', stroke: 'rgba(255,255,255,.55)', 'stroke-width': 2.4, 'stroke-linecap': 'round'}));
    const g = sv('g', {transform: 'translate(17.6 17.6) scale(1.2)', fill: 'none', stroke: got ? '#fff' : 'rgba(255,255,255,.42)', 'stroke-width': 1.9, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'});
    const d = hidden ? G.secret : DAYS[b.id] ? G.cal : G[b.id] || G.skill;
    g.append(sv('path', {d}));
    if (DAYS[b.id] && !hidden) { const n = sv('text', {x: 12, y: 17.6, 'text-anchor': 'middle', fill: got ? '#fff' : 'rgba(255,255,255,.42)', stroke: 'none', 'font-size': DAYS[b.id].length > 1 ? 6.4 : 7.4, 'font-weight': 700}); n.textContent = DAYS[b.id]; g.append(n); }
    s.append(g); return s;
  }

  const lang = () => document.documentElement.lang || 'en';
  const when = s => { const d = new Date(s * 1000), same = d.getFullYear() === new Date().getFullYear(); return d.toLocaleDateString(lang(), same ? {month: 'short', day: 'numeric'} : {year: 'numeric', month: 'short', day: 'numeric'}); };
  const isOpen = () => $('badge').classList.contains('open');
  const send = (what, more = {}) => tools.send({t: what, ...more});
  const bar = (n, goal) => el('i', {className: 'meter', css: {'--f': Math.min(1, n / goal)}});
  function next() {
    const left = v.items.filter(b => !b.got && !b.secret);
    return left.filter(b => b.goal > 1 && b.n > 0).sort((a, b) => b.n / b.goal - a.n / a.goal)[0] || left[0];
  }
  const said = b => b.got ? t('bd_earned', when(b.got)) : b.goal > 1 && b.n ? `${b.n.toLocaleString(lang())} / ${b.goal.toLocaleString(lang())}` : b.secret ? t('bd_secret') : t('bd_locked');

  // ---------------------------------------------- 모아 보기
  function tile(b) {
    return el('button', {type: 'button', className: 'btile' + (b.got ? ' got' : '') + (b.new ? ' new' : ''), 'data-id': b.id, 'aria-label': `${b.name}. ${said(b)}`, on: {click: () => { look = b.id; draw(); }}},
      medal(b), el('span', {className: 'bname', textContent: b.name}),
      !b.got && b.goal > 1 && b.n ? bar(b.n, b.goal) : el('small', {textContent: b.got ? when(b.got) : b.secret ? '?' : t('bd_locked')}));
  }
  function summary() {
    const c = v.count, n = next(), all = c.got === c.all && c.all;
    return el('section', {className: 'bsum'},
      el('div', {className: 'ring', css: {'--f': c.all ? c.got / c.all : 0}}, el('b', {textContent: c.got}), el('small', {textContent: `/ ${c.all}`})),
      el('div', {className: 'label'}, el('p', {className: 'big', textContent: all ? t('bd_all') : c.got ? t('bd_sum') : t('bd_none')}),
        !all && n ? el('small', {textContent: t('bd_next', n.name) + (n.goal > 1 && n.n ? ` · ${n.n} / ${n.goal}` : '')}) : null));
  }
  function detail() {
    const b = v.items.find(x => x.id === look);
    if (!b) { look = ''; return null; }
    return el('div', {className: 'bshow', role: 'dialog', 'aria-modal': 'true', 'aria-label': b.name, on: {click: () => { look = ''; draw(); }}},
      el('div', {className: 'bcard' + (b.got ? ' got' : '')}, medal(b, 132),
        el('p', {className: 'big', textContent: b.name}), el('p', {textContent: b.about}),
        b.got ? el('p', {className: 'meta', textContent: t('bd_earned', when(b.got))}) : b.goal > 1 && b.n ? el('div', {className: 'meta'}, bar(b.n, b.goal), el('span', {textContent: said(b)})) : el('p', {className: 'meta', textContent: said(b)}),
        el('button', {type: 'button', className: 'small', textContent: t('close'), on: {click: e => { e.stopPropagation(); look = ''; draw(); }}})));
  }
  function draw() {
    if (!isOpen()) return;
    const top = box().scrollTop, out = [];
    if (why) out.push(el('p', {className: 'notice', role: 'alert', textContent: why}));
    out.push(summary());
    for (const [cat, name] of Object.entries(v.cats)) {
      const list = v.items.filter(b => b.cat === cat);
      if (list.length) out.push(el('section', {className: 'bcat'}, el('h2', {textContent: name}), el('div', {className: 'bgrid'}, ...list.map(tile))));
    }
    const pop = el('button', {type: 'button', className: 'row switch', role: 'switch', 'aria-checked': !v.count.quiet, on: {click: () => { v.count.quiet = !v.count.quiet; send('badge-quiet', {on: v.count.quiet}); draw(); }}}, el('span', {className: 'label', textContent: t('bd_pop')}), el('i'));
    const reset = el('button', {type: 'button', className: 'row' + (sure ? ' hot' : ''), on: {click: () => { if (!sure) { sure = true; draw(); setTimeout(() => { if (sure) { sure = false; draw(); } }, 4000); return; } sure = false; send('badge-reset'); }}}, el('span', {className: 'label', textContent: sure ? t('bd_resetsure') : t('bd_reset')}));
    out.push(el('section', {className: 'group'}, pop, reset), el('p', {className: 'foot', textContent: t('bd_local')}));
    box().replaceChildren(...out); box().scrollTop = top;
    const d = detail(); $('badge').querySelector('.bshow')?.remove(); if (d) { $('badge').append(d); d.querySelector('button').focus({preventScroll: true}); }
  }

  // ---------------------------------------------- 새로 받으면 잠깐 띄운다
  function pop() {
    if (showing || !queue.length) return;
    const b = showing = queue.shift(), p = $('badgepop');
    p.replaceChildren(el('button', {type: 'button', 'aria-label': `${t('bd_new')}: ${b.name}. ${b.about}`, on: {click: () => { hide(); open(b.id); }}},
      el('span', {className: 'shine'}, medal(b, 62)), el('span', {className: 'label'}, el('small', {textContent: t('bd_new')}), el('b', {textContent: b.name}), el('span', {textContent: b.about}))));
    p.hidden = false; p.dataset.cat = b.cat; void p.offsetWidth; p.classList.add('in');
    tools.chime(); tools.cheer();
    clearTimeout(timer); timer = setTimeout(hide, 5600);
  }
  function hide() {
    const p = $('badgepop'); clearTimeout(timer); p.classList.remove('in');
    timer = setTimeout(() => { p.hidden = true; showing = null; pop(); }, 380);
  }
  function counted(c) {
    v.count = {...v.count, ...c};
    const e = $('badgecount'); e.hidden = !c.new; e.textContent = c.new > 9 ? '9+' : c.new || '';
    $('tobadge').setAttribute('aria-label', `${t('badges')} ${c.got}/${c.all}` + (c.new ? ` · ${t('bd_new')} ${c.new}` : ''));
  }

  function open(id = '') {
    look = id; why = ''; sure = false; $('badge').classList.add('open'); $('badge').setAttribute('aria-hidden', 'false'); document.body.classList.add('deep'); tools.layout(); $('badgeshut').focus({preventScroll: true}); send('badges'); draw();
  }
  function close() {
    if (!isOpen()) return; if ($('badge').contains(document.activeElement)) document.activeElement.blur();
    $('badge').classList.remove('open'); $('badge').setAttribute('aria-hidden', 'true'); $('badge').querySelector('.bshow')?.remove(); document.body.classList.remove('deep'); look = ''; sure = false; tools.layout();
  }
  function told(m) {
    if (m.t === 'badges') { v = {items: m.items, cats: m.cats, count: m.count}; why = ''; counted(m.count); draw(); if (isOpen() && m.count.new) setTimeout(() => { if (isOpen()) send('badge-seen'); }, 1500); }
    else if (m.t === 'badge-count') counted(m);
    else if (m.t === 'badge') {
      counted(m.count);
      if (isOpen()) send('badges');
      if (!m.count.quiet) { queue.push(m); pop(); }
    } else if (m.t === 'badge-error') { why = m.why; draw(); }
  }
  function init(x) {
    tools = x; $('badgeshut').onclick = close;
    addEventListener('keydown', e => { if (e.key !== 'Escape' || !isOpen()) return; if (look) { look = ''; draw(); } else close(); });
  }
  return {init, told, open, close, isOpen};
})();
