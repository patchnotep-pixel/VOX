'use strict';
/* 종탑. 이 페이지는 두 곳에서 열린다. PC가 직접 준 주소(늘 하던 길)와, 주소가 안 바뀌는 홈 화면 앱(heyvox.pages.dev/app).
   홈 화면 앱일 때는 사이트에 잠가 둔 PC의 지금 주소를 열쇠로 열어서 찾아가고, 폰에서 VOX를 닫아 두면 알림을 받는다. PC 쪽은 vox/tower.py */
const wire = (() => {
  const mark = document.documentElement.dataset.w || '', far = !!mark, BOX = 'vox-app', enc = new TextEncoder(), $ = id => document.getElementById(id);
  const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''), raw = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
  const home = navigator.standalone === true || matchMedia('(display-mode: standalone)').matches, apple = /iPhone|iPad|iPod/.test(navigator.userAgent) || navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1;
  const GOOD = /^[ABCDEFGHJKMNPQRSTUVWXYZ2-9]{16}$/, REAL = location.hostname === '127.0.0.1' ? /^https?:\/\/[\w.-]+(:\d{1,5})?$/ : /^https:\/\/[\w.-]+(:\d{1,5})?$/;
  let me = {}; if (far) try { me = JSON.parse(localStorage.getItem(BOX)) || {}; } catch {}
  function keep(more) { Object.assign(me, more); try { localStorage.setItem(BOX, JSON.stringify(me)); } catch {} }
  function wear() { T.use(me.lang || (/^ko/i.test(navigator.language) ? 'ko' : 'en')); if (me.eyes) document.body.dataset.eyes = me.eyes; if (me.pin) document.body.dataset.pin = me.pin; }      // 로그인하기 전부터 고른 언어와 눈 색으로

  // ---------------------------------------------- PC에게 말 거는 길
  const url = path => far ? me.base + path : path;
  function http(path, o = {}) {
    if (!far) return fetch(path, {credentials: 'same-origin', ...o});
    return fetch(url(path), {...o, credentials: 'omit', headers: {...o.headers, ...(me.token ? {Authorization: 'Bearer ' + me.token} : {}), ...(me.device ? {'X-Device': me.device} : {})}});
  }
  const ws = path => far ? new WebSocket(me.base.replace(/^http/, 'ws') + path, ['vox', me.token || 'none', me.device || 'new']) : new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${path}`);

  // ---------------------------------------------- 열쇠로 PC 찾기
  const hmac = async (key, text) => crypto.subtle.sign('HMAC', await crypto.subtle.importKey('raw', key, {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']), enc.encode(text));
  async function cut(key) {               // 열쇠 하나에서 자리 번호, 자물쇠, 도장을 만든다
    const k = await crypto.subtle.importKey('raw', enc.encode(key), 'PBKDF2', false, ['deriveBits']), root = await crypto.subtle.deriveBits({name: 'PBKDF2', hash: 'SHA-256', salt: enc.encode('heyvox nest 1'), iterations: 250000}, k, 256);
    const [nest, lock, seal] = await Promise.all(['nest', 'lock', 'seal'].map(x => hmac(root, x)));
    return {key, nest: b64(nest.slice(0, 16)), lock: b64(lock), seal: b64(seal)};
  }
  async function find(who = me) {         // 사이트에 맡겨 둔 지금 주소. 주소, 'off'(꺼 뒀다), 'none'(그런 열쇠가 없다)
    const r = await fetch('/api/nest/' + who.nest, {cache: 'no-store', signal: AbortSignal.timeout(8000)}); if (r.status === 404) return 'none'; if (!r.ok) throw 0;
    const box = raw((await r.json()).body), k = await crypto.subtle.importKey('raw', raw(who.lock), 'AES-GCM', false, ['decrypt']);
    const got = JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name: 'AES-GCM', iv: box.slice(0, 12), additionalData: enc.encode(who.nest)}, k, box.slice(12))));
    return !got.u ? 'off' : REAL.test(got.u) ? got.u : 'none';
  }
  async function hi(base) {               // 그 주소에 있는 게 정말 내 PC인지. 도장이 맞아야 PIN도 보낸다
    const n = b64(crypto.getRandomValues(new Uint8Array(16))), r = await fetch(`${base}/hi?n=${n}`, {cache: 'no-store', credentials: 'omit', signal: AbortSignal.timeout(7000)}); if (!r.ok) throw 0;
    const h = await r.json(); if (h.s !== b64(await hmac(raw(me.seal), 'hi ' + n))) throw 0;
    return {base, h};
  }
  let looking = null;
  const reach = () => looking ||= look().finally(() => { looking = null; });      // 찾았으면 '', 아니면 왜 못 찾았는지
  async function look() {
    const site = find().catch(() => null), old = me.base; let got;
    // 지난번 주소와 새로 찾은 주소를 같이 두드려 보고 먼저 대답하는 쪽으로 간다
    try { got = await Promise.any([old ? hi(old) : Promise.reject(0), site.then(x => /^http/.test(x || '') ? hi(x) : Promise.reject(0))]); }
    catch { const x = await site; return x === null ? 'net' : /^http/.test(x) ? 'mute' : x; }
    keep({base: got.base, pin: got.h.pin, lang: got.h.lang, eyes: got.h.eyes}); wear();
    if (got.h.w !== mark && /^\w{16}$/.test(got.h.w) && await fetch(`/app/w/${got.h.w}/mark.txt`, {cache: 'no-store'}).then(r => r.text()).catch(() => '') === got.h.w) { location.replace(`/app/w/${got.h.w}/${home ? '' : '#' + me.key}`); await new Promise(() => {}); }      // PC와 같은 판으로
    return '';
  }

  // ---------------------------------------------- 처음 열었을 때
  const pick = s => { const m = /#([^#]*)$/.exec(s); return (m ? m[1] : s).toUpperCase().replace(/[^A-Z0-9]/g, ''); };
  let ui, answer = () => {};
  function porch(what) { document.body.dataset.porch = what; $('porch').querySelector('p[role=alert]').textContent = ''; ui.say(); ui.mode('porch'); return new Promise(r => { answer = r; }); }
  async function open(tools) {
    ui = tools; wear();
    const given = pick(location.hash), seen = me.seen || [];
    if (GOOD.test(given) && given !== me.key && !(home && seen.includes(given))) {      // 홈 화면의 아이콘은 늘 처음 열쇠를 들고 온다
      if (!me.key || await porch('swap')) keep({...await cut(given), base: '', token: '', seen: [...seen, given].slice(-5)}); else keep({seen: [...seen, given].slice(-5)});
    }
    while (!me.key) {
      ui.face('curious'); const key = pick(await porch('key')); let why = 'p_bad';
      if (GOOD.test(key)) { ui.face('thinking'); const got = await cut(key), at = await find(got).catch(() => null); if (at === null) why = 'far_net'; else if (at !== 'none') { keep({...got, base: '', token: '', seen: [...seen, key].slice(-5)}); break; } }
      ui.face('skeptical'); await fail(why);
    }
    if (!home) { history.replaceState(null, '', '/app/#' + me.key); if (apple && !me.guided) { ui.face('happy'); reach().catch(() => {}); $('porchkey').querySelector('b').textContent = me.key.replace(/(.{4})(?=.)/g, '$1 '); await porch('guide'); keep({guided: true}); } }      // 주소에 열쇠가 있어야 홈 화면에 넣을 때 같이 들어간다
    delete document.body.dataset.porch; ui.mode('boot'); ui.face('connecting');
    for (let n = 0; ; n++) {
      const why = await reach(); if (!why) return;
      if (why === 'none' && n > 1 && home) { keep({key: ''}); return open(tools); }
      ui.face('disconnected'); ui.say(T.t('far_' + why)); await rest(n < 5 ? 4000 : 9000);
    }
  }
  const fail = why => new Promise(r => { $('porch').querySelector('p[role=alert]').textContent = T.t(why); setTimeout(r, 900); });
  let up = () => {}; const rest = ms => new Promise(r => { const t = setInterval(() => { if (!document.hidden) { clearInterval(t); r(); } }, ms); up = () => { clearInterval(t); r(); }; });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) up(); }); addEventListener('online', () => up());
  if (far) {
    const form = $('porch').querySelector('form'), box = form.querySelector('input');
    form.onsubmit = e => { e.preventDefault(); box.blur(); answer(box.value); };
    box.oninput = () => { const all = pick(box.value), at = box.selectionStart === box.value.length; if (all.length <= 16 && at) box.value = all.replace(/(.{4})(?=.)/g, '$1 '); if (all.length === 16) form.requestSubmit(); };
    $('porchno').onclick = () => answer(false); $('porchyes').onclick = () => answer(true); $('porchhere').onclick = () => answer(true);
    $('porchkey').onclick = () => navigator.clipboard?.writeText(me.key).then(() => { const s = $('porchkey').firstElementChild; s.textContent = T.t('p_copied'); setTimeout(() => { s.textContent = T.t('p_ask'); }, 1800); }).catch(() => {});
  }
  return {far, home, apple, me: () => me, keep, url, http, ws, reach, open, raw, b64, alive: () => hi(me.base).then(() => true, () => false)};
})();

// ================================================= 알림
const bells = (() => {
  const able = wire.far && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
  let got = null, tools = null, blocked = false, asked = false, busy = false;
  const helper = () => navigator.serviceWorker.register('/app/sw.js', {scope: '/app/'}).then(() => navigator.serviceWorker.ready);
  if (able) helper().catch(() => {});

  async function sub() {                  // 이 PC만 보낼 수 있는 알림 주소
    const reg = await helper(); let s = await reg.pushManager.getSubscription();
    if (s && wire.b64(s.options.applicationServerKey) !== got.key) { await s.unsubscribe(); s = null; }
    return (s || await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: wire.raw(got.key)})).toJSON();
  }
  async function turn(on) {
    if (busy) return; busy = true;
    try {
      if (!on) { wire.keep({bell: false}); tools.send({t: 'bell', on: false}); (await (await helper()).pushManager.getSubscription())?.unsubscribe(); return; }
      blocked = Notification.permission !== 'granted' && await Notification.requestPermission() !== 'granted'; if (blocked) { tools.draw(); return; }
      wire.keep({bell: true}); tools.send({t: 'bell', on: true, sub: await sub()});
    } catch { blocked = true; tools.draw(); } finally { busy = false; }
  }
  function told(m) {
    got = m.bell || got; if (!got) return;
    if (m.t === 'hello' && able && wire.me().bell && Notification.permission === 'granted') turn(true);      // 알림 주소는 가끔 바뀐다. 이을 때마다 새로 알려 준다
    if (asked && got.link) { asked = false; location.href = got.link; }
    tools.draw();
  }
  /* 설정 판의 줄들. k: settings.js가 빌려준 도구 */
  function rows(k) {
    if (!got) return null;
    const note = key => k.el('p', {className: 'row faint', textContent: T.t(key)});
    if (!wire.far) return [k.act(k.words('appget', 'appget2'), () => k.fold('app'), k.DOWN), ...(k.unfolded('app') ? [k.el('div', {className: 'repo'}, k.el('p', {textContent: T.t('appwhy')}), k.el('button', {type: 'button', className: 'row go', textContent: T.t(got.on ? 'appopen' : 'appgo'), on: {click: () => { if (got.on) location.href = got.link; else { asked = true; tools.send({t: 'tower', on: true}); } }}}))] : [])];
    if (!able) return [note(wire.apple ? 'bellhome' : 'bellnone')];
    const b = k.el('button', {type: 'button', className: 'row switch', role: 'switch', 'aria-checked': got.mine, on: {click: () => { b.setAttribute('aria-checked', !got.mine); turn(!got.mine); }}}, k.words('bellon', 'bellon2'), k.el('i'));
    return [b, ...(blocked ? [note('bellno')] : []), ...(got.mine ? [...['bell_alarm', 'bell_done', 'bell_ask', 'bell_mail'].map(x => k.toggle(x, x)), k.act(k.words('belltest', 'belltest2'), () => tools.send({t: 'bell-test'}))] : [])];
  }
  return {init: t => { tools = t; }, told, rows};
})();
