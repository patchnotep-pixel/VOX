'use strict';
/* PC 화면 구석의 작은 복스. 마우스를 올리면 입력칸이 나오고, 누르면 대화 창이 열린다. 창의 자리와 키보드는 widget.py가 맡는다. */
(() => {
const $ = id => document.getElementById(id), body = document.body, wait = ms => new Promise(r => setTimeout(r, ms));
const W = {
  ph: ['Tell Vox what to do', '복스한테 시켜 봐'], open: ['Open the conversation with Vox', '복스와 나눈 대화 열기'], send: ['Send', '보내기'], halt: ['Stop', '멈추기'], no: ['No', '아니'], yes: ['Yes', '응'],
  gotit: ['Got it! What should I do with it?', '받았어! 뭐 해 줄까?'], gotmany: ['Got all {}! What should I do with them?', '{}개 받았어! 뭐 해 줄까?'], far: ['I can only take files that are on this PC.', '이 PC에 있는 파일만 받을 수 있어.'], many: ['Up to 10 at a time, please.', '한 번에 10개까지만 줘.'], off: ['Remove', '빼기'],
  hello: ['Hi! I live here now. Point at me to type, click me to open our chat.', '안녕! 나 이제 여기 살아. 마우스를 올리면 말 걸 수 있고, 누르면 대화 창이 열려.'],
  tricks: ['Hold my hand to move me. And rub my head… I like that!', '내 손을 잡고 끌면 옮길 수 있어. 그리고 머리 쓰다듬어 주면 좋아해!'],
  steered: ['Your phone has the wheel', '폰에서 조종하는 중'], cut: ['Stop', '끊기'],
  fivemore: ['5 more minutes', '5분만 더'], fivelater: ['Again in 5 min', '5분 뒤에 다시'], imup: ['I\'m up', '일어났어'], ok: ['Got it', '알았어'], morning: ['Good morning!', '좋은 아침!'], soon: ['Okay, {} more minutes!', '알았어, 딱 {}분이야!'], timesup: ['Time\'s up', '시간 다 됐어'], timer: ['Timer', '타이머'], again: ['I\'ll ring again', '조금 뒤에 다시 울릴게'], left: ['{} left', '{} 남았어'], stopit: ['Cancel the timer', '타이머 취소'], stopalarm: ['Don\'t ring again', '다시 안 울려도 돼'],
  nice: ['I like it here!', '여기 좋다!'], house: ['That\'s my little house over there! When it\'s quiet for 5 minutes I go home and nap. Knock on the door and I\'ll come out.', '저기 저 작은 집이 내 집이야! 5분 동안 조용하면 집에 가서 잘게. 문을 똑똑 두드리면 나올게.'],
  bored: ['I\'m bored… I\'ll go play on my computer!', '심심해… 집에 가서 컴퓨터 할래!'], onway: ['Coming!', '응, 갈게!'], busyhere: ['Give me a second, I\'m busy!', '잠깐만, 지금 바빠!'], bye: ['I\'m heading home for a bit!', '나 집에 갔다 올게!'], back: ['Here I am!', '나왔어!'], slept: ['Yaaawn… that was a good nap!', '으아암… 잘 잤다!'], woke: ['I was SLEEPING!!', '자고 있었단 말이야!!'], here: ['I\'m over here!', '나 여기 있어!'], dizzy: ['Whoa… everything\'s spinning…', '으어… 어질어질해…'], pet: [['Hehe', 'That feels nice~', 'More, please!', 'That tickles~', 'You\'re the best!'], ['헤헤', '기분 좋다~', '더 해 줘!', '간지러워~', '네가 최고야!']], notyet: ['I\'m still getting ready. Give me a moment.', '아직 준비하는 중이야. 조금만 기다려 줘.'],
};
let s = {step: 'boot', ready: {}}, ko = document.documentElement.lang === 'ko', spot = null;
let open = false, inside = false, typing = false, busy = false, away = false, mine = false, asking = null, mood = 'idle', roamed = false, steer = false;      // steer: 폰에서 이 PC를 조종하는 중. 끊는 단추를 늘 보여 준다

let living = 'out', idle = performance.now(), leg = 0;      // 어디 사는 중인지: out 구석, going 가는 중, home 집, coming 나오는 중. 마지막으로 부른 때, 몇 번째 나들이인지
let at = {x: 92, y: 448, flip: false}, aside = false, hold = null, held = false;       // 창 안에서 복스의 자리, 비켜 있는지, 누르고 있는 곳, 손을 잡혀 끌려가는 중인지
const t = k => W[k][ko ? 1 : 0], tell = m => (window.chrome?.webview ?? window.webkit?.messageHandlers?.vox)?.postMessage(JSON.stringify(m));
const send = m => { if (!['hi', 'out', 'snap'].includes(m.t)) idle = performance.now(); return fetch('do', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({do: 'talk', m})}).catch(() => {}); };
const hi = () => send({t: 'hi', spot});

// ------------------------------------------------ 눌리는 자리. 보이는 것만 남기고 아래 앱에 양보한다
let holes = '';
function mark() {
  if (held) return;                      // 끌려가는 동안에는 그대로 둔다. 누르고 있는 창이 바뀌면 안 된다
  const list = [], up = at.flip ? 0 : 62, talking = body.classList.contains('talking'), b = $('bubble'), w = b.offsetWidth, h = b.offsetHeight, mid = at.x + 108, left = Math.round(Math.max(0, Math.min(innerWidth - w, mid - w / 2)));
  body.style.setProperty('--bx', left + 'px'); body.style.setProperty('--bo', mid - left + 'px');
  body.style.setProperty('--most', Math.max(70, Math.min(300, (at.flip ? innerHeight - at.y - 242 : at.y - 60) - 28 - (body.classList.contains('offer') ? 140 : asking || bell ? 56 : 0))) + 'px');
  const hid = aside && !bell && !steer || body.classList.contains('homed'), p = $('steer'), pw = p.offsetWidth, px = Math.round(Math.max(0, Math.min(innerWidth - pw, mid - pw / 2)));
  body.style.setProperty('--sx', px + 'px'); if (steer && !hid && !talking && !open) list.push([px, at.y + (at.flip ? 168 : -30), pw, 42]);
  if (hid) { /* 대화 창 뒤로 비켜 있거나 집에 갔다 */ }
  else if (away) list.push([at.x + 87, at.y + 96, 42, 42]);
  else if (open) list.push([at.x + 14, at.y + 10 - up, 188, 162 + up], [0, at.y + (at.flip ? 170 : 106), 400, 62]);
  else list.push([at.x + 14, at.y + 14, 188, 158]);
  if (talking && !hid) { const y = at.flip ? at.y + (open ? 242 : away ? 148 : 172) - 12 : at.y + 2 - (open ? 62 : away ? -78 : 0) - h; list.push([left, y, w, h + 12]); }
  const now = JSON.stringify(list); if (now !== holes) { holes = now; tell({holes: list}); }
}
new ResizeObserver(mark).observe($('bubble'));

// ------------------------------------------------ 입력칸
let leaving = 0;
function show(on) {
  if (on === open || on && (bell || steer || asking || away || aside || held || living === 'home' || living === 'coming')) return;
  open = on; body.classList.toggle('open', on); clearTimeout(leaving);
  if (on) { if (performance.now() > woozy) { face.set(busy ? face.state : 'curious'); setTimeout(rest, 900); } if (s.nap) send({t: 'here'}); } else { $('say').blur(); tell({type: false}); typing = false; }
  mark();
}
function drift() {                       // 마우스가 떠나면 조금 있다가 닫는다. 쓰던 글이 있으면 그대로 둔다
  clearTimeout(leaving); if (inside || !open) return;
  leaving = setTimeout(() => { if (!inside && !(typing && document.hasFocus()) && !$('say').value.trim()) show(false); }, 650);
}
window.over = on => {                    // 마우스가 들어오고 나간 것은 widget.py가 알려 준다
  if (on === inside) return; inside = on; stir();
  if (on) { clearTimeout(leaving); if (!body.classList.contains('veiled')) show(true); if (gifts.length && !busy && !asking && !body.classList.contains('talking')) offer(); else timing(); }
  else { drift(); if (!busy && !asking && body.classList.contains('talking')) hush(2600); }
};
addEventListener('mousemove', e => { if (!inside || hold) return; if (!open && !away && !body.classList.contains('veiled')) show(true); const r = $('vox').getBoundingClientRect(); if (!busy) face.look(Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / 150)), Math.max(-1, Math.min(1, (e.clientY - r.top - r.height / 2) / 130))); }, {passive: true});
$('box').addEventListener('mousedown', e => { if (!typing) { typing = true; tell({type: true}); send({t: 'here'}); } if (e.target === $('box')) { e.preventDefault(); $('say').focus(); } });
addEventListener('blur', () => { typing = false; drift(); });
function fill() { const full = !!$('say').value.trim(); body.classList.toggle('full', full); body.classList.toggle('stop', busy && !full); $('go').setAttribute('aria-label', t(busy && !full ? 'halt' : 'send')); }
$('say').addEventListener('input', fill);
$('say').addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); $('box').requestSubmit(); }
  else if (e.key === 'Escape' && !e.isComposing) { $('say').value = ''; fill(); show(false); }
});
$('box').onsubmit = e => {
  e.preventDefault(); const text = $('say').value.trim();
  if (!text) { if (busy) halt(); else if (gifts.length) { offer(); face.set('curious'); setTimeout(rest, 900); } return; }
  if (ship(text)) { $('say').value = ''; fill(); }
};
const halt = () => { send({t: 'halt'}); mine = false; quiet(); };
$('halt').onclick = halt;
$('vox').onclick = () => { $('vox').blur(); if (body.classList.contains('touched')) return; if (bell) { send({t: 'ring-later', minutes: 5}); return; } face.set('happy'); setTimeout(rest, 900); tell({open: true}); };

