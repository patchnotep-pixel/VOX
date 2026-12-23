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
    peeking: eyes(108, 152, {Y: -9, up: 1}),      // 비밀번호를 칠 때: 눈을 가리고 손가락 사이로 훔쳐본다
    shutdown: eyes(120, 2, {Y: 16, light: 0, hy: -120}),
  };
  const QUICK = {blink: 1, wake: 1, surprised: 1, laughing: 1};
  const LIDS_SHUT = new Set(['sleeping', 'shutdown', 'happy', 'laughing', 'connecting', 'booting', 'disconnected', 'blink']);
  const WANDER = {idle: 1, muted: 1, listening: .35, speaking: .5, confirmation: .3, bored: .8, tired: .4, curious: .7, booting: 0, peeking: .55};

  // 설정에서 고를 수 있는 눈 색. 처음 색은 원래 캐릭터 그대로.
  const DYES = {blue: ['#00c7ff', '#0081ff', '#003bff'], mint: ['#5dffd6', '#00d9a3', '#008f78'], violet: ['#cdb0ff', '#8f5bff', '#4d1cf0'], pink: ['#ffaed8', '#ff5aa8', '#d61a74'], amber: ['#ffe07a', '#ffae1a', '#f56a00'], white: ['#ffffff', '#dbe6f6', '#8ea6c6']};
  // 손 그림은 검정과 파랑뿐이라서, 파란 만큼만 눈 색으로 바꾸면 손도 눈과 같은 색이 된다. 색을 고를 때 한 번만 칠해 둔다.
  const rgb = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
  let inkHands = null, inkCover = null;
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
  function dip() { inkHands = ink(hands, dye); inkCover = ink(cover, dye); }

  let state = 'booting', since = 0, last = 0, now = 0;
  let level = 0, voice = 0;                       // 소리 크기, 부드럽게 만든 값
  let blinkAt = 1800, blinkLen = 170, again = false;
  let gx = 0, gy = 0, lookAt = 0, hold = 0;      // 시선 목표
  const pose = {...base, ...states.booting, hl: 8, hr: 8, light: 0, hy: -90}, speed = {};
  for (const k in pose) speed[k] = 0;
  const seat = {x: 0, y: 0, s: 0}, want = {x: 0, y: 0, s: 1}; let placed = false;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let pinched = -1e4, calm = still ? .3 : 1, handed = 1, showHands = true, dye = DYES[document.body.dataset.eyes] || DYES.blue;

  function set(name) {
    if (!states[name] || name === state) return;
    // 큰 표정 변화는 사람처럼 눈을 한 번 깜빡이면서 넘어간다
    if (!LIDS_SHUT.has(state) && !LIDS_SHUT.has(name) && !QUICK[name] && now > blinkAt - 1e4 && random() < .6) { blinkAt = now; blinkLen = 150; }
    state = name; since = now; canvas.dataset.state = name;
  }

  function capsule(x, y, w, h, bend, turn, light) {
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
    g.globalAlpha = min(1, light); g.fillStyle = paint; g.fill(); g.restore();
  }

  function hand(side, x, y, turn, squash, light) {
    if (!hands.naturalWidth || light < .01) return;
    g.save(); g.globalAlpha = min(1, light); g.translate(x, y); g.rotate(turn); g.scale(1 + squash * .5, 1 - squash);
    g.drawImage(inkHands || hands, side < 0 ? 330 : 914, 535, 450, 305, -137, -93, 274, 186); g.restore();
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

  function frame(ms) {
    requestAnimationFrame(frame);
    const dt = min(.05, (ms - last) / 1000 || .016); last = now = ms;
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

    // 상태마다 살아 있는 움직임
    let shake = 0, bob = 0, typeL = 0, typeR = 0;
    const m = calm;
    if (state === 'looking') { to.x += sin(u * 2.3) * 78 * m; to.Y += sin(u * 3.1) * 20 * m; }
    else if (state === 'thinking') { to.x += sin(u * 1.7) * 14 * m; to.Y += sin(u * 2.4) * 8 * m; to.dr += sin(u * 5) * 7 * m; }
    else if (state === 'working') {
      to.x += sin(u * 2.1) * 34 * m; to.Y += abs(sin(u * 1.05)) * -10;
      const hit = p => max(0, sin(p)) ** 3, burst = .55 + .45 * (sin(u * 1.3) > -.55);
      typeL = hit(t * 15) * burst + hit(t * 9.4 + 1) * .4; typeR = hit(t * 15 + 2.5) * burst + hit(t * 11.2) * .4; bob = (typeL + typeR) * 1.6;
    }
    else if (state === 'connecting') { to.yl += sin(u * 5) * 26 * m; to.yr += sin(u * 5 - 1.2) * 26 * m; }
    else if (state === 'laughing') { bob = -abs(sin(u * 11)) * 24 * max(.35, 1 - u * .22) * m; to.hy += abs(sin(u * 11)) * 14; }
    else if (state === 'happy') { bob = -abs(sin(u * 6)) * 13 * max(0, 1 - u * .55) * m; }
    else if (state === 'success') { bob = -abs(sin(min(PI, u * 6))) * 26 * m; to.dr += sin(u * 9) * 10 * max(0, 1 - u * .6); }
    else if (state === 'angry') { shake = sin(u * 38) * 9 * max(.12, 1 - u * 1.4) * m; to.hy += abs(sin(u * 7)) * -14 * max(0, 1 - u * .5); }
    else if (state === 'error') shake = sin(u * 27) * 30 * Math.exp(-u * 4) * m;
    else if (state === 'sad') { to.Y += sin(u * 1.2) * 5; to.hr += sin(u * 1.2) * 4; }
    else if (state === 'tired') { const nod = max(0, sin(u * .9)) ** 6; to.hl -= nod * 52; to.hr -= nod * 52; to.Y += nod * 26; }
    else if (state === 'bored') { to.x += sin(u * .7) * 30; to.dl += max(0, sin(u * 5)) * 12 * (sin(u * .8) > 0); }
    else if (state === 'confused') { to.tl += sin(u * 2) * .04; to.tr += sin(u * 2) * .04; to.dl += sin(u * 4) * 6; }
    else if (state === 'wake' || state === 'surprised') bob = -sin(min(PI, u * 7)) * 30 * m;
    else if (state === 'booting') { const open = min(1, max(0, u * 1.5 - .3)); to.hl = to.hr = 8 + 188 * open * open * (3 - 2 * open); to.wl = to.wr = 70 + 30 * open; to.light = min(1, u * 1.6); }
    else if (state === 'confirmation') { to.hr += sin(u * 2.6) * 7; to.hy += sin(u * 2.6) * 5; }
    else if (state === 'peeking') {
      // 가리자마자 슬쩍 벌려서 훔쳐보고, 번호를 누르면 화들짝 오므린다
      const shy = (ms - pinched) / 1000, dare = max(0, min(1, (min(shy - .28, u - .5)) / .3));
      const more = .72 + .28 * sin(u * 1.1); to.sl = dare * more; to.sr = dare * (.5 + .4 * sin(u * .83 + 2)); to.hl -= (1 - dare) * 40; to.hr -= (1 - dare) * 40;
      to.dl += sin(u * 1.9) * 3; to.dr += sin(u * 1.9 + 1) * 3; if (shy < .22) bob = -10 * m;
    }
    else if (state === 'sleeping') { to.Y += sin(t * 1.25) * 9; to.hl += sin(t * 1.25) * 3; to.hr += sin(t * 1.25) * 3; }

    // 소리에 맞춰 눈이 커지고 몸이 통통 튄다. 어떤 표정으로 말하든 똑같이.
    if (to.hl > 60) { to.hl += voice * 34; to.hr += voice * 34; } else { to.hl += voice * 12; to.hr += voice * 12; to.bend += voice * 9; }
    to.wl += voice * 8; to.wr += voice * 8; bob -= voice * 17;
    to.dl += voice * 15 * (1 + sin(t * 5.3)); to.dr += voice * 15 * (1 + sin(t * 4.1 + 2));

    const stiff = QUICK[state] ? 300 : state === 'shutdown' ? 60 : state === 'sleeping' || state === 'tired' ? 55 : 150, damp = 2 * Math.sqrt(stiff) * .72;
    for (let step = 0; step < 2; step++) for (const k in pose) {
      const fast = k === 'x' || k === 'Y' ? 2 : 1, h = dt / 2;
      speed[k] += ((to[k] - pose[k]) * stiff * fast - speed[k] * damp * Math.sqrt(fast)) * h; pose[k] += speed[k] * h;
    }

    // 깜빡임: 감을 때 빠르고 뜰 때 느리게, 가끔 두 번 연속
    let shut = 0;
    if (ms >= blinkAt) {
      const p = (ms - blinkAt) / blinkLen;
      if (p >= 1) { again = !again && random() < .16; blinkAt = ms + (again ? 90 : 1900 + random() * 4200); blinkLen = 140 + random() * 70; }
      else if (!LIDS_SHUT.has(state)) shut = p < .38 ? sin(p / .38 * PI / 2) : cos((p - .38) / .62 * PI / 2);
    }

    if (placed) for (const k of ['x', 'y', 's']) seat[k] += (want[k] - seat[k]) * (1 - Math.exp(-dt * 7));
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H);
    if (!placed) return;
    const k = seat.s * px; g.setTransform(k, 0, 0, k, seat.x * px, seat.y * px);     // (0,0) = 두 눈 가운데
    const p = pose, lid = h => h + (14 - h) * shut * (h > 14), wide = 1 + shut * .07;
    const ex = p.x + shake, ey = p.Y + breath * 4.5 + bob;
    // 시선이 옆을 향하면 먼 쪽 눈이 조금 작아진다
    const far = max(-.09, min(.09, p.x / 900));
    capsule(-140 + ex, ey + p.yl, p.wl * wide * (1 - far), lid(p.hl) * (1 - far), p.bend, p.tl, p.light);
    capsule(140 + ex, ey + p.yr, p.wr * wide * (1 + far), lid(p.hr) * (1 + far), p.bend, -p.tr, p.light);
    handed += ((showHands ? 1 : 0) - handed) * (1 - Math.exp(-dt * 6));
    // 눈을 가릴 때는 평소 손이 아래로 내려가고, 손등이 보이는 손이 올라온다
    const up = max(0, p.up), rest = min(1, p.light * 1.3) * handed * max(0, 1 - up * 1.7), hx = 186 + p.hx, hy = 246 - p.hy + breath * 5 + bob * .4 + up * 130, sway = sin(t * 1.3) * 3 * m;
    hand(-1, -hx + p.x * .16 + shake * .4, hy - p.dl + typeL * 22 + sway, p.hr2 - p.dl * .0035 + sin(t * 1.7) * .018 - typeL * .05, typeL * .07 + breath * .008, rest);
    hand(1, hx + p.x * .16 + shake * .4, hy - p.dr + typeR * 22 - sway, p.hr2 + p.dr * .0035 + sin(t * 1.7 + 2) * .018 + typeR * .05, typeR * .07 + breath * .008, rest);
    if (up > .02) {
      const cy = 46 + (1 - up) * 250 + breath * 2 + bob * .5, seen = min(1, up * 4);
      shade(-1, -150 + shake * .4, cy - p.dl, .1 - (1 - up) * .35 + sin(t * 1.7) * .012, p.sl, seen); shade(1, 150 + shake * .4, cy - p.dr, -.1 + (1 - up) * .35 + sin(t * 1.7 + 2) * .012, p.sr, seen);
    }
  }
  for (const image of [hands, cover]) image.complete && image.naturalWidth ? dip() : image.addEventListener('load', dip);
  requestAnimationFrame(frame);

  return {
    set, names: Object.keys(states), get state() { return state; }, get age() { return now - since; },
    style({eyes, hands: h, motion}) { const next = DYES[eyes] || DYES.blue; if (next !== dye) { dye = next; dip(); } showHands = h !== false; calm = still ? .3 : {calm: .35, lively: 1.6}[motion] || 1; },
    react(v) { level = max(0, min(1, v)); },
    look(x, y) { gx = x * 70; gy = y * 46; hold = now + 1400; lookAt = hold; },
    pinch() { pinched = now; },
    blink() { blinkAt = now; blinkLen = 150; },
    // 화면에서 비어 있는 자리의 한가운데에 앉는다
    sit(r) {
      const s = min(r.width / 700, r.height / 560, 1.25);
      want.x = r.left + r.width / 2; want.y = r.top + r.height / 2 - 95 * s; want.s = s;
      if (!placed) { Object.assign(seat, want); placed = true; }
    },
  };
})();
