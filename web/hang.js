'use strict';
/* 화면을 돌아다니는 복스. 손을 잡혀 대롱대롱 매달릴 때는 widget.py가 창을 마우스를 따라 옮기고, 여기서는 진자처럼 흔들리는 몸을 그린다. 집에 오갈 때는 여기서 길을 정하고 창을 옮겨 달라고 한다. */
(() => {
const {sin, cos, abs, max, min, hypot, atan2, exp} = Math, tell = m => (window.chrome?.webview ?? window.webkit?.messageHandlers?.vox)?.postMessage(JSON.stringify(m));
const AT = [192, 192], PULL = 2900, AIR = 1.7, FAST = 2600, WILD = 760;      // 창 안에서 마우스가 있는 자리, 떨어지는 힘, 공기, 가장 빠른 속도, 손보다 얼마나 빨리 흔들릴 수 있는지(한 바퀴 돌지 않을 만큼)
let on = null, last = 0;

function swing(dt) {                     // 화면의 자리로 계산한다. at 잡힌 손, b 몸, v 몸의 빠르기
  const n = 5, h = dt / n, l = face.HANG * on.s;
  for (let i = 0; i < n; i++) {
    const [x, y] = on.b, [px, py] = on.at, k = 1 - exp(-h * 70); on.at[0] += (on.to[0] - on.at[0]) * k; on.at[1] += (on.to[1] - on.at[1]) * k;
    const air = exp(-h * AIR), bx = x + on.v[0] * air * h, by = y + (on.v[1] * air + PULL * h) * h, dx = bx - on.at[0], dy = by - on.at[1], d = hypot(dx, dy) || 1;
    on.b = [on.at[0] + dx / d * l, on.at[1] + dy / d * l];
    const hx = (on.at[0] - px) / h, hy = (on.at[1] - py) / h, rx = (on.b[0] - x) / h - hx, ry = (on.b[1] - y) / h - hy, wild = min(1, WILD / (hypot(rx, ry) || 1)), vx = hx + rx * wild, vy = hy + ry * wild, slow = min(1, FAST / (hypot(vx, vy) || 1)); on.v = [vx * slow, vy * slow];
  }
}
function tick(ms) {
  if (!on) return; if (on.walk) { stroll(ms); return; }
  const dt = min(.05, (ms - last) / 1000); last = ms; swing(dt); on.age += dt; on.ill += ((giddy() ? 1 : 0) - on.ill) * (1 - exp(-dt * 5));
  const a = atan2(on.b[0] - on.at[0], on.b[1] - on.at[1]), k = min(1, on.age / .2), in_ = k * k * (3 - 2 * k), l = face.HANG * on.s, v = hypot(...on.v) / FAST;
  let d = a - on.late; if (d > Math.PI) d -= 2 * Math.PI; else if (d < -Math.PI) d += 2 * Math.PI; on.late += d * (1 - exp(-dt * 6.5));
  const ox = on.from[0] + (sin(a) * l - on.from[0]) * in_, oy = on.from[1] + (cos(a) * l - on.from[1]) * in_; on.o = [ox, oy];
  face.hang({side: on.side, s: on.s, px: AT[0], py: AT[1], ox, oy, r: (-a - on.side * .42) * in_, late: on.late * in_, v, ill: on.ill, x: max(-1, min(1, on.v[0] / 900)), y: max(-1, min(1, on.v[1] / 900))});
  if (++on.n === 2) { document.body.classList.add('on'); if (!on.done) tell({hung: 'hand'}); }
  requestAnimationFrame(tick);
}

// ------------------------------------------------ 집에 가고 오기. q는 0이면 구석, 1이면 집 문 앞. 문에 가까울수록 작아져서 쏙 들어간다
const EYES = [192, 156], TINY = .27, soft = p => { p = max(0, min(1, p)); return p * p * (3 - 2 * p); };
function stroll(ms) {
  const dt = min(.05, (ms - last) / 1000), old = soft(on.q); last = ms; on.q = max(0, min(1, on.q + on.way * dt / on.time)); const e = soft(on.q), near = soft((on.q - .5) / .42), s = on.s * (1 - near * (1 - TINY)), x = on.a[0] + (on.b[0] - on.a[0]) * e, y = on.a[1] + (on.b[1] - on.a[1]) * e;
  on.step += abs(e - old) * on.far / (128 * (s / on.s) ** .7 + 14); const edge = soft(min(on.q, 1 - on.q) / .07), move = on.way * Math.sign(on.b[0] - on.a[0]) || 1, ends = on.q === 0 && on.way < 0 || on.q === 1 && on.way > 0;
  face.walk({x: EYES[0], y: EYES[1], s, step: on.step, way: move, jump: edge, go: soft((on.q - .1) / .15), in: near * 96}); $('face').style.opacity = on.n && on.q > .93 ? max(0, (1 - on.q) / .07) ** .6 : ''; tell({to: [x - EYES[0], y - EYES[1]]});
  if (on.q > .74 !== on.gate) { on.gate = !on.gate; tell({gate: on.gate}); }
  if (++on.n === 2) { document.body.classList.add('on'); tell({hung: 'walk'}); }
  if (ends) { tell({came: on.way > 0 ? 'home' : 'out'}); on = null; return; } requestAnimationFrame(tick);
}
const $ = id => document.getElementById(id);
window.walk = (a, b, home, time) => { const s = face.scale; on = {walk: true, a, b, s, q: home ? 0 : 1, way: home ? 1 : -1, time, far: hypot(b[0] - a[0], b[1] - a[1]), step: 0, n: 0, gate: !home}; $('face').style.opacity = ''; last = performance.now(); requestAnimationFrame(tick); };
window.turn = time => { if (on?.walk && on.way > 0) { on.way = -1; on.time = time; } };      // 가다가 부르면 돌아온다
const sit = () => face.sit({left: 0, top: 6, width: 216, height: 166});       // 모자를 쓰면 구석에서도 조금 작아진다. 크기가 같아야 이어져 보인다
window.dress = s => { face.style({...s, hands: true, motion: 'normal'}); sit(); };
window.hang = (side, x, y, fx, fy) => {  // fx, fy: 잡기 직전에 몸이 있던 자리. 거기서부터 이어진다
  if (!side) { on = null; document.body.classList.remove('on'); face.hang(null); $('face').style.opacity = ''; return; }
  const s = face.scale, l = face.HANG * s; on = {side, s, at: [x, y], to: [x, y], b: [x, y + l], v: [0, 0], from: [fx - x, fy - y], o: [0, l], late: 0, age: 0, n: 0, turns: [], far: [x, y], way: [0, 0], ill: 0}; last = performance.now(); requestAnimationFrame(tick);
};
window.pull = (x, y) => {
  if (!on || on.walk) return; const now = performance.now(); on.to = [x, y];
  [x, y].forEach((v, i) => {             // 옆이나 위아래로 45px 넘게 되돌아온 것이 자꾸 이어지면 어지럽다
    const way = Math.sign(v - on.far[i]); if (!on.way[i]) { if (abs(v - on.far[i]) > 45) { on.way[i] = way; on.far[i] = v; } return; }
    if ((v - on.far[i]) * on.way[i] > 0) on.far[i] = v; else if (abs(v - on.far[i]) > 45) { on.way[i] = -on.way[i]; on.far[i] = v; on.turns = [...on.turns.filter(t => now - t < 2000), now]; }
  });
};
const giddy = () => on.turns.filter(t => performance.now() - t < 2000).length >= 5;
window.drop = () => { if (on && !on.walk && !on.done) { on.done = true; tell({dropped: on.n > 1 ? on.o : [0, 0], dizzy: giddy()}); } };
sit();
})();