// ------------------------------------------------ 손을 잡고 끌면 옮기고, 머리를 문지르면 쓰다듬는다. 그냥 누르면 대화 창이 열린다
let feel = '', rubbed = 0, calm = 0, woozy = 0;       // woozy: 이때까지는 어지러워서 다른 표정을 짓지 않는다
const spotOf = e => { const r = $('vox').getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }, dress = () => ({eyes: s.eyes, hat: s.hat, stickers: s.stickers});
$('vox').addEventListener('mousedown', e => { if (e.button || away) return; const part = face.part(...spotOf(e)); hold = {part, x: e.clientX, y: e.clientY, lx: e.clientX, ly: e.clientY, far: 0, moved: false}; if (part !== 'head') { tell({near: dress()}); face.set('surprised'); } });
addEventListener('mousemove', e => {
  if (!hold) { const now = inside && !away && $('vox').contains(e.target) ? face.part(...spotOf(e)) : ''; if (now !== feel) { feel = now; $('vox').style.cursor = now === 'a' || now === 'b' ? 'grab' : 'pointer'; if (now === 'a' || now === 'b') tell({near: dress()}); } return; }
  if (!(e.buttons & 1)) { let_go(); return; }
  const far = Math.hypot(e.clientX - hold.lx, e.clientY - hold.ly); hold.far += far; hold.lx = e.clientX; hold.ly = e.clientY;
  if (hold.part === 'head') { if (hold.far > 16) { touched(); stroke(e, far); } }
  else if (!hold.moved && Math.hypot(e.clientX - hold.x, e.clientY - hold.y) > 5) { touched(); const r = $('vox').getBoundingClientRect(), [x, y] = face.eyes, out = [e.screenX - e.clientX, e.screenY - e.clientY]; tell({lift: [hold.part === 'a' ? -1 : 1, e.screenX, e.screenY, out[0] + r.left + x, out[1] + r.top + y, x, y]}); $('vox').style.cursor = 'grabbing'; }
}, {passive: true});
addEventListener('mouseup', () => let_go());
function touched() { hold.moved = true; body.classList.add('touched'); clearTimeout(calm); }
function let_go() {
  if (!hold) return; const was = hold; hold = null; $('vox').style.cursor = 'pointer'; feel = '';
  if (!was.moved) { if (was.part !== 'head') rest(); return; }
  setTimeout(() => body.classList.remove('touched'), 60);      // 누르기로 치지 않게, 곧 올 click이 지나간 다음에
  if (was.part === 'head') { face.set('happy'); calm = setTimeout(rest, 1300); rubbed = 0; }
}
function stroke(e, far) {
  const r = $('vox').getBoundingClientRect(), before = rubbed; rubbed += far; face.pet((e.clientX - r.left - r.width / 2) / 62, far);
  if (bell) { if (rubbed > 420) send({t: 'ring-off'}); return; }      // 울릴 때 쓰다듬으면 꺼진다
  const said = [260, 1500, 3400, 6000, 9500], n = said.findIndex(v => before < v && rubbed >= v); if (n >= 0 && !busy && !asking) { speak(W.pet[ko ? 1 : 0][n]); hush(1900); }
}
window.lifted = () => { stir(); held = true; show(false); quiet(); body.classList.add('lifted'); };
window.landed = dizzy => {               // 놓은 자리에 앉았다
  held = false; hold = null; body.classList.remove('lifted'); woozy = dizzy ? performance.now() + 2950 : 0; face.set(dizzy ? 'dizzy' : 'happy'); if (!dizzy) face.trick('land'); mark(); if (!busy && !asking) { speak(t(dizzy ? 'dizzy' : 'nice')); hush(dizzy ? 3000 : 2300); } clearTimeout(calm); calm = setTimeout(rest, dizzy ? 3000 : 1500);
};
window.aside = on => { aside = on; body.classList.toggle('aside', on && !bell && !steer); if (on) show(false); mark(); };      // 대화 창이 앞에 와서 겹치면 비켜 준다. 복스가 둘이 되고, 보내기 단추도 가리니까

