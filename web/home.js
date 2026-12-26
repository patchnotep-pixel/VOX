'use strict';
/* 바탕화면에 놓인 복스의 작은 집. 문을 누르면 노크하고, 창문을 누르면 안이 보이고, 끌면 옮겨진다. 창의 자리와 복스가 어디 있는지는 widget.py가 알려 준다. */
(() => {
const $ = id => document.getElementById(id), body = document.body, wait = ms => new Promise(r => setTimeout(r, ms)), {sin, min, max, PI} = Math;
const W = {knock: ['Knock on the door', '똑똑 두드리기'], peek: ['Look inside', '안을 들여다보기'], tap: ['Knock knock!', '똑똑!'], who: [['Who is it~?', 'Coming!'], ['누구세요~?', '나갈게!']], away: ['Nobody\'s home right now!', '지금 집에 아무도 없어!'], call: ['Vox, come home!', '복스야, 집에 와!'], called: ['Call Vox home', '복스 집으로 부르기']};
const SHEET = [400, 380], SIZE = [200, 190], DOOR = [90, 111, 40, 60], STEP = [110, 166], PANE = [46.5, 104, 32, 32.5], TOP = [141, 4];      // 그림 한 칸, 화면에서의 크기, 문과 문턱과 창과 굴뚝의 자리
let ko = document.documentElement.lang === 'ko', eyes = body.dataset.eyes || 'blue', home = house.read(null), at = 'out', off = [60, 142];
let lit = 0, bright = 0, gate = 0, open = 0, shake = 0, peep = 0, peeping = 0, night = false, looks = {}, going = 0, last = 0, ready = false;      // ready: 그림이 다 떴는지. 그전에 그리면 빈 집이 남는다
const t = k => W[k][ko ? 1 : 0], tell = m => (window.chrome?.webview ?? window.webkit?.messageHandlers?.vox)?.postMessage(JSON.stringify(m)), soft = p => p * p * (3 - 2 * p), clip = v => max(0, min(1, v));
const canvas = $('house'), g = canvas.getContext('2d'), sheet = new Image(); sheet.src = 'home.webp';
const winter = () => [11, 0, 1].includes(new Date().getMonth()) ? 1 : 0;

// ------------------------------------------------ 집 그림. 지붕은 하얗게 찍어 두고 여기서 색을 입힌다
function look(on) {
  const key = [winter(), night, on, eyes, home.roof].join(); if (looks[key]) return looks[key];
  const [w, h] = SHEET, make = () => Object.assign(document.createElement('canvas'), {width: w, height: h}), c = make(), q = c.getContext('2d'), roof = make(), r = roof.getContext('2d');
  r.drawImage(sheet, winter() * w, 2 * h, w, h, 0, 0, w, h); r.globalCompositeOperation = 'source-in'; r.fillStyle = house.light(house.roof(home, eyes), .08); r.fillRect(0, 0, w, h);
  q.drawImage(sheet, ((night ? 2 : 0) + (on ? 1 : 0)) * w, winter() * h, w, h, 0, 0, w, h); q.globalCompositeOperation = 'multiply'; q.drawImage(roof, 0, 0); return looks[key] = c;
}
function draw(ms) {
  going = 0; if (!ready) return; const dt = min(.05, (ms - last) / 1000 || .016); last = ms; const px = devicePixelRatio || 1, W0 = Math.round(SIZE[0] * px), H0 = Math.round(SIZE[1] * px);
  if (canvas.width !== W0 || canvas.height !== H0) { canvas.width = W0; canvas.height = H0; }
  const to = (v, a, rate) => Math.abs(a - v) < .01 ? a : v + (a - v) * (1 - Math.exp(-dt * rate)); bright = to(bright, lit, 12); open += max(-dt * 6.5, min(dt * 6.5, gate - open)); peep += max(-dt * 6, min(dt * 5, peeping - peep)); shake = max(0, shake - dt);
  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W0, H0); g.imageSmoothingQuality = 'high'; g.setTransform(px, 0, 0, px, 0, 0);
  if (bright < 1) g.drawImage(look(0), 0, 0, ...SIZE); if (bright > 0) { g.globalAlpha = bright; g.drawImage(look(1), 0, 0, ...SIZE); g.globalAlpha = 1; }
  const n = Math.ceil(clip(open) * 4), [x, y, w, h] = DOOR; if (n) g.drawImage(sheet, 2 * SHEET[0] + (night ? 4 : 0) * w * 2 + (n - 1) * w * 2, 2 * SHEET[1] + winter() * h * 2, w * 2, h * 2, x, y, w, h);
  else if (shake > 0) { const k = sin(shake * 90) * 1.1 * min(1, shake * 5); g.drawImage(look(bright > .5 ? 1 : 0), (x + 4) * 2, (y + 4) * 2, (w - 7) * 2, (h - 8) * 2, x + 4 + k, y + 4, w - 7, h - 8); }
  if (flick >= 0 && bright > .5) { const [a, b, c, d] = PANE; g.save(); g.globalCompositeOperation = 'source-atop'; g.globalAlpha = .34 + flick * .34; g.fillStyle = flick > .72 ? '#8fe3ff' : flick > .4 ? '#4c8dff' : '#7a5cff'; g.fillRect(a, b, c, d); g.restore(); }      // 컴퓨터 화면 빛
  if (peep > 0) {                        // 누가 왔나 창문으로 내다보는 두 눈
    const [a, b, c, d] = PANE, dye = house.DYES[eyes] || house.DYES.blue, up = soft(clip(peep)), blink = sin(ms / 1000 * 5.2) > .96 ? .2 : 1; g.save(); g.beginPath(); g.rect(a, b, c, d - 4); g.clip();
    for (const q of [-1, 1]) { const ex = a + c / 2 + q * 7.6 + 1.5, ey = b + d - 13 + (1 - up) * 18, eh = 12.5 * blink, paint = g.createLinearGradient(0, ey - 6, 0, ey + 6); dye.forEach((v, i) => paint.addColorStop(i / 2, v)); g.fillStyle = paint; g.beginPath(); g.roundRect(ex - 3.2, ey - eh / 2, 6.4, eh, min(3.2, eh / 2)); g.fill(); } g.restore();
  }
  if (bright !== lit || open !== gate || peep !== peeping || shake > 0 || peep > 0) stir();
}
const stir = () => { if (!going) going = requestAnimationFrame(draw); };

// ------------------------------------------------ 자고 있으면 굴뚝에서 쿨쿨이 나온다. 천천히 움직이니 1초에 아홉 번만 그린다
let flick = -1, dozing = 0, dozed = 0; const zz = [...$('zzz').children];
function doze(on) {
  clearInterval(dozing); dozing = 0; if (!on) { zz.forEach(z => { z.style.opacity = 0; }); return; } dozed = performance.now();
  dozing = setInterval(() => { const s = (performance.now() - dozed) / 1000; zz.forEach((z, i) => { const u = s - 1.2 - i * 1.5, p = u % 4.5 / 4.5; if (u < 0) return; z.style.opacity = (soft(clip(p / .15)) * (1 - soft(clip((p - .62) / .38)))).toFixed(2); z.style.transform = `translate(${(TOP[0] - 8 + p * 26 + sin(p * 8 + i) * 6).toFixed(1)}px,${(TOP[1] - 26 - p * 62).toFixed(1)}px) scale(${(.45 + p * .6).toFixed(2)})`; }); }, 110);
}

// ------------------------------------------------ 말과 이름표
let hushing = 0; function speak(text, ms = 1500) { $('say').textContent = text; $('say').classList.add('on'); body.classList.add('talk'); clearTimeout(hushing); hushing = setTimeout(() => { $('say').classList.remove('on'); body.classList.remove('talk'); }, ms); }
function tip(k) { if (k === 'knock' && at === 'out') k = 'called'; $('tip').classList.toggle('on', !!k); if (k) $('tip').textContent = t(k); }
for (const [id, k] of [['door', 'knock'], ['pane', 'peek']]) { $(id).addEventListener('mouseenter', () => tip(k)); $(id).addEventListener('mouseleave', () => tip('')); }

// ------------------------------------------------ 누르기와 끌기. 끄는 동안에는 widget.py가 띄운 다른 창에서 이 페이지(?cart)가 들어 올린 집을 그린다
let down = null, moved = 0; $('place').addEventListener('mousedown', e => { if (!e.button) down = [e.clientX, e.clientY]; }); $('place').addEventListener('mouseenter', () => tell({cart: true})); addEventListener('mouseup', () => { down = null; });
addEventListener('mousemove', e => { if (down && e.buttons & 1 && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) { const from = down; down = null; moved = performance.now(); tip(''); tell({carry: from}); } }, {passive: true});
const fair = () => performance.now() - moved > 400;
let knocked = 0; $('door').onclick = () => { $('door').blur(); if (!fair() || performance.now() - knocked < 700) return; knocked = performance.now(); tip(''); body.classList.remove('tap'); void body.offsetWidth; body.classList.add('tap'); $('tap').textContent = t('tap'); shake = .5; stir(); tell({knock: true}); };
$('pane').onclick = () => { $('pane').blur(); if (fair()) { tip(''); tell({peek: true}); } };

// ------------------------------------------------ 들어 올린 집. 흔들흔들 끌려간다
const CART = location.search === '?cart'; let cart = null;
window.cart = on => { if (on && (cart || !ready)) return; if (!on) { cart = null; body.classList.remove('lift'); return; } cart = {x: 0, y: 0, a: 0, v: 0, up: 0, n: 0, last: performance.now()}; body.classList.remove('front', 'soft'); requestAnimationFrame(swing); };
window.front = on => { if (!ready || cart) return; $('place').style.transform = ''; body.classList.add('soft'); body.classList.toggle('front', on); };      // 복스가 드나들 때, 다른 창에 가린 집 대신 맨 앞에 잠깐 나온다
window.sway = (x, y) => { if (!cart) return; if (cart.n) cart.v -= max(-60, min(60, x - cart.x)) * .055; cart.x = x; cart.y = y; };
function swing(ms) {                     // 손잡이는 지붕 꼭대기. 끄는 쪽 반대로 기울었다가 제자리로 돌아온다
  if (!cart) return; const dt = min(.05, (ms - cart.last) / 1000); cart.last = ms; cart.v += (-cart.a * 130 - cart.v * 9) * dt; cart.a = max(-16, min(16, cart.a + cart.v * dt * 10)); cart.up += (1 - cart.up) * (1 - Math.exp(-dt * 16));
  $('place').style.transform = `translateY(${(-9 * cart.up).toFixed(1)}px) rotate(${cart.a.toFixed(2)}deg) scale(${(1 + .05 * cart.up).toFixed(3)})`; if (++cart.n === 2) { body.classList.add('lift'); tell({loaded: true}); } requestAnimationFrame(swing);
}
window.carried = on => body.classList.toggle('gone', on);

// ------------------------------------------------ widget.py가 부르는 것
const light = on => { lit = on ? 1 : 0; stir(); };
window.where = now => { at = now; if (at === 'home') { light(true); doze(!CART && !house.fun(home)); } else { doze(false); if (!gate) setTimeout(() => { if (at === 'out' && !gate) light(false); }, 2600); } };
window.gate = on => { gate = on ? 1 : 0; if (on) light(true); else if (at === 'out') setTimeout(() => { if (at === 'out' && !gate) light(false); }, 420); stir(); };
window.play = async what => {
  if (what === 'away') speak(t('away'), 1700);
  if (what === 'call') speak(t('call'), 1700);
  if (what === 'who') { const [a, b] = t('who'); doze(false); await wait(330); peeping = 1; stir(); speak(a, 900); await wait(560); speak(b, 1200); await wait(260); peeping = 0; stir(); }
};
window.put = (x, y, flip) => { off = [x, y]; body.style.setProperty('--x', x + 'px'); body.style.setProperty('--y', y + 'px'); body.classList.toggle('flip', flip); shape(); };
function shape() {                       // 집이 보이는 자리만 눌리게, 그림에서 줄마다 끝과 끝을 찾는다
  if (!ready || CART) return; const [w, h] = SHEET, d = look(1).getContext('2d').getImageData(0, 0, w, h).data, list = [], band = 24;
  for (let y = 0; y < h; y += band) { let a = w, b = -1; for (let q = y; q < min(h, y + band); q += 4) for (let x = 0; x < w; x += 3) if (d[(q * w + x) * 4 + 3] > 90) { a = min(a, x); b = max(b, x); } if (b > a) list.push([off[0] + a / 2, off[1] + y / 2, (b - a) / 2 + 2, band / 2]); }
  tell({shape: list.map(v => v.map(Math.round)), step: [off[0] + STEP[0], off[1] + STEP[1]]});
}
function clock() { const now = house.sun(house.hour()).day < .5; if (now !== night) { night = now; stir(); } }
function told(m) {
  if (m.talk) return; if (m.eyes) { eyes = m.eyes; body.dataset.eyes = eyes; } if ('lang' in m) { ko = m.lang === 'ko'; document.documentElement.lang = m.lang; $('door').setAttribute('aria-label', t('knock')); $('pane').setAttribute('aria-label', t('peek')); } if ('home' in m) home = house.read(m.home); if (m.eyes || 'home' in m) { looks = {}; stir(); }
}
clock(); setInterval(clock, 60000); setInterval(() => { if (at === 'home' && !CART) { const f = house.fun(home); if (f === !!dozing) doze(!f); if (f) { flick = Math.random(); stir(); } else if (flick >= 0) { flick = -1; stir(); } } else if (flick >= 0) { flick = -1; stir(); } }, 420); sheet.decode().then(() => { ready = true; stir(); shape(); if (CART) { body.classList.add('cart'); tell({aboard: true}); } else setTimeout(() => body.classList.add('here'), 80); });
const feed = new EventSource('talks'); feed.onmessage = e => told(JSON.parse(e.data));
})();
