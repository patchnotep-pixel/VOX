'use strict';
/* 복스가 입는 것: 모자 10개와 스티커 50개. 얼굴(face.js)이 움직이면 모자는 용수철에 매달려 조금 늦게 따라가고, 스티커는 붙은 자리와 함께 움직인다. */
const wear = (() => {
  const {sin, cos, abs, max, min, hypot, atan2, PI} = Math, clip = (v, a, b) => max(a, min(b, v));
  // 모자마다 [왼쪽, 위, 오른쪽, 아래] 크기, 챙이나 테두리의 아래쪽, 눈을 다 떴을 때 눈을 덮는 정도
  const HATS = {none: [0, 0, 0, 0, 0, 0], santa: [-250, -304, 305, 75, 75, 44], beanie: [-226, -366, 226, 37, 37, 38], crown: [-233, -241, 233, 28, 28, 30], wizard: [-326, -346, 326, 38, 38, 34], chef: [-277, -281, 272, 5, 5, 10], cowboy: [-340, -197, 340, 36, 36, 30], party: [-168, -422, 168, 36, 36, 26], cap: [-212, -206, 212, 86, 86, 46], grad: [-245, -176, 245, 78, 22, 24], frog: [-213, -244, 213, 16, 16, 18], halo: [-146, -174, 146, -61, 0, 6], bunny: [-191, -339, 191, 21, 21, 22], phones: [-256, -182, 256, 140, 8, 12], tophat: [-178, -264, 178, 38, 38, 30]};
  const STICKERS = ['smile', 'love', 'cool', 'wow', 'joy', 'cry', 'mad', 'sleepy', 'wink', 'ghost', 'strawberry', 'ramen', 'burger', 'pizza', 'donut', 'icecream', 'taiyaki', 'boba', 'egg', 'kimbap', 'cat', 'dog', 'rabbit', 'bear', 'panda', 'penguin', 'fox', 'chick', 'whale', 'octopus', 'sun', 'moon', 'cloud', 'rainbow', 'bolt', 'snowflake', 'snowman', 'umbrella', 'planet', 'shooting', 'heart', 'star', 'sparkle', 'flower', 'ribbon', 'gem', 'note', 'balloon', 'gift', 'letter'];
  const SETS = ['faces', 'food', 'animals', 'sky', 'shiny'], MOST = 24, SIZE = .92, WIDE = 108;       // 스티커는 10개씩 다섯 묶음
  const sheet = new Image(), hat = {name: 'none', image: null, x: 0, y: 0, r: 0, vx: 0, vy: 0, vr: 0, set: false, on: 0};
  let list = [], said = '', picked = -1, spots = {}, light = 1;

  // 저장하는 글: "이름,자리,x,y,크기,기울기;…"  자리: l r 눈, a b 손, h 모자, s 둘레
  const read = text => (text || '').split(';').map(x => x.split(',')).filter(x => x.length === 6 && STICKERS.includes(x[0]) && 'lrabhs'.includes(x[1])).slice(0, MOST).map(([id, on, ...n]) => { const [x, y, s, r] = n.map(Number); return {id, on, x, y, s: s / 100, r: r * PI / 180, born: -1e4}; });
  const whole = (v, most) => clip(Math.round(v) || 0, -most, most);
  const text = () => list.map(k => [k.id, k.on, whole(k.x, 999), whole(k.y, 999), clip(whole(k.s * 100, 300), 30, 300), whole(atan2(sin(k.r), cos(k.r)) * 180 / PI, 180)].join(',')).join(';');
  // 알람이 울리는 동안에는 모자를 벗고 자명종의 종을 쓴다. hammer: 망치가 왼쪽 종, 가운데, 오른쪽 종에 있는 그림
  const BELLS = [-215, -246, 215, 40, 10, 24]; let mine = 'none', tolling = false, hammer = 1, loud = 0;
  function dress(name) {
    if (name === hat.name) return; hat.name = name; hat.set = false; hat.image = null;
    if (name !== 'none') { const i = new Image(); i.onload = () => { if (hat.name === name) { hat.image = i; hat.dark = name === 'bells' ? null : shadow(i); hat.on = 0; } }; i.src = name === 'bells' ? 'bells.webp' : `hat-${name}.webp`; }
  }
  function toll(on) { tolling = on; hammer = 1; loud = 0; dress(on ? 'bells' : mine); }
  const strike = (n, k) => { hammer = n; loud = k; };
  function put({hat: name = 'none', stickers = ''}) {
    if (!HATS[name]) name = 'none';
    mine = name; dress(tolling ? 'bells' : name);
    if (stickers && !sheet.src) sheet.src = 'stickers.webp';
    if (stickers !== said) { said = stickers; list = read(stickers); picked = -1; }
  }
  const tall = () => hat.name === 'none' ? 0 : max(0, -(HATS[hat.name] || BELLS)[1] * SIZE - 26);         // 모자를 쓰면 머리 위에 더 필요한 자리

  // 모자: 두 눈 꼭대기의 가운데를 따라간다. 옆으로 움직이면 뒤로 기울고, 갑자기 내려가면 살짝 떠오른다
  // 눈을 가늘게 뜰수록(웃기, 자기, 화내기) 모자를 덜 내려 써서 표정이 가려지지 않게 한다
  function follow(x, y, roll, open, dt, still) {
    if (hat.name === 'none') return;
    const [, , , , rim, over] = (HATS[hat.name] || BELLS), k = clip((open - 60) / 120, 0, 1); y += over * k - 9 * (1 - k) - rim * SIZE;
    if (!hat.set) { Object.assign(hat, {x, y, r: roll, vx: 0, vy: 0, vr: 0, set: true}); }
    if (still) { Object.assign(hat, {x, y, r: roll}); return; }
    for (let n = 0, h = dt / 3; n < 3; n++) {
      const lean = roll + clip(-hat.vx * .00042, -.3, .3);
      hat.vx += ((x - hat.x) * 420 - hat.vx * 27) * h; hat.x += hat.vx * h; hat.vy += ((y - hat.y) * 340 - hat.vy * 21) * h; hat.y += hat.vy * h; hat.vr += ((lean - hat.r) * 190 - hat.vr * 10) * h; hat.r += hat.vr * h;
    }
  }
  function shadow(image) { const c = document.createElement('canvas'), q = c.getContext('2d'); c.width = 240; c.height = 200; q.drawImage(image, 0, 0, 240, 200); q.globalCompositeOperation = 'source-in'; q.fillRect(0, 0, 240, 200); return c; }
  function drawHat(g, bright, dt) {
    if (hat.name === 'none' || !hat.image || bright < .01) return;
    hat.on = min(1, hat.on + dt * 3.4); const q = hat.on, pop = 1 + (q - 1) ** 3 * 1 + sin(q * PI) * .16 * (1 - q), drop = (1 - q) ** 2 * -90;
    g.save(); const seen = min(1, bright * 3) * min(1, q * 3); g.globalAlpha = seen; g.translate(hat.x, hat.y); g.rotate(hat.r); g.translate(0, drop); g.scale(SIZE * pop, SIZE * pop * (1 + clip(-hat.vy / 9000, -.05, .05)));
    if (hat.name === 'bells') {
      g.drawImage(hat.image, hammer * hat.image.naturalWidth / 3, 0, hat.image.naturalWidth / 3, hat.image.naturalHeight, -360, -455, 720, 600); g.lineCap = 'round'; g.lineWidth = 9; g.strokeStyle = '#ffd24a';
      if (loud > .02) for (const k of [-1, 1]) for (let n = 0; n < 3; n++) { const r = 40 + n * 27 + loud * 9; g.globalAlpha = seen * loud * (1 - n * .27); g.beginPath(); g.arc(k * 196, -196, r, k > 0 ? -.95 : PI + .05, k > 0 ? -.05 : PI + .95); g.stroke(); }
      g.restore(); return;
    }
    g.drawImage(hat.image, -360, -455, 720, 600); if (bright < .99) { g.globalAlpha = seen * (1 - bright) * .8; g.drawImage(hat.dark, -360, -455, 720, 600); } g.restore();       // 잠들면 비치지 않고 어두워진다
  }
  // 이번 장면에서 붙일 수 있는 자리들. [x, y, 기울기, 가로, 세로 배율, 보이는 정도]
  function where(s) { spots = {...s, s: [0, 0, 0, 1, 1, s.l[5]]}; if (hat.name !== 'none' && hat.name !== 'bells' && hat.image) spots.h = [hat.x, hat.y, hat.r, SIZE, SIZE, s.l[5]]; }
  function drawStickers(g, places, now) {
    if (!list.length || !sheet.naturalWidth) return;
    const cell = sheet.naturalWidth / 10;
    list.forEach((k, i) => {
      if (!places.includes(k.on)) return;
      const f = spots[k.on]; if (!f || f[5] < .01) return;                       // 모자를 벗으면 모자에 붙인 스티커도 함께 벗는다
      const q = clip((now - k.born) / 380, 0, 1), pop = q < 1 ? 1 + 2.2 * (q - 1) ** 3 + 1.2 * (q - 1) ** 2 : 1, n = STICKERS.indexOf(k.id), size = WIDE * k.s * max(.05, pop);
      g.save(); g.globalAlpha = min(1, f[5]); g.translate(f[0], f[1]); g.rotate(f[2]); g.translate(k.x * f[3], k.y * f[4]); g.scale(k.on === 'l' || k.on === 'r' ? clip(f[3], .8, 1.2) : 1, k.on === 'l' || k.on === 'r' ? .45 + .55 * min(1.1, f[4]) : 1); g.rotate(k.r);
      g.drawImage(sheet, n % 10 * cell, Math.floor(n / 10) * cell, cell, cell, -size / 2, -size / 2, size, size); g.restore();
    });
  }
  const need = () => { if (!sheet.src) sheet.src = 'stickers.webp'; };
  function drawOne(g, id, x, y, size, turn, seen) { if (!sheet.naturalWidth) return; const c = sheet.naturalWidth / 10, n = STICKERS.indexOf(id); g.save(); g.globalAlpha = seen; g.translate(x, y); g.rotate(turn); g.drawImage(sheet, n % 10 * c, Math.floor(n / 10) * c, c, c, -size / 2, -size / 2, size, size); g.restore(); }
  // 고르는 중인 스티커의 테두리와 손잡이 두 개: 돌리고 키우기, 떼기
  const at = k => { const f = spots[k.on] || spots.s, x = k.x * f[3], y = k.y * f[4], c = cos(f[2]), s = sin(f[2]); return {x: f[0] + x * c - y * s, y: f[1] + x * s + y * c, r: k.r + f[2], half: WIDE * k.s / 2 + 4}; };
  const knob = (p, a) => ({x: p.x + cos(p.r + a) * p.half * 1.3, y: p.y + sin(p.r + a) * p.half * 1.3});
  function drawFrame(g, unit) {                                                  // unit: 화면 1px이 얼굴 그림에서 얼마인지
    const k = list[picked]; if (!k) return;
    const p = at(k), a = knob(p, PI / 4), b = knob(p, -PI * 3 / 4), r = 13 * unit;
    g.save(); g.globalAlpha = 1; g.lineWidth = 2 * unit; g.strokeStyle = '#fff'; g.setLineDash([7 * unit, 5 * unit]); g.translate(p.x, p.y); g.rotate(p.r); g.beginPath(); g.roundRect ? g.roundRect(-p.half, -p.half, p.half * 2, p.half * 2, 16 * unit) : g.rect(-p.half, -p.half, p.half * 2, p.half * 2); g.stroke(); g.restore();
    for (const [q, color, cross] of [[a, '#fff', false], [b, '#ff4058', true]]) {
      g.save(); g.translate(q.x, q.y); g.fillStyle = color; g.beginPath(); g.arc(0, 0, r, 0, PI * 2); g.fill(); g.lineWidth = 2.2 * unit; g.lineCap = 'round'; g.strokeStyle = cross ? '#fff' : '#16202e'; g.beginPath(); const e = r * .36;
      if (cross) { g.moveTo(-e, -e); g.lineTo(e, e); g.moveTo(e, -e); g.lineTo(-e, e); } else { g.arc(0, 0, r * .44, -PI * .35, PI * 1.1); g.moveTo(r * .44 * cos(-PI * .35) - e * .9, r * .44 * sin(-PI * .35) - e * .1); g.lineTo(r * .44 * cos(-PI * .35), r * .44 * sin(-PI * .35)); g.lineTo(r * .44 * cos(-PI * .35) + e * .1, r * .44 * sin(-PI * .35) - e * .95); }
      g.stroke(); g.restore();
    }
  }
  // ------------------------------------------------ 손으로 붙이기. x, y는 얼굴 그림의 자리
  function hit(x, y, unit) {
    const k = list[picked];
    if (k) { const p = at(k), a = knob(p, PI / 4), b = knob(p, -PI * 3 / 4), near = 24 * unit; if (hypot(x - b.x, y - b.y) < near) return {i: picked, part: 'off'}; if (hypot(x - a.x, y - a.y) < near) return {i: picked, part: 'turn'}; if (hypot(x - p.x, y - p.y) < p.half) return {i: picked, part: 'body'}; }
    for (let i = list.length - 1; i >= 0; i--) { const p = at(list[i]); if (hypot(x - p.x, y - p.y) < max(p.half * .95, 24 * unit)) return {i, part: 'body'}; }
    return null;
  }
  const local = (f, x, y) => { const c = cos(-f[2]), s = sin(-f[2]), dx = x - f[0], dy = y - f[1]; return [(dx * c - dy * s) / max(.2, f[3]), (dx * s + dy * c) / max(.2, f[4])]; };
  function moveTo(i, x, y) {                                                    // 놓인 곳에서 가장 어울리는 자리에 붙는다
    const k = list[i]; if (!k) return;
    let on = 's', b = (HATS[hat.name] || BELLS), turn = k.r + (spots[k.on] || spots.s)[2];
    for (const e of ['l', 'r']) { const [u, v] = local(spots[e], x, y); if (abs(u) < 62 && abs(v) < 112) on = e; }
    for (const e of ['a', 'b']) if (spots[e]?.[5] > .3) { const [u, v] = local(spots[e], x, y); if (abs(u) < 105 && abs(v) < 72) on = e; }
    if (spots.h) { const [u, v] = local(spots.h, x, y); if (u > b[0] * .86 && u < b[2] * .86 && v > b[1] * .94 && v < b[3]) on = 'h'; }
    const [u, v] = local(spots[on], x, y); Object.assign(k, {on, x: clip(u, -900, 900), y: clip(v, -900, 900), r: turn - spots[on][2]});
  }
  const START = [[-140, -30], [140, -30], [-250, -150], [250, -150], [-186, 262], [186, 262], [0, 40], [-140, 60], [140, 60], [0, -120], [-300, 20], [300, 20]];
  function add(id, now) {
    if (list.length >= MOST || !STICKERS.includes(id)) return -1;
    if (!sheet.src) sheet.src = 'stickers.webp';
    const free = START.find(([x, y]) => list.every(k => { const p = at(k); return hypot(p.x - x, p.y - y) > 70; })) || [Math.random() * 500 - 250, Math.random() * 300 - 150];
    list.push({id, on: 's', x: 0, y: 0, s: 1.1, r: (Math.random() - .5) * .3, born: now}); picked = list.length - 1; moveTo(picked, ...free); said = text(); return picked;
  }
  return {HATS, STICKERS, SETS, MOST, put, toll, strike, tall, follow, drawHat, where, drawStickers, drawOne, need, drawFrame, hit, at, moveTo, add, text,
    get list() { return list; }, get hat() { return hat; }, get picked() { return picked; }, set picked(i) { picked = i; },
    remove(i) { list.splice(i, 1); picked = -1; said = text(); }, clear() { list = []; picked = -1; said = ''; }, keep() { return said = text(); }};
})();
