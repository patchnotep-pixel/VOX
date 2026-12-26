'use strict';
/* 복스네 집 꾸미기. 붓 단추를 누르면 옆에 판이 열린다. 가구는 끌어서 칸에 맞춰 놓고, 벽지와 바닥과 이불과 지붕은 눌러서 고른다. 바꿀 때마다 저절로 저장되고 되돌릴 수 있다. 방은 room.js가 그린다. */
(() => {
const room = window.room, {THINGS, MOST, WALLS, PAPERS, FLOORS, QUILTS, PATCH, ROOFS, SETS, DYES} = house, {M, hex} = GL3, $ = id => document.getElementById(id), {min, max, abs, round, hypot, PI} = Math, body = document.body, SIDE = 25.6, CELL = .25, N = 16, HIGH = 10.2;
const W = {
  deco: ['Decorate', '꾸미기'], done: ['Done', '다 했어'], undo: ['Undo', '되돌리기'], turn: ['Turn', '돌리기'], pic: ['Change the picture', '그림 바꾸기'], away: ['Put away', '치우기'], full: ['There\'s no room for that!', '놓을 자리가 없어!'], bed: ['Vox needs its bed!', '침대는 복스가 자야 해서 못 치워!'], most: ['The house is full!', '집이 꽉 찼어!'], drop: ['Drop here to put it away', '여기에 놓으면 치워져'], tip: ['Drag things to move them', '가구를 끌어서 옮겨 봐'],
  things: ['Furniture', '가구'], wall: ['Walls', '벽지'], floor: ['Floor', '바닥'], quilt: ['Blanket', '이불'], roof: ['Roof', '지붕'], art: ['Pictures', '그림'], sets: ['Ready rooms', '한 번에'], color: ['Colour', '색'], pattern: ['Pattern', '무늬'], both: ['The little house on your desktop changes too.', '바탕화면의 작은 집도 같이 바뀌어.'],
  bed_: ['Bed', '침대'], sofa: ['Sofa', '소파'], bean: ['Beanbag', '빈백'], chair: ['Chair', '의자'], desk: ['Desk', '책상'], pc: ['Computer', '컴퓨터'], tv: ['Game console', '게임기'], stand: ['Nightstand', '협탁'], shelf: ['Bookshelf', '책장'], lamp: ['Small lamp', '작은 조명'], floorlamp: ['Floor lamp', '긴 조명'], mushroom: ['Mushroom lamp', '버섯 조명'], fish: ['Fishbowl', '어항'], plant: ['Plant', '화분'], cactus: ['Cactus', '선인장'], teddy: ['Teddy bear', '곰 인형'], berry: ['Strawberry cushion', '딸기 쿠션'], rocket: ['Rocket', '로켓'], tree: ['Christmas tree', '트리'], gift: ['Present', '선물'], rug: ['Round rug', '동그란 깔개'], mat: ['Long rug', '긴 깔개'], frame: ['Picture', '액자'], clock: ['Clock', '시계'], garland: ['String lights', '꼬마전구'],
  start: ['First room', '처음 방'], sberry: ['Strawberry room', '딸기 방'], forest: ['Forest room', '숲속 방'], space: ['Space room', '우주 방'], winter: ['Christmas room', '크리스마스 방'],
};
const t = k => W[k][room.ko ? 1 : 0], TABS = ['sets', 'things', 'wall', 'floor', 'quilt', 'roof', 'art'];
const ICON = {brush: '<path d="M14.5 4.5 20 10l-7.6 7.1a2 2 0 0 1-2.8 0l-2.2-2.2a2 2 0 0 1 0-2.8zM7 15.5c-1.900.2-2.700 1.400-2.900 2.700-.1.8-.6 1.300-1.300 1.600 2.300 1.100 5.500.700 6.200-2.300"/>', undo: '<path d="M8.500 5 4 9.500 8.500 14M4.500 9.500H14a5.500 5.500 0 0 1 0 11h-3"/>', turn: '<path d="M20 12a8 8 0 1 1-2.500-5.800M20 3.500v4.300h-4.300"/>', pic: '<rect x="3.500" y="4.500" width="17" height="15" rx="3"/><circle cx="9" cy="10" r="1.700"/><path d="m4.500 17.500 4.800-4 3.200 2.600 3-3 4.500 4"/>', away: '<path d="M4.500 7h15M9.500 7V4.500h5V7M6.500 7l.9 12.500h9.200L17.500 7M10.300 11v5M13.700 11v5"/>', done: '<path d="m5 12.500 4.700 4.700L19 7.500"/>'};
const icon = k => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[k]}</svg>`;
const make = (tag, name, to, text) => { const e = document.createElement(tag); if (name) e.className = name; if (tag === 'button') e.type = 'button'; if (text !== undefined) e.textContent = text; to?.append(e); return e; }, sign = (b, k) => { b.title = t(k); b.setAttribute('aria-label', t(k)); };
let on = false, tab = 'things', sel = null, grab = null, past = [], jobs = [], saving = 0;
const all = () => room.home.things, of = src => room.set.find(o => o.src === src);

// ------------------------------------------------ 칸. 자리가 맞는지는 여기서만 정한다
const rect = s => { const k = THINGS[s[0]]; if (k.wall) { const [w, h] = k.wall; return [s[1] - w / 2, s[2] - h / 2, s[1] + w / 2, s[2] + h / 2]; } const [w, h] = s[3] % 2 ? [k.size[1], k.size[0]] : k.size; return [s[1], s[2], s[1] + w, s[2] + h]; };
const mid = r => [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2], meet = (a, b, e = .02) => a[0] < b[2] - e && a[2] > b[0] + e && a[1] < b[3] - e && a[3] > b[1] + e, within = (r, [x, y]) => x > r[0] && x < r[2] && y > r[1] && y < r[3];
const under = s => THINGS[s[0]].small ? all().find(u => u !== s && THINGS[u[0]].top && within(rect(u), mid(rect(s)))) : null;
const kids = s => THINGS[s[0]].top ? all().filter(u => u !== s && under(u) === s) : [];
function fits(s, skip = []) {
  const k = THINGS[s[0]], r = rect(s), rest = all().filter(u => u !== s && !skip.includes(u));
  if (k.wall) { if (r[0] < 0 || r[2] > N || r[1] < .8 || r[3] > HIGH || s[3] && r[0] < 13.2 && r[2] > 5.7 && r[1] < 9.4 && r[3] > 3) return false; return !rest.some(u => THINGS[u[0]].wall && !u[3] === !s[3] && meet(r, rect(u))); }      // 창문 자리에는 못 건다
  if (r[0] < -.01 || r[1] < -.01 || r[2] > N + .01 || r[3] > N + .01) return false; if (k.flat) return true; const deck = k.small && under(s);
  if (deck) { const q = rect(deck); return r[0] > q[0] - .3 && r[1] > q[1] - .3 && r[2] < q[2] + .3 && r[3] < q[3] + .3 && !rest.some(u => THINGS[u[0]].small && under(u) === deck && meet(r, rect(u), .3)); }
  return !rest.some(u => { const z = THINGS[u[0]]; return !z.wall && !z.flat && !(z.small && under(u)) && meet(r, rect(u), z.small || k.small ? .3 : .02); });
}
const snap = (v, q) => round(v / q) * q, clamp = (v, a, b) => max(a, min(b, v));

// ------------------------------------------------ 바꾸기, 되돌리기, 저장
function changed(before) { if (before === JSON.stringify(room.home)) return; past.push(before); if (past.length > 60) past.shift(); fresh(); clearTimeout(saving); saving = setTimeout(save, 350); }
function save() { saving = 0; fetch('do', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({do: 'home', home: room.home}), keepalive: true}).catch(() => {}); }
function change(fn) { const before = JSON.stringify(room.home); fn(room.home); room.home = room.home; changed(before); }
function undo() { if (!past.length || grab) return; sel = null; room.home = house.read(JSON.parse(past.pop())); clearTimeout(saving); saving = setTimeout(save, 350); fresh(); }
function fresh() { $('undo').disabled = !past.length; for (const b of $('wares').querySelectorAll('[data-k]')) b.classList.toggle('on', String(room.home[b.dataset.k]) === b.dataset.v); room.hurry(1500); }
let noting = 0; function note(k) { $('note').textContent = t(k); $('note').className = 'on'; clearTimeout(noting); noting = setTimeout(() => { $('note').className = ''; }, 2200); }
function choose(s) { sel = s; $('tools').querySelector('.pic').hidden = s?.[0] !== 'frame'; $('tools').querySelector('.turn').hidden = !s || !!THINGS[s[0]].wall; $('tools').querySelector('.away').hidden = s?.[0] === 'bed'; $('tools').classList.toggle('on', !!s); }

function add(name, more) {                      // 빈자리를 찾아 놓는다. 작은 것은 가구 위부터 본다
  if (all().length >= MOST) { note('most'); return null; } const k = THINGS[name], s = more === undefined ? [name, 0, 0, 0] : [name, 0, 0, 0, more], spots = [];
  if (k.wall) for (const side of [0, 1]) for (let y = 5; y < HIGH; y += .5) for (let x = k.wall[0] / 2; x <= N - k.wall[0] / 2; x += .5) spots.push([x, y, side, abs(y - (name === 'garland' ? 8.6 : 6.2)) * 2 + abs(x - 11) * .4 + side * 3]);
  else { const [w, h] = k.size; if (k.small) for (const u of all()) if (THINGS[u[0]].top) { const [a, b, c, d] = rect(u); for (let x = a; x + w <= c + .01; x += .5) for (let y = b; y + h <= d + .01; y += .5) spots.push([x, y, u[3] || 0, -9 + hypot(x + w / 2 - (a + c) / 2, y + h / 2 - (b + d) / 2)]); } for (let x = 0; x <= N - w; x++) for (let y = 0; y <= N - h; y++) spots.push([x, y, 0, k.flat ? hypot(x + w / 2 - 10, y + h / 2 - 10) : hypot(x + w / 2 - 9.500, y + h / 2 - 9.500) + (y === 0 || x === 0 ? -1.500 : 0)]); }
  all().push(s); for (const [x, y, side] of spots.sort((a, b) => a[3] - b[3])) { s[1] = x; s[2] = y; s[3] = side; if (fits(s)) return s; } all().pop(); return null;
}
function place(name, more) { let s = null; const before = JSON.stringify(room.home); s = add(name, more); if (!s) { if (all().length < MOST) note('full'); return; } room.home = room.home; const o = of(s); if (o) { if (o.wall) o.up = 1.500; else o.seen[2] += .6; o.vhop = 0; } changed(before); choose(s); }
function drop(s) { if (!s) return; if (s[0] === 'bed') { note('bed'); return; } const gone = [s, ...kids(s)]; choose(null); change(h => { h.things = h.things.filter(u => !gone.includes(u)); }); }      // 위에 있던 것도 같이 치운다

function turn(s) {
  if (!s || THINGS[s[0]].wall) return; const before = JSON.stringify(room.home), was = s.slice(), mine = kids(s), old = mine.map(u => u.slice()), [cx, cy] = mid(rect(s)), k = THINGS[s[0]];
  s[3] = ((s[3] || 0) + 1) % 4; const [w, h] = s[3] % 2 ? [k.size[1], k.size[0]] : k.size, q = k.small ? .5 : 1, X = snap(cx - w / 2 - .01, q), Y = snap(cy - h / 2 - .01, q); let ok = false;
  const carry = () => mine.forEach((u, i) => { const [a, b] = mid(rect(old[i])), c = THINGS[u[0]].size, [nx, ny] = mid(rect(s)); u[3] = ((old[i][3] || 0) + 1) % 4; const [uw, uh] = u[3] % 2 ? [c[1], c[0]] : c; u[1] = snap(nx - (b - cy) - uw / 2, .5); u[2] = snap(ny + (a - cx) - uh / 2, .5); });
  find: for (let far = 0; far <= 4; far++) for (let i = -far; i <= far; i++) for (let j = -far; j <= far; j++) { if (max(abs(i), abs(j)) !== far) continue; s[1] = X + i * q; s[2] = Y + j * q; if (fits(s, mine)) { carry(); ok = true; break find; } }
  if (!ok) { s.splice(0, s.length, ...was); mine.forEach((u, i) => u.splice(0, u.length, ...old[i])); const o = of(s); if (o) o.vhop += 5; note('full'); } room.home = room.home; changed(before); if (ok) { const o = of(s); if (o) o.vhop += 3; }
}

// ------------------------------------------------ 끌기
const overPanel = e => { const r = $('deco').getBoundingClientRect(); return e.clientX > r.left && e.clientX < r.right && e.clientY > r.top && e.clientY < r.bottom; };
function take(s, e, point, before = JSON.stringify(room.home)) { const o = of(s); grab = {s, x: e.clientX, y: e.clientY, far: 0, live: false, ok: true, before, was: s.slice(), mine: kids(s).map(u => [u, u[1] - s[1], u[2] - s[2]]), h: point ? max(0, point[2] - o.at[2]) : 0, d: point ? point.map((v, i) => v - o.at[i]) : [0, 0, 0]}; if (o?.wall) grab.d[2] = point ? point[2] - o.at[2] : 0; }
function haul(e) {
  const g = grab, s = g.s, k = THINGS[s[0]]; g.far = max(g.far, hypot(e.clientX - g.x, e.clientY - g.y)); if (g.far < 5 && !g.live) return; if (!g.live) { g.live = true; room.lift = s; choose(null); body.classList.add('hold'); }
  const [a, d] = room.ray(e.clientX, e.clientY), on_ = z => { const r = (z - a[2]) / d[2]; return [(a[0] + d[0] * r - g.d[0]) / CELL, (a[1] + d[1] * r - g.d[1]) / CELL]; };
  if (k.wall) { const r = -a[1] / d[1], x = a[0] + d[0] * r, side = x < .02 ? 1 : 0, r2 = -a[0] / d[0], u = side ? a[1] + d[1] * r2 - (s[3] ? g.d[1] : g.d[0]) : x - (s[3] ? g.d[1] : g.d[0]), z = a[2] + d[2] * (side ? r2 : r) - g.d[2], [w, h] = k.wall; if (side !== (s[3] || 0)) g.d[0] = g.d[1] = 0; s[3] = side; s[1] = clamp(snap(u / CELL, .5), w / 2, N - w / 2); s[2] = clamp(snap(z / CELL, .5), h / 2 + .8, HIGH - h / 2); }
  else {
    const [w, h] = s[3] % 2 ? [k.size[1], k.size[0]] : k.size, q = k.small ? .5 : 1; let c = null; if (k.small) for (const u of all().filter(u => u !== s && THINGS[u[0]].top).sort((u, v) => THINGS[v[0]].top - THINGS[u[0]].top)) { const p = on_(THINGS[u[0]].top + g.h), r = rect(u); if (within(r, p)) { c = [clamp(p[0], r[0] + w / 2, max(r[0] + w / 2, r[2] - w / 2)), clamp(p[1], r[1] + h / 2, max(r[1] + h / 2, r[3] - h / 2))]; break; } }
    c = c || on_(g.h); s[1] = clamp(snap(c[0] - w / 2, q), 0, N - w); s[2] = clamp(snap(c[1] - h / 2, q), 0, N - h); for (const [u, x, y] of g.mine) { u[1] = s[1] + x; u[2] = s[2] + y; }
  }
  g.ok = fits(s, g.mine.map(m => m[0])); g.out = overPanel(e); body.classList.toggle('bin', g.out && !g.made); room.furnish(); room.canvas.style.cursor = 'grabbing';
}
function let_(cancel) {
  const g = grab; grab = null; room.lift = null; body.classList.remove('hold', 'bin'); room.canvas.style.cursor = ''; if (!g.live) { choose(g.made ? null : sel === g.s ? null : g.s); return; }
  if (g.out && !cancel) { if (g.made || g.s[0] !== 'bed') { const gone = [g.s, ...g.mine.map(m => m[0])]; room.home.things = all().filter(u => !gone.includes(u)); room.home = room.home; if (!g.made) changed(g.before); return; } note('bed'); }
  if (!g.ok || cancel || g.out) { if (g.made) { room.home.things = all().filter(u => u !== g.s); room.home = room.home; if (!cancel) note('full'); return; } g.s.splice(0, g.s.length, ...g.was); for (const [u, x, y] of g.mine) { u[1] = g.s[1] + x; u[2] = g.s[2] + y; } room.home = room.home; choose(g.s); return; }
  const o = of(g.s); if (o && !o.wall) o.vhop -= 1; room.home = room.home; changed(g.before); choose(g.s);
}
const edit = {
  down(e) { const h = room.hit(e.clientX, e.clientY, false); if (!h) { choose(null); return false; } take(h.thing.src, e, h.point); return true; },
  move(e) { if (grab) { haul(e); return true; } const h = room.hit(e.clientX, e.clientY, false); if (!e.buttons) room.canvas.style.cursor = h ? 'grab' : ''; return !e.buttons; },
  up(e, cancel) { if (!grab) return false; let_(cancel); return true; },
};

// ------------------------------------------------ 놓일 자리 표시와, 고른 가구 위의 단추
const EDGE = .020, LINES = []; for (let i = 0; i < 4; i++) LINES.push(i * 4, i * 4 + 1, i * 4 + 2, i * 4, i * 4 + 2, i * 4 + 3);
room.marks = () => {
  const s = grab?.live ? grab.s : sel, o = on && s && of(s); if (!o || grab?.out) return []; const wall = !!o.wall, k = THINGS[s[0]], [a, b] = wall ? k.wall.map(v => v * CELL / 2) : o.half, id = room.G.head.mats.indexOf('mark'), v = [], q = (x0, y0, x1, y1) => { for (const [x, y] of [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]) v.push(x, y, 0, id, 0, 0, 1, 0); }, e = EDGE;
  q(-a, -b, a, -b + e); q(-a, b - e, a, b); q(-a, -b + e, -a + e, b - e); q(a - e, -b + e, a, b - e); room.G.shape('mark', new Float32Array(v), LINES); room.paint('mark', [...hex(grab?.live ? grab.ok ? '#37e28b' : '#ff4d5e' : '#ffffff'), 1]);
  const [x, y, z] = o.at, m = wall ? M.all(M.move(x + (s[3] ? .012 : 0), y + (s[3] ? 0 : .012), z), M.rz(o.turn), M.rx(PI / 2)) : M.move(x, y, z + (o.on ? .006 : .024)); return [{part: 'mark', m, bare: true, wall: true}];
};
room.after = () => {
  const o = on && sel && !grab && of(sel), T = $('tools'); if (!o) return; const p = room.G.parts[o.id === 'fish' ? 'bowl' : o.id]?.box, top = p ? p[5] : .3, [x, y] = room.flat([o.seen[0], o.seen[1], o.seen[2] + top + .1]); T.style.transform = `translate(${clamp(x, 90, room.wide - 90).toFixed(1)}px,${max(58, y).toFixed(1)}px) translate(-50%,-100%)`;
};
room.before = () => { for (let i = 0; i < 2 && jobs.length; i++) { const j = jobs.shift(); if (j.to.isConnected) j.go(); } if (jobs.length) room.hurry(200); };

// ------------------------------------------------ 판. 그림은 방을 그리는 엔진으로 하나씩 찍는다
const draw = (to, go) => jobs.push({to, go}), sheet = new Image(), houses = new Image(); sheet.src = 'stickers.webp'; houses.src = 'home.webp';
function tile(to, w, h, label, click, k, v) { const b = make('button', 'ware', to), c = make('canvas', '', b), px = min(2, devicePixelRatio || 1); c.width = round(w * px); c.height = round(h * px); if (label) make('span', '', b, label); else b.classList.add('bare'); b.onclick = click; if (k) { b.dataset.k = k; b.dataset.v = v; } return [b, c]; }
function snapThing(to, name, h = room.home) {
  const k = THINGS[name], p = room.G.parts[name === 'fish' ? 'bowl' : name].box, s = k.wall ? [name, 8, 5, 0] : [name, 8 - k.size[0] / 2, 8 - k.size[1] / 2, 0], at = k.wall ? [2, 0, 1.25] : [2, 2, 0], c = [0, 1, 2].map(i => at[i] + (p[i] + p[i + 3]) / 2), pts = []; for (let i = 0; i < 8; i++) pts.push([0, 1, 2].map(j => at[j] + p[j + (i >> j & 1) * 3]));
  room.still({...h, things: [s]}, {at: c, pts, az: k.wall ? 62 : 45, el: k.flat ? 38 : 24, grow: 1.12}, to);
}
const row = (to, title) => { make('h3', '', to, title); return make('div', 'dots', to); }, dots = (to, k, list, color) => { for (const n of list) { const b = make('button', 'dot', to); b.dataset.k = k; b.dataset.v = n; b.style.setProperty('--c', color(n)); if (n === 'eyes') b.classList.add('eyes'); b.setAttribute('aria-label', n); b.onclick = () => { change(h => { h[k] = n; }); if (k !== 'roof') again(); else roofs(); }; } };
let againAt = 0; const again = () => { clearTimeout(againAt); againAt = setTimeout(() => { if (on && ['wall', 'quilt'].includes(tab)) for (const c of $('wares').querySelectorAll('canvas')) c.redo?.(); }, 60); };
function roofs() { const c = $('wares').querySelector('canvas'); if (!c) return; const g = c.getContext('2d'), w = 400, h = 380, cold = [11, 0, 1].includes(new Date().getMonth()) ? 1 : 0, r = Object.assign(document.createElement('canvas'), {width: w, height: h}), q = r.getContext('2d'); q.drawImage(houses, cold * w, 2 * h, w, h, 0, 0, w, h); q.globalCompositeOperation = 'source-in'; q.fillStyle = house.light(house.roof(room.home, room.eyes), .08); q.fillRect(0, 0, w, h); g.globalCompositeOperation = 'source-over'; g.clearRect(0, 0, w, h); g.drawImage(houses, w, cold * h, w, h, 0, 0, w, h); g.globalCompositeOperation = 'multiply'; g.drawImage(r, 0, 0); }
const PAGE = {
  things(to) {
    const box = make('div', 'rows', to); for (const name of Object.keys(THINGS)) { if (name === 'bed') continue; const [b, c] = tile(box, 84, 70, t(name), () => { if (!b.pulled) place(name); b.pulled = false; }); draw(c, () => snapThing(c, name)); pull(b, name); }
  },
  wall(to) { dots(row(to, t('color')), 'wall', Object.keys(WALLS), n => n === 'eyes' ? DYES[room.eyes][1] : WALLS[n][1]); make('h3', '', to, t('pattern')); const box = make('div', 'rows', to); for (const p of PAPERS) { const [, c] = tile(box, 84, 74, '', () => change(h => { h.paper = p; }), 'paper', p); c.redo = () => draw(c, () => room.still({...room.home, paper: p, things: []}, {az: 90, el: 0, at: [2.7, 0, 1.45], pts: [[2.2, 0, 1], [3.2, 0, 1.9]], grow: 1, shell: true}, c)); c.redo(); } },
  floor(to) { const box = make('div', 'rows', to); for (const f of Object.keys(FLOORS)) { const [, c] = tile(box, 84, 74, '', () => change(h => { h.floor = f; }), 'floor', f); draw(c, () => room.still({...room.home, floor: f, things: []}, {az: 45, el: 58, at: [2.3, 2.3, 0], pts: [[1.7, 1.7, 0], [2.9, 2.9, 0], [1.7, 2.9, 0], [2.9, 1.7, 0]], grow: .78, shell: true}, c)); } },
  quilt(to) { dots(row(to, t('color')), 'quilt', Object.keys(QUILTS), n => n === 'eyes' ? DYES[room.eyes][1] : QUILTS[n]); make('h3', '', to, t('pattern')); const box = make('div', 'rows two', to); for (const p of PATCH) { const [, c] = tile(box, 128, 96, '', () => change(h => { h.patch = p; }), 'patch', p); c.redo = () => draw(c, () => snapThing(c, 'bed', {...room.home, patch: p})); c.redo(); } },
  roof(to) { dots(row(to, t('color')), 'roof', Object.keys(ROOFS), n => n === 'eyes' ? DYES[room.eyes][1] : ROOFS[n]); const c = make('canvas', 'roofs', to); c.width = 400; c.height = 380; make('p', 'tip', to, t('both')); houses.decode().then(roofs, () => {}); },
  art(to) { const box = make('div', 'rows five', to); for (let i = 0; i < 50; i++) { const [b, c] = tile(box, 46, 46, '', () => { if (sel?.[0] === 'frame') { const s = sel; change(() => { s[4] = i; }); const o = of(s); if (o) o.vhop += 4; } else if (!b.pulled) place('frame', i); b.pulled = false; }); pull(b, 'frame', i); b.setAttribute('aria-label', String(i + 1)); sheet.decode().then(() => { const k = sheet.naturalWidth / 10; c.getContext('2d').drawImage(sheet, i % 10 * k, Math.floor(i / 10) * k, k, k, 0, 0, c.width, c.height); }, () => {}); } },
  sets(to) { const box = make('div', 'rows two', to); for (const n of Object.keys(SETS)) { const [, c] = tile(box, 128, 112, t(n === 'berry' ? 'sberry' : n), () => { choose(null); const before = JSON.stringify(room.home); room.home = house.read(JSON.parse(JSON.stringify(SETS[n]))); room.set.forEach((o, i) => { if (o.wall) return; o.seen = [...o.at]; o.seen[2] += .25 + (i % 5) * .09; }); changed(before); }); draw(c, () => room.still(house.read(SETS[n]), {at: [1.86, 1.86, 1.1], pts: [[0, 0, -.2], [4, 0, -.2], [0, 4, -.2], [4, 4, -.2], [0, 0, 2.66], [4, 0, 2.66], [0, 4, 2.66]], el: 31, grow: 1.02, shell: true}, c)); } },
};
function pull(b, name, more) {                     // 판에서 바로 끌어내기
  let from = null; b.addEventListener('pointerdown', e => { if (!e.button) { from = [e.clientX, e.clientY]; b.pulled = false; b.setPointerCapture(e.pointerId); } });
  b.addEventListener('pointermove', e => { if (!from) return; if (!grab) { if (hypot(e.clientX - from[0], e.clientY - from[1]) < 9 || overPanel(e)) return; if (all().length >= MOST) { note('most'); from = null; return; } const before = JSON.stringify(room.home), s = more === undefined ? [name, 0, 0, 0] : [name, 0, 0, 0, more]; all().push(s); room.home = room.home; take(s, e, null, before); Object.assign(grab, {live: true, made: true}); room.lift = s; choose(null); body.classList.add('hold'); b.pulled = true; } haul(e); });
  const end = cancel => { from = null; if (grab?.made) let_(cancel); }; b.addEventListener('pointerup', () => end(false)); b.addEventListener('pointercancel', () => end(true));
}
function page(k) { tab = k; jobs = []; const to = $('wares'); to.replaceChildren(); to.scrollTop = 0; for (const b of $('kinds').children) { b.classList.toggle('on', b.dataset.t === k); b.setAttribute('aria-selected', b.dataset.t === k); } PAGE[k](to); fresh(); }
function fit() { const r = $('deco').getBoundingClientRect(), low = matchMedia('(max-width:760px)').matches; Object.assign(room.cam, {tside: on && !low ? room.canvas.clientWidth - r.left : 0, tunder: on && low ? room.canvas.clientHeight - r.top : 0}); room.hurry(900); }
function names() { $('brush').innerHTML = icon('brush'); make('span', '', $('brush'), t('deco')); $('title').textContent = t('deco'); $('undo').innerHTML = icon('undo'); sign($('undo'), 'undo'); $('ready').innerHTML = icon('done'); make('span', '', $('ready'), t('done')); $('bin').textContent = t('drop'); $('kinds').replaceChildren(...TABS.map(k => { const b = make('button', '', null, t(k)); b.dataset.t = k; b.setAttribute('role', 'tab'); b.onclick = () => page(k); return b; })); for (const k of ['turn', 'pic', 'away']) { const b = $('tools').querySelector('.' + k); b.innerHTML = icon(k); sign(b, k); } if (on) page(tab); }
function show(now) { if (!room.G?.head) return; on = now; body.classList.toggle('deco', on); body.classList.remove('hint'); choose(null); room.edit = on ? edit : null; if (on) { past = []; page(tab); note('tip'); } else { jobs = []; room.canvas.style.cursor = ''; if (saving) { clearTimeout(saving); save(); } } requestAnimationFrame(fit); }

$('brush').onclick = () => show(true); $('ready').onclick = () => show(false); $('undo').onclick = undo; $('tools').querySelector('.turn').onclick = () => turn(sel); $('tools').querySelector('.away').onclick = () => drop(sel); $('tools').querySelector('.pic').onclick = () => page('art');
addEventListener('resize', () => { if (on) fit(); }); addEventListener('pagehide', () => { if (saving) { clearTimeout(saving); save(); } });
addEventListener('keydown', e => {
  if (!on) return; const k = e.key.toLowerCase(); if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); undo(); return; } if (e.ctrlKey || e.metaKey || e.altKey) return; if (k === 'escape') { if (grab) let_(true); else if (sel) choose(null); else show(false); return; } if (!sel) return;
  if (k === 'delete' || k === 'backspace') { e.preventDefault(); drop(sel); } else if (k === 'r' || e.code === 'KeyR') turn(sel); else if (k.startsWith('arrow')) { e.preventDefault(); const s = sel, w = THINGS[s[0]], q = w.wall || w.small ? .5 : 1, [dx, dy] = {arrowleft: w.wall ? [s[3] ? -1 : 1, 0] : [1, 0], arrowright: w.wall ? [s[3] ? 1 : -1, 0] : [-1, 0], arrowup: w.wall ? [0, 1] : [0, -1], arrowdown: w.wall ? [0, -1] : [0, 1]}[k], before = JSON.stringify(room.home), was = s.slice(), mine = kids(s); s[1] += dx * q; s[2] += dy * q; if (fits(s, mine)) for (const u of mine) { u[1] += dx * q; u[2] += dy * q; } else s.splice(0, s.length, ...was); room.home = room.home; changed(before); }
});
room.told = names; names();
})();
