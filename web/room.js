'use strict';
/* 복스네 집 안. 작은 집의 창문을 누르면 열리는 창이다. 복스는 침대에서 자고, 빨리 여러 번 누르면 깬다. 창과 복스가 어디 있는지는 widget.py가 알려 준다. */
(() => {
const $ = id => document.getElementById(id), body = document.body, {M, sub, dot, unit, hex, mix, clip} = GL3, {sin, cos, abs, max, min, PI, hypot, exp, tan} = Math;
const W = {
  hint: ['Tap Vox quickly to wake it up', '복스를 빨리 여러 번 누르면 깨'], out: ['Vox is out. Call it home', '복스는 지금 밖에 있어. 부르기'], none: ['This PC can\'t draw the 3D room.', '이 PC에서는 3D 방을 그릴 수 없어.'],
  stir: [['Mmnya…', 'Zzz… five more minutes…', 'Mmm…'], ['음냐…', '쿨쿨… 5분만 더…', '으음…']], peek: [['Who is it…', 'Hmm…?'], ['누구야…', '으응…?']], up: ['I\'m up!', '깼다!'], mad: ['HEY!!!', '야!!!'], game: [['One more round!', 'Wait, I\'m winning!', 'Shh, boss fight!'], ['이 판만 하고!', '잠깐, 이기고 있어!', '쉿, 지금 보스전이야!']], look: ['Vox\'s room', '복스네 방'],
};
let ko = document.documentElement.lang === 'ko', eyes = body.dataset.eyes || 'blue', home = house.read(null), G = null;
const t = k => W[k][ko ? 1 : 0], pick = a => a[Math.floor(Math.random() * a.length)], tell = m => (window.chrome?.webview ?? window.webkit?.messageHandlers?.vox)?.postMessage(JSON.stringify(m)), soft = p => { p = clip(p); return p * p * (3 - 2 * p); };
const canvas = $('room'), SKIN = .13;           // 얼굴 그림의 100이 13cm

// ------------------------------------------------ 카메라. 방을 살짝 돌려 볼 수 있다
const cam = {az: 45, el: 31, zoom: 1, side: 0, under: 0, taz: 45, tel: 31, tzoom: 1, tside: 0, tunder: 0, open: 0, shake: 0, at: [1.86, 1.86, 1.02]}, FOV = 24 * PI / 180;
let view, proj, eye, wide = 1, high = 1, now = 0, began = 0;
const ROOM = [[0, 0, -.2], [4, 0, -.2], [0, 4, -.2], [4, 4, -.2], [0, 0, 2.66], [4, 0, 2.66], [0, 4, 2.66]];
function aim(az, el, at, pts, grow, fx = 1, fy = 1, sx = 0, sy = 0) {      // 점들이 다 들어오게 카메라를 놓는다. fx, fy는 화면에서 쓸 수 있는 몫, sx, sy는 옆으로 비키는 만큼
  const d = [cos(az) * cos(el), sin(az) * cos(el), sin(el)], aspect = wide / high, right = unit(GL3.cross([0, 0, 1], d)), up = GL3.cross(d, right), f = tan(FOV / 2); let far = 0;
  for (const p of pts) { const q = sub(p, at), z = dot(q, d); far = max(far, z + abs(dot(q, right)) / (f * aspect * fx), z + abs(dot(q, up)) / (f * fy)); }
  far *= grow; eye = at.map((v, i) => v + d[i] * far); view = M.look(eye, at); proj = M.see(FOV, aspect, max(.2, far - 6), far + 7); proj[8] = sx; proj[9] = sy;
}
function shoot(dt) {
  const k = 1 - exp(-dt * 9); for (const q of ['az', 'el', 'zoom', 'side', 'under']) cam[q] += (cam['t' + q] - cam[q]) * k; cam.shake *= exp(-dt * 5); cam.open = min(1, cam.open + dt / 1.25);
  const o = 1 - (1 - cam.open) ** 3, s = cam.shake, a = cam.side / wide, b = cam.under / high; aim((cam.az + (1 - o) * 16) * PI / 180, (cam.el - (1 - o) * 13) * PI / 180, cam.at.map(v => s > .002 ? v + (Math.random() - .5) * s * .12 : v), ROOM, 1.10 / cam.zoom * (.62 + .38 * o), 1 - a, 1 - b, a, -.045 - b);
}
const flat = p => { const v = M.at(M.mul(proj, view), p); return [(v[0] / v[3] * .5 + .5) * wide, (.5 - v[1] / v[3] * .5) * high]; };
function ray(x, y) { const f = tan(FOV / 2), u = (x / wide * 2 - 1 + proj[8]) * f * wide / high, v = (1 - y / high * 2 + proj[9]) * f, d = [0, 1, 2].map(i => view[i * 4] * u + view[i * 4 + 1] * v - view[i * 4 + 2]); return [eye, unit(d)]; }
function cross(m, box, [o, d]) {                // 빛줄기가 돌려 놓은 상자에 닿는 거리. 안 닿으면 0
  const b = M.back(m), p = M.at(b, o), q = M.at(b, d, 0); let a = 0, z = 1e9; for (let i = 0; i < 3; i++) { const u = (box[i] - p[i]) / (q[i] || 1e-9), v = (box[i + 3] - p[i]) / (q[i] || 1e-9); a = max(a, min(u, v)); z = min(z, max(u, v)); } return a < z ? a : 0;
}

// ------------------------------------------------ 하루의 빛. 창밖의 하늘과 방의 밝기가 PC의 시각을 따라간다
let lampOn = null, glow = 0, sky = {day: 0, dusk: 0};
const {hour, sun} = house;
const night = () => sky.day < .5;
function lights() {
  const {day, dusk} = sky, dark = 1 - day, all = {sky: mix(mix([.24, .25, .43], [.80, .88, 1.05], day), [.62, .45, .52], dusk * .6), ground: mix(mix([.12, .095, .12], [.46, .40, .35], day), [.34, .24, .20], dusk * .6), c1: mix(mix([.40, .41, .62], [1.5, 1.42, 1.3], day), [1.15, .80, .64], dusk * .6), c2: mix(mix([.52, .68, 1.35], [3.3, 2.9, 2.1], day), [3.0, 1.35, .62], dusk * .8)};
  const wall = hex(house.wall(home, eyes)[0]); all.sky = all.sky.map((v, i) => v * (.72 + wall[i] * .9)); all.expo = .98 - .22 * day; all.dark = dark; return all;
}

// ------------------------------------------------ 가구. 칸으로 적힌 자리를 방 안의 자리로 바꾼다
let set = [], lift = null;                      // {id, src(적힌 그대로), at, seen(지금 보이는 자리), turn, ...}. lift: 꾸미면서 들고 있는 것
const CELL = .25;
function lay(h, old) {
  const out = h.things.map((src, i) => {
    const [id, x, y, turn = 0, more] = src, k = house.THINGS[id], was = old.find(o => o.src === src) || (old[i]?.id === id && !h.things.includes(old[i].src) ? old[i] : null), o = {id, src, turn, hop: was?.hop || 0, vhop: was?.vhop || 0, off: was ? was.off : id === 'tv' && night(), up: was?.up || 0};
    if (k.wall) { o.at = turn ? [0, x * CELL, y * CELL] : [x * CELL, 0, y * CELL]; o.turn = turn ? -PI / 2 : 0; o.pic = more ?? 40; o.wall = true; }
    else { const [w, d] = turn % 2 ? [k.size[1], k.size[0]] : k.size; o.at = [(x + w / 2) * CELL, (y + d / 2) * CELL, k.flat ? i * .0015 : 0]; o.turn = turn * PI / 2; o.half = [w * CELL / 2, d * CELL / 2]; o.flat = k.flat; o.small = k.small; o.top = k.top; }
    o.spin = was ? was.spin : o.turn; o.seen = was ? was.seen : null; return o;
  });
  for (const o of out) if (o.small) { const under = out.find(u => u.top && abs(o.at[0] - u.at[0]) < u.half[0] && abs(o.at[1] - u.at[1]) < u.half[1]); o.at[2] = under ? under.top : 0; o.on = under; }
  for (const o of out) if (!o.seen) o.seen = [...o.at]; return out;
}
function furnish() { if (lampOn === null) { sky = sun(hour()); lampOn = night(); } set = lay(home, set); }
function settle(dt) {                           // 옮긴 가구는 제자리로 스르르 가고, 누른 가구는 폴짝 뛴다
  const k = 1 - exp(-dt * 20); for (const o of set) {
    for (let i = 0; i < 3; i++) o.seen[i] += (o.at[i] - o.seen[i]) * k; let turn = (o.turn - o.spin) % (2 * PI); if (turn > PI) turn -= 2 * PI; else if (turn < -PI) turn += 2 * PI; o.spin += turn * k; o.up += ((o.src === lift || lift && o.on?.src === lift ? 1 : 0) - o.up) * k;
    for (let i = 0; i < 3; i++) { o.vhop += (-o.hop * 420 - o.vhop * 13) * dt / 3; o.hop += o.vhop * dt / 3; } if (o.hop < 0 && !o.wall) { o.hop = 0; o.vhop = abs(o.vhop) * .35; }
  }
}
const place = o => { const [x, y, z] = o.seen, u = o.up * .07, side = o.wall ? [abs(sin(o.turn)) * u, abs(cos(o.turn)) * u, 0] : [0, 0, u]; return M.all(M.move(x + side[0], y + side[1], z + side[2] + (o.on ? o.on.hop : 0) * .16 + o.hop * .16), M.rz(o.spin), M.size(1 + o.vhop * -.004, 1 + o.vhop * -.004, 1 + o.vhop * .012)); };
// 가구 하나를 그리는 데 드는 것들. 어항에는 금붕어가 돌고, 시계 바늘은 PC의 시각을 가리킨다
function show(o) {
  const m = place(o), T = now / 1000, lit = o.id === 'pc' || o.id === 'tv', a = [{part: o.id, m, sway: o.id === 'plant' ? 1 : 0, pic: lit ? o.off ? -1 : 1 : o.pic, bare: o.flat, hot: o.up * .22}];
  if (o.id === 'bed') a.push({part: 'quilt', m, puff: vox.v.puff});
  if (o.id === 'fish') { const w = T * .8 + sin(T * .37) * 1.6; a.push({part: 'goldfish', m: M.all(m, M.rz(w), M.move(.066, 0, .128 + sin(T * .9) * .022), M.rz(PI / 2 + sin(T * 7) * .16))}, {part: 'bowl', m, clear: true, bare: true, wall: true}); }
  if (o.id === 'clock') { const h = hour(); a.push({part: 'needle', m: M.all(m, M.ry(-(h % 12) / 12 * 2 * PI), M.size(1.35, 1, .74))}, {part: 'needle', m: M.all(m, M.ry(-(h % 1) * 2 * PI), M.size(.85, 1.04, 1.12))}); }
  return a;
}
const bed = () => set.find(o => o.id === 'bed'), NARROW = {};

// ------------------------------------------------ 복스. 값마다 용수철이 달려서 표정과 몸짓이 이어진다
const REST = {x: 0, y: -.60, z: .855, tip: 52, yaw: 0, roll: 0, wl: 1.36, wr: 1.36, hl: .20, hr: .20, bend: -.17, mad: 0, big: 1, light: .80, hx: .335, hy: -.27, hz: .785, ht: -14, hup: 0, puff: 1, cap: 1};
const POSE = {
  sleep: REST,
  stir: {...REST, hl: .09, hr: .09, wl: 1.2, wr: 1.2, bend: -.22, z: .87, tip: 54, roll: .16, hz: .82, light: .72},
  peek: {...REST, z: .93, tip: 34, yaw: -16, hr: 1.25, wr: 1.0, hl: .15, bend: -.05, light: .95, hz: .83, roll: -.12},
  up: {...REST, z: 1.23, y: -.60, tip: 0, yaw: -38, wl: 1.12, wr: 1.12, hl: 2.25, hr: 2.25, bend: 0, light: 1, hx: .40, hy: -.38, hz: 1.12, ht: 10, puff: .55},
  play: {...REST, x: 0, y: -.05, z: 1.13, tip: 0, yaw: -34, wl: 1.2, wr: 1.2, hl: 2.5, hr: 2.5, bend: 0, light: 1, hx: .24, hy: .40, hz: .80, ht: 0, puff: 0, big: .82},
  mad: {...REST, z: 1.32, y: -.52, tip: 0, yaw: -42, wl: 1.55, wr: 1.55, hl: 1.95, hr: 1.95, bend: 0, mad: 1, light: 1, big: 1.16, hx: .46, hy: -.36, hz: 1.02, ht: 26, puff: .4},
};
const vox = {pose: 'sleep', since: 0, in: false, go: 0, way: 0, taps: [], extra: 0, v: {...REST}, s: Object.fromEntries(Object.keys(REST).map(k => [k, 0]))};
const set_pose = p => { if (vox.pose !== p) { vox.pose = p; vox.since = now; hurry(1600); } };
function spring(to, dt) {
  const n = max(1, Math.ceil(dt / .012)), h = dt / n, stiff = vox.pose === 'sleep' ? 46 : vox.pose === 'mad' || vox.pose === 'up' ? 210 : 120, damp = 2 * Math.sqrt(stiff) * (vox.pose === 'sleep' ? .95 : .62);
  for (let i = 0; i < n; i++) for (const k in vox.v) { vox.s[k] += ((to[k] - vox.v[k]) * stiff - vox.s[k] * damp) * h; vox.v[k] += vox.s[k] * h; }
}
// 눈: 둥근 캡슐을 두툼하게. 화나면 위가 비스듬히 잘린다
const RING = [], NV = 9; for (let q = 0; q < 4; q++) { const a = q === 0 || q === 3 ? 1 : -1, b = q < 2 ? 1 : -1, [c, d] = [[-1, 1], [-1, -1], [1, -1], [1, 1]][q]; for (let k = 0; k <= 9; k++) RING.push([a, b, (q + k / 9) * PI / 2]); for (let k = 1; k < 7; k++) RING.push([a + (c - a) * k / 7, b + (d - b) * k / 7, (q + 1) * PI / 2]); }
const NU = RING.length, FACES = []; for (const o of [0, NU * NV]) { for (let i = 0; i < NV - 1; i++) for (let j = 0; j < NU; j++) { const k = (j + 1) % NU, a = o + i * NU; FACES.push(a + j, a + k, a + NU + k, a + j, a + NU + k, a + NU + j); } for (const e of [0, NV - 1]) for (let j = 1; j < NU - 1; j++) FACES.push(o + e * NU, o + e * NU + j, o + e * NU + j + 1); }
const flesh = new Float32Array(NU * NV * 2 * 8);
function pupils(v) {
  let n = 0; const id = G.head.mats.indexOf('eye'); for (const side of [-1, 1]) {
    const w = max(.06, side < 0 ? v.wl : v.wr), h = max(.06, side < 0 ? v.hl : v.hr), r = min(w, h) / 2, bend = v.bend, cut = clip(v.mad);
    for (let i = 0; i < NV; i++) { const a = -PI / 2 + PI * i / (NV - 1), cv = cos(a), sv = sin(a); for (const [sx, sz, u] of RING) {
      const cu = cos(u), su = sin(u), x = sx * (w / 2 - r) + r * cv * cu; let z = sz * (h / 2 - r) + r * cv * su - bend * (2 * x * x / (w * w / 4) - 1) * .62; const top = h / 2 * (.18 + .72 * x * side / (w / 2)); z -= cut * max(0, z - top);
      flesh.set([side * 1.4 + x, r * sv * .62, z, id, cv * cu, sv, cv * su, clip(z / 2 + .5)], n); n += 8;
    } }
  }
  G.shape('eye', flesh, FACES);
}
function live(dt) {                             // 지금 몸짓에 숨과 떨림을 얹는다
  const u = (now - vox.since) / 1000, T = now / 1000, to = {...POSE[vox.pose]}, breath = sin(T * 1.55);
  if (vox.pose === 'sleep') { to.z += breath * .011; to.hz += breath * .012; to.puff = 1 + breath * .085; to.hl = to.hr = .20 + max(0, sin(T * .37)) ** 40 * .1; }
  if (vox.swap) { to.big = .02; if (u > .36) { vox.swap = 0; vox.desk = vox.next; vox.pose = vox.desk ? 'play' : 'sleep'; vox.since = now; Object.assign(vox.v, POSE[vox.pose], {big: .02}); } }      // 침대와 컴퓨터 사이는 뿅 하고 옮겨 간다
  else if (vox.pose === 'play') { const win = max(0, sin(T * .55)) ** 30; to.x = sin(T * .8) * .035; to.roll = sin(T * 1.3) * .05; to.z += breath * .01 + abs(sin(T * 9)) * .10 * win; to.hz += .22 * win; to.hl = to.hr = 2.5 - max(0, sin(T * 1.9)) ** 60 * 2.3; if (win > .4) { to.bend = .5; to.hl = to.hr = 1.3; } }
  if (vox.pose === 'stir') { to.roll = sin(u * 9) * .20 * exp(-u * 1.1); to.x = sin(u * 9) * .03 * exp(-u * 1.1); to.puff = 1 + sin(u * 9) * .16 * exp(-u); if (u > 1.5) set_pose('sleep'); }
  if (vox.pose === 'peek') { to.yaw += sin(u * 2.2) * 13; to.hr = 1.25 - max(0, sin(u * 4.4)) ** 12 * .9; to.puff = 1 + sin(u * 3) * .06; if (u > 2.5) set_pose('sleep'); }
  if (vox.pose === 'up') { to.z += abs(sin(u * 7.5)) * .09 * exp(-u * 1.2); to.hz += abs(sin(u * 7.5)) * .14 * exp(-u); if (u > 1.15 && !vox.go) leave(false); }
  if (vox.pose === 'mad') { to.x += sin(u * 46) * .022 * max(.25, 1 - u); to.roll = sin(u * 39) * .05; to.hz += max(0, sin(u * 17)) * .16; cam.shake = max(cam.shake, .28 * max(0, 1 - u)); if (u > .1 && Math.random() < dt * 16) puffs.push({x: (Math.random() - .5) * .5, y: 0, z: .26, a: 0, r: .05 + Math.random() * .05}); if (u > 1.7 && !vox.go) leave(true); }
  spring(to, dt);
}
// 컴퓨터 앞의 자리. 가까운 의자에 앉고, 의자가 없으면 화면 앞에 떠 있는다
function station() {
  const pc = set.find(o => o.id === 'pc'); if (!pc) return null; const c = set.filter(o => ['chair', 'bean', 'sofa'].includes(o.id)).map(o => [hypot(o.seen[0] - pc.seen[0], o.seen[1] - pc.seen[1]), o]).sort((a, b) => a[0] - b[0])[0];
  let [x, y] = c && c[0] < 1.4 ? c[1].seen : [0, 0]; const dx = 2 - pc.seen[0], dy = 2 - pc.seen[1], l = hypot(dx, dy) || 1; if (!x) { x = pc.seen[0] + dx / l * .75; y = pc.seen[1] + dy / l * .75; }
  const turn = Math.atan2(pc.seen[1] - y, pc.seen[0] - x) - PI / 2; return {m: M.all(M.move(x, y, 0), M.rz(turn)), turn};
}
const seat = () => vox.desk && station() || {m: bed() ? place(bed()) : M.size(1), turn: bed()?.turn || 0};
const puffs = [];                               // 화나면 머리에서 나는 김
function leave(mad) { vox.go = 1; vox.way = 0; tell({woke: mad ? 'mad' : 'up'}); hurry(2500); }
function arrive() { vox.in = true; vox.desk = house.fun(home) && !!station(); vox.go = -1; vox.way = 1; vox.pose = 'up'; vox.since = now; Object.assign(vox.v, POSE.up, {puff: 0}); hurry(3500); }
function head(v) {                              // 얼굴이 있는 곳. 침대 위거나, 침대와 문 사이를 뛰어가는 중이다
  const b = seat(), B = b.m; let base = M.move(v.x, v.y, v.z), yaw = v.yaw * PI / 180, hop = 0; const p = vox.way;
  if (p > 0) { const a = M.at(B, [v.x, v.y, v.z]), z = [3.35, 4.5, .74], k = soft(p), n = p * 3.2 % 1; hop = 4 * n * (1 - n) * .30 * (p > .02 && p < .98 ? 1 : 0); base = M.move(a[0] + (z[0] - a[0]) * k, a[1] + (z[1] - a[1]) * k, a[2] + (z[2] - a[2]) * min(1, k * 1.7) + hop); const face = Math.atan2(z[1] - a[1], z[0] - a[0]) - PI / 2; return {m: M.all(base, M.rz((yaw + b.turn) * (1 - min(1, p * 5)) + face * min(1, p * 5)), M.rx(v.tip * PI / 180 - .16 * min(1, p * 5)), M.ry(v.roll + sin(p * 20) * .07), M.rz(PI), M.size(SKIN * v.big)), B, out: true}; }
  return {m: M.all(B, base, M.rz(yaw), M.rx(v.tip * PI / 180), M.ry(v.roll), M.rz(PI), M.size(SKIN * v.big)), B, out: false};
}
function person(list) {                         // 눈, 손, 모자를 그릴 것들에 넣는다
  const v = vox.v, b = bed(); if (!b) return null; const B = place(b), h = vox.in ? head(v) : null;
  if (h && v.big > .12) {
    pupils(v); list.push({part: 'eye', m: h.m, bare: true, wall: true});
    for (const [q, name] of [[-1, 'handL'], [1, 'handR']]) {
      const wave = vox.pose === 'play' ? max(0, sin(now / 1000 * 12 + q * 1.7)) * .035 : vox.pose === 'mad' ? sin(now / 1000 * 17 + q) * .05 : sin(now / 1000 * 1.55 + .5) * .006, m = h.out ? M.all(h.m, M.move(q * 1.9, 0, -2.2 + sin(vox.way * 30 + q) * .5), M.size(1 / v.big)) : M.all(h.B, M.move(-q * v.hx, v.hy, v.hz + wave), M.rx(-v.ht * PI / 180), M.rz(PI + q * .12), M.size(SKIN));
      list.push({part: name, m: M.mul(m, M.size(1 / SKIN)), wall: true});
    }
  }
  const worn = h && v.big > .12 && v.cap > .5 && !h.out, c = worn ? M.all(h.m, M.size(1 / SKIN / v.big), M.move(.012, .06 + v.tip * .0024, .115 + min(.095, v.tip * .0019) + max(.02, (v.hl + v.hr) * .25 * SKIN)), M.rx(v.tip * PI / 180 * .80 - .10), M.ry(.10), M.size(1.10)) : M.all(B, M.move(.12, -.82, .815), M.rz(2.6), M.rx(.12), M.size(1.12)); list.push({part: 'cap', m: c, wall: true}); return h;
}

// ------------------------------------------------ 누르기
function hit(x, y, all = true) {                // all이 아니면 복스는 빼고 가구만
  const r = ray(x, y); let best = null, near = 1e9; const v = vox.v;
  if (all && vox.in && !vox.go && vox.desk) { const d = cross(seat().m, [-.42, -.35, .62, .42, .45, 1.55], r); if (d && d < near) { near = d; best = {vox: true}; } }
  else if (all && vox.in && !vox.go && bed()) for (const [box, k] of [[[-.42, -.98, .60, .42, -.34, 1.02 + (v.z - .84) * 1.6], 0], [[-.40, -.34, .55, .40, .92, .93], 0]]) { const d = cross(place(bed()), box, r); if (d && d < near) { near = d; best = {vox: true}; } }
  for (const o of set) { const p = G.parts[o.id === 'fish' ? 'bowl' : o.id]; if (!p) continue; const d = cross(place(o), p.box, r); if (d && d < near - (best?.vox && o.id === 'bed' ? .9 : 0)) { near = d; best = {thing: o}; } } if (best) best.point = r[0].map((q, i) => q + r[1][i] * near); return best;
}
function tap(x, y) {
  const h = hit(x, y); if (!h) return; if (h.vox) { poke(); return; }
  const o = h.thing; if (['lamp', 'floorlamp', 'mushroom'].includes(o.id)) lampOn = !lampOn; if (o.id === 'pc') { window.rig?.open(); return; } if (o.id === 'tv') o.off = !o.off; if (!o.flat) { o.vhop += o.id === 'bed' ? 3 : 6; hurry(1500); }
}
function poke() {                               // 한 번은 잠꼬대, 세 번이면 한쪽 눈, 다섯 번이면 벌떡, 더 누르면 화낸다
  const ms = performance.now(); vox.taps = [...vox.taps.filter(a => ms - a < 2400), ms]; const n = vox.taps.length; hurry(1500); body.classList.remove('hint'); if (vox.go) return;
  if (vox.pose === 'play') { if (n >= 5) { vox.extra = 0; set_pose('up'); speak(t('up')); } else if (n % 2) speak(pick(t('game'))); return; }
  if (vox.pose === 'up') { if (++vox.extra >= 3) { set_pose('mad'); speak(t('mad'), 'mad'); } return; } if (vox.pose === 'mad') return;
  if (n >= 5) { vox.extra = 0; set_pose('up'); speak(t('up')); } else if (n >= 3) { if (vox.pose !== 'peek') speak(pick(t('peek'))); vox.pose = ''; set_pose('peek'); } else { speak(pick(t('stir'))); vox.pose = ''; set_pose('stir'); } vox.s.z += .8; vox.s.puff += 2.4;
}
let down = null; canvas.addEventListener('pointerdown', e => { if (e.button) return; if (room.edit?.down(e)) { canvas.setPointerCapture(e.pointerId); return; } down = {x: e.clientX, y: e.clientY, az: cam.taz, el: cam.tel, far: 0}; canvas.setPointerCapture(e.pointerId); });
canvas.addEventListener('pointermove', e => { if (room.edit?.move(e)) return; if (!down) { if (G?.head && view && !room.edit) { const h = hit(e.clientX, e.clientY); canvas.style.cursor = h && (h.vox || ['lamp', 'floorlamp', 'mushroom', 'pc', 'tv'].includes(h.thing.id)) ? 'pointer' : 'grab'; } return; } const dx = e.clientX - down.x, dy = e.clientY - down.y; down.far = max(down.far, hypot(dx, dy)); if (down.far > 5) { canvas.style.cursor = 'grabbing'; cam.taz = clip(down.az - dx * .16, 14, 76); cam.tel = clip(down.el + dy * .12, 13, 60); hurry(700); } });
canvas.addEventListener('pointerup', e => { if (room.edit?.up(e)) return; const d = down; down = null; canvas.style.cursor = 'grab'; if (d && d.far <= 5 && !room.edit) tap(e.clientX, e.clientY); }); canvas.addEventListener('pointercancel', e => { down = null; room.edit?.up(e, true); });
canvas.addEventListener('wheel', e => { e.preventDefault(); cam.tzoom = clip(cam.tzoom * exp(-e.deltaY * .0011), 1, 2.6); hurry(700); }, {passive: false}); canvas.addEventListener('dblclick', e => { const h = G && hit(e.clientX, e.clientY); if (!h) { Object.assign(cam, {taz: 45, tel: 31, tzoom: 1}); hurry(900); } });

// ------------------------------------------------ 말풍선과 쿨쿨
let hushing = 0; const bubble = $('say'), zz = [...$('zzz').children];
function speak(text, how = '') { bubble.textContent = text; bubble.className = 'on ' + how; clearTimeout(hushing); hushing = setTimeout(() => { bubble.className = how; }, how === 'mad' ? 1500 : 1900); }
function float(h) {
  if (h) { const v = vox.v, tall = 1 - clip(v.tip / 40), q = M.at(h.m, [0, tall * -.2, 3 + tall * 1.9]), [x, y] = flat(q); bubble.style.transform = `translate(${x.toFixed(1)}px,${max(66, y - 14).toFixed(1)}px) translate(-50%,-100%)`; }
  const asleep = h && !h.out && vox.pose === 'sleep' && now - vox.since > 900, a = asleep ? flat(M.at(h.m, [0, 0, 3.1])) : null; zz.forEach((z, i) => { if (!a) { z.style.opacity = 0; return; } const p = (now / 3600 + i / 3) % 1, k = min(1, high / 640); z.style.opacity = (soft(p / .2) * (1 - soft((p - .62) / .38)) * .95).toFixed(3); z.style.transform = `translate(${(a[0] + (16 + p * 46 + sin(p * 9 + i) * 9) * k).toFixed(1)}px,${(a[1] - (10 + p * 118) * k).toFixed(1)}px) scale(${((.55 + p * .75) * k).toFixed(3)}) rotate(${(sin(p * 7 + i) * 9).toFixed(1)}deg)`; });
}

// ------------------------------------------------ 한 장면. 빛은 네 개까지 가구를 비춘다: [높이, 갓이 있는지, 세기, 색, 번지는 크기, 늘 켜져 있는지]
const GLOW = {lamp: [.34, 1, 1, [1, .62, .27], .95], floorlamp: [1.30, 1, 1.25, [1, .64, .30], 1.25], mushroom: [.20, 0, .40, [1, .34, .18], .60], tree: [.95, 0, .26, [1, .66, .34], 1.3, true], garland: [-.03, 0, .22, [1, .66, .36], 1.2, true]};
function compose({shell = true, who = true} = {}) {
  const list = shell ? [{part: 'shell', bare: true, wall: true}, {part: 'window', m: M.all(M.move(0, G.head.window[0], 0), M.rz(-PI / 2)), wall: true}] : []; for (const o of set) list.push(...show(o)); const body_ = who ? person(list) : null;
  const L = lights(), wall = house.wall(home, eyes), ground = house.FLOORS[home.floor], dye = house.DYES[eyes] || house.DYES.blue, q = house.quilt(home, eyes), lp = new Float32Array(16), lc = new Float32Array(12), lk = new Float32Array(4), halos = [], dim = .35 + .65 * L.dark;
  set.filter(o => GLOW[o.id]).sort((a, b) => GLOW[b.id][2] - GLOW[a.id][2]).forEach((o, i) => { const [z, cone, k, c, r, always] = GLOW[o.id], g = always ? .85 : glow, p = [o.seen[0] + (o.wall && o.turn ? .22 : 0), o.seen[1] + (o.wall && !o.turn ? .22 : 0), o.seen[2] + z]; if (i < 4) { lp.set([...p, cone], i * 4); lc.set(c, i * 3); lk[i] = g * k * (.62 + .75 * L.dark); } halos.push([p, r, c.map(v => v * .150 * k ** .6 * g * dim)]); });
  for (const o of set) if (!o.off && (o.id === 'pc' || o.id === 'tv')) halos.push([[o.seen[0], o.seen[1], o.seen[2] + (o.id === 'pc' ? .28 : .76)], o.id === 'pc' ? .5 : .95, [.012, .030, .075].map(v => v * dim * 1.6)]);
  if (body_) { const c = hex(vox.v.mad > .5 ? '#ff2a44' : dye[1]), e = M.at(body_.m, [0, 0, 0]).slice(0, 3); halos.push([e, .62, c.map(x => x * .10 * vox.v.light)]); for (const p of puffs) { const at = M.at(body_.m, [p.x / SKIN, .4, 1.6]); halos.push([[at[0], at[1], at[2] + p.a * .5], p.r * (1 + p.a * 2.2) * 1.6, [.20, .20, .22].map(x => x * (1 - p.a) * min(1, p.a * 8))]); } }
  const red = clip(vox.v.mad), D = [dye[2], dye[1], dye[0]].map((c, i) => mix([1, 3, 5].map(k => parseInt(c.slice(k, k + 2), 16) / 255), [[.72, .02, .10], [1, .16, .26], [1, .45, .42]][i], red).map(x => x * clip(vox.v.light, 0, 1))).flat();
  return [{t: now / 1000, list, view, proj, eye, win: G.head.window, l1: unit([1.5, .62, 1.75]), l2: unit([-1, -.34, .86]), beam: shell ? hex('#ffffff').map((x, i) => L.c2[i] * .011 * (.35 + .65 * max(sky.day, sky.dusk, .55))) : null, halos: shell ? halos : [], light: {...L, day: sky.day, dusk: sky.dusk, winter: [11, 0, 1].includes(new Date().getMonth()) ? 1 : 0, glow, dye: D, pal: palette(q), wallB: hex(wall[1]), floorB: hex(ground[2]), quiltB: hex(house.light(q, .55)), wallK: house.PAPERS.indexOf(home.paper), floorK: ground[0], quiltK: house.PATCH.indexOf(home.patch), lamp: lp, lampc: lc, lampk: lk}}, body_];
}
function still(h, {az = 45, el = 27, at, pts, grow = 1.06, shell = false}, to) {      // 작은 그림 한 장. 방을 그리기 바로 전에 같은 캔버스에 그려서 to(2D 캔버스)로 베껴 간다
  const keep = [home, set, view, proj, eye, sky, glow], k = min(high * .96 / to.height, wide * .96 / to.width), w = to.width * k, d = to.height * k, px = canvas.width / wide; home = h; sky = {day: 1, dusk: 0}; glow = 1; set = lay(h, []); for (const o of set) o.off = false;
  aim(az * PI / 180, el * PI / 180, at, pts, grow, w / wide, d / high); const [scene] = compose({shell, who: false}); if (!shell) { scene.light.c1 = [2.0, 1.95, 1.85]; scene.light.c2 = [0, 0, 0]; scene.light.expo = .95; } G.draw(scene);
  const g = to.getContext('2d'); g.clearRect(0, 0, to.width, to.height); g.drawImage(canvas, (wide - w) / 2 * px, (high - d) / 2 * px, w * px, d * px, 0, 0, to.width, to.height); [home, set, view, proj, eye, sky, glow] = keep;
}

// ------------------------------------------------ 그리기. 아무 일도 없으면 드문드문 그려서 PC가 쉰다
let lively = 0, napping = 0; const hurry = (ms = 900) => { lively = max(lively, performance.now() + ms); if (napping) { clearTimeout(napping); napping = 0; requestAnimationFrame(frame); } };
function frame(ms) {
  const dt = min(.05, (ms - now) / 1000 || .016); now = ms; const px = min(2, devicePixelRatio || 1), w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h || document.hidden || body.classList.contains('rig')) { napping = setTimeout(() => { napping = 0; requestAnimationFrame(frame); }, 400); return; } wide = w; high = h; if (canvas.width !== Math.round(w * px) || canvas.height !== Math.round(h * px)) { canvas.width = Math.round(w * px); canvas.height = Math.round(h * px); }
  sky = sun(hour()); glow += ((lampOn ? 1 : 0) - glow) * (1 - exp(-dt * 11)); shoot(dt); if (vox.in) live(dt); else { spring({...REST, puff: 0}, dt); } puffs.forEach(p => { p.a += dt * 1.5; }); while (puffs[0]?.a > 1) puffs.shift();
  if (vox.go > 0) { vox.way = min(1, vox.way + dt / 1.05); if (vox.way >= 1) { vox.in = false; vox.go = 0; vox.way = 0; vox.pose = 'sleep'; } } else if (vox.go < 0) { vox.way = max(0, vox.way - dt / 1.05); if (!vox.way) { vox.go = 0; set_pose(vox.desk ? 'play' : 'sleep'); } }
  settle(dt); room.before?.(); const [scene, body_] = compose(); if (room.marks) scene.list.push(...room.marks()); G.draw(scene); room.after?.();
  float(body_); if (!began) { began = ms; body.classList.add('on'); }
  if (ms < lively || down || room.edit || cam.open < 1 || vox.go || !['sleep'].includes(vox.pose) || abs(cam.taz - cam.az) > .05) requestAnimationFrame(frame); else napping = setTimeout(() => { napping = 0; requestAnimationFrame(frame); }, 30);
}
const COLOR = {wood: ['#9a6236', .52], wood2: ['#7d4c28', .55], cream: ['#efe3cc', .8], sheet: ['#f5f6fb', .85], trim: ['#eadfcb', .5], cap: ['#d9cdb8', .6], gold: ['#e2ab45', .22], glaze: ['#e8e6e0', .2], shade: ['#ffcf86', .9], bulb: ['#fff1d0', .6], leaf: ['#2f9b5f', .45], leaf2: ['#58c482', .45], stem: ['#3f8a55', .6], pot: ['#cf6d47', .7], soil: ['#3d281c', .95], fluff: ['#f3f1fb', .95], hand: ['#0a0c14', .5], side: ['#4b2f1d', .6], pic: ['#262a4c', .6], sky: ['#0d1b45', 1], eye: ['#ffffff', 1],
  dark: ['#1b202c', .34], metal: ['#99a3b6', .26], white: ['#eef1f7', .36], red: ['#e0374a', .34], blue: ['#3f86f0', .3], orange: ['#ff8a2b', .3], orange2: ['#ffab55', .5], sand: ['#e3cb95', .9], coral: ['#ff8d7a', .7], weed: ['#2ea862', .6], cactus: ['#48a865', .7], bloom: ['#ff7fb4', .6], book1: ['#d8594f', .6], book2: ['#4a86e0', .6], book3: ['#f3b53f', .6], book4: ['#4db281', .6], pine: ['#23804b', .8], light: ['#ffffff', .4], berry: ['#ee3249', .5], seed: ['#ffdf8c', .5], calyx: ['#49b35d', .7], shroom: ['#ea4132', .4], dots: ['#fff3e2', .6], porthole: ['#59c3ff', .12], fur: ['#c08a5b', .97], fur2: ['#efd9b8', .97], glass: ['#e8f6ff', .04], water: ['#8fd2ff', .05], screen: ['#10141f', .2], tele: ['#10141f', .2], mark: ['#37e28b', 1]};
let pal = null, palFor = '';
function palette(q) {
  const wall = house.wall(home, eyes), key = q + wall[0] + home.floor; if (key === palFor) return pal; palFor = key; pal = new Float32Array(G.head.mats.length * 4); const deep = c => hex(c).map(v => v * .62);
  G.head.mats.forEach((n, i) => { const c = n === 'wall' ? [hex(wall[0]), .9] : n === 'floor' ? [hex(house.FLOORS[home.floor][1]), .4] : n === 'quilt' || n === 'curtain' ? [hex(q), .9] : n === 'quilt2' ? [hex(house.light(q, .45)), .9] : n === 'rug1' ? [hex(house.light(q, .28)), .95] : n === 'rug2' ? [hex(q), .95] : n === 'rug3' ? [deep(q), .95] : n === 'soft' ? [hex(house.light(q, .18)), .9] : n === 'bean' ? [hex(house.light(q, .10)), .8] : n === 'sofa' || n === 'sofa2' ? [mix(hex(q), hex('#98a0b8'), .62).map(v => v * (n === 'sofa' ? .80 : 1.02)), .92] : [hex((COLOR[n] || ['#ff00ff'])[0]), (COLOR[n] || [0, .6])[1]]; pal.set([...c[0], c[1]], i * 4); }); return pal;
}

// ------------------------------------------------ VOX가 알려 주는 것
window.where = (at, quick) => {                 // 복스가 집에 있는지. widget.py가 부른다
  const inside = at === 'home'; if (inside && !vox.in) { if (quick || !began) { vox.in = true; vox.go = 0; vox.way = 0; vox.desk = house.fun(home) && !!station(); vox.pose = vox.desk ? 'play' : 'sleep'; Object.assign(vox.v, POSE[vox.pose]); } else arrive(); if (!localStorage.hinted) setTimeout(() => { if (vox.in) { body.classList.add('hint'); $('hint').textContent = t('hint'); } }, 1800); }
  else if (!inside && vox.in && !vox.go) { if (vox.pose === 'sleep' || vox.pose === 'play') { set_pose('up'); vox.go = 1; vox.way = 0; } }
  body.classList.toggle('out', !inside); if (!inside) { $('hint').textContent = t('out'); $('hint').onclick = () => { if (body.classList.contains('out')) tell({knock: true}); }; }
  hurry(1500);
};
function told(m) {
  if (m.talk) { window.rig?.heard(m.talk); return; } if (m.eyes) { eyes = m.eyes; body.dataset.eyes = eyes; } if ('lang' in m) { ko = m.lang === 'ko'; document.documentElement.lang = m.lang; canvas.setAttribute('aria-label', t('look')); room.told?.(); } if ('home' in m && !room.edit) { home = house.read(m.home); furnish(); } hurry();
}
const room = window.room = {canvas, cam, hit, ray, flat, still, furnish, hurry, tell, get G() { return G; }, get ko() { return ko; }, get eyes() { return eyes; }, get wide() { return wide; }, get high() { return high; }, get set() { return set; }, get home() { return home; }, set home(h) { home = h; furnish(); hurry(1500); }, set lift(t) { lift = t; }, paint(name, c) { const i = G.head.mats.indexOf(name); if (pal && i >= 0) pal.set(c, i * 4); }, edit: null, before: null, marks: null, after: null, told: null};
async function start() {
  // 처음 켤 때 그래픽 쪽이 한 번 새로 뜨면서 그림판을 잃어버리기도 한다. 그러면 까만 창만 남으니 처음부터 다시 그린다
  let lost = false; const again = () => { const n = +(sessionStorage.again || 0); if (lost || n >= 4) return; lost = true; sessionStorage.again = n + 1; setTimeout(() => location.reload(), 300 * (n + 1)); };
  canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); again(); });
  G = GL3.make(canvas); if (!G) { body.classList.add('none'); $('hint').textContent = t('none'); return; } furnish();
  const pics = new Image(); pics.src = 'stickers.webp'; await Promise.all([G.load('room.bin'), pics.decode()]); G.picture(pics); if (canvas.getContext('webgl2').isContextLost()) { again(); return; } setTimeout(() => { if (!lost) sessionStorage.again = 0; }, 8000); tell({room: true}); requestAnimationFrame(frame);
}
// 잘 때와 놀 때가 바뀌면 자리를 옮긴다
setInterval(() => { if (!vox.in || vox.go || vox.swap || !['sleep', 'play'].includes(vox.pose)) return; const want = house.fun(home) && !!station(); if (want !== !!vox.desk) { vox.next = want; vox.swap = 1; vox.since = now; hurry(2500); } }, 1500);
start(); if (location.search.includes('home')) window.where('home', true);
const feed = new EventSource('talks'); feed.onmessage = e => told(JSON.parse(e.data));
})();
