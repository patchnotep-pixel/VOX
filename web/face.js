'use strict';
/* 복스의 얼굴. 눈은 둥근 캡슐, 손은 원본 이미지. 모든 값은 용수철처럼 따라가서 표정이 뚝뚝 끊기지 않는다. */
const face = (() => {
  const canvas = document.getElementById('face'), g = canvas.getContext('2d');
  const hands = new Image(); hands.src = 'hands.webp';
  const cover = new Image(); cover.src = 'cover.webp';        // 손등이 앞을 보는 손을 3D로 찍은 것. 손가락을 오므린 장면부터 벌린 장면까지 17장이 가로로 이어져 있다.
  const {sin, cos, abs, max, min, PI, random} = Math;

  // w 너비, h 높이, bend 웃는 휘어짐(+)·처짐(-), tilt 기울기(+ 화남, - 슬픔), y 눈별 높이, 왼쪽과 오른쪽
  // x·Y 시선, light 밝기, 손: hy 높이(+위), hx 벌어짐, hr 회전, dl·dr 왼손·오른손만 따로 드는 높이
  const base = {wl: 100, hl: 200, wr: 100, hr: 200, bend: 0, tl: 0, tr: 0, yl: 0, yr: 0, x: 0, Y: 0, light: 1, hy: 0, hx: 0, hr2: 0, dl: 0, dr: 0,
    up: 0, sl: 0, sr: 0};                 // 눈 가리는 손이 올라온 정도, 왼손·오른손 손가락 벌리기
  const eyes = (w, h, more) => ({wl: w, wr: w, hl: h, hr: h, ...more});
  const tilt = t => ({tl: t, tr: t});
  const states = {
    idle: {}, blink: eyes(108, 16),
    wake: eyes(114, 226, {Y: -24, hy: 34, hx: 8}),
    listening: eyes(106, 214, {Y: -8, hy: 10, tl: .03, tr: .03}),
    thinking: {wl: 94, hl: 150, wr: 100, hr: 176, x: 34, Y: -34, yl: 8, yr: -8, dr: 62, hr2: -.1},
    speaking: eyes(104, 192, {Y: -4, hy: 14}),
    working: eyes(104, 142, {Y: 34, ...tilt(.1), hy: 12, hx: -34}),
    building: eyes(104, 156, {Y: 22, x: 26, ...tilt(.13), hy: 16, hx: -8}),        // 앱을 만드는 중: 망치질
    testing: eyes(106, 178, {Y: 36, hy: 26, hx: -26}),                             // 만든 앱을 눌러 보는 중
    proud: eyes(124, 44, {bend: 48, Y: -20, hy: 34, hx: 34}),                      // 짠! 다 만든 앱을 보여 준다
    looking: eyes(102, 186, {Y: -6}),
    sleeping: eyes(112, 15, {bend: -13, Y: 46, light: .5, hy: -26}),
    happy: eyes(120, 40, {bend: 42, Y: -6, hy: 26, hx: 6}),
    sad: eyes(100, 118, {...tilt(-.36), Y: 34, light: .78, hy: -16, hx: -20}),
    angry: eyes(122, 86, {...tilt(.42), Y: 14, hy: 6, hx: 10}),
    surprised: eyes(126, 238, {Y: -18, hy: 44, hx: 22}),
    confused: {wl: 90, hl: 108, wr: 114, hr: 208, tl: -.16, tr: -.16, yl: 16, yr: -14, x: -14, dl: 40, hr2: .08},
    skeptical: {wl: 114, hl: 50, wr: 102, hr: 146, tl: .08, tr: .14, yl: 12, yr: -20, x: 22, light: .95},
    bored: eyes(110, 58, {x: -30, Y: 24, light: .8, hy: -8}),
    tired: eyes(104, 78, {...tilt(-.1), Y: 38, bend: -6, light: .66, hy: -20}),
    curious: {wl: 106, hl: 216, wr: 94, hr: 170, tl: -.05, tr: -.05, yl: -18, yr: 12, x: 26, Y: -14, dl: 26},
    laughing: eyes(126, 42, {bend: 54, Y: -14, hy: 22, hx: -26}),
    booting: eyes(78, 110, {Y: 10, light: .85, hy: -40}),
    connecting: eyes(80, 80, {light: .9}),
    disconnected: eyes(102, 22, {...tilt(-.18), Y: 26, yl: 6, yr: 6, light: .45, hy: -30}),
    success: {wl: 118, hl: 38, wr: 108, hr: 184, bend: 14, Y: -10, dr: 66, hy: 6},
    error: eyes(106, 62, {...tilt(-.26), Y: 14, light: .82, hy: -10, hx: 14}),
    confirmation: {wl: 102, hl: 204, wr: 100, hr: 168, tl: -.04, tr: -.04, yl: -14, yr: 10, hy: 20, hx: 26},
    muted: eyes(100, 168, {Y: 8, light: .86, hy: -6}),
    catching: eyes(122, 226, {Y: 4, hy: 96, hx: 16}),                            // 파일을 받으려고 두 손을 내밀었다
    petted: eyes(124, 40, {bend: 46, Y: 2, hy: 44, hx: -44}),                      // 쓰담쓰담
    hanging: eyes(100, 226, {Y: -4}),                                              // 손 하나를 잡혀 대롱대롱
    walking: eyes(104, 196, {Y: -8}),                                              // 집에 오가며 통통 뛰어간다
    ringing: eyes(112, 214, {Y: 10, hy: 70, hx: 30}),                              // 알람이 울린다. 자명종이 되어 흔들린다
    groove: eyes(110, 164, {Y: 6, bend: 6}),                                        // 노래에 맞춰 손가락을 튕긴다
    dizzy: eyes(108, 112, {Y: 4, hy: 30, hx: 18}),                                 // 너무 흔들려서 어질어질
    peeking: eyes(108, 152, {Y: -9, up: 1}),      // 비밀번호를 칠 때: 눈을 가리고 손가락 사이로 훔쳐본다
    shutdown: eyes(120, 2, {Y: 16, light: 0, hy: -120}),
  };
  const QUICK = {blink: 1, wake: 1, surprised: 1, laughing: 1, catching: 1, petted: 1, hanging: 1};
  const LIDS_SHUT = new Set(['sleeping', 'shutdown', 'happy', 'proud', 'laughing', 'petted', 'dizzy', 'connecting', 'booting', 'disconnected', 'blink']);
  const WANDER = {idle: 1, muted: 1, listening: .35, speaking: .5, confirmation: .3, bored: .8, tired: .4, curious: .7, booting: 0, peeking: .55};

  // 설정에서 고를 수 있는 눈 색. 처음 색은 원래 캐릭터 그대로.
  const DYES = {blue: ['#00c7ff', '#0081ff', '#003bff'], mint: ['#5dffd6', '#00d9a3', '#008f78'], violet: ['#cdb0ff', '#8f5bff', '#4d1cf0'], pink: ['#ffaed8', '#ff5aa8', '#d61a74'], amber: ['#ffe07a', '#ffae1a', '#f56a00'], white: ['#ffffff', '#dbe6f6', '#8ea6c6'], ruby: ['#ff9aa8', '#ff2d55', '#b0002a'], lime: ['#e6ff8a', '#9be01c', '#4f9a00'], sunset: ['#ffc38a', '#ff7a3d', '#d6301a'], gold: ['#fff1a8', '#ffcc33', '#c98a00'], ice: ['#e8fdff', '#9fe9ff', '#4bb5e6'], galaxy: ['#ffb8f2', '#a35cff', '#3b1fbf']};
  // 손 그림은 검정과 파랑뿐이라서, 파란 만큼만 눈 색으로 바꾸면 손도 눈과 같은 색이 된다. 색을 고를 때 한 번만 칠해 둔다.
  const rgb = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
  let inkHands = null, inkCover = null, snaps = null, inkSnap = null;
  function ink(image, colors) {
    if (!image.naturalWidth || colors === DYES.blue) return image;
    const c = document.createElement('canvas'), q = c.getContext('2d', {willReadFrequently: true}), [hi, mid, lo] = colors.map(rgb);
    c.width = image.naturalWidth; c.height = image.naturalHeight; q.drawImage(image, 0, 0);
    const all = q.getImageData(0, 0, c.width, c.height), d = all.data;
    for (let i = 0; i < d.length; i += 4) {
      if (!d[i + 3]) continue;
      const r = d[i], grey = Math.min(r, d[i + 1], d[i + 2]), blue = d[i + 2] - grey; if (blue < 3) continue;
      const pale = Math.min(1, max(0, (d[i + 1] - grey) / blue - .25) * 1.7), strong = blue / 255;       // 밝은 파랑이던 곳은 밝은 색으로
      for (let k = 0; k < 3; k++) { const deep = lo[k] + (mid[k] - lo[k]) * min(1, .45 + strong * .8); d[i + k] = min(255, grey + (deep + (hi[k] - deep) * pale) * strong); }
    }
    q.putImageData(all, 0, 0); return c;
  }
  let paw = null;                                       // 손 색(7.0.0 스토어). 없으면 눈 색을 따라간다
  function dip() { inkHands = ink(hands, paw || dye); inkCover = ink(cover, dye); inkSnap = snaps && ink(snaps, paw || dye); }

  // 혼자 있을 때 보여 주는 재주. [걸리는 시간, 그리는 법]. p는 0에서 1, f는 이번 장면에만 얹는 움직임, to는 용수철이 따라갈 표정.
  // f: round 공처럼 동그래진 정도, l·r 눈마다 {x, y 옮기기, w, h 곱하기, bend}, roll 고개 기울기, hl·hr 손 들기
  const soft = p => p * p * (3 - 2 * p), clip = (v, a = 0, b = 1) => max(a, min(b, v)), hump = (p, edge) => soft(clip(min(p, 1 - p) / edge));
  const along = (p, ...keys) => { let i = 0; while (i < keys.length - 2 && p > keys[i + 1][0]) i++; const [a, u] = keys[i], [b, v] = keys[i + 1]; return u + (v - u) * soft(clip((p - a) / (b - a))); };
  function orbit(f, turn, w) {                    // 두 눈이 공이 되어 서로의 둘레를 돈다
    const c = cos(turn), s = sin(turn); f.round = max(f.round, w);
    f.l.x += (140 - 140 * c) * w; f.l.y -= 118 * s * w; f.r.x -= (140 - 140 * c) * w; f.r.y += 118 * s * w; f.hl += s * 34 * w; f.hr -= s * 34 * w;
  }
  const TRICKS = {
    swirl: [1500, (p, f) => orbit(f, soft(p) * PI * 2, hump(p, .2))],
    juggle: [3700, (p, f) => {
      const w = hump(p, .11), q = clip((p - .12) / .76) * 6, n = min(5, Math.floor(q)), s = q - n, side = n % 2 ? 1 : -1, x = side * (1 - 2 * s) * 158, arc = 4 * s * (1 - s);
      f.round = w; f.l.x = (x + 140) * w; f.r.x = (-x - 140) * w; f.l.y = (62 - arc * (n % 2 ? 62 : 206)) * w; f.r.y = (62 - arc * (n % 2 ? 206 : 62)) * w;
      const toss = (1 - Math.exp(-((min(s, 1 - s) / .16) ** 2))) * 34; f.hl = (26 + toss) * w; f.hr = (26 + toss) * w; f.in = 26 * w;
    }],
    stretch: [2300, (p, f, to, t) => {
      const h = along(p, [0, 1], [.2, .1], [.3, .1], [.48, 1.26], [.74, 1.3], [.84, .82], [1, 1]), w = along(p, [0, 1], [.2, 1.16], [.3, 1.16], [.48, .84], [.74, .82], [.84, 1.1], [1, 1]), up = hump(clip((p - .24) / .6), .3);
      f.l.h = f.r.h = h; f.l.w = f.r.w = w; f.hl = f.hr = up * 112 - hump(clip(p / .34), .4) * 18; f.in = up * -76; f.l.y = f.r.y = up * -22 + sin(t * 46) * 2.4 * up;
    }],
    wink: [1000, (p, f) => { const w = hump(p, .3); f.r.h = 1 - w * .84; f.r.bend = 30 * w; f.r.w = 1 + w * .12; f.roll = w * .1; f.hr = 58 * w; f.l.h = 1 + w * .06; }],
    hop: [1700, (p, f) => {
      const [a, b, high] = p < .4 ? [0, .4, 96] : p < .72 ? [.4, .72, 58] : [.72, 1, 30], s = (p - a) / (b - a), land = Math.exp(-((min(s, 1 - s) / .13) ** 2)) * (high / 96) * hump(p, .05);
      f.l.y = f.r.y = -4 * s * (1 - s) * high + land * 34; f.l.h = f.r.h = 1 - land * .34; f.l.w = f.r.w = 1 + land * .24; f.hl = f.hr = 4 * s * (1 - s) * high * .35;
    }],
    peekaboo: [2700, (p, f, to) => { if (p < .74) to.up = 1; const o = p > .42 ? 1 : 0; to.sl = to.sr = o; if (o && p < .7) { to.hl = to.hr = 226; to.wl = to.wr = 118; } }],
    land: [900, (p, f) => {               // 놓은 자리에 떨어져서 통 튄다. 혼자서는 하지 않는다
      const a = clip(p / .3), b = clip((p - .3) / .4), y = p < .3 ? (a * a - 1) * 70 : p < .7 ? -4 * b * (1 - b) * 54 : 0, hit = Math.exp(-(((p - .3) / .07) ** 2)) + .45 * Math.exp(-(((p - .7) / .07) ** 2));
      f.l.y = f.r.y = y + hit * 26; f.l.h = f.r.h = 1 - hit * .36; f.l.w = f.r.w = 1 + hit * .26; f.hl = f.hr = -y * .9 + (p < .3 ? (1 - a) * 90 : 0); f.roll = (1 - soft(clip(p / .4))) * -.2;
    }],
    wave: [1700, (p, f) => { const w = hump(p, .16), a = sin(p * PI * 9); f.hr = 196 * w; f.wag = (.30 + a * .34) * w; f.roll = .07 * w + a * .02 * w; f.hl = 10 * w; }],      // 손을 흔든다. 혼자서는 하지 않는다
    hum: [3600, (p, f) => { const w = hump(p, .14), a = p * PI * 6; f.roll = sin(a) * .085 * w; f.l.x = f.r.x = sin(a) * 42 * w; f.l.y = f.r.y = -abs(sin(a)) * 20 * w; f.hl = max(0, -sin(a)) * 58 * w; f.hr = max(0, sin(a)) * 58 * w; f.l.h = f.r.h = 1 - w * .12 + abs(cos(a)) * .06 * w; }],
  };
  let trick = null, trickAt = 0, lastTrick = '', resting = 0, rings = [], ringAt = 0;
  const ASKED = ['land', 'wave'];                       // 시킬 때만 하는 것
  const perform = name => { if (TRICKS[name]) { trick = lastTrick = name; trickAt = now; hurry(); } };
  // 숨만 쉴 때는 1초에 스무 번만 그린다. 그 정도로 느린 움직임은 눈으로 봐도 똑같고, 폰 배터리와 PC가 훨씬 덜 바쁘다
  let napping = 0, lively = 0, few = 0;          // few: 아무도 건드리지 않을 때 1초에 그리는 횟수. 0이면 화면이 따라 주는 만큼
  const hurry = (ms = 400) => { lively = max(lively, performance.now() + ms); if (napping) { clearTimeout(napping); napping = 0; requestAnimationFrame(frame); } };
  function moving() {
    if (!['idle', 'muted', 'sleeping'].includes(state) || now - since < 1500 || trick || posing || carrying || lifted > .01 || armed > .01 || bits.length || rings.length || voice > .01 || level > .01) return true;
    if (now >= blinkAt && !LIDS_SHUT.has(state) || abs(handed - (showHands ? 1 : 0)) > .01 || ['x', 'y'].some(k => abs(want[k] - seat[k]) > .4) || abs(want.s - seat.s) > .002) return true;
    for (const k in speed) if (abs(speed[k]) > (['tl', 'tr', 'hr2', 'up', 'sl', 'sr', 'light'].includes(k) ? .12 : 16)) return true;
    return false;
  }
  const later = ms => { napping = setTimeout(() => { napping = 0; requestAnimationFrame(frame); }, ms); };
  let paused = false, waiting = false;           // 아무도 볼 수 없을 때(집에 가 있을 때)는 아예 그리지 않는다
  function next() {
    waiting = true;
    if (now < lively) { requestAnimationFrame(frame); return; }
    if (moving()) {
      const gap = 1000 / few - 9; if (!few || tune && state === 'groove') requestAnimationFrame(frame); else later(gap); return;      // 손가락을 튕길 때는 화면이 따라 주는 만큼 다 그린다. 빠르고 짧은 움직임이라 띄엄띄엄 그리면 걸려 보인다
    }
    // 작게 보일수록 한 번에 움직이는 거리도 짧아서, 더 드물게 그려도 똑같아 보인다
    const gap = min(120, (state === 'sleeping' ? 84 : 42) / clip(seat.s * 1.6, .35, 1)); later(state === 'sleeping' ? gap : max(0, min(gap, blinkAt - now)));
  }
  const ring = (power = 1, late = 0) => { rings = [...rings.slice(-5), {at: now + late, power}]; };

  let state = 'booting', since = 0, last = 0, now = 0;
  let level = 0, voice = 0;                       // 소리 크기, 부드럽게 만든 값
  let blinkAt = 1800, blinkLen = 170, again = false;
  let gx = 0, gy = 0, lookAt = 0, hold = 0;      // 시선 목표
  const pose = {...base, ...states.booting, wl: 86, wr: 86, hl: 86, hr: 86, light: 0, hy: -90}, speed = {};
  for (const k in pose) speed[k] = 0;
  const seat = {x: 0, y: 0, s: 0}, want = {x: 0, y: 0, s: 1}; let placed = false;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let carrying = '', lifted = 0, held = '';      // 손에 든 것과, 들어 올린 정도, 마지막에 든 것
  let bits = [], beats = 0, armed = 0;            // 튀는 불꽃과 반짝이, 이번 동작에서 친 횟수, 망치를 꺼낸 정도
  let grip = null, rub = 0, rubTo = 0, press = 0, hearts = 0, palms = [[-186, 246], [186, 246]];      // 잡힌 손, 쓰다듬는 쪽과 세기, 다음 하트, 두 손이 있는 자리
  let chime = null, hop = -1;                    // 알람 {off PC 시계와의 차이(ms), soft 살짝 알리는 것인지, since}. 종소리는 PC 시계의 4초마다 되풀이된다: 두 번 따르릉, 그다음 2초는 노래
  let tune = null, raised = 0, last8 = -1;       // 듣고 있는 박자 {at 튕길 때(1970년부터의 ms), every 간격}, 튕기는 손이 올라온 정도, 마지막으로 음표를 날린 박자
  let posing = false;                             // 꾸미는 동안에는 재주를 부리지 않는다
  let pinched = -1e4, calm = still ? .3 : 1, handed = 1, showHands = true, dye = DYES[document.body.dataset.eyes] || DYES.blue;

  function set(name) {
    if (!states[name] || name === state || chime && name !== 'ringing') return;       // 울리는 동안에는 누가 뭐래도 자명종이다
    hurry();
    // 큰 표정 변화는 사람처럼 눈을 한 번 깜빡이면서 넘어간다
    if (!LIDS_SHUT.has(state) && !LIDS_SHUT.has(name) && !QUICK[name] && now > blinkAt - 1e4 && random() < .6) { blinkAt = now; blinkLen = 150; }
    state = name; since = now; canvas.dataset.state = name; beats = 0;
    if (name === 'proud' && !still) for (let i = 0; i < 26; i++) { const a = -PI / 2 + (random() - .5) * 2.5, v = 420 + random() * 620; bits.push({x: (random() - .5) * 220, y: 30, vx: cos(a) * v, vy: sin(a) * v, r: 9 + random() * 15, life: 1.1 + random() * .7, all: 1.8, star: i % 3 > 0, spin: random() * 6}); }
    if (trick) { trick = null; delete canvas.dataset.trick; }
    if (!still && (name === 'wake' || name === 'success')) { ring(1); ring(.7, 170); }
  }

  function capsule(x, y, w, h, bend, turn, light, line = 0) {
    if (light < .01) return;
    w = max(4, w); h = max(4, h);
    g.save(); g.translate(x, y); g.rotate(turn); g.beginPath();
    const r = min(w, h) / 2, put = (px, py, first) => {
      const q = py + bend * (2 * px * px / (w * w / 4) - 1) * .62;
      first ? g.moveTo(px, q) : g.lineTo(px, q);
    };
    for (let i = 0; i < 4; i++) {
      const cx = (i === 0 || i === 3 ? 1 : -1) * (w / 2 - r), cy = (i < 2 ? 1 : -1) * (h / 2 - r);
      for (let j = 0; j <= 16; j++) { const a = (i + j / 16) * PI / 2; put(cx + r * cos(a), cy + r * sin(a), !i && !j); }
      if (!(i % 2)) { const ex = cx + r * cos((i + 1) * PI / 2), ey = cy + r * sin((i + 1) * PI / 2); for (let j = 1; j < 20; j++) put(ex * (1 - j / 10), ey); }
    }
    g.closePath();
    const paint = g.createLinearGradient(0, -100, 0, 100);
    dye.forEach((c, i) => paint.addColorStop(i / 2, c));
    g.globalAlpha = min(1, light); if (line) { g.lineWidth = line; g.strokeStyle = paint; g.stroke(); } else { g.fillStyle = paint; g.fill(); } g.restore();
  }

  function hand(side, x, y, turn, squash, light) {
    if (!hands.naturalWidth || light < .01) return;
    g.save(); g.globalAlpha = min(1, light); g.translate(x, y); g.rotate(turn); g.scale(1 + squash * .5, 1 - squash);
    g.drawImage(inkHands || hands, side < 0 ? 330 : 914, 535, 450, 305, -137, -93, 274, 186); g.restore();
  }

  // ------------------------------------------------ 박자. 32박자마다 24번 튕기고 8번은 눈을 감고 고개만 끄덕인다
  let slid = 0, slidAt = 0;                      // 박자의 자리를 고치면 그 차이를 0.8초에 걸쳐 스르르 따라간다. 안 그러면 움직임이 툭 걸린다
  const beatAt = t => (Date.now() - t.at) / t.every + (t.n || 0), count = () => { const u = (now - slidAt) / 800, q = beatAt(tune) + (u < 1 ? slid * (1 - u * u * (3 - 2 * u)) : 0), n = Math.floor(q); return [n, q - n, q]; }, clicks = n => (n % 32 + 32) % 32 < 24;
  const nod = p => p > .76 ? soft((p - .76) / .24) : 1 - soft(clip(p / .6));      // 박자에 딱 맞춰 가장 낮아진다
  function snapper(side, x, y, turn, ms, half, light) {     // ms: 이 손이 튕긴 뒤로 지난 시간, half: 두 박자 가운데 어디쯤인지(0~1)
    if (!snaps?.naturalWidth || light < .01) return;
    const w = snaps.naturalWidth / 5, back = clip((half - .5) / .16), shot = ms < 16 ? 2 : ms < 36 ? 3 : back > 0 ? 4 - Math.round(back * 3) : 4, n = half > .88 ? 0 : shot, hit = Math.exp(-ms / 75), pull = soft(clip((half - .84) / .14));
    g.save(); g.globalAlpha = min(1, light); g.translate(x, y - hit * 20 + pull * 9); g.rotate(turn + side * (hit * .17 - pull * .07)); g.scale(side * (1 + hit * .05), 1 + hit * .05); g.drawImage(inkSnap || snaps, n * w, 0, w, w, -140, -140, 280, 280);
    if (ms < 190) { const q = ms / 190; g.strokeStyle = dye[0]; g.lineWidth = 11 * (1 - q) + 1; g.lineCap = 'round'; g.globalAlpha = min(1, light) * (1 - q * q); for (const a of [-1.95, -1.3, -.72, -.2]) { const r = 108 + 38 * q, e = r + 40 * (1 - q); g.beginPath(); g.moveTo(cos(a) * r, -14 + sin(a) * r); g.lineTo(cos(a) * e, -14 + sin(a) * e); g.stroke(); } }
    g.restore();
  }
  function melody(x, y, r, turn, light) { g.save(); g.globalAlpha = light; g.translate(x, y); g.rotate(turn); g.scale(r / 16, r / 16); g.fillStyle = g.strokeStyle = dye[0]; g.lineWidth = 3.6; g.lineCap = 'round'; g.beginPath(); g.ellipse(-4, 10, 7, 5.4, -.4, 0, 7); g.fill(); g.beginPath(); g.moveTo(2, 9); g.lineTo(2, -15); g.quadraticCurveTo(4, -7, 11, -5); g.stroke(); g.restore(); }

  // 손에 쥔 망치. 눈과 같은 색이라 얼굴의 한 부분처럼 보인다
  function hammer(x, y, turn, light) {
    if (light < .02) return;
    g.save(); g.translate(x, y); g.rotate(turn); g.scale(light, light); g.globalAlpha = min(1, light);
    const box = (a, b, w, h, r, fill) => { g.fillStyle = fill; g.beginPath(); g.roundRect ? g.roundRect(a, b, w, h, r) : g.rect(a, b, w, h); g.fill(); };
    const wood = g.createLinearGradient(-11, 0, 11, 0); wood.addColorStop(0, '#f2c48a'); wood.addColorStop(1, '#b97b3d'); box(-10, -150, 20, 160, 9, wood);
    const iron = g.createLinearGradient(0, -196, 0, -132); dye.forEach((c, i) => iron.addColorStop(i / 2, c)); box(-62, -196, 124, 62, 18, iron); box(-50, -188, 100, 12, 6, 'rgba(255,255,255,.35)'); g.restore();
  }
  // 받은 파일. 사진은 하얀 테두리가 있는 사진으로, 나머지는 귀퉁이가 접힌 종이로
  function sheet(x, y, size, turn, light) {
    const k = size / 158, line = (a, b, w) => { g.beginPath(); g.moveTo(a, b); g.lineTo(a + w, b); g.stroke(); };
    g.save(); g.globalAlpha = light; g.translate(x, y); g.rotate(turn); g.scale(k, k); g.lineJoin = g.lineCap = 'round';
    if (held === 'photo') {
      g.fillStyle = '#f6f8fc'; g.beginPath(); g.roundRect ? g.roundRect(-66, -62, 132, 124, 12) : g.rect(-66, -62, 132, 124); g.fill(); g.save(); g.beginPath(); g.rect(-54, -50, 108, 84); g.clip();
      const sky = g.createLinearGradient(0, -50, 0, 34); sky.addColorStop(0, dye[2]); sky.addColorStop(1, dye[0]); g.fillStyle = sky; g.fillRect(-54, -50, 108, 84); g.fillStyle = '#fff3b8'; g.beginPath(); g.arc(24, -22, 13, 0, 7); g.fill();
      g.fillStyle = '#17324f'; g.beginPath(); g.moveTo(-60, 36); g.lineTo(-22, -14); g.lineTo(6, 20); g.lineTo(24, 2); g.lineTo(60, 36); g.fill(); g.restore();
    } else {
      g.fillStyle = '#f6f8fc'; g.beginPath(); g.moveTo(-48, -62); g.lineTo(22, -62); g.lineTo(52, -32); g.lineTo(52, 62); g.lineTo(-48, 62); g.closePath(); g.fill(); g.lineWidth = 12; g.strokeStyle = '#f6f8fc'; g.stroke();
      g.fillStyle = dye[1]; g.beginPath(); g.moveTo(22, -66); g.lineTo(22, -32); g.lineTo(56, -32); g.closePath(); g.fill(); g.lineWidth = 9; g.strokeStyle = '#b9c4d6'; line(-32, -10, 66); line(-32, 14, 66); line(-32, 38, 40);
    }
    g.restore();
  }
  function heart(x, y, r, turn, light) {
    g.save(); g.globalAlpha = light; g.translate(x, y); g.rotate(turn); g.scale(r / 16, r / 16); const c = g.createLinearGradient(0, -16, 0, 18); c.addColorStop(0, '#ff9cc4'); c.addColorStop(1, '#ff4f8f'); g.fillStyle = c;
    g.beginPath(); g.moveTo(0, 17); g.bezierCurveTo(-24, 1, -20, -17, -9, -17); g.bezierCurveTo(-3, -17, 0, -12, 0, -8); g.bezierCurveTo(0, -12, 3, -17, 9, -17); g.bezierCurveTo(20, -17, 24, 1, 0, 17); g.fill(); g.restore();
  }
  // 불꽃과 반짝이. 튀어 올랐다가 떨어지며 사라진다. 하트는 천천히 떠오른다
  function sparks(dt, light) {
    bits = bits.filter(q => (q.life -= dt) > 0);
    for (const q of bits) {
      const drifts = q.heart || q.note; q.vy += (drifts ? 70 : 1500) * dt; q.x += (q.vx + (drifts ? sin(q.spin) * 46 : 0)) * dt; q.y += q.vy * dt; q.spin += dt * 5; const a = min(1, q.life / q.all * 2.2), r = q.r * (.5 + .5 * a);
      if (drifts) { (q.heart ? heart : melody)(q.x, q.y, r * min(1, (q.all - q.life) * 7), sin(q.spin * .7) * .22, a * light); continue; }
      g.save(); g.globalAlpha = a * light; g.fillStyle = q.star ? '#fff3b8' : dye[0]; g.translate(q.x, q.y); g.rotate(q.spin); g.beginPath();
      if (q.star) for (let i = 0; i < 8; i++) { const d = i % 2 ? r * .36 : r * 1.25; g.lineTo(cos(i * PI / 4) * d, sin(i * PI / 4) * d); } else g.arc(0, 0, r * .55, 0, 7);
      g.fill(); g.restore();
    }
  }

  // 눈을 가리는 손. 벌어진 정도에 맞는 두 장면을 섞어서 손가락이 부드럽게 움직인다.
  const SHOTS = 17, blend = document.createElement('canvas'), b = blend.getContext('2d');
  function shade(side, x, y, turn, spread, light) {
    if (!cover.naturalWidth || light < .01) return;
    const w = cover.naturalWidth / SHOTS, h = cover.naturalHeight, at = max(0, min(1, spread)) * (SHOTS - 1), n = min(SHOTS - 2, Math.floor(at)), part = at - n;
    if (blend.width !== w) { blend.width = w; blend.height = h; }
    b.globalCompositeOperation = 'copy'; b.globalAlpha = 1 - part; b.drawImage(inkCover || cover, n * w, 0, w, h, 0, 0, w, h);
    b.globalCompositeOperation = 'lighter'; b.globalAlpha = part; b.drawImage(inkCover || cover, (n + 1) * w, 0, w, h, 0, 0, w, h);
    g.save(); g.globalAlpha = min(1, light); g.translate(x, y); g.rotate(turn); g.scale(-side, 1); g.drawImage(blend, -150, -145, 300, 290); g.restore();
  }

  const HANG = 330;                              // 잡힌 손에서 두 눈 가운데까지
  function frame(ms) { waiting = false; if (paused) return; try { paint(ms); } finally { next(); } }
  function paint(ms) {
    const dt = min(.1, (ms - last) / 1000 || .016); last = now = ms;
    const t = ms / 1000, u = (ms - since) / 1000;
    const px = min(3, devicePixelRatio || 1), W = Math.round(canvas.clientWidth * px), H = Math.round(canvas.clientHeight * px);
    if (!W || !H) return;
    if (W !== canvas.width || H !== canvas.height) { canvas.width = W; canvas.height = H; }

    voice += ((level > voice ? 26 : 9) * dt) * (level - voice);
    const breath = sin(t * (state === 'sleeping' ? 1.25 : state === 'tired' ? 1.5 : 2.0)) * calm;
    const to = {...base, ...states[state]};

    // 시선: 잠깐 머물다 휙 옮기고, 머무는 동안에도 아주 조금씩 떨린다
    if (ms > lookAt && ms > hold) {
      const far = random() < .22;
      gx = (random() - .5) * (far ? 92 : 40); gy = (random() - .5) * (far ? 44 : 22);
      lookAt = ms + (far ? 700 : 1300) + random() * 2600;
      if (far && random() < .5 && ms > blinkAt - 2500) blinkAt = ms;
    }
    const free = ms < hold ? 1 : WANDER[state] || 0;
    to.x += (gx * free + sin(t * 7.3) * .8 * free) * calm; to.Y += (gy * free + cos(t * 6.1) * .6 * free) * calm;

    // 가끔 재주를 부린다. 움직임을 "차분"으로 해 두면 윙크만 한다
    const f = {round: 0, roll: 0, hl: 0, hr: 0, in: 0, wag: 0, l: {x: 0, y: 0, w: 1, h: 1, bend: 0}, r: {x: 0, y: 0, w: 1, h: 1, bend: 0}}, alone = state === 'idle' || state === 'muted';
    if (!alone || voice > .04 || ms < hold || posing) resting = ms;
    if (!trick && !still && ms - resting > (calm > 1 ? 3500 : calm < 1 ? 20000 : 6500) && ms > trickAt + (calm > 1 ? 7000 : 13000) && random() < dt * .5) {
      const all = calm < 1 ? ['wink'] : Object.keys(TRICKS).filter(k => k !== lastTrick && !ASKED.includes(k) && (showHands || !['juggle', 'peekaboo'].includes(k))); perform(all[Math.floor(random() * all.length)]);
    }
    if (trick) {
      const p = (ms - trickAt) / TRICKS[trick][0]; canvas.dataset.trick = trick;
      if (p >= 1) { trick = null; delete canvas.dataset.trick; blinkAt = max(blinkAt, ms + 500); } else { TRICKS[trick][1](p, f, to, t); gx *= .9; gy *= .9; blinkAt = max(blinkAt, ms + 60); }
    }

    // 상태마다 살아 있는 움직임
    let shake = 0, bob = 0, typeL = 0, typeR = 0, swing = 0;
    const m = calm;
    if (state === 'looking') { to.x += sin(u * 2.3) * 78 * m; to.Y += sin(u * 3.1) * 20 * m; }
    else if (state === 'thinking') { to.x += sin(u * 1.7) * 14 * m; to.Y += sin(u * 2.4) * 8 * m; to.dr += sin(u * 5) * 7 * m;
      const long = (u - 2.2) % 3.4; if (u > 2.2 && long < 1.5 && !still) { orbit(f, soft(long / 1.5) * PI * 2, hump(long / 1.5, .2)); to.x *= .2; to.Y *= .3; to.dr *= .15; }      // 생각이 길어지면 머리를 굴린다
    }
    else if (state === 'working') {
      to.x += sin(u * 2.1) * 34 * m; to.Y += abs(sin(u * 1.05)) * -10;
      const hit = p => max(0, sin(p)) ** 3, burst = .55 + .45 * (sin(u * 1.3) > -.55);
      typeL = hit(t * 15) * burst + hit(t * 9.4 + 1) * .4; typeR = hit(t * 15 + 2.5) * burst + hit(t * 11.2) * .4; bob = (typeL + typeR) * 1.6;
    }
    else if (state === 'building') {                     // 들었다가 쾅. 네 번 치면 한 번 쉬면서 살펴본다
      const beat = u / .56, n = Math.floor(beat), p = beat - n, rest = n % 5 === 4;
      if (rest) { swing = still ? 0 : .35 * hump(p, .4); to.tl = to.tr = -.04; to.hl += 34; to.hr += 20; to.x = 34 * cos(p * PI * 2); }
      else {
        swing = still ? .3 : p < .58 ? soft(p / .58) : max(0, 1 - ((p - .58) / .13) ** 2); const hit = p > .7 ? Math.exp(-(p - .7) * 13) : 0; bob = hit * 12 * m; f.l.h = f.r.h = 1 - hit * .16; to.Y += hit * 16;
        if (p > .7 && beats <= n && !still) { beats = n + 1; for (let i = 0; i < 7; i++) { const a = -PI / 2 + (random() - .5) * 2.4, v = 320 + random() * 420; bits.push({x: 74, y: 232, vx: cos(a) * v, vy: sin(a) * v, r: 6 + random() * 9, life: .5 + random() * .25, all: .75, star: i % 2 > 0, spin: random() * 6}); } }
      }
      f.hr += swing * 118 * min(1, m + .2);
    }
    else if (state === 'testing') {                      // 두 손으로 번갈아 톡톡 눌러 보면서 눈으로 따라간다
      const beat = u / .4, n = Math.floor(beat), p = beat - n, tap = still ? 0 : hump(p, .32), left = n % 2; if (left) { f.hl += tap * 40; typeL = p > .8 ? .8 : 0; } else { f.hr += tap * 40; typeR = p > .8 ? .8 : 0; }
      to.x += (left ? -46 : 46) * m; to.Y += p > .8 ? 8 : 0; bob = p > .8 ? 3 : 0;
    }
    else if (state === 'proud') {                        // 두 손을 활짝 들고 통통 뛴다
      const up = still ? .6 : soft(clip(u / .28)), w = sin(u * 9) * max(0, 1 - u * .45); f.hl += up * 112 + w * 16; f.hr += up * 112 - w * 16; bob = -abs(sin(u * 6.4)) * 34 * max(0, 1 - u * .5) * m; f.roll = sin(u * 4.6) * .06 * max(0, 1 - u * .4) * m;
    }
    else if (state === 'connecting') { to.yl += sin(u * 5) * 26 * m; to.yr += sin(u * 5 - 1.2) * 26 * m; }
    else if (state === 'laughing') { bob = -abs(sin(u * 11)) * 24 * max(.35, 1 - u * .22) * m; to.hy += abs(sin(u * 11)) * 14; }
    else if (state === 'happy') { bob = -abs(sin(u * 6)) * 13 * max(0, 1 - u * .55) * m; }
    else if (state === 'success') { const flip = still ? 1 : max(.07, abs(cos(soft(clip(u / .62)) * PI * 2))); f.l.w = f.r.w = flip; bob = -abs(sin(min(PI, u * 6))) * 26 * m; to.dr += sin(u * 9) * 10 * max(0, 1 - u * .6); }
    else if (state === 'angry') { shake = sin(u * 38) * 9 * max(.12, 1 - u * 1.4) * m; to.hy += abs(sin(u * 7)) * -14 * max(0, 1 - u * .5); }
    else if (state === 'error') shake = sin(u * 27) * 30 * Math.exp(-u * 4) * m;
    else if (state === 'sad') { to.Y += sin(u * 1.2) * 5; to.hr += sin(u * 1.2) * 4; }
    else if (state === 'tired') { const nod = max(0, sin(u * .9)) ** 6; to.hl -= nod * 52; to.hr -= nod * 52; to.Y += nod * 26; }
    else if (state === 'bored') { to.x += sin(u * .7) * 30; to.dl += max(0, sin(u * 5)) * 12 * (sin(u * .8) > 0); }
    else if (state === 'confused') { to.tl += sin(u * 2) * .04; to.tr += sin(u * 2) * .04; to.dl += sin(u * 4) * 6; }
    else if (state === 'wake' || state === 'surprised') bob = -sin(min(PI, u * 7)) * 30 * m;
    else if (state === 'booting') {
      const s = u / .36, b2 = (u - .36) / .24, fall = still ? 0 : s < 1 ? (s * s - 1) * 460 : b2 < 1 ? -4 * b2 * (1 - b2) * 62 : 0, hit = still ? 0 : Math.exp(-(((u - .36) / .05) ** 2)) + .4 * Math.exp(-(((u - .6) / .05) ** 2));      // 위에서 공처럼 떨어져서 통 튄 다음 눈을 뜬다
      f.l.y = fall; f.r.y = still ? 0 : fall - hump(clip(u / .7), .3) * 26; f.l.h = f.r.h = 1 - hit * .3; f.l.w = f.r.w = 1 + hit * .26;
      const open = min(1, max(0, u * 1.5 - .95)); to.hl = to.hr = 86 + 112 * open * open * (3 - 2 * open); to.wl = to.wr = 86 + 14 * open; to.light = min(1, u * 5);
    }
    else if (state === 'catching') { bob = -abs(sin(u * 7)) * 16 * m; f.hl += sin(u * 7) * 12 * m; f.hr += sin(u * 7 + .6) * 12 * m; }
    else if (state === 'petted') {                       // 쓰다듬는 쪽으로 머리를 기대고, 손을 번갈아 들썩인다
      const a = sin(u * 5.4); press *= Math.exp(-dt * 7); rub += (rubTo - rub) * (1 - Math.exp(-dt * 11)); f.roll = rub * .15 + a * .035 * m; to.x += rub * 34; bob = -abs(a) * 8 * m + press * 16; f.l.h = f.r.h = 1 - press * .22; f.l.w = f.r.w = 1 + press * .08; f.hl += max(0, a) * 40 * m; f.hr += max(0, -a) * 40 * m;
    }
    else if (state === 'hanging' && grip) {              // 잡힌 손에서 몸이 흔들린다. 각도는 hang.js가 정한다
      f.roll = grip.r; f.l.h = f.r.h = 1 + grip.v * .16; f.l.w = f.r.w = 1 - grip.v * .1; to.x += grip.x * 34; to.Y += grip.y * 26; if (grip.ill > .02) orbit(f, now / 1000 * 8.5, grip.ill);
    }
    else if (state === 'walking' && grip) {              // 어디쯤 갔는지는 hang.js가 정한다. 걸음마다 한 번 뛰고 손을 번갈아 든다. go는 구석에 다 와서 자세를 바로 할 때 0이 된다
      const a = grip.step * PI, n = grip.step % 1, go = grip.go, hit = Math.exp(-((min(n, 1 - n) / .13) ** 2)) * go; bob = -abs(sin(a)) * 92 * grip.jump; to.x += grip.way * 66 * go; f.roll = (grip.way * .05 + cos(a) * .055) * go; f.l.h = f.r.h = 1 - hit * .17; f.l.w = f.r.w = 1 + hit * .13; f.hl += max(0, cos(a)) * 66 * go; f.hr += max(0, -cos(a)) * 66 * go; f.in = grip.in;
    }
    else if (state === 'ringing' && chime) {
      const lap = (Date.now() + chime.off) % 4000 / 1000, quiet = chime.soft && ms - chime.since > 4200, burst = !chime.soft && lap < 1.9 && lap % 1 < .87, song = chime.soft ? !quiet : lap >= 2, k = min(1, m);
      if (burst) {                       // 따르릉: 망치가 1초에 열여섯 번 두 종을 친다
        const n = Math.floor(lap % 1 / .0605), q = n % 2 ? 1 : -1; wear.strike(n % 2 ? 2 : 0, 1); to.x += q * 9 * k; f.roll = q * .03 * k; bob = -8 * k; f.l.h = f.r.h = 1.06; f.hl += 60 * k + q * 34 * k; f.hr += 60 * k - q * 34 * k;
      } else if (song) {                 // 노래: 반 박자마다 폴짝
        const p = lap % .5 / .5, n = Math.floor(lap / .5), q = n % 2 ? 1 : -1, hit = Math.exp(-((min(p, 1 - p) / .12) ** 2)); wear.strike(1, 0); bob = -sin(p * PI) * 46 * k; f.roll = q * sin(p * PI) * .07 * k; f.l.h = f.r.h = 1 - hit * .16; f.l.w = f.r.w = 1 + hit * .1; to.hl = to.hr = 46; to.wl = to.wr = 124; to.bend = 44; f.hl += (n % 2 ? 1 : 0) * sin(p * PI) * 80 * k; f.hr += (n % 2 ? 0 : 1) * sin(p * PI) * 80 * k;
        if (n !== hop) { hop = n; if (!still) { const s = n % 2 ? 1 : -1; bits.push({note: true, x: s * 290, y: -20, vx: s * (10 + random() * 30), vy: -150 - random() * 60, r: 26 + random() * 10, life: 1.05, all: 1.15, spin: random() * 6}); } }
      } else { wear.strike(1, 0); f.roll = sin(u * 2.2) * .03 * k; }
    }
    else if (state === 'groove' && tune) {
      const [n, p, q] = count(), low = nod(p), lean = cos(q * PI), shutEyes = (n % 16 + 16) % 16 > 7; bob = (low * 40 - 14) * min(1, m); f.roll = lean * .075 * min(1, m); to.x += lean * 30; f.l.h = f.r.h = 1 - low * .15; f.l.w = f.r.w = 1 + low * .09;
      if (shutEyes) { to.hl = to.hr = 42; to.wl = to.wr = 122; to.bend = 44; }
      if (n !== last8 && p < .4) { last8 = n; if (raised > .6 && clicks(n) && n % 2 === 0 && !still) { const s = n % 4 ? -1 : 1; bits.push({note: true, x: s * 300, y: 40, vx: s * (6 + random() * 26), vy: -170 - random() * 60, r: 27 + random() * 10, life: 1.15, all: 1.25, spin: random() * 6}); } }
    }
    else if (state === 'dizzy') { const w = max(0, 1 - u * .3); orbit(f, u * 8.5, w); f.roll = sin(u * 3.4) * .2 * w; bob = sin(u * 6.8) * 9 * w; }
    else if (state === 'confirmation') { to.hr += sin(u * 2.6) * 7; to.hy += sin(u * 2.6) * 5; }
    else if (state === 'peeking') {
      // 가리자마자 슬쩍 벌려서 훔쳐보고, 번호를 누르면 화들짝 오므린다
      const shy = (ms - pinched) / 1000, dare = max(0, min(1, (min(shy - .28, u - .5)) / .3));
      const more = .72 + .28 * sin(u * 1.1); to.sl = dare * more; to.sr = dare * (.5 + .4 * sin(u * .83 + 2)); to.hl -= (1 - dare) * 40; to.hr -= (1 - dare) * 40;
      to.dl += sin(u * 1.9) * 3; to.dr += sin(u * 1.9 + 1) * 3; if (shy < .22) bob = -10 * m;
    }
    else if (state === 'sleeping') { to.Y += sin(t * 1.25) * 9; to.hl += sin(t * 1.25) * 3; to.hr += sin(t * 1.25) * 3; }

    raised += ((state === 'groove' && tune && clicks(count()[0] + (raised < .5 ? 1 : 0)) && showHands ? 1 : 0) - raised) * (1 - Math.exp(-dt * 11));
    armed += ((state === 'building' ? 1 : 0) - armed) * (1 - Math.exp(-dt * 9));
    lifted += ((carrying ? 1 : 0) - lifted) * (1 - Math.exp(-dt * 7)); if (lifted > .01) { to.dr += lifted * (74 + sin(t * 4.2) * 7); if (carrying && alone) { to.x += 24 * lifted; to.Y += 10 * lifted; } }

    // 소리에 맞춰 눈이 커지고 몸이 통통 튄다. 어떤 표정으로 말하든 똑같이.
    if (to.hl > 60) { to.hl += voice * 34; to.hr += voice * 34; } else { to.hl += voice * 12; to.hr += voice * 12; to.bend += voice * 9; }
    to.wl += voice * 8; to.wr += voice * 8; bob -= voice * 17;
    to.dl += voice * 15 * (1 + sin(t * 5.3)); to.dr += voice * 15 * (1 + sin(t * 4.1 + 2));

    const stiff = QUICK[state] ? 300 : state === 'shutdown' ? 60 : state === 'sleeping' || state === 'tired' ? 55 : 150, damp = 2 * Math.sqrt(stiff) * .72;
    const steps = max(2, Math.ceil(dt / .025));
    for (let step = 0; step < steps; step++) for (const k in pose) {
      const fast = k === 'x' || k === 'Y' ? 2 : 1, h = dt / steps;
      speed[k] += ((to[k] - pose[k]) * stiff * fast - speed[k] * damp * Math.sqrt(fast)) * h; pose[k] += speed[k] * h;
    }

    // 깜빡임: 감을 때 빠르고 뜰 때 느리게, 가끔 두 번 연속
    let shut = 0;
    if (ms >= blinkAt) {
      const p = (ms - blinkAt) / blinkLen;
      if (p >= 1) { again = !again && random() < .16; blinkAt = ms + (again ? 90 : 1900 + random() * 4200); blinkLen = 140 + random() * 70; }
      else if (!LIDS_SHUT.has(state)) shut = p < .38 ? sin(p / .38 * PI / 2) : cos((p - .38) / .62 * PI / 2);
    }

    // 내 말을 듣는 동안에는 소리가 커질 때마다 눈에서 빛이 번진다
    if (state === 'listening' && level > .34 && ms > ringAt && !still) { ringAt = ms + 340; ring(.35 + level * .5); }

    if (grip) { Object.assign(seat, {x: grip.px + grip.ox, y: grip.py + grip.oy, s: grip.s}); placed = true; }
    else if (placed) for (const k of ['x', 'y', 's']) seat[k] += (want[k] - seat[k]) * (1 - Math.exp(-dt * 7));
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H);
    if (!placed) return;
    const k = seat.s * px; g.setTransform(k, 0, 0, k, seat.x * px, seat.y * px);     // (0,0) = 두 눈 가운데
    const p = pose, lid = h => h + (14 - h) * shut * (h > 14), wide = 1 + shut * .07;
    const ex = p.x + shake, ey = p.Y + breath * 4.5 + bob;
    // 시선이 옆을 향하면 먼 쪽 눈이 조금 작아진다
    const far = max(-.09, min(.09, p.x / 900));
    // 빨리 움직이면 그 방향으로 말랑하게 늘어난다
    const dash = (v, most) => still ? 0 : clip(abs(v) / 9000, 0, most) * min(1, calm), tall = dash(speed.Y, .14) - dash(speed.x, .12);
    const eye = (side, e, w, h, y, turn) => {
      const x0 = side * 140 + ex + e.x, y0 = ey + y + e.y, c = cos(f.roll), s = sin(f.roll), W0 = (w + (112 - w) * f.round) * e.w * (1 - tall * .7) * wide * (1 + side * far), H0 = lid((h + (112 - h) * f.round) * e.h * (1 + tall)) * (1 + side * far);
      return [x0 * c - y0 * s, x0 * s + y0 * c, W0, H0, p.bend + e.bend, turn + f.roll, (h + (112 - h) * f.round) * e.h * (1 + side * far)];
    };
    const two = [eye(-1, f.l, p.wl, p.hl, p.yl, p.tl), eye(1, f.r, p.wr, p.hr, p.yr, -p.tr)];
    rings = rings.filter(r => ms - r.at < 900);
    for (const r of rings) { const q = (ms - r.at) / 900; if (q <= 0) continue; const grow = (1 - (1 - q) ** 3) * 120 * (.5 + r.power * .5); for (const [x, y, w, h, bend, turn] of two) capsule(x, y, w + grow, h + grow, bend, turn, (1 - q) ** 2 * .55 * r.power * p.light, 7 * (1 - q) + 1); }
    for (const e of two) capsule(...e.slice(0, 6), p.light);
    // 모자와 스티커. 깜빡일 때 모자가 출렁이지 않게, 감기 전의 눈 높이를 따라간다
    const bright = min(1, p.light * 1.3), spot = e => [e[0], e[1], e[5], e[2] / 100, e[3] / 200, bright];
    const top = e => e[1] - e[6] / 2 - max(0, e[4]) * .62 - abs(sin(e[5] - f.roll)) * e[2] * .4;
    wear.follow((two[0][0] + two[1][0]) / 2, min(top(two[0]), top(two[1])) * .6 + max(top(two[0]), top(two[1])) * .4, f.roll + (p.yr - p.yl) * .0011, (two[0][6] + two[1][6]) / 2, dt, still);
    handed += ((showHands ? 1 : 0) - handed) * (1 - Math.exp(-dt * 6));
    // 눈을 가릴 때는 평소 손이 아래로 내려가고, 손등이 보이는 손이 올라온다
    const up = max(0, p.up, raised), rest = min(1, p.light * 1.3) * handed * max(0, 1 - up * 1.7), hx = 186 + p.hx - f.in, hy = 246 - p.hy + breath * 5 + bob * .4 + up * 130, sway = sin(t * 1.3) * 3 * m;
    const palm = [[-hx + p.x * .16 + shake * .4, hy - p.dl - f.hl + typeL * 22 + sway, p.hr2 - (p.dl + f.hl) * .0035, 1, 1, rest], [hx + p.x * .16 + shake * .4 + f.wag * 74, hy - p.dr - f.hr + typeR * 22 - sway, p.hr2 + (p.dr + f.hr) * .0035 + f.wag, 1, 1, rest]];
    if (grip && state === 'hanging') {                   // 잡힌 손은 마우스에 붙어 있고, 남은 손은 아래에서 한 박자 늦게 흔들린다
      const held = grip.side > 0 ? 1 : 0, r = f.roll * .5 - grip.late * .9, q = [-grip.side * 176, 232]; palm[held].splice(0, 3, -grip.ox / grip.s, -grip.oy / grip.s + 26, grip.side * .5); palm[1 - held].splice(0, 3, q[0] * cos(r) - q[1] * sin(r), q[0] * sin(r) + q[1] * cos(r), r);
    }
    palms = palm; wear.where({l: spot(two[0]), r: spot(two[1]), a: palm[0], b: palm[1]}); wear.drawStickers(g, 'lr', ms); wear.drawHat(g, bright, dt); wear.drawStickers(g, 'hs', ms);
    if (armed > .02) hammer(palm[1][0] - 34, palm[1][1] + 6, -.98 + swing * 1.18, armed * rest);
    hand(-1, palm[0][0], palm[0][1], palm[0][2] + sin(t * 1.7) * .018 - typeL * .05, typeL * .07 + breath * .008, rest);
    hand(1, palm[1][0], palm[1][1], palm[1][2] + sin(t * 1.7 + 2) * .018 + typeR * .05, typeR * .07 + breath * .008, rest);
    wear.drawStickers(g, 'ab', ms); if (lifted > .02) { const q = [palm[1][0] - 8, palm[1][1] - 96, 158 * lifted, sin(t * 2.1) * .07 - .06, bright]; held === 'letter' ? wear.drawOne(g, 'letter', ...q) : sheet(q[0] + 44, q[1] + 26, ...q.slice(2)); }
    if (raised > .02 && tune) {
      const [, , q] = count(); for (const s of [-1, 1]) { const half = ((q - (s > 0 ? 0 : 1)) / 2 % 1 + 1) % 1; snapper(s, s * 282 + p.x * .2, 124 + (1 - raised) * 250 + bob * .5 - s * f.roll * 150, f.roll * .8 + s * .10, half * 2 * tune.every, half, min(1, raised * 3) * bright * handed); }
    }
    if (p.up > .02) {
      const up = p.up, cy = 46 + (1 - up) * 250 + breath * 2 + bob * .5, seen = min(1, up * 4);
      shade(-1, -150 + shake * .4, cy - p.dl, .1 - (1 - up) * .35 + sin(t * 1.7) * .012, p.sl, seen); shade(1, 150 + shake * .4, cy - p.dr, -.1 + (1 - up) * .35 + sin(t * 1.7 + 2) * .012, p.sr, seen);
    }
    if (bits.length) sparks(dt, bright);
    if (posing) wear.drawFrame(g, 1 / seat.s);
  }
  for (const image of [hands, cover]) image.complete && image.naturalWidth ? dip() : image.addEventListener('load', dip);
  waiting = true; requestAnimationFrame(frame);

  return {
    pause(on) { paused = on; if (!on && !waiting) { waiting = true; last = performance.now(); requestAnimationFrame(frame); } },
    set, names: Object.keys(states), get state() { return state; }, get age() { return now - since; },
    style({eyes, hands: h, motion, hat, stickers, paws}) { hurry(1500); if (!posing) wear.put({hat, stickers}); const next = DYES[eyes] || DYES.blue, hand = paws && paws !== 'eyes' && DYES[paws] || null; if (next !== dye || hand !== paw) { dye = next; paw = hand; dip(); } showHands = h !== false; calm = still ? .3 : {calm: .35, lively: 1.6}[motion] || 1; }, set rate(n) { few = n; },
    // 꾸미기 화면이 쓴다: 화면의 한 점이 얼굴 그림에서 어디인지
    posing(on) { hurry(); posing = on; if (on) { trick = null; delete canvas.dataset.trick; } }, spot: (x, y) => ({x: (x - seat.x) / seat.s, y: (y - seat.y) / seat.s, unit: 1 / seat.s}), get now() { return now; },
    carry(what) { if (what === carrying) return; hurry(); carrying = what; if (what) { held = what; if (what === 'letter') wear.need(); } }, get carrying() { return carrying; },
    react(v) { level = max(0, min(1, v)); if (level > .01) hurry(); },
    look(x, y) { hurry(); gx = x * 70; gy = y * 46; hold = now + 1400; lookAt = hold; },
    pinch() { hurry(); pinched = now; },
    toll(c) { hurry(); chime = c ? {...c, since: performance.now()} : null; wear.toll(!!c); if (c) set('ringing'); }, get tolling() { return !!chime; },
    groove(b) { const was = tune ? count()[2] : null; tune = b; slidAt = performance.now(); slid = b && was !== null && abs(was - beatAt(b)) < .45 ? was - beatAt(b) : 0; if (b && !snaps) { snaps = new Image(); snaps.onload = dip; snaps.src = 'snap.webp'; } }, clicks,
    trick: perform, tricks: Object.keys(TRICKS),
    blink() { hurry(); blinkAt = now; blinkLen = 150; },
    // 화면의 한 점이 어디인지: 왼손 a, 오른손 b, 머리 head
    part(x, y) { const u = (x - seat.x) / seat.s, v = (y - seat.y) / seat.s; for (const [n, i] of [['a', 0], ['b', 1]]) if (abs(u - palms[i][0]) < 142 && abs(v - palms[i][1]) < 104) return n; return 'head'; },
    // 쓰다듬기. side는 손이 머리의 왼쪽(-1)인지 오른쪽(1)인지, far는 문지른 거리
    pet(side, far) {
      hurry(); set('petted'); rubTo = max(-1, min(1, side)); press = min(1, press + far * .012); hearts -= far; if (hearts > 0 || still) return; hearts = 46 + random() * 40;
      const left = random() < .5 ? -1 : 1; bits.push({heart: true, x: left * (190 + random() * 130), y: 40 - random() * 150, vx: left * (10 + random() * 40), vy: -150 - random() * 130, r: 20 + random() * 24, life: 1.25 + random() * .4, all: 1.6, spin: random() * 6});
    },
    // 손을 잡혀 매달리기. px·py 잡힌 손의 자리, ox·oy 거기서 몸까지, r 기울기, late 남은 손의 각도, x·y 보는 쪽, v 빠르기(0~1), s 크기
    hang(what) { hurry(); grip = what; if (what) set('hanging'); }, get scale() { return want.s; }, get eyes() { return [want.x, want.y]; }, HANG,
    // 걷기. x·y 두 눈 가운데의 자리, s 크기, step 몇 걸음째인지, way 가는 쪽, jump 뛰는 높이, in 손을 모은 정도
    walk(what) { hurry(); grip = what ? {px: 0, py: 0, ox: what.x, oy: what.y, ...what} : null; if (what) set('walking'); },
    // 화면에서 비어 있는 자리의 한가운데에 앉는다
    sit(r) {
      hurry();
      const more = wear.tall(), s = min(r.width / 700, r.height / (560 + more), 1.25);
      want.x = r.left + r.width / 2; want.y = r.top + r.height / 2 + (more / 2 - 95) * s; want.s = s;
      if (!placed) { Object.assign(seat, want); placed = true; }
    },
  };
})();
