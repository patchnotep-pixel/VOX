/* 복스의 손. 복스의 컴퓨터(rig.html) 안에서만 돈다. 화면에 보이는 것을 글로 적어 밖(rig.js)에 알리고, 복스가 고른 대로 커서를 움직여 누르고 적는다. */
(() => {
  const up = window.__up, wait = ms => new Promise(r => setTimeout(r, ms)), say = m => up.postMessage({vox: 'hand', ...m}, '*'), doc = document; let things = [], on = false, at = [innerWidth / 2, innerHeight * .8], tip = null, mine = 0;
  const text = e => (e.getAttribute('aria-label') || e.dataset.tip || e.title || e.placeholder || (e.innerText || '').trim() || e.value || e.dataset.path || '').replace(/\s+/g, ' ').trim().slice(0, 46);
  function look() {                       // 지금 보이고 눌리는 것들과 맨 앞 창의 글
    const all = [...doc.querySelectorAll('button:not([data-you]),a[href],input:not([type=hidden]):not([type=file]),textarea,select,[contenteditable=true],[data-path],[role=button],video')], names = new Set(), shown = [...doc.querySelectorAll('#windows > *')].filter(w => w.getBoundingClientRect().width > 40); things = [];
    for (const e of all) {
      if (e.dataset.app && e.closest('#dock') && shown.some(w => w.classList.contains(e.dataset.app) || w.getAttribute('aria-label') === e.getAttribute('aria-label'))) continue;      // 벌써 떠 있는 앱의 단추를 또 누르면 창이 내려간다
      const r = e.getBoundingClientRect(); if (r.width < 7 || r.height < 7 || e.disabled) continue; const x = r.left + r.width / 2, y = r.top + Math.min(r.height / 2, 60); if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) continue;
      const top = doc.elementFromPoint(x, y); if (!top || !(e === top || e.contains(top) || top.contains(e) && top.tagName !== 'BODY')) continue; const box = /INPUT|TEXTAREA|SELECT/.test(e.tagName) || e.isContentEditable, kind = e.tagName === 'VIDEO' ? 'video' : box ? 'text box' : e.dataset.path ? 'file' : 'button', name = text(e); if (!name && !box) continue;
      const key = kind + name; if (names.has(key)) continue; names.add(key); things.push({e, kind, name, z: e.closest('[role=dialog],#modal,#lock') ? 0 : e.closest('#windows') ? 1 : 2});
    }
    things.sort((a, b) => a.z - b.z); things = things.slice(0, 44); const mid = doc.elementFromPoint(innerWidth / 2, innerHeight / 2), win = mid?.closest('#windows > *') || doc.querySelector('#windows > *:last-child') || mid;
    return {title: (win?.getAttribute?.('aria-label') || '').slice(0, 60), text: (win?.innerText || '').replace(/[ \t]+/g, ' ').replace(/\n\s*\n+/g, '\n').trim().slice(-700), things: things.map((t, i) => [i + 1, t.kind, t.name]), video: [...doc.querySelectorAll('video')].some(v => !v.paused)};
  }
  function cursor() {
    if (tip) return tip; tip = doc.createElement('div'); tip.style.cssText = 'position:fixed;left:0;top:0;width:44px;height:44px;z-index:2147483647;pointer-events:none;transition:transform .5s cubic-bezier(.3,.9,.3,1),opacity .25s;filter:drop-shadow(0 3px 5px #0007)';
    tip.innerHTML = '<svg viewBox="0 0 44 44" width="44" height="44"><defs><linearGradient id="voxhand" x2="0" y2="1"><stop stop-color="#cdb0ff"/><stop offset="1" stop-color="#4d1cf0"/></linearGradient></defs><path d="M6 5.500 37 18.500a2.600 2.600 0 0 1-.2 4.900L25 27.500l-5.500 10.700a2.600 2.600 0 0 1-4.800-.6L3.500 8.500A2.300 2.300 0 0 1 6 5.500Z" fill="url(#voxhand)" stroke="#fff" stroke-width="2" stroke-linejoin="round"/><rect x="15.500" y="15" width="3.800" height="8" rx="1.900" fill="#fff"/><rect x="21.800" y="15" width="3.800" height="8" rx="1.900" fill="#fff"/></svg>';
    doc.documentElement.append(tip); return tip;
  }
  async function move(e) { const r = e.getBoundingClientRect(); at = [r.left + r.width / 2, r.top + Math.min(r.height / 2, 60)]; cursor().style.opacity = 1; tip.style.transform = `translate(${at[0] - 4}px,${at[1] - 4}px)`; await wait(560); }
  function ring() { const o = doc.createElement('i'); o.style.cssText = `position:fixed;left:${at[0] - 20}px;top:${at[1] - 20}px;width:40px;height:40px;border:3px solid #b69cff;border-radius:50%;z-index:2147483646;pointer-events:none`; doc.documentElement.append(o); o.animate([{transform: 'scale(.2)', opacity: 1}, {transform: 'scale(1.3)', opacity: 0}], 420).onfinish = () => o.remove(); }
  const fire = (e, Kind, type, more = {}) => e.dispatchEvent(new Kind(type, {bubbles: true, cancelable: true, view: window, button: 0, clientX: at[0], clientY: at[1], pointerId: 1, isPrimary: true, ...more}));
  function press(e, times = 1) { ring(); const t = doc.elementFromPoint(...at), to = t && e.contains(t) ? t : e; for (let i = 1; i <= times; i++) { fire(to, PointerEvent, 'pointerdown', {buttons: 1}); fire(to, MouseEvent, 'mousedown', {buttons: 1, detail: i}); if (i === 1) e.focus?.({preventScroll: true}); fire(to, PointerEvent, 'pointerup'); fire(to, MouseEvent, 'mouseup', {detail: i}); fire(to, MouseEvent, 'click', {detail: i}); } if (times > 1) fire(to, MouseEvent, 'dblclick', {detail: 2}); }
  const key = (e, k) => { for (const type of ['keydown', 'keyup']) e.dispatchEvent(new KeyboardEvent(type, {key: k, code: k, bubbles: true, cancelable: true})); };
  async function act(m) {
    const t = things[m.n - 1]?.e, now = doc.activeElement && doc.activeElement !== doc.body ? doc.activeElement : doc; let ok = true;
    if (m.act === 'click' || m.act === 'open') { if (!t?.isConnected) ok = false; else { await move(t); press(t, m.act === 'open' ? 2 : 1); } }
    else if (m.act === 'type') {
      let e = t?.isConnected && (/INPUT|TEXTAREA/.test(t.tagName) || t.isContentEditable) ? t : /INPUT|TEXTAREA/.test(now.tagName || '') ? now : things.find(x => x.kind === 'text box')?.e; if (!e) ok = false;
      else { await move(e); press(e); if ('value' in e) { e.value = ''; for (const c of String(m.text).slice(0, 200)) { if (!on) return; e.value += c; e.dispatchEvent(new InputEvent('input', {bubbles: true, data: c, inputType: 'insertText'})); await wait(34); } } else { e.textContent = m.text; e.dispatchEvent(new InputEvent('input', {bubbles: true})); } if (m.enter) { await wait(160); const f = e.form; key(e, 'Enter'); if (f && e.isConnected && f.isConnected) f.requestSubmit?.(); } }
    }
    else if (m.act === 'key') key(now, /^[a-z]+$/i.test(m.text) ? m.text[0].toUpperCase() + m.text.slice(1) : 'Escape');
    else if (m.act === 'scroll') { let e = t || doc.elementFromPoint(innerWidth / 2, innerHeight / 2); while (e && e.scrollHeight <= e.clientHeight + 8) e = e.parentElement; e?.scrollBy({top: e.clientHeight * .7, behavior: 'smooth'}); }
    await wait(m.act === 'open' ? 1100 : m.act === 'wait' ? 1600 : 750); if (on) say({seen: look(), ok});
  }
  async function enter(tidy) {                 // 로그인과 첫 인사는 늘 똑같아서 생각할 것 없이 손이 알아서 한다
    const lock = doc.getElementById('lock'), find = q => [...doc.querySelectorAll(q)].find(e => { const r = e.getBoundingClientRect(); return r.width > 5 && r.height > 5; });
    for (let i = 0; i < 40 && on && lock && !lock.hidden; i++) {
      const box = find('#lock input:not([type=hidden])'); if (box) { await move(box); press(box); box.value = ''; for (const c of '2404') { box.value += c; box.dispatchEvent(new InputEvent('input', {bubbles: true, data: c})); await wait(110); } await wait(200); key(box, 'Enter'); if (box.form && box.isConnected) box.form.requestSubmit?.(); await wait(2600); }
      else { const user = [...doc.querySelectorAll('#lock button')].find(b => /vox/i.test(b.innerText) && b.getBoundingClientRect().height > 30); if (user) { await move(user); press(user); await wait(900); } else await wait(700); }
    }
    await wait(500); const skip = [...doc.querySelectorAll('#windows button')].find(b => /^(skip|건너뛰기)$/i.test(b.innerText.trim())); if (skip && on) { await move(skip); press(skip); await wait(900); }
    if (tidy) for (let i = 0; i < 4 && on; i++) { const x = [...doc.querySelectorAll('#windows [data-win=close]')].filter(b => b.getBoundingClientRect().width > 5).pop(); if (!x) break; await move(x); press(x); await wait(450); }      // 새로운 일을 하기 전에 열어 둔 창을 닫는다
    if (on) say({seen: look(), ok: true, came: true});
  }
  addEventListener('message', e => { if (e.source !== up || !e.data || e.data.vox !== 'hand') return; const m = e.data; if (m.go === 'look') { on = true; enter(m.tidy === true).catch(() => say({seen: look(), ok: true})); } else if (m.go === 'stop') { on = false; if (tip) tip.style.opacity = 0; } else if (m.go === 'act') { on = true; act(m).catch(() => say({seen: look(), ok: false})); } });
  for (const type of ['pointerdown', 'keydown', 'wheel']) addEventListener(type, e => { if (e.isTrusted && performance.now() - mine > 400) { mine = performance.now(); say({user: true}); } }, {capture: true, passive: true});      // 사람이 직접 만졌다
})();
