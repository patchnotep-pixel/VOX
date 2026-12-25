'use strict';
// 메일함. 편지 내용은 언제나 글자로만 넣는다(textContent). 남이 쓴 글이 화면을 바꾸거나 실행될 수 없다.
const mail = (() => {
  const $ = id => document.getElementById(id), t = T.t, G = '<svg viewBox="0 0 48 48" class="g" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.5 0 6.700 1.200 9.200 3.600l6.900-6.900C35.900 2.400 30.500 0 24 0 14.600 0 6.500 5.400 2.600 13.200l8 6.200C12.400 13.700 17.700 9.500 24 9.500z"/><path fill="#4285F4" d="M47 24.500c0-1.600-.1-3.100-.4-4.500H24v9h12.900c-.6 3-2.200 5.500-4.800 7.200l7.700 6C44.400 38 47 31.800 47 24.500z"/><path fill="#FBBC05" d="M10.500 28.600c-.5-1.400-.8-3-.8-4.600s.3-3.200.8-4.600l-8-6.200C1 16.500 0 20.100 0 24s1 7.500 2.600 10.800l7.900-6.200z"/><path fill="#34A853" d="M24 48c6.500 0 11.900-2.100 15.900-5.800l-7.700-6c-2.200 1.500-4.900 2.300-8.200 2.300-6.300 0-11.600-4.200-13.500-9.900l-8 6.200C6.500 42.600 14.600 48 24 48z"/></svg>';
  let tools, v = {state: 'out', me: {}, friends: [], asks: [], blocked: [], letters: [], news: [], unread: 0}, tab = 'letters', at = null, draft = {to: '', text: '', stamps: []}, note = '', busy = false, sure = '';
  const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, x] of Object.entries(props)) k in e ? e[k] = x : e.setAttribute(k, x); e.append(...kids.filter(x => x !== null && x !== undefined && x !== false)); return e; };
  const icon = d => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.append(p); return s; };
  const BACK = 'm14.5 6.500-5.500 5.500 5.500 5.500', PEN = 'M5 19l1-4L16.500 4.500l3 3L9 18z', isOpen = () => $('mail').classList.contains('open');
  const btn = (label, go, cls = 'small') => el('button', {type: 'button', className: cls, textContent: t(label), onclick: go});
  const send = (what, more = {}) => tools.send({t: what, ...more});
  const row = (...kids) => el('div', {className: 'row'}, ...kids), group = (title, ...rows) => el('section', {className: 'group'}, title ? el('h2', {textContent: t(title)}) : null, ...rows);
  // 두 번 눌러야 하는 것
  const twice = (key, label, go, cls = 'small') => el('button', {type: 'button', className: cls + (sure === key ? ' hot' : ''), textContent: t(sure === key ? 'mailsure' : label), onclick: () => { if (sure !== key) { sure = key; draw(); setTimeout(() => { if (sure === key) { sure = ''; draw(); } }, 4000); } else { sure = ''; go(); draw(); } }});
  function when(ms) { const d = new Date(ms), n = new Date(), day = d.toDateString() === n.toDateString(); return d.toLocaleString(document.documentElement.lang, day ? {hour: 'numeric', minute: '2-digit'} : {month: 'short', day: 'numeric', ...(d.getFullYear() === n.getFullYear() ? {} : {year: 'numeric'})}); }
  // 보낸 복스의 작은 모습: 눈 색과 모자
  function mini(look = {}, big = false) {
    const names = Object.keys(wear.HATS), i = names.indexOf(look.hat) - 1, hat = el('b');
    if (i >= 0) hat.style.backgroundPosition = `${i % 5 * 25}% ${Math.floor(i / 5) * 100}%`; else hat.hidden = true;
    return el('span', {className: `mini ${look.eyes || 'blue'}${big ? ' big' : ''}`, 'aria-hidden': 'true'}, hat, el('i'), el('i'));
  }
  function stamp(id, props = {}) { const n = wear.STICKERS.indexOf(id), e = el(props.onclick ? 'button' : 'span', {className: 'stamp', ...props}); if (props.onclick) e.type = 'button'; if (n < 0) e.hidden = true; e.style.backgroundPosition = `${n % 10 / 9 * 100}% ${Math.floor(n / 10) * 25}%`; return e; }

  // ---------------------------------------------- 편지 목록
  const teamLook = {eyes: 'blue', hat: 'cap'};
  function letters() {
    const all = [...v.letters.map(x => ({...x, team: false})), ...v.news.map(x => ({...x, team: true, name: t('team'), look: teamLook}))].sort((a, b) => b.at - a.at);
    return [v.state !== 'in' ? signin() : v.me.name ? null : naming(), v.state === 'in' && v.friends.length ? el('button', {type: 'button', className: 'write', onclick: () => compose('')}, icon(PEN), el('span', {textContent: t('mailwrite')})) : null,
      ...v.asks.map(ask), all.length ? el('div', {className: 'group list'}, ...all.map(x => el('button', {type: 'button', className: 'row item' + (x.read ? '' : ' new'), onclick: () => { at = {id: x.id, team: x.team}; if (!x.read) send('mail-read', {id: x.id}); draw(true); }},
        mini(x.look), el('span', {className: 'label'}, el('strong', {textContent: x.mine ? t('mailto', x.name) : x.name}), el('small', {textContent: x.team ? x.title : x.text || t('justset')})), el('time', {textContent: x.at ? when(x.at) : ''})))) : el('p', {className: 'how', textContent: t('mailnone')})];
  }
  const ask = p => el('div', {className: 'card ask'}, el('p', {textContent: t('askyou', p.name)}), el('div', {className: 'acts'}, btn('accept', () => send('mail-friend', {what: 'accept', id: p.id}), 'pill main'), btn('decline', () => send('mail-friend', {what: 'remove', id: p.id}), 'pill'), twice('b' + p.id, 'block', () => send('mail-friend', {what: 'block', id: p.id}), 'pill')));
  function signin() {
    if (v.state === 'going') return el('div', {className: 'card'}, el('p', {textContent: t('numsame')}), el('output', {className: 'num', textContent: v.going.num}), el('a', {className: 'google', href: v.going.url, target: '_blank', rel: 'noopener noreferrer'}, svg(), el('span', {textContent: t('gopen')})), btn('cancel', () => send('mail-stop'), 'pill'));
    return el('div', {className: 'card'}, el('p', {textContent: t('mailwhy')}), el('button', {type: 'button', className: 'google', disabled: busy, onclick: () => { busy = true; send('mail-in'); draw(); }}, svg(), el('span', {textContent: t('gsign')})), el('small', {textContent: t('gonly')}));
  }
  const svg = () => { const s = document.createElement('span'); s.innerHTML = G; return s.firstChild; };
  const form = (label, value, most, go, key) => el('form', {className: 'row', onsubmit: e => { e.preventDefault(); const i = e.target.querySelector('input'), x = i.value.trim(); if (x) { i.blur(); go(x); } }}, el('input', {type: 'text', maxLength: most, value, placeholder: t(label), 'aria-label': t(label), autocomplete: 'off', autocapitalize: key === 'code' ? 'characters' : 'words', spellcheck: false, enterKeyHint: 'done', name: key}), el('button', {className: 'small', textContent: t(key === 'code' ? 'add' : 'save')}));
  const naming = () => group('myname', form('nameph2', v.me.name || '', 20, name => send('mail-name', {name}), 'name'));

  // ---------------------------------------------- 친구
  const pretty = c => c ? `${c.slice(0, 4)}-${c.slice(4)}` : '';
  function friends() {
    if (v.state !== 'in') return [signin()];
    return [group('mycode', el('div', {className: 'row code'}, el('output', {textContent: pretty(v.me.code)}), btn('share', async e => {
        const b = e.currentTarget, text = t('sharetext', pretty(v.me.code)); try { if (navigator.share) await navigator.share({text}); else { await navigator.clipboard.writeText(pretty(v.me.code)); b.textContent = t('copied'); } } catch {} }))),
      group('addfriend', form('codeph', '', 20, code => send('mail-ask', {code}), 'code')), v.sent ? el('p', {className: 'how', textContent: t('waiting', v.sent)}) : null, ...v.asks.map(ask),
      v.friends.length ? group('myfriends', ...v.friends.map(f => el('details', {className: 'fold'}, el('summary', {className: 'row'}, el('span', {className: 'label', textContent: f.name}), icon('m7 10 5 5 5-5')), el('div', {className: 'acts'}, btn('mailwrite', () => compose(f.id), 'pill main'), twice('r' + f.id, 'unfriend', () => send('mail-friend', {what: 'remove', id: f.id}), 'pill'), twice('b' + f.id, 'block', () => send('mail-friend', {what: 'block', id: f.id}), 'pill'))))) : el('p', {className: 'how', textContent: t('nofriends')}),
      naming(), v.blocked.length ? group('blocked', ...v.blocked.map(f => row(el('span', {className: 'label', textContent: f.name}), btn('unblock', () => send('mail-friend', {what: 'remove', id: f.id}))))) : null,
      group('account', twice('code', 'newcode', () => send('mail-code'), 'row'), el('button', {type: 'button', className: 'row', textContent: t('mailout'), onclick: () => send('mail-out')}), twice('erase', 'mailerase', () => send('mail-erase'), 'row'))];
  }

  // ---------------------------------------------- 읽기와 쓰기
  function reading() {
    const x = (at.team ? v.news : v.letters).find(y => y.id === at.id); if (!x) { at = null; return letters(); }
    return [el('article', {className: 'paper'}, el('header', {}, mini(at.team ? teamLook : x.look, true), el('div', {}, el('strong', {textContent: at.team ? t('team') : x.mine ? t('mailto', x.name) : x.name}), el('time', {textContent: x.at ? when(x.at) : ''}))), at.team ? el('h3', {textContent: x.title}) : null, el('p', {textContent: x.text}), x.stamps?.length ? el('div', {className: 'stamps'}, ...x.stamps.map(s => stamp(s))) : null),
      at.team ? null : el('div', {className: 'acts'}, !x.mine && v.friends.some(f => f.id === x.who) ? btn('reply', () => compose(x.who), 'pill main') : null, twice('d' + x.id, 'maildrop', () => { send('mail-drop', {id: x.id}); at = null; }, 'pill'))];
  }
  function compose(to) { at = 'write'; draft.to = to || draft.to || (v.friends.length === 1 ? v.friends[0].id : ''); if (!v.friends.some(f => f.id === draft.to)) draft.to = ''; draw(true); }
  function writing() {
    const who = el('select', {'aria-label': t('who2'), onchange: e => { draft.to = e.target.value; go.disabled = !ready(); }}, el('option', {value: '', textContent: t('who2')}), ...v.friends.map(f => el('option', {value: f.id, textContent: f.name}))); who.value = draft.to;
    const ready = () => draft.to && (draft.text.trim() || draft.stamps.length) && !busy, tray = el('div', {className: 'stamps on'});
    const text = el('textarea', {rows: 6, maxLength: 2000, value: draft.text, placeholder: t('letterph'), 'aria-label': t('letterph'), oninput: e => { draft.text = e.target.value; go.disabled = !ready(); }});
    const go = el('button', {type: 'button', className: 'write', disabled: !ready(), onclick: () => { busy = true; go.disabled = true; note = ''; send('mail-send', {id: draft.to, text: draft.text, stamps: draft.stamps}); }}, icon('M4.500 12 20 4.500 15 20l-3.500-6.500z'), el('span', {textContent: t('mailsend')}));
    const show = () => { tray.replaceChildren(...draft.stamps.map((s, i) => stamp(s, {'aria-label': t('drop') + ' ' + s, onclick: () => { draft.stamps.splice(i, 1); show(); }}))); tray.hidden = !draft.stamps.length; go.disabled = !ready(); }; show();
    return [el('div', {className: 'group'}, el('label', {className: 'row'}, el('span', {className: 'label', textContent: t('mailfor')}), el('span', {className: 'pick'}, who, icon('m7 10 5 5 5-5')))), el('div', {className: 'paper write'}, text, tray), el('div', {className: 'pickstamps', role: 'group', 'aria-label': t('stickers')}, ...wear.STICKERS.map(s => stamp(s, {'aria-label': t('stick') + ' ' + s, onclick: () => { if (draft.stamps.length < 6) { draft.stamps.push(s); show(); } }}))), go];
  }

  function draw(top = false) {
    if (!isOpen()) return;
    const box = $('letters'), y = box.scrollTop, focus = box.contains(document.activeElement) && document.activeElement.matches('input,textarea') ? {name: document.activeElement.name, value: document.activeElement.value} : null, unfolded = [...box.querySelectorAll('details[open] .label')].map(e => e.textContent);
    if (at === 'write' && !top && box.querySelector('textarea') && !note) return;                 // 쓰고 있는 편지는 건드리지 않는다
    $('mailback').hidden = !at; $('mailtabs').hidden = !!at; $('mailtabs').style.setProperty('--i', tab === 'letters' ? 0 : 1);
    for (const b of $('mailtabs').children) b.setAttribute('aria-checked', b.dataset.tab === tab);
    box.replaceChildren(...[note ? el('p', {className: 'notice', role: 'status', textContent: note}) : null, ...(at === 'write' ? writing() : at ? reading() : tab === 'letters' ? letters() : friends())].filter(Boolean));
    for (const d of box.querySelectorAll('details')) d.open = unfolded.includes(d.querySelector('.label').textContent);
    if (focus?.name) { const i = box.querySelector(`input[name=${focus.name}]`); if (i) { i.value = focus.value; i.focus({preventScroll: true}); } }
    box.scrollTop = top ? 0 : y;
  }
  function badge() { const n = v.unread || 0; document.body.toggleAttribute('data-mail', n > 0); $('mailcount').textContent = n > 99 ? '99+' : n || ''; $('mailcount').hidden = !n; }
  function open(where, to) { tab = where || 'letters'; at = null; note = ''; $('mail').classList.add('open'); $('mail').setAttribute('aria-hidden', 'false'); document.body.classList.add('deep'); tools.layout(); $('mailshut').focus({preventScroll: true}); send('mail'); if (to) compose(to); else draw(true); post(''); }
  function close() { if (!isOpen()) return; if ($('mail').contains(document.activeElement)) document.activeElement.blur(); $('mail').classList.remove('open'); $('mail').setAttribute('aria-hidden', 'true'); document.body.classList.remove('deep'); tools.layout(); note = ''; $('more').focus({preventScroll: true}); }
  // 편지가 오면 복스가 봉투를 들고, 아래에 알림이 뜬다
  let hide; function post(text) { clearTimeout(hide); $('post').classList.toggle('on', !!text); $('post').setAttribute('aria-hidden', !text); if (text) { $('post').querySelector('span').textContent = text; hide = setTimeout(() => post(''), 12000); } face.carry(text ? 'letter' : ''); }
  function told(m) {
    if (m.t === 'mail') { const was = v; v = m; if (m.state !== 'out') busy = busy && at === 'write'; if (was.state !== 'in' && m.state === 'in' && isOpen()) { note = ''; face.set('happy'); setTimeout(() => tools.rest(), 1500); } badge(); draw(); }
    else if (m.t === 'mail-new') { if (!isOpen()) post(m.text); }
    else if (m.t === 'mail-open') open(m.tab, m.to);
    else if (m.t === 'mail-done') {
      busy = false; note = m.what === 'no' ? m.text : t({sent: 'mailsent', asked: 'asked', friends: 'nowfriends'}[m.what] || 'mailsent');
      if (m.what === 'sent') { draft = {to: '', text: '', stamps: []}; at = null; tab = 'letters'; face.set('success'); setTimeout(() => tools.rest(), 1600); } else if (m.what === 'no') { face.set('sad'); setTimeout(() => tools.rest(), 1600); }
      const mine = note; draw(true); if (at === 'write') note = ''; else setTimeout(() => { if (note === mine) { note = ''; draw(); } }, 5000);
    }
  }
  function init(x) {
    tools = x; $('mailshut').onclick = close; $('mailback').onclick = () => { at = null; note = ''; draw(true); }; $('post').onclick = () => open();
    $('mailtabs').onclick = e => { const b = e.target.closest('button'); if (b) { tab = b.dataset.tab; note = ''; draw(true); } };
    addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
    document.addEventListener('pointerdown', e => { if (isOpen() && !e.target.closest('#mail')) { close(); e.preventDefault(); e.stopPropagation(); tools.shield(); } }, true);
    document.addEventListener('visibilitychange', () => { if (!document.hidden && isOpen()) send('mail'); });
  }
  return {init, told, open, close, isOpen, draw};
})();