// ------------------------------------------------ 끌어다 준 파일. 어디에 있는 파일인지는 widget.py와 서버만 안다
const QUICK = {photo: [['What\'s in this photo?', '이 사진 설명해 줘'], ['Copy out the text', '글자 다 적어 줘']], paper: [['Summarize this', '이거 요약해 줘'], ['What matters most here?', '뭐가 제일 중요해?']]};
const ICON = {paper: 'M7 3.500h7l4.500 4.500v12.500H7zM14 3.500V8h4.500M9.800 12.500h5.900M9.800 16h5.900', folder: 'M3.500 7.500a2 2 0 0 1 2-2h4l2 2.500h7a2 2 0 0 1 2 2v6.500a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z', other: 'M7 3.500h7l4.500 4.500v12.500H7zM14 3.500V8h4.500'};
let gifts = [], hoping = false;
window.offered = on => {                 // 파일이 복스 위로 왔거나 떠났다
  if (on === hoping || away) return; hoping = on; if (on) { face.set('catching'); return; }
  setTimeout(() => { if (!hoping) rest(); }, 350);
};
function given(m) {
  hoping = false; const room = 10 - gifts.length; gifts.push(...m.items.slice(0, room)); for (const x of m.items.slice(0, room)) if (x.pic) send({t: 'peek', id: x.id});
  if (m.items.length) { face.set('success'); setTimeout(rest, 1200); offer(); hush(14000); } else { speak(t(m.left || 'far'), {dim: true}); face.set('confused'); setTimeout(rest, 1600); hush(3600); }
}
function card(x) {
  const c = document.createElement('div'), f = document.createElement('i'), n = document.createElement('span'), off = document.createElement('button'); c.className = 'gift ' + (x.kind === 'photo' ? 'shot' : 'leaf'); c.setAttribute('role', 'listitem'); c.title = x.name; n.textContent = x.name; off.type = 'button'; off.setAttribute('aria-label', t('off'));
  off.innerHTML = '<svg viewBox="0 0 24 24"><path d="M8 8l8 8M16 8l-8 8"/></svg>'; off.onclick = () => { gifts = gifts.filter(y => y !== x); send({t: 'take-back', id: x.id}); gifts.length ? offer() : (empty(), quiet()); };
  if (x.src) f.append(Object.assign(new Image(), {src: x.src, alt: ''})); else f.innerHTML = `<svg viewBox="0 0 24 24"><path d="${ICON[x.kind] || ICON.other}"/></svg>`; c.append(f, n, off); return c;
}
function offer() {                       // 받은 것을 말풍선에 늘어놓고 무엇을 할지 묻는다
  if (bell) return;
  speak(t(gifts.length > 1 ? 'gotmany' : 'gotit').replace('{}', gifts.length)); $('held').replaceChildren(...gifts.map(card)); const kinds = new Set(gifts.map(x => x.kind)), set = kinds.size === 1 && QUICK[[...kinds][0]] || [];
  $('quick').replaceChildren(...set.map(q => { const b = document.createElement('button'); b.type = 'button'; b.textContent = q[ko ? 1 : 0]; b.onclick = () => ship(b.textContent); return b; })); body.classList.add('offer'); face.carry(kinds.size === 1 && kinds.has('photo') ? 'photo' : 'sheet'); mark();
}
function empty() { gifts = []; body.classList.remove('offer'); face.carry(''); }
function ship(text) {                    // 부탁을 보낸다. 들고 있던 파일도 함께
  if (!s.ready?.mind) { speak(t('notyet'), {dim: true}); hush(3000); return false; }
  mine = true; roamed = false; work(true); typing = false; tell({type: false}); $('say').blur(); send({t: 'text', text, ...(gifts.length ? {files: gifts.map(x => x.id)} : {})}); empty(); dots(); face.set('thinking'); return true;
}

