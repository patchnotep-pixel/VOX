'use strict';
/* PC의 대화 창. 대화를 그리는 일은 폰과 같은 chat.js가 하고, 여기서는 앱(host.py)과 이어 준다. */
(() => {
const $ = id => document.getElementById(id), body = document.body;
let s = {step: 'boot', ready: {}}, mood = 'idle', asking = null, busy = false;
const send = m => fetch('do', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({do: 'talk', m: m.t === 'tap' ? {t: 'halt'} : {...m, long: true}})}).catch(() => {});

function layout() { body.style.setProperty('--h', innerHeight + 'px'); requestAnimationFrame(() => { const r = $('space').getBoundingClientRect(); face.sit({left: 0, top: r.top + 8, width: innerWidth, height: Math.max(100, r.height - 8)}); }); }
new ResizeObserver(layout).observe($('panel')); addEventListener('resize', layout);
window.offered = on => { body.classList.toggle('offered', on); on ? face.set('catching') : rest(); };      // 파일을 창 위로 끌어왔다. widget.py가 알려 준다
function rest() { face.set(body.classList.contains('offered') ? 'catching' : asking ? 'confirmation' : busy ? (mood === 'idle' ? 'thinking' : mood) : s.nap ? 'sleeping' : 'idle'); }
function ask(m) { asking = m ? m.id : null; body.dataset.mode = m ? 'ask' : 'home'; layout(); rest(); if (!m) $('say').focus(); }
$('ask').onclick = e => { const b = e.target.closest('button'); if (b && asking) { send({t: 'confirm', id: asking, ok: b.dataset.ok === '1'}); ask(null); } };

function heard(m) {
  if (m.t === 'bag') { if (m.to === 'chat') { offered(false); bag.shelve(m.items); if (m.left) chat.turn('note', T.t(m.left === 'many' ? 'toomany' : 'notfile')); $('say').focus(); } return; }      // 끌어다 놓거나 고른 파일
  chat.told(m); const k = m.t;
  if (k === 'hello') { busy = m.busy; mood = m.state; ask(m.ask); layout(); }
  else if (k === 'heard') { busy = true; mood = 'thinking'; rest(); }
  else if (k === 'state') { mood = m.s; if (m.s === 'idle' && !asking) busy = false; rest(); }
  else if (k === 'confirm') ask(m);
  else if (k === 'confirmed') ask(null);
  else if (k === 'say' && !m.hold && !m.aside && !m.shown) { busy = false; face.set(m.emotion || 'happy'); setTimeout(() => busy || rest(), 2600); }
  else if (k === 'quiet' && !asking) { busy = false; rest(); }
}
function told(m) {
  if (m.talk) { heard(m.talk); return; }
  const before = s; s = {...s, ...m};
  if ('lang' in m) { T.use(m.lang); chat.ideas(); $('myapps').title = apps.name(); $('myapps').setAttribute('aria-label', apps.name()); }
  body.dataset.eyes = s.eyes || 'blue'; face.style({eyes: s.eyes, hands: true, motion: 'normal', hat: s.hat, stickers: s.stickers});
  if (before.step !== s.step) send({t: 'hi'});
  if (!busy) rest();
}
const app = m => (window.chrome?.webview ?? window.webkit?.messageHandlers?.vox)?.postMessage(JSON.stringify(m));
chat.init({send, layout, audio() {}, shield() {}, pick: () => app({pick: true}), hold: face.carry, peek: id => send({t: 'peek', id})});
addEventListener('mousemove', e => { if (!busy) face.look(2 * e.clientX / innerWidth - 1, 2 * e.clientY / innerHeight - .6); }, {passive: true});
let fast = 0; $('face').onclick = () => { const n = performance.now(); if (n - fast < 500) { face.set('laughing'); setTimeout(rest, 2000); } else face.blink(); fast = n; };
$('myapps').onclick = () => { $('myapps').blur(); apps.show(); };
addEventListener('focus', () => { if (!asking && !apps.isOpen) $('say').focus(); });
const feed = new EventSource('talks'); feed.onmessage = e => told(JSON.parse(e.data));
layout(); $('say').focus();
})();
