'use strict';
/* 첨부: 클립 단추로 고른 사진과 파일을 조각으로 나눠 PC에 맡기고, 입력칸 위에 늘어놓는다. 대화에 붙은 사진과 파일도 여기서 그린다.
   PC의 대화 창에서는 파일이 이미 PC에 있다. 고르는 일은 widget.py가 하고, 여기서는 번호와 작은 그림만 받아서 그린다. */
const bag = (() => {
  const $ = id => document.getElementById(id), PART = 2 << 20, MOST = 10, NS = 'http://www.w3.org/2000/svg', wait = ms => new Promise(r => setTimeout(r, ms));
  const ICONS = {paper: 'M7 3.500h7l4.500 4.500v12.500H7zM14 3.500V8h4.500M9.800 12.500h5.900M9.800 16h5.900', sound: 'M9.500 17V6.500l9-2V15M9.500 17a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0zM18.500 15a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0z', film: 'M5.500 5.500h13a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2zM10.200 9.200v5.600l4.800-2.800z', folder: 'M3.500 7.500a2 2 0 0 1 2-2h4l2 2.500h7a2 2 0 0 1 2 2v6.500a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z', other: 'M7 3.500h7l4.500 4.500v12.500H7zM14 3.500V8h4.500', photo: 'M5.500 5h13a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM4 16l4.500-4.500 4 4 2.500-2.500 5 4.500M15.500 9.500h.01'};
  let tools, list = [], going = false, later = null, serial = 0, kick = () => {};
  const pics = {}, asked = {};              // 번호 → 바로 보여 줄 그림, 그림을 기다리는 자리
  const el = (tag, name, text) => { const e = document.createElement(tag); if (name) e.className = name; if (text) e.textContent = text; return e; };
  const draw = (d, name) => { const s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path'); s.setAttribute('viewBox', '0 0 24 24'); if (name) s.setAttribute('class', name); p.setAttribute('d', d); s.append(p); return s; };
  const size = n => n < 1000 ? n + 'B' : n < 1e6 ? Math.round(n / 1e3) + 'KB' : n < 1e9 ? (n / 1e6).toFixed(n < 1e7 ? 1 : 0) + 'MB' : (n / 1e9).toFixed(1) + 'GB';
  const kindly = x => { const end = (x.name.match(/\.(\w{1,5})$/) || [])[1]; return [end && end.toUpperCase(), x.size ? size(x.size) : ''].filter(Boolean).join(' · '); };

  // ------------------------------------------------ 그리기
  function picture(x) {                     // 사진이나 첫 쪽. 그림이 없어졌으면 표시만 남긴다
    const im = el('img'); im.alt = x.name; im.decoding = 'async'; im.onerror = () => im.replaceWith(draw(ICONS[x.kind] || ICONS.other));
    if (pics[x.id]) im.src = pics[x.id]; else if (tools.peek) { (asked[x.id] ||= []).push(im); tools.peek(x.id); } else if (typeof wire !== 'undefined' && wire.far) wire.http('/peek/' + x.id).then(r => r.ok ? r.blob() : null).then(b => { if (b) im.src = pics[x.id] = URL.createObjectURL(b); }).catch(() => {}); else im.src = 'peek/' + x.id;
    return im;
  }
  function cards(files) {                   // 대화에 붙은 것. 사진은 크게, 나머지는 이름표로
    const box = el('div', 'gave'), shots = files.filter(x => x.kind === 'photo' && x.pic), rest = files.filter(x => !shots.includes(x));
    if (shots.length) { const g = el('div', 'shots'); g.dataset.n = Math.min(3, shots.length); g.append(...shots.map(x => { const f = el('i'), [w, h] = x.pic, k = Math.min(Math.min(232, innerWidth * .62) / w, 270 / h); if (shots.length === 1) f.style.cssText = `width:${Math.round(w * k)}px;height:${Math.round(h * k)}px`; f.append(picture(x)); return f; })); box.append(g); }
    for (const x of rest) { const c = el('div', 'sheaf'), s = el('span', '', x.name); s.append(el('small', '', kindly(x))); const f = el('i'); f.append(x.pic ? picture(x) : draw(ICONS[x.kind] || ICONS.other)); c.append(f, s); box.append(c); }
    return box;
  }
  function chip(x) {
    const c = el('div', 'chip ' + (x.kind === 'photo' ? 'shot' : 'leaf')), f = el('i'), off = el('button', 'off'); c.setAttribute('role', 'listitem'); c.setAttribute('aria-label', x.name); off.type = 'button'; off.setAttribute('aria-label', T.t('takeout')); off.append(draw('M8 8l8 8M16 8l-8 8'));
    f.append(x.local ? Object.assign(el('img'), {src: x.local, alt: ''}) : x.pic ? picture(x) : draw(ICONS[x.kind] || ICONS.other)); c.append(f);
    if (x.kind !== 'photo') { const s = el('span', '', x.name); s.append(el('small', '', kindly(x))); c.append(s); }
    c.append(el('b'), off); off.onclick = e => { e.stopPropagation(); drop(x); }; c.onclick = () => { if (x.state === 'bad') { x.state = 'wait'; show(x); pump(); } };
    return c;
  }
  function show(x) {
    const looks = x.kind + !!x.pic; if (!x.chip) { x.chip = chip(x); $('bag').append(x.chip); $('bag').scrollLeft = 1e6; } else if (x.looks !== looks && !x.local) { const c = chip(x); c.style.animation = 'none'; x.chip.replaceWith(c); x.chip = c; }
    x.looks = looks;
    x.chip.dataset.state = x.state; x.chip.style.setProperty('--done', x.done || 0); x.chip.querySelector('b').hidden = x.state === 'in';
  }
  function changed() { const on = !!list.length; if (document.body.toggleAttribute('data-bag', on) !== changed.was) { changed.was = on; tools.layout(); } tools.changed(); tools.hold?.(on ? list.every(x => x.kind === 'photo') ? 'photo' : 'sheet' : ''); }
  function drop(x) { x.gone = true; x.stop?.abort(); x.chip?.remove(); if (x.local) setTimeout(() => URL.revokeObjectURL(x.local), 500); list = list.filter(y => y !== x); if (x.id) tools.send({t: 'take-back', id: x.id}); later = list.length ? later : null; changed(); }

  // ------------------------------------------------ 폰에서 PC로 보내기
  const HEIC = /\.(heic|heif)$/i;
  async function jpeg(file) {               // 아이폰의 HEIC 사진은 PC가 못 읽는 일이 많다. 여기서 그려서 JPEG로 바꾼다
    const url = URL.createObjectURL(file), im = new Image();
    try {
      im.src = url; await im.decode(); const k = Math.min(1, Math.sqrt(16e6 / (im.naturalWidth * im.naturalHeight))), c = document.createElement('canvas'); c.width = Math.round(im.naturalWidth * k); c.height = Math.round(im.naturalHeight * k);
      c.getContext('2d').drawImage(im, 0, 0, c.width, c.height); const b = await new Promise(r => c.toBlob(r, 'image/jpeg', .92)); c.width = c.height = 0; return b ? new File([b], file.name.replace(HEIC, '') + '.jpg', {type: 'image/jpeg'}) : file;
    } catch { return file; } finally { URL.revokeObjectURL(url); }
  }
  function add(files) {
    files = [...files].filter(f => f instanceof File); if (!files.length) return;
    if (tools.pick) return;                  // PC에서는 widget.py가 맡는다
    const room = MOST - list.length; if (files.length > room) tools.note(T.t('toomany'));
    for (const file of files.slice(0, room)) {
      const photo = /^image\//.test(file.type) || HEIC.test(file.name), x = {key: ++serial, file, name: file.name || 'file', size: file.size, kind: photo ? 'photo' : /^video\//.test(file.type) ? 'film' : /^audio\//.test(file.type) ? 'sound' : 'paper', state: 'wait', done: 0};
      if (photo) x.local = URL.createObjectURL(file); list.push(x); show(x);
    }
    changed(); pump();
  }
  async function pump() {                   // 한 번에 하나씩
    if (going) return; going = true;
    for (let x; x = list.find(y => y.state === 'wait');) {
      x.state = 'up'; show(x);
      try { await push(x); if (!x.gone) { x.state = 'in'; if (x.local) pics[x.id] = x.local; } }
      catch (e) { if (!x.gone) { x.state = 'bad'; later = null; tools.note(e.say || T.t('notsent')); } }
      if (!x.gone) { x.file = x.state === 'in' ? null : x.file; show(x); changed(); }
    }
    going = false;
    if (later && list.length && list.every(x => x.state === 'in')) { const go = later; later = null; go(); }
  }
  async function push(x) {
    x.stop = new AbortController(); if (HEIC.test(x.name) || /hei[cf]/.test(x.file.type)) { x.file = await jpeg(x.file); x.name = x.file.name; }
    const file = x.file; if (!x.id) x.id = (await call(x, 'give', {'Content-Type': 'application/json'}, JSON.stringify({name: x.name, size: file.size}))).id;
    for (let at = 0; ;) {
      const r = await call(x, 'give/' + x.id, {'Content-Type': 'application/octet-stream', 'X-At': at}, file.slice(at, at + PART));
      if (r.item) { Object.assign(x, r.item); x.done = 1; return; }
      if (r.at <= at && r.at !== 0) await wait(400);        // 앞에 보낸 조각을 PC가 아직 적는 중이다
      at = r.at; x.done = at / file.size; show(x);
    }
  }
  async function call(x, url, headers, body) {              // 전파가 약하면 몇 번이고 다시. 폰을 껐다 켜도 이어진다
    for (let n = 0; ; n++) {
      try {
        const how = {method: 'POST', headers, body, signal: x.stop.signal}, res = await (typeof wire === 'undefined' ? fetch(url, how) : wire.http('/' + url, how));
        if (res.ok || res.status === 409) return await res.json();
        if (res.status === 404 || res.status === 401) x.id = null;
        if (res.status < 500 && res.status !== 400 || n > 1) throw {say: ''};
        const why = (await res.json().catch(() => ({}))).error; if (why) throw {say: why};
      } catch (e) { if (x.gone || 'say' in e || e.name === 'AbortError' || n > 9) throw e; }
      await Promise.race([wait(Math.min(9000, 500 * 2 ** n)), new Promise(r => { kick = r; })]);
    }
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) kick(); }); addEventListener('online', () => kick());

  // ------------------------------------------------ 입력칸과 주고받기
  function shelve(items) {                  // PC에 이미 있는 것들
    for (const c of items) if (list.length < MOST && !list.some(x => x.id === c.id)) { const x = {...c, state: 'in', done: 1}; list.push(x); show(x); }
    changed();
  }
  function told(m) {
    if (m.t === 'hello' && m.bag) {         // 화면을 새로 열어도 맡겨 둔 것은 그대로 있다. PC가 버린 것은 뺀다
      const there = new Set(m.bag.map(x => x.id)); for (const x of [...list]) if (x.state === 'in' && !there.has(x.id)) { x.id = null; drop(x); }
      shelve(m.bag);
    } else if (m.t === 'heard' && m.files) { const ids = new Set(m.files.map(x => x.id)); for (const x of [...list]) if (ids.has(x.id)) { x.chip.remove(); list = list.filter(y => y !== x); } changed(); }
    else if (m.t === 'peek') { pics[m.id] = m.src; for (const im of asked[m.id] || []) im.src = m.src; delete asked[m.id]; }
    else if (m.t === 'chat' && !(m.items || []).length) { for (const x of [...list]) { x.id = null; drop(x); } }
  }
  function init(t) {
    tools = t; if (!$('clip')) return;
    $('clip').onclick = () => { tools.audio(); if (tools.pick) tools.pick(); else $('pick').click(); }; for (const id of ['clip', 'bag']) $(id).addEventListener('mousedown', e => e.preventDefault());      // 쓰던 글과 키보드는 그대로 둔다
    $('pick').onchange = () => { add($('pick').files); $('pick').value = ''; };
    $('say').addEventListener('paste', e => { const f = [...(e.clipboardData?.files || [])]; if (f.length && !tools.pick) { e.preventDefault(); add(f); } });
    addEventListener('dragover', e => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); }); addEventListener('drop', e => { if (e.dataTransfer?.files.length && document.body.hasAttribute('data-chat')) { e.preventDefault(); add(e.dataTransfer.files); } });
  }
  return {init, add, told, cards, shelve, any: () => list.length > 0, busy: () => list.some(x => x.state === 'wait' || x.state === 'up'), get soon() { return !!later; },
    when(go) { later = go; if (!going) pump(); }, cancel() { later = null; }, ids: () => list.filter(x => x.state === 'in').map(x => x.id)};
})();