// ------------------------------------------------ 말풍선
let hushing = 0;
function speak(text, {dim = false, more = '', big = ''} = {}) {
  if (bell && !big) return;              // 울리는 동안 말풍선은 알람이 쓴다
  body.classList.remove('offer');
  const p = $('words'); p.classList.toggle('dim', dim); p.replaceChildren(plain(text)); if (big) p.prepend(Object.assign(document.createElement('b'), {textContent: big})); if (more) p.append(Object.assign(document.createElement('small'), {textContent: plain(more)})); p.scrollTop = 0; fit();
  body.classList.add('talking'); clearTimeout(hushing); mark();
}
function fit() {                         // 줄이 바뀌면 남는 오른쪽 빈자리를 없앤다
  const p = $('words'), r = document.createRange(); p.style.width = ''; r.selectNodeContents(p);
  for (let n = 0; n < 2; n++) {           // 폭을 줄이면 줄이 다시 나뉘기도 해서 한 번 더 잰다
    const all = [...r.getClientRects()]; if (!all.length) return;
    const k = p.getBoundingClientRect().width / p.offsetWidth || 1; p.style.width = Math.ceil((Math.max(...all.map(b => b.right)) - Math.min(...all.map(b => b.left))) / k) + 1 + 'px';
  }
}
function dots(label = '') { if (bell) return; body.classList.remove('offer'); const p = $('words'); p.style.width = ''; p.classList.add('dim'); p.replaceChildren(label || '', ...(label ? [] : [1, 2, 3].map(() => document.createElement('i')))); body.classList.add('talking'); clearTimeout(hushing); mark(); }
function hush(ms) { clearTimeout(hushing); if (ms) hushing = setTimeout(() => inside ? hush(1500) : quiet(), ms); }     // 읽고 있으면(마우스가 위에 있으면) 기다린다
function quiet() { if (asking || bell) return; clearTimeout(hushing); body.classList.remove('talking', 'offer'); mark(); }
const plain = x => x.replace(/```\w*\n?/g, '').replace(/\*\*|`/g, '').replace(/^#+\s*/gm, '').trim(), reading = (...x) => Math.min(20000, 3200 + x.join('').length * 75);
$('yesno').onclick = e => { const b = e.target.closest('button'); if (b && bell) { send(b.dataset.ok === '1' ? {t: 'ring-off'} : {t: 'ring-later', minutes: 5}); return; } if (b && asking) { send({t: 'confirm', id: asking, ok: b.dataset.ok === '1'}); ask(null); dots(); } };
function ask(m) { if (!m && asking && inside) setTimeout(() => inside && show(true), 500); asking = m ? m.id : null; asked = m; body.classList.toggle('asking', !!m); if (m) speak(m.text); mark(); }

// ------------------------------------------------ 표정과 PC 나들이
function work(on) { busy = on; fill(); if (!on) drift(); }
function rest() { if (performance.now() < woozy || bell || away || held || hold?.moved || living !== 'out') return; if (sway()) return; face.set(hoping ? 'catching' : busy ? (mood === 'idle' ? 'thinking' : mood) : s.nap ? 'sleeping' : ['setup', 'opening'].includes(s.step) || s.ready?.mind === 'loading' ? 'working' : 'idle'); }
let setting = 0;

// ------------------------------------------------ 알람. 울리면 집에 있다가도 나와서 자명종이 되고, 타이머가 돌면 머리 위에 남은 시간을 적어 둔다
let bell = null, off = 0, clocks = [], ticking = 0, asked = null; const guest = new URLSearchParams(location.search).has('guest');
const span = ms => { const v = Math.max(0, Math.round(ms / 1000)), h = Math.floor(v / 3600), two = n => String(n).padStart(2, '0'), m = Math.floor(v % 3600 / 60); return h ? `${h}:${two(m)}:${two(v % 60)}` : `${m}:${two(v % 60)}`; };
function ringing(m) {
  off = m.now - Date.now(); const was = bell;
  if (m.on) {
    show(false); stir(true); bell = m; body.classList.add('ringing'); window.aside(aside); $('yesno').children[0].textContent = t(m.kind === 'alarm' ? 'fivemore' : 'fivelater'); $('yesno').children[1].textContent = t(m.kind === 'alarm' ? 'imup' : 'ok');
    if (!was || was.id !== m.id) speak(m.line, {big: m.kind === 'timer' ? t('timesup') : m.clock}); face.toll({off, soft: m.soft}); mark(); return;
  }
  if (!was || m.how === 'next') { bell = null; return; }
  bell = null; body.classList.remove('ringing'); face.toll(null); words(); window.aside(aside); quiet(); clearTimeout(calm); calm = setTimeout(rest, 2600);
  if (asking) { rest(); ask(asked); } else if (m.how === 'later') { face.set('tired'); speak(t('soon').replace('{}', Math.round(m.seconds / 60))); hush(2600); }
  else if (m.how === 'off') { face.set('happy'); if (!held) face.trick('land'); if (m.kind === 'alarm' && new Date().getHours() < 12) { speak(t('morning')); hush(2600); } } else rest();
  part(); mark();
}
function part() { if (guest) setTimeout(() => { if (!bell && !asking && !steer) { quiet(); body.classList.add('slip'); } }, 5000); }      // 잠깐 부른 거면 할 일을 마치고 내려간다
function steered(on) {                   // 폰에서 PC를 조종하기 시작했거나 끝냈다
  steer = on; body.classList.toggle('steer', on); if (on) { stir(true); show(false); quiet(); } else idle = performance.now(); window.aside(aside); tick(); part(); mark(); setTimeout(mark, 60);
}
$('steer').querySelector('button').onclick = () => send({t: 'helm-cut'});
function clock(m) { off = m.now - Date.now(); clocks = m.items.filter(x => x.kind === 'timer' || x.again); tick(); }
function tick() {
  clearTimeout(ticking); const x = clocks.find(x => x.at > Date.now() + off - 900), on = !!x && !bell && !guest, p = $('togo'); p.classList.toggle('on', on);
  if (on) { p.querySelector('span').textContent = span(x.at - Date.now() - off); if (picked === x.id && body.classList.contains('offer')) $('words').lastChild.textContent = t('left').replace('{}', span(x.at - Date.now() - off)); ticking = setTimeout(tick, (x.at - Date.now() - off) % 1000 + 20); }
}
let picked = '';
function timing() {                      // 마우스를 올리면 무슨 타이머인지 보여 주고, 그만둘 수 있게
  const x = clocks.find(x => x.at > Date.now() + off); if (!x || guest || bell || busy || asking || body.classList.contains('talking')) return; speak(x.again ? t('again') : x.name || t('timer'), {more: t('left').replace('{}', span(x.at - Date.now() - off))}); picked = x.id; $('held').replaceChildren();
  const b = document.createElement('button'); b.type = 'button'; b.textContent = t(x.again ? 'stopalarm' : 'stopit'); b.onclick = () => { send({t: 'alarm-drop', id: x.id}); quiet(); }; $('quick').replaceChildren(b); body.classList.add('offer'); tick(); mark();
}

// ------------------------------------------------ PC에서 나오는 노래에 맞춰 손가락을 튕긴다. 박자는 서버(music.py)가 듣고 미리 알려 준다
let tune = null, dancing = false, fading = 0, clicked = -1, seen = null;
const groovy = () => tune && !bell && !busy && !asking && !away && !held && !hold && !aside && !hoping && !open && living === 'out' && !body.classList.contains('talking') && !['setup', 'opening', 'bye'].includes(s.step);
function sway() { dancing = !!groovy(); if (dancing) face.set('groove'); return dancing; }
function beat(m) {
  clearTimeout(fading); tune = m.on ? {at: m.at, every: m.every, n: m.n, snap: m.snap} : null; if (tune) { face.groove(tune); fading = setTimeout(() => beat({on: false}), 9000); }
  if (!tune) { clicked = -1; if (dancing) { dancing = false; rest(); } } else if (!dancing) sway();
}
setInterval(() => {
  const now = living === 'out' && !aside && !away; if (now !== seen) { seen = now; send({t: 'out', on: now}); }
  if (dancing !== !!groovy()) { if (dancing) { dancing = false; if (face.state === 'groove') rest(); } else sway(); } else if (dancing && face.state !== 'groove') face.set('groove');
  if (dancing) idle = Math.max(idle, performance.now() - QUIET + 20000);      // 노래가 나오는 동안에는 집에 가지 않는다. 끝나고 조금 있다가 간다
}, 400);
setInterval(() => {                      // 딱 소리는 서버가 낸다. 나갈 때까지 걸리는 만큼 미리 알려 준다
  if (!dancing || !tune.snap) return; const k = Math.ceil((Date.now() + 40 - tune.at) / tune.every), n = k + (tune.n || 0), at = tune.at + k * tune.every; if (n > clicked && at - Date.now() < 260 && face.clicks(n)) { clicked = n; send({t: 'snap', at}); }
}, 60);
async function trip(on, gone = 0) {
  if (on) { away = true; inside = false; show(false); quiet(); body.classList.add('roam'); mark(); return; }
  if (!away) return;
  await wait(Math.max(0, gone * 1000 - 40)); away = false; body.classList.remove('roam'); face.set('success'); mood = 'idle'; setTimeout(rest, 1300); mark();
}
let veil = 0;
function veiled(on) { clearTimeout(veil); if (on) { body.classList.add('veiled'); veil = setTimeout(() => veiled(false), 9000); } else veil = setTimeout(() => body.classList.remove('veiled'), 450); }

// ------------------------------------------------ 집에 다녀오기. 한동안 부르지 않으면 집에 가서 자고, 문을 두드리거나 일이 생기면 나온다. 걸어가는 모습은 hang.js가 그린다
const QUIET = (+new URLSearchParams(location.search).get('quiet') || 300) * 1000, CALLS = ['heard', 'say', 'turn', 'hint', 'confirm', 'open', 'trip', 'bag'];
const free = () => !guest && !bell && !steer && !busy && !asking && !open && !inside && !away && !held && !hold && !gifts.length && !hoping && ['open', 'problem'].includes(s.step) && s.ready?.mind !== 'loading';
function stir(now = false) {             // 누가 불렀거나 일이 생겼다
  idle = performance.now(); if (living === 'going') stay(); else if (living === 'home') come(''); if (now && living !== 'out') appear();
}
setInterval(() => { if (living === 'out' && performance.now() - idle > QUIET && free()) go(); }, 3000);
async function go(called = false) {     // called: 집에서 불렀다
  const n = ++leg, on = () => n === leg; living = 'going'; tell({near: dress(), cart: true}); face.set('happy'); face.trick('wave'); speak(t(called ? 'onway' : Math.floor(Date.now() / 420000) % 2 && (s.home?.things ? s.home.things.some(x => x[0] === 'pc') : true) ? 'bored' : 'bye')); await wait(called ? 900 : 2200); if (!on()) return;
  quiet(); face.set('idle'); await wait(180); if (on()) tell({walk: 'home', eyes: face.eyes, look: dress(), time: 2.7, quiet: aside});
}
function stay() {                        // 가려다가 부르는 소리를 들었다. 벌써 나섰으면 돌아온다
  if (body.classList.contains('homed')) { living = 'coming'; tell({turn: .9}); return; } leg++; living = 'out'; quiet(); face.set('curious'); setTimeout(rest, 900);
}
async function come(why) {               // why: knock 노크, woke 자다가 깸, mad 화나서 깸, 없으면 일이 생겨서
  const n = ++leg; living = 'coming'; idle = performance.now(); body.dataset.why = why; tell({at: 'out', near: dress(), cart: true}); if (why === 'knock') { tell({yard: 'who'}); await wait(1130); } if (n === leg) tell({walk: 'out', eyes: face.eyes, look: dress(), time: why ? 1.75 : 1.1, quiet: aside});
}
function appear() { leg++; living = 'out'; body.dataset.why = ''; face.pause(false); body.classList.remove('homed', 'slip'); tell({at: 'out', stop: true}); mark(); }      // 걸어올 틈이 없다. 바로 구석에 나타난다
window.gone = () => { body.classList.add('homed'); mark(); };
window.came = async where => {
  if (where === 'home') { living = 'home'; tell({at: 'home'}); face.pause(true); body.classList.add('homed'); mark(); return; }
  const why = body.dataset.why || ''; appear(); await wait(130); if (living !== 'out') return;       // 걸어온 복스가 사라질 때까지는 똑같은 자리에 가만히 선다. 안 그러면 잠깐 둘로 보인다
  face.trick('land'); if (busy || asking) { rest(); return; }
  if (why === 'mad') { face.set('angry'); speak(t('woke')); hush(2600); } else if (why === 'woke') { face.set('idle'); setTimeout(() => face.trick('stretch'), 950); speak(t('slept')); hush(3000); } else if (why === 'knock') { face.set('happy'); face.trick('land'); speak(t('back')); hush(2400); }
  setTimeout(rest, 2700);
};
window.slip = async home => {            // 영화나 게임이 화면을 다 쓰고 있으면 가로질러 가지 않는다. 아래로 쏙 내려갔다가 쏙 올라온다
  if (home) { body.classList.add('slip'); await wait(420); if (living === 'going') came('home'); return; }
  face.pause(false); body.classList.remove('homed'); void body.offsetWidth; came('out');
};
window.knocked = () => { if (living === 'home') come('knock'); else if (living === 'out') { if (guest || held || hold || bell || steer || away) { tell({yard: 'away'}); return; } tell({yard: 'call'}); if (busy || asking || gifts.length) { speak(t('busyhere')); hush(1900); return; } show(false); clicked = -1; setTimeout(() => living === 'out' && !busy && !asking && !held && go(true), 700); } };      // 밖에 있을 때 문을 누르면 집으로 부른다
window.woken = mad => { if (living === 'home') come(mad ? 'mad' : 'woke'); };

// ------------------------------------------------ VOX가 알려 주는 것
function heard(m) {
  const k = m.t, near = mine || !s.phone; if (CALLS.includes(k) || k === 'state' && !['idle', 'sleeping', 'listening', 'muted'].includes(m.s)) stir(k === 'trip' && m.on);
  if (k === 'beat') { beat(m); return; }
  if (k === 'helm') { steered(m.on); return; }
  if (k === 'ring') { ringing(m); return; } if (k === 'alarms') { clock(m); return; }
  if (k === 'bag') { if (m.to === 'widget') given(m); return; }
  if (k === 'peek') { const x = gifts.find(x => x.id === m.id); if (x) { x.src = m.src; if (body.classList.contains('offer')) $('held').children[gifts.indexOf(x)]?.replaceWith(card(x)); } return; }
  if (k === 'hello') { if (!!m.helm !== steer) steered(!!m.helm); work(m.busy); mood = m.state; if (m.away !== away) m.away ? 0 : trip(false); if (!m.ask) ask(null); else { mine = true; ask(m.ask); } rest(); }
  else if (k === 'heard') { mine = m.desk === 'widget'; roamed = false; work(true); if (mine) dots(); else if (!asking) quiet(); }
  else if (k === 'state') { mood = m.s; if (m.s === 'idle' && !asking) { work(false); } if (mine && busy && m.label && !away) dots(m.label); if (!away && !held && !hold?.moved) face.set(m.s === 'idle' ? (s.nap ? 'sleeping' : 'idle') : m.s); }
  else if (k === 'hint' && near) speak(m.text, {dim: true});
  else if (k === 'turn' && m.role === 'note' && near) { speak(m.text); hush(reading(m.text)); work(false); }
  else if (k === 'say') {
    if (m.shown || m.aside || m.hold) return;
    work(false); if (!near) { quiet(); return; }
    const said = () => { speak(m.text, {more: m.detail}); face.set(m.emotion || 'happy'); mood = 'idle'; hush(reading(m.text, m.detail || '')); setTimeout(() => { if (!busy) rest(); }, 3200); };
    away ? setTimeout(said, 700) : said();
  }
  else if (k === 'open') { mood = 'idle'; if (!busy) setTimeout(rest, 1500); }
  else if (k === 'confirm') { if (m.both) stir(true); if (near || m.both) ask(m); }
  else if (k === 'confirmed') { ask(null); if (m.end) quiet(); part(); }
  else if (k === 'quiet') { work(false); mood = 'idle'; ask(null); if (mine) quiet(); rest(); }
  else if (k === 'trip') { clearTimeout(setting); if (!m.on) trip(false, m.gone); else if (m.out) setting = setTimeout(() => trip(true), Math.max(0, m.after * 1000 - 160)); }
  else if (k === 'veil') veiled(m.on);
}
function told(m) {
  if (m.talk) { heard(m.talk); return; }
  const before = s; s = {...s, ...m};
  if ('lang' in m) { tell({lang: m.lang}); ko = m.lang === 'ko'; document.documentElement.lang = m.lang; words(); }
  body.dataset.eyes = s.eyes || 'blue'; face.style({eyes: s.eyes, hands: true, motion: 'normal', hat: s.hat, stickers: s.stickers}); sit();
  if (before.step !== s.step || 'ready' in m) hi();
  if (s.step === 'bye') { face.set('shutdown'); quiet(); return; }
  if (!busy && ('nap' in m || 'ready' in m || 'step' in m)) rest();
}
function words() { $('say').placeholder = t('ph'); $('say').setAttribute('aria-label', t('ph')); $('vox').setAttribute('aria-label', t('open')); $('halt').setAttribute('aria-label', t('halt')); $('steer').querySelector('span').textContent = t('steered'); $('steer').querySelector('button').textContent = t('cut'); $('yesno').children[0].textContent = t('no'); $('yesno').children[1].textContent = t('yes'); fill(); }
function sit() { face.sit({left: 0, top: 6, width: $('vox').offsetWidth, height: $('vox').offsetHeight - 6}); }

// 창이 화면 어디에 있는지 widget.py가 알려 준다. 복스가 이 자리에서 커서로 뛰어나간다
window.placed = (x, y, w, h, vx, vy, flip) => { at = {x: vx, y: vy, flip}; body.style.setProperty('--x', vx + 'px'); body.style.setProperty('--y', vy + 'px'); body.classList.toggle('flip', flip); spot = [(x + vx + 108) / w, (y + vy + 96) / h].map(n => Math.max(0, Math.min(1, n))); mark(); hi(); };

words(); sit(); mark(); face.rate = 30;
setTimeout(async () => { body.classList.add('here'); face.set('wake'); setTimeout(rest, 1000); if (!new URLSearchParams(location.search).has('hello')) return; await wait(700); speak(t('hello')); hush(7000); await wait(7600); if (busy || asking || open || held || steer || body.classList.contains('talking')) return; speak(t('tricks')); hush(7000); await wait(7600); if (busy || asking || open || held || steer || living !== 'out' || body.classList.contains('talking')) return; speak(t('house')); hush(8500); }, 350);
const feed = new EventSource('talks'); feed.onmessage = e => told(JSON.parse(e.data)); feed.onerror = () => { work(false); ask(null); };
})();
