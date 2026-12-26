'use strict';
/* 복스네 집 안을 그리는 3D 엔진. 가구 모양은 room.bin에 들어 있고(블렌더로 만든 것), 색과 무늬와 빛은 여기서 정한다.
   1은 1m다. 방은 가로세로 4m이고, 창문은 x = 0 벽에, 침대 머리는 y = 0 벽에 있다. z가 위. */
const GL3 = (() => {
const {sin, cos, abs, max, min, PI, hypot, tan, sqrt} = Math, clip = (v, a = 0, b = 1) => max(a, min(b, v));

// ------------------------------------------------ 행렬. 세로줄 먼저
const M = {
  mul(a, b) { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[c * 4 + r] = a[r] * b[c * 4] + a[r + 4] * b[c * 4 + 1] + a[r + 8] * b[c * 4 + 2] + a[r + 12] * b[c * 4 + 3]; return o; },
  move: (x, y, z) => new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]),
  size: (x, y = x, z = x) => new Float32Array([x, 0, 0, 0, 0, y, 0, 0, 0, 0, z, 0, 0, 0, 0, 1]),
  rx: a => { const c = cos(a), s = sin(a); return new Float32Array([1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]); },
  ry: a => { const c = cos(a), s = sin(a); return new Float32Array([c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]); },
  rz: a => { const c = cos(a), s = sin(a); return new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]); },
  all: (...m) => m.reduce(M.mul),
  see(fov, aspect, near, far) { const f = 1 / tan(fov / 2), d = 1 / (near - far); return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * d, -1, 0, 0, 2 * far * near * d, 0]); },
  flat: (w, h, near, far) => new Float32Array([1 / w, 0, 0, 0, 0, 1 / h, 0, 0, 0, 0, -2 / (far - near), 0, 0, 0, -(far + near) / (far - near), 1]),
  look(eye, at, up = [0, 0, 1]) { const z = unit(sub(eye, at)), x = unit(cross(up, z)), y = cross(z, x); return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1]); },
  at: (m, p, w = 1) => [0, 1, 2, 3].map(r => m[r] * p[0] + m[r + 4] * p[1] + m[r + 8] * p[2] + m[r + 12] * w),
  back(m) {                               // 옮기고 돌리고 고르게 키운 것만 거꾸로
    const s = hypot(m[0], m[1], m[2]) ** 2, o = new Float32Array(16); for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) o[c * 4 + r] = m[r * 4 + c] / s; for (let r = 0; r < 3; r++) o[12 + r] = -(o[r] * m[12] + o[r + 4] * m[13] + o[r + 8] * m[14]); o[15] = 1; return o;
  },
};
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], unit = a => { const l = hypot(...a) || 1; return a.map(v => v / l); };
const lin = c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4, hex = (h, k = 1) => [1, 3, 5].map(i => lin(parseInt(h.slice(i, i + 2), 16) / 255) * k), mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);

// ------------------------------------------------ 셰이더
const VERT = `layout(location=0) in vec4 a_p; layout(location=1) in vec3 a_n; layout(location=2) in vec4 a_x; layout(location=3) in vec3 a_q; layout(location=4) in vec3 a_m;
uniform mat4 m, vp; uniform float puff, t, sway; out vec3 P, N, L; out vec4 X; flat out int I;
void main(){ vec3 p = mix(a_q, a_p.xyz, puff) / 8192., n = mix(a_m, a_n, puff); L = p; X = a_x; I = int(a_p.w + .5); vec4 w = m * vec4(p, 1.); w.xy += sway * vec2(sin(t * 1.1 + w.z * 2.6), cos(t * .9 + w.z * 2.1)) * p.z * p.z * .012; P = w.xyz; N = mat3(m) * n; gl_Position = vp * w; }`;

const FRAG = names => `precision highp float; precision highp int; precision highp sampler2DShadow;
${names.map((n, i) => `#define M_${n} ${i}`).join('\n')}
in vec3 P, N, L; in vec4 X; flat in int I; out vec4 o;
uniform vec4 pal[${names.length}]; uniform vec3 eye, l1, c1, l2, c2, sky, ground, lampc[4], dye[3], wallB, floorB, quiltB; uniform vec4 win, lamp[4]; uniform mat4 s1, s2; uniform sampler2DShadow m1, m2; uniform sampler2D ao, pics; uniform vec2 size;
uniform float t, day, dusk, winter, glow, expo, hot, lampk[4], hour, minute; uniform int wallK, floorK, quiltK, pic;
float h1(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float h3(vec3 p){ p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vn(vec3 x){ vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(mix(mix(h3(i), h3(i + vec3(1,0,0)), f.x), mix(h3(i + vec3(0,1,0)), h3(i + vec3(1,1,0)), f.x), f.y), mix(mix(h3(i + vec3(0,0,1)), h3(i + vec3(1,0,1)), f.x), mix(h3(i + vec3(0,1,1)), h3(i + vec3(1,1,1)), f.x), f.y), f.z); }
#define less(a, b, x) (1. - smoothstep(b, a, x))
float edge(float d){ float w = fwidth(d) + 1e-5; return less(w, -w, d); }
float star(vec2 p, float r, float rf){ const vec2 a = vec2(.809016994, -.587785252), b = vec2(-.809016994, -.587785252); p.x = abs(p.x); p -= 2. * max(dot(a, p), 0.) * a; p -= 2. * max(dot(b, p), 0.) * b; p.x = abs(p.x); p.y -= r; vec2 q = rf * vec2(-a.y, a.x) - vec2(0, 1); float h = clamp(dot(p, q) / dot(q, q), 0., r); return length(p - q * h) * sign(p.y * q.x - p.x * q.y); }
float heart(vec2 p){ p.x = abs(p.x); p.y += .55; if (p.y + p.x > 1.) return length(p - vec2(.25, .75)) - .3535; vec2 q = p - .5 * max(p.x + p.y, 0.); return sqrt(min(dot(p - vec2(0, 1), p - vec2(0, 1)), dot(q, q))) * sign(p.x - p.y); }
float leafy(vec2 p, float r, float d){ p = abs(p); float b = sqrt(r * r - d * d); return (p.y - b) * d > p.x * b ? length(p - vec2(0, b)) : length(p - vec2(-d, 0)) - r; }
float shade(sampler2DShadow m, mat4 s, vec3 p, float w){ vec3 c = (s * vec4(p, 1.)).xyz * .5 + .5; if (c.x < .01 || c.y < .01 || c.x > .99 || c.y > .99 || c.z > 1.) return 1.; float a = 0.; for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++) a += texture(m, vec3(c.xy + vec2(i, j) * w, c.z)); return a / 25.; }
vec2 grid(vec2 u, float n, out vec2 id){ u *= n; float r = floor(u.y); u.x += mod(r, 2.) * .5; id = floor(u); return fract(u) - .5; }
vec3 paper(vec2 u, vec3 a, vec3 b){                     // 벽지 무늬
  vec2 id; if (wallK == 1) return mix(a, b, edge(abs(fract(u.x * 2.5) - .5) - .25));
  if (wallK == 2){ vec2 p = grid(u, 3.4, id); return mix(a, b, edge(length(p) - .17)); }
  if (wallK == 3){ vec2 p = grid(u, 2.3, id); float k = h1(id); float s = .13 + .12 * k, an = (k - .5) * 1.2; p = mat2(cos(an), sin(an), -sin(an), cos(an)) * p; return mix(a, b, edge(star(p, s, .45))); }
  if (wallK == 4){ vec2 p = grid(u, 2.6, id); return mix(a, b, edge(heart(p / .30) * .30)); }
  if (wallK == 5){ vec2 p = grid(u, 1.55, id); p.y *= 1.1; float d = min(min(length(p) - .17, length(p - vec2(.18, -.05)) - .12), min(length(p + vec2(.18, .05)) - .12, max(abs(p.x) - .19, abs(p.y + .11) - .06))); return mix(a, b, edge(d)); }
  if (wallK == 6){ vec2 p = grid(u, 2.5, id); float an = h1(id) > .5 ? .75 : -.75; p = mat2(cos(an), sin(an), -sin(an), cos(an)) * p; float d = leafy(p, .34, .20); return mix(a, b, edge(d) * (1. - .55 * edge(abs(p.x) - .008))); }
  if (wallK == 7){ vec2 q = abs(fract(u * 2.) - .5); return mix(a, b, .5 * edge(q.x - .25) + .5 * edge(q.y - .25)); }
  if (wallK == 8){ vec2 p = grid(u, 2.1, id); float k = h1(id + 3.); vec2 q = p / .2; float d = length(vec2(q.x * (1. + .42 * max(-q.y, 0.)), q.y * .86)) - 1.; vec3 c = mix(a, vec3(.78, .03, .06), edge(d * .2)); vec2 e = fract(q * 2.6 + .5) - .5; c = mix(c, vec3(1., .72, .25), edge(d * .2 + .03) * edge(length(e * vec2(1., .7)) - .13)); float l = max(abs(q.x) - .55 + abs(q.y - .82) * .9, abs(q.y - .86) - .2); return mix(c, vec3(.05, .32, .08), edge(l * .2)); }
  return a;
}
vec3 floors(vec2 u, vec3 a, vec3 b, out float r){       // 바닥. x를 따라 놓인 널빤지, 네모 타일, 카펫, 잔디, 우주
  r = .42; if (floorK == 1){ vec2 q = fract(u) - .5; float k = q.x * q.y > 0. ? 1. : 0.; vec2 s = abs(fract(u * 2.) - .5); r = .16; return mix(mix(a, b, clamp(.5 + q.x * q.y / (fwidth(q.x * q.y) + 1e-5), 0., 1.)), a * .45, edge(.488 - max(s.x, s.y)) * .5); }
  if (floorK == 2){ r = .95; return a * (.80 + .30 * vn(vec3(u * 46., 1.)) + .10 * vn(vec3(u * 11., 4.))); }
  if (floorK == 3){ r = .9; float n = vn(vec3(u * 38., 2.)) * .6 + vn(vec3(u * 9., 7.)) * .4; vec3 c = mix(a * .72, b, n); vec2 id; vec2 p = grid(u, 2.2, id); float k = h1(id + 9.); if (k > .62){ vec2 q = p - (vec2(h1(id + 1.), h1(id + 2.)) - .5) * .5; float an = atan(q.y, q.x), d = length(q) - .045 * (1. + .35 * cos(an * 5.)); c = mix(c, k > .8 ? vec3(1., .95, .9) : vec3(1., .72, .22), edge(d)); c = mix(c, vec3(1., .62, .08), edge(length(q) - .016)); } return c; }
  if (floorK == 4){ r = .22; vec3 c = mix(a, b, smoothstep(.35, .8, vn(vec3(u * .9, 3.)) * .6 + vn(vec3(u * 2.1, 5.)) * .4)); for (int i = 0; i < 2; i++){ float n = i == 0 ? 9. : 17.; vec2 id = floor(u * n), p = fract(u * n) - .5; float k = h1(id + float(i) * 31.); if (k > .80) c += vec3(.9, .93, 1.) * edge(length(p - (vec2(h1(id + 4.), h1(id + 6.)) - .5) * .7) - .035 - .05 * (k - .8)) * (.6 + .4 * sin(t * (1. + k) + k * 40.)); } return c; }
  float w = .235, row = floor(u.y / w), v = fract(u.y / w), k = h1(vec2(row, 3.)), x = u.x + k * 1.7, len = 1.55, plank = floor(x / len), z = fract(x / len), q = h1(vec2(row, plank)); float g = vn(vec3(x * 2.2 + q * 9., u.y * 34., q * 7.)) * .6 + vn(vec3(x * 7., u.y * 90., 2.)) * .4;
  vec3 c = mix(a, b, .15 + q * .55) * (.84 + .28 * g); float gap = min(min(v, 1. - v) * w, min(z, 1. - z) * len); r = .34 + .2 * g; float px = fwidth(u.x) + fwidth(u.y); return c * (1. - .66 * less(.0045 + px * .8, 0., gap) * min(1., .007 / (px + .002)));
}
vec3 outside(vec2 u, vec3 v){                           // 창밖. u는 창 안에서의 자리, v는 보는 쪽
  vec2 q = u + vec2(-v.y, v.z + .52) * .9; float up = clamp(q.y * .9 + .62, 0., 1.);
  vec3 night = mix(vec3(.030, .050, .155), vec3(.006, .010, .046), up), noon = mix(vec3(.60, .82, 1.), vec3(.12, .38, .88), up), eve = mix(vec3(1., .42, .16), vec3(.16, .10, .38), smoothstep(.1, .95, up)); vec3 c = mix(mix(night, noon, day), eve, dusk);
  float dark = (1. - day) * (1. - dusk * .7); for (int i = 0; i < 2; i++){ float n = i == 0 ? 9. : 15.; vec2 id = floor(q * n), p = fract(q * n) - .5; float k = h1(id + float(i) * 17.); if (k > .82) c += dark * vec3(.85, .9, 1.) * less(.10, .0, length(p - (vec2(h1(id + 2.), h1(id + 5.)) - .5) * .7)) * (.55 + .45 * sin(t * (1.2 + k) + k * 50.)); }
  vec2 mo = q - vec2(.40, .26); float d = length(mo) - .115, e = length(mo + vec2(.052, -.030)) - .10; float moon = edge(d) * (1. - edge(e)); c += dark * (vec3(1., .90, .62) * moon * 1.1 + vec3(.20, .22, .34) * exp(-max(d, 0.) * 7.) * .5);
  vec2 su = q - vec2(-.20, .26 - dusk * .42); float s = length(su); c += (day * .8 + dusk) * (mix(vec3(1., .93, .70), vec3(1., .45, .16), dusk) * (less(.10, .085, s) * 1.4 + exp(-s * 5.) * .35));
  float cl = 0.; for (int i = 0; i < 3; i++){ float f = float(i), x = mod(q.x + t * (.010 + f * .004) + f * .83, 2.4) - 1.2, y = q.y - .10 - f * .17; float b = min(min(length(vec2(x, y) * vec2(1., 1.2)) - .10, length(vec2(x - .11, y + .025) * vec2(1., 1.2)) - .07), length(vec2(x + .11, y + .03) * vec2(1., 1.2)) - .065); cl = max(cl, less(.03, -.03, max(b, -y - .06))); } c = mix(c, mix(mix(vec3(.05, .07, .16), vec3(1.), day), vec3(1., .60, .46), dusk), cl * (.35 + .55 * day));
  float a = -.30 + .07 * sin(q.x * 3.1 + 1.) + .03 * sin(q.x * 7.), b = -.42 + .06 * sin(q.x * 4.3 + 3.); vec3 g1 = mix(vec3(.10, .34, .14), vec3(.80, .87, .97), winter), g2 = mix(vec3(.16, .46, .17), vec3(.93, .96, 1.), winter); float lit = mix(.045 + .02 * winter, 1., day) + dusk * .28; c = mix(c, g1 * lit, edge(q.y - a)); c = mix(c, g2 * lit, edge(q.y - b));
  if (winter > .5) for (int i = 0; i < 3; i++){ float f = float(i), n = 5. + f * 3.; vec2 p = q * n + vec2(sin(t * .5 + f * 2.) * .4, t * (.55 + f * .12)); vec2 id = floor(p); p = fract(p) - .5; float k = h1(id + f * 7.); if (k > .55) c = mix(c, vec3(.25 + .75 * max(day, dusk * .7)), .8 * less(.085, .03, length(p - (vec2(k, h1(id + 1.)) - .5) * .6))); }
  return c;
}
vec3 tone(vec3 c){ c *= expo; return clamp((c * (2.51 * c + .03)) / (c * (2.43 * c + .59) + .14), 0., 1.); }
vec3 srgb(vec3 c){ return mix(c * 12.92, 1.055 * pow(c, vec3(1. / 2.4)) - .055, step(.0031308, c)); }
void main(){
  vec3 n = normalize(N), v = normalize(eye - P); if (!gl_FrontFacing) n = -n; vec4 m = pal[I]; vec3 c = m.rgb, e = vec3(0); float r = m.a, open = X.x * X.x;
  if (I == M_eye){ float k = X.y; vec3 a = k < .5 ? mix(dye[0], dye[1], k * 2.) : mix(dye[1], dye[2], k * 2. - 1.); o = vec4(a * (.90 + .10 * max(0., dot(n, v))) + .10 * pow(max(0., dot(n, normalize(v + vec3(0, 0, .9)))), 24.), 1.); return; }
  if (I == M_mark){ o = vec4(srgb(m.rgb), 1.); return; }
  if (I == M_sky){ o = vec4(srgb(clamp(outside(L.xz - vec2(0, win.y), normalize(P - eye)), 0., 1.)), 1.); return; }
  if (I == M_wall){ vec2 u = abs(n.y) > .5 ? vec2(P.x, P.z) : vec2(-P.y, P.z); c = paper(u, c, wallB) * (.95 + .08 * vn(vec3(u * 60., 1.))); float corner = abs(n.y) > .5 ? P.x : P.y; open *= (1. - .38 * exp(-corner * 4.2)) * (1. - .30 * exp(-P.z * 3.4)); }
  else if (I == M_floor){ c = floors(P.xy, c, floorB, r); open *= (1. - .34 * exp(-P.x * 4.2)) * (1. - .34 * exp(-P.y * 4.2)); }
  else if (I == M_wood || I == M_wood2){ float g = vn(L * vec3(5., 9., 26.) + 3.) * .55 + vn(L * vec3(14., 24., 80.)) * .45; c *= .84 + .32 * g; }
  else if (I == M_quilt && X.y + X.z > .004){ vec2 u = X.yz * vec2(10., 7.8), f = abs(fract(u) - .5); float d = .5 - max(f.x, f.y), k = smoothstep(0., .22, d); vec2 g = vec2(f.x > f.y ? sign(fract(u.x) - .5) : 0., f.x > f.y ? 0. : sign(fract(u.y) - .5)); vec3 tx = normalize(vec3(1, 0, 0) - n * n.x), ty = cross(n, tx); n = normalize(n + (tx * g.x + ty * g.y) * (1. - k) * .42); open *= .72 + .28 * k; vec2 q = fract(u) - .5; float on = mod(floor(u.x) + floor(u.y), 2.), s = quiltK == 1 ? star(q, .30, .45) : quiltK == 2 ? heart(q / .52) * .52 : quiltK == 3 ? length(q) - .20 : 1.; c = mix(c, quiltB, edge(s) * (quiltK == 3 ? 1. : on) * .85); }
  else if (I == M_pic){ vec2 u = vec2(-L.x, L.z) / .51 + .5; vec2 q = u - .5; float cell = float(pic); vec2 at = (vec2(mod(cell, 10.), floor(cell / 10.)) + clamp(q * 1.36 + .5, .02, .98) * vec2(1., -1.) + vec2(0., 1.)) / vec2(10., 5.); vec4 s = texture(pics, at); float in_ = step(abs(q.x * 1.36), .48) * step(abs(q.y * 1.36), .48); c = mix(c * (1.15 - .35 * length(q)), pow(s.rgb / max(s.a, .01), vec3(2.2)), pic < 0 ? 0. : s.a * in_); r = .5; }
  else if (I == M_shade){ float h = X.y > 0. ? X.y : clamp((L.z - .255) / .21, 0., 1.); e = c * glow * (1.25 + .9 * exp(-pow((h - .30) / .42, 2.))) * (.86 + .14 * abs(dot(n, v))); }
  else if (I == M_bulb){ e = vec3(1., .86, .62) * glow * 5.; }
  else if (I == M_shroom || I == M_dots) e = c * glow * (I == M_dots ? .9 : 1.15) * (.62 + .38 * abs(dot(n, v)));
  else if (I == M_light){ float k = h3(floor(L * 23.) + 2.), tw = .5 + .5 * sin(t * (1.6 + k) + k * 40.); c = k < .28 ? vec3(.95, .08, .06) : k < .52 ? vec3(1., .58, .08) : k < .76 ? vec3(.10, .42, 1.) : vec3(.12, .85, .28); e = c * (.30 + .9 * tw) * (.45 + .9 * (1. - day)); }
  else if (I == M_fur || I == M_fur2) c *= .78 + .30 * vn(L * 95.) + .16 * vn(L * 210.);
  else if (I == M_berry) c *= .88 + .24 * vn(L * 14.);
  else if ((I == M_screen || I == M_tele) && pic > 0){               // 컴퓨터에는 복스의 눈이, 텔레비전에는 복스가 뛰어다니는 게임이 나온다
    vec2 q = X.yz - .5; q.x *= I == M_screen ? 1.64 : 1.73; r = .2; c = vec3(.004);
    if (I == M_screen){ e = mix(vec3(.012, .02, .075), vec3(.045, .07, .24), X.z); float wink = 1. - .93 * smoothstep(.975, 1., sin(t * 1.1) * sin(t * .43 + 1.)), y = q.y - .02; vec2 p = vec2(abs(q.x + .10 * sin(t * .31)) - .17, y); float d = length(vec2(p.x, max(abs(p.y) - .13 * wink, 0.))) - .062, k = clamp(y * 2.2 + .5, 0., 1.); e = mix(e, (k < .5 ? mix(dye[0], dye[1], k * 2.) : mix(dye[1], dye[2], k * 2. - 1.)) * 1.1, edge(d)); }
    else { float s = t * .42, y = q.y + .5; e = mix(vec3(.62, .86, 1.), vec3(.10, .36, .92), y); vec2 cl = vec2(fract((q.x + s * .3) * .8) - .5, y - .78); e = mix(e, vec3(1.), .9 * edge(min(length(cl * vec2(.8, 1.4)) - .10, length((cl - vec2(.12, -.02)) * vec2(.9, 1.4)) - .07))); e = mix(e, vec3(.10, .42, .20), edge(y - .36 - .07 * sin((q.x + s * .5) * 4.) - .03 * sin((q.x + s * .5) * 9.))); e = mix(e, vec3(.25, .70, .16), edge(y - .22)); e = mix(e, vec3(.40, .20, .07), edge(y - .17));
      float at = -.30, ph = fract((at + s) * .62 + .5) - .5, bx = (fract((q.x + s) * .62 + .5) - .5) / .62; e = mix(e, vec3(.75, .28, .08) * (.75 + .5 * step(.5, fract(y * 9.))), edge(max(abs(bx) - .05, abs(y - .28) - .06))); float hop = .30 * max(0., 1. - ph * ph / .036); vec2 p = vec2(abs(q.x - at) - .034, y - .285 - hop); e = mix(e, vec3(.03, .05, .10), edge(length(vec2(p.x, max(abs(p.y) - .035, 0.))) - .028)); e = mix(e, mix(dye[0], dye[2], clamp(p.y * 9. + .5, 0., 1.)) * 1.2, edge(length(vec2(p.x, max(abs(p.y) - .035, 0.))) - .019)); }
    e *= .85; }
  if (I == M_leaf || I == M_leaf2) c *= .82 + .36 * vn(L * 22.);
  float a = texture(ao, gl_FragCoord.xy / size).r; open *= a; vec3 q = P + n * .022;
  float d1 = max(0., dot(n, l1)), k1 = d1 > 0. ? shade(m1, s1, q, .0016) : 0.; vec3 light = c1 * d1 * k1;
  float d2 = max(0., dot(n, l2)), k2 = 0.; if (d2 > 0. && P.x > .02){ float s = P.x / -l2.x; vec3 h = P + l2 * s; vec2 w = abs(vec2(h.y - win.x, h.z - win.y)), f = win.zw * .5; float b = .010 + .035 * s; k2 = less(b, -b, w.x - f.x + .055) * less(b, -b, w.y - f.y + .055) * smoothstep(-b, b, w.x - .024) * smoothstep(-b, b, w.y - .024); if (k2 > .001) k2 *= shade(m2, s2, q, .0014); } light += c2 * d2 * k2;
  vec3 h = normalize(l1 + v); float gloss = 1. - r, sp = mix(6., 90., gloss * gloss), spec = pow(max(0., dot(n, h)), sp) * gloss * gloss * k1 * d1; vec3 shine = c1 * spec * .55; h = normalize(l2 + v); shine += c2 * pow(max(0., dot(n, h)), sp) * gloss * gloss * k2 * .5;
  for (int i = 0; i < 4; i++) if (lampk[i] > 0.){ vec3 l = lamp[i].xyz - P; float d = length(l); l /= d; float w = max(0., dot(n, l) * .82 + .18), cone = mix(1., .42 + 1.15 * smoothstep(.40, .78, abs(l.z)), lamp[i].w), fall = lampk[i] / (.16 + d * d * 1.15) * less(3.4, 1.2, d); light += lampc[i] * w * cone * fall * mix(1., a, .6); shine += lampc[i] * pow(max(0., dot(n, normalize(l + v))), sp) * gloss * gloss * fall * cone * .5; }
  vec3 amb = mix(ground, sky, n.z * .5 + .5) * open;
  if (I == M_glass || I == M_water){ float f = pow(1. - abs(dot(n, v)), 2.4), k = I == M_water ? .34 : .06 + .52 * f; vec3 q2 = (I == M_water ? vec3(.26, .60, .82) : mix(vec3(.55, .80, .96), vec3(1.), f)) * (amb + light * .55 + .05); q2 = srgb(tone(q2 + shine * 2.2)); k = min(1., k + dot(shine, vec3(.6))); o = vec4(q2 * k, k); return; }
  if (I == M_hand){ float k = n.z * .5 + .5; float g = k < .42 ? mix(0., .004, k / .42) : k < .62 ? mix(.004, .022, smoothstep(.42, .62, k)) : k < .82 ? mix(.022, .13, smoothstep(.62, .82, k)) : mix(.13, .42, smoothstep(.82, 1., k)); e = dye[1] * dye[1] * g * 1.5; }
  if (I == M_leaf || I == M_leaf2 || I == M_curtain) light += c1 * .22 * max(0., -dot(n, l1)) + c2 * .8 * max(0., dot(vec3(-1, 0, 0), l2)) * float(I == M_curtain) * .25;
  float rim = pow(1. - max(0., dot(n, v)), 3.); vec3 col = c * (light + amb) + shine + rim * sky * .16 * open + e; col += hot * (c * .35 + .04);
  o = vec4(srgb(tone(col)), 1.);
}`;
const DEPTH = 'precision highp float; void main(){}';
const FULL = 'out vec2 u; void main(){ vec2 p = vec2(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1.); u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }';
// 구석이 어두워지는 것(SSAO). 깊이만 보고 둘레가 얼마나 막혔는지 센다
const CORNER = `precision highp float; in vec2 u; out vec4 o; uniform sampler2D depth; uniform mat4 back; uniform vec2 px; uniform float k;
vec3 at(vec2 q){ vec4 p = back * vec4(vec3(q, texture(depth, q).r) * 2. - 1., 1.); return p.xyz / p.w; }
void main(){ float z = texture(depth, u).r; if (z >= 1.){ o = vec4(1.); return; } vec3 c = at(u), r = at(u + vec2(px.x, 0.)) - c, l = c - at(u - vec2(px.x, 0.)), a = at(u + vec2(0., px.y)) - c, b = c - at(u - vec2(0., px.y)); vec3 dx = abs(r.z) < abs(l.z) ? r : l, dy = abs(a.z) < abs(b.z) ? a : b, n = normalize(cross(dx, dy));
  float R = .34, s = k * R / -c.z, sum = 0.; ivec2 i = ivec2(gl_FragCoord.xy); float turn = float((i.x & 3) * 4 + (i.y & 3)) * .3927 * 5.; const int NS = 14; for (int j = 0; j < NS; j++){ float f = (float(j) + .5) / float(NS), an = f * 6.2831853 * 3. + turn; vec3 q = at(u + vec2(cos(an), sin(an)) * f * s * vec2(px.x / px.y, 1.)) - c; float d = dot(q, q); sum += max(0., dot(q, n) - .012) / (d + .006) * (1. - smoothstep(0., R * R * 1.4, d)); }
  o = vec4(clamp(1. - sum * .30 * R * 2.2 / float(NS) * 1.55, 0., 1.), -c.z / 40., 0., 1.); }`;
const BLUR = `precision highp float; in vec2 u; out vec4 o; uniform sampler2D a; uniform vec2 px; void main(){ vec2 c = texture(a, u).rg; float s = 0., w = 0.; for (int i = -2; i < 2; i++) for (int j = -2; j < 2; j++){ vec2 q = texture(a, u + (vec2(i, j) + .5) * px).rg; float k = 1. / (.0006 + abs(q.g - c.g)); s += q.r * k; w += k; } o = vec4(s / w, c.g, 0., 1.); }`;
// 은은하게 번지는 빛. 늘 카메라를 보는 동그라미
const HALO = [`uniform mat4 v, p; uniform vec4 at; out vec2 u; void main(){ u = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2. - 1.; vec4 c = v * vec4(at.xyz, 1.); c.xy += u * at.w; c.z += .25; gl_Position = p * c; }`, `precision highp float; in vec2 u; out vec4 o; uniform vec3 c; void main(){ float d = length(u), k = pow(max(0., 1. - d), 2.2); o = vec4(c * k, 0.); }`];
// 창으로 들어오는 빛줄기
const SHAFT = [`uniform mat4 vp; uniform vec3 l; uniform vec4 win, lamp[4]; out vec3 P; void main(){ int i = gl_VertexID / 6, q = gl_VertexID % 6; vec2 s = vec2(q == 1 || q == 2 || q == 4 ? 1. : 0., q == 2 || q == 4 || q == 5 ? 1. : 0.); float y = win.x + win.z * (float(i) / 11. - .5) * .9; vec3 a = vec3(.02, y, win.y + win.w * (s.y - .5) * .9); P = vec3(s.x, float(i), s.y); gl_Position = vp * vec4(a - l * s.x * 2.6, 1.); }`, `precision highp float; in vec3 P; out vec4 o; uniform vec3 c; void main(){ o = vec4(c * pow(1. - P.x, 1.6) * smoothstep(0., .16, P.z) * (1. - smoothstep(.84, 1., P.z)) * smoothstep(0., .05, abs(P.z - .5)), 0.); }`];

// ------------------------------------------------
function make(canvas) {
  const g = canvas.getContext('webgl2', {antialias: true, alpha: true, premultipliedAlpha: true, powerPreference: 'low-power', depth: true}); if (!g) return null;
  const build = (v, f) => {
    const p = g.createProgram(); for (const [k, s] of [[g.VERTEX_SHADER, v], [g.FRAGMENT_SHADER, f]]) { const q = g.createShader(k); g.shaderSource(q, '#version 300 es\n' + (k === g.VERTEX_SHADER ? 'precision highp float;\n' : '') + s); g.compileShader(q); if (!g.getShaderParameter(q, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(q)); g.attachShader(p, q); }
    g.linkProgram(p); if (!g.getProgramParameter(p, g.LINK_STATUS)) throw new Error(g.getProgramInfoLog(p)); const u = {}, n = g.getProgramParameter(p, g.ACTIVE_UNIFORMS); for (let i = 0; i < n; i++) { const a = g.getActiveUniform(p, i), name = a.name.replace('[0]', ''); u[name] = [g.getUniformLocation(p, a.name), a.type, a.size]; }
    return {p, u, set(what) { for (const k in what) { const q = u[k]; if (!q) continue; const [l, t] = q, x = what[k]; if (t === g.FLOAT) typeof x === 'number' ? g.uniform1f(l, x) : g.uniform1fv(l, x); else if (t === g.FLOAT_VEC2) g.uniform2fv(l, x); else if (t === g.FLOAT_VEC3) g.uniform3fv(l, x); else if (t === g.FLOAT_VEC4) g.uniform4fv(l, x); else if (t === g.FLOAT_MAT4) g.uniformMatrix4fv(l, false, x); else g.uniform1i(l, x); } }};
  };
  const depth = (w, h, cmp) => { const t = g.createTexture(); g.bindTexture(g.TEXTURE_2D, t); g.texStorage2D(g.TEXTURE_2D, 1, g.DEPTH_COMPONENT24, w, h); for (const [k, v] of [[g.TEXTURE_MIN_FILTER, cmp ? g.LINEAR : g.NEAREST], [g.TEXTURE_MAG_FILTER, cmp ? g.LINEAR : g.NEAREST], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v); if (cmp) { g.texParameteri(g.TEXTURE_2D, g.TEXTURE_COMPARE_MODE, g.COMPARE_REF_TO_TEXTURE); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_COMPARE_FUNC, g.LEQUAL); } const f = g.createFramebuffer(); g.bindFramebuffer(g.FRAMEBUFFER, f); g.framebufferTexture2D(g.FRAMEBUFFER, g.DEPTH_ATTACHMENT, g.TEXTURE_2D, t, 0); g.drawBuffers([g.NONE]); g.readBuffer(g.NONE); return {t, f, w, h}; };
  const plate = (w, h) => { const t = g.createTexture(); g.bindTexture(g.TEXTURE_2D, t); g.texStorage2D(g.TEXTURE_2D, 1, g.RGBA8, w, h); for (const [k, v] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v); const f = g.createFramebuffer(); g.bindFramebuffer(g.FRAMEBUFFER, f); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0); return {t, f, w, h}; };
  const drop = q => { if (q) { g.deleteTexture(q.t); g.deleteFramebuffer(q.f); } };

  let head = null, parts = {}, main, only, corner, blur, halo, shaft, empty, near = null, soft = [null, null], pics = null, m1, m2; const free = {};
  function wire(vb, ib, off, wide) {
    const a = g.createVertexArray(); g.bindVertexArray(a); g.bindBuffer(g.ARRAY_BUFFER, vb); g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, ib); const two = wide > 20;
    for (const [n, size, type, norm, at] of [[0, 4, g.SHORT, false, 0], [1, 3, g.BYTE, true, 8], [2, 4, g.UNSIGNED_BYTE, true, 12], [3, 3, g.SHORT, false, two ? 16 : 0], [4, 3, g.BYTE, true, two ? 24 : 8]]) { g.enableVertexAttribArray(n); g.vertexAttribPointer(n, size, type, norm, wide, off + at); }
    g.bindVertexArray(null); return a;
  }
  async function load(url) {
    const raw = await (await fetch(url)).arrayBuffer(), [n, nv] = new Uint32Array(raw, 0, 2); head = JSON.parse(new TextDecoder().decode(new Uint8Array(raw, 8, n))); head.mats.push('eye');
    const vb = g.createBuffer(), ib = g.createBuffer(); g.bindVertexArray(null); g.bindBuffer(g.ARRAY_BUFFER, vb); g.bufferData(g.ARRAY_BUFFER, new Uint8Array(raw, 8 + n, nv), g.STATIC_DRAW); g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, ib); g.bufferData(g.ELEMENT_ARRAY_BUFFER, new Uint8Array(raw, 8 + n + nv), g.STATIC_DRAW);
    for (const k in head.parts) { const q = head.parts[k]; parts[k] = {vao: wire(vb, ib, q.v, q.wide), n: q.n, i: q.i, box: q.box}; }
    const all = ['wall', 'floor', 'wood', 'wood2', 'quilt', 'pic', 'shade', 'bulb', 'leaf', 'leaf2', 'hand', 'curtain', 'sky', 'eye', 'mark', 'glass', 'water', 'screen', 'tele', 'light', 'shroom', 'dots', 'fur', 'fur2', 'berry']; for (const k of all) if (!head.mats.includes(k)) head.mats.push(k);
    main = build(VERT, FRAG(head.mats)); only = build(VERT, DEPTH); corner = build(FULL, CORNER); blur = build(FULL, BLUR); halo = build(...HALO); shaft = build(...SHAFT); empty = g.createVertexArray(); m1 = depth(1536, 1536, true); m2 = depth(1024, 1024, true); g.bindFramebuffer(g.FRAMEBUFFER, null); return head;
  }
  // 눈처럼 매번 모양이 바뀌는 것. v: 점마다 [x, y, z, 재료, nx, ny, nz, 색 자리]
  function shape(name, v, idx) {
    const n = v.length / 8, b = new ArrayBuffer(n * 16), s = new Int16Array(b), c = new Int8Array(b), u = new Uint8Array(b); for (let i = 0; i < n; i++) { for (let k = 0; k < 3; k++) { s[i * 8 + k] = v[i * 8 + k] * 8192; c[i * 16 + 8 + k] = v[i * 8 + 4 + k] * 127; } s[i * 8 + 3] = v[i * 8 + 3]; u[i * 16 + 12] = 255; u[i * 16 + 13] = v[i * 8 + 7] * 255; }
    let q = free[name]; if (!q) { q = free[name] = {vb: g.createBuffer(), ib: g.createBuffer()}; g.bindVertexArray(null); g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, q.ib); g.bufferData(g.ELEMENT_ARRAY_BUFFER, new Uint16Array(idx), g.STATIC_DRAW); g.bindBuffer(g.ARRAY_BUFFER, q.vb); g.bufferData(g.ARRAY_BUFFER, b, g.DYNAMIC_DRAW); parts[name] = {vao: wire(q.vb, q.ib, 0, 16), n: idx.length, i: 0, box: [-.1, -.1, -.1, .1, .1, .1]}; return; }
    g.bindBuffer(g.ARRAY_BUFFER, q.vb); g.bufferSubData(g.ARRAY_BUFFER, 0, b);
  }
  function picture(image) { pics = g.createTexture(); g.bindTexture(g.TEXTURE_2D, pics); g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, image); g.generateMipmap(g.TEXTURE_2D); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.LINEAR_MIPMAP_LINEAR); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE); }

  const I4 = M.size(1), bind = (n, t) => { g.activeTexture(g.TEXTURE0 + n); g.bindTexture(g.TEXTURE_2D, t); };
  function things(pr, list, skip, clear = false) {
    for (const x of list) {
      const p = parts[x.part]; if (!p || clear !== !!x.clear || skip && x[skip]) continue; const s = pr.u; g.uniformMatrix4fv(s.m[0], false, x.m || I4); s.puff && g.uniform1f(s.puff[0], x.puff ?? 1); s.sway && g.uniform1f(s.sway[0], x.sway || 0); s.hot && g.uniform1f(s.hot[0], x.hot || 0); s.pic && g.uniform1i(s.pic[0], x.pic ?? -1);
      g.bindVertexArray(p.vao); g.drawElements(g.TRIANGLES, p.n, g.UNSIGNED_SHORT, p.i);
    }
  }
  /* scene: {list, view, proj, eye, l1, l2, light: {...}, halos, t}. list의 것들은 {part, m, puff, sway, hot, pic, bare(그림자 없음), wall(창으로 들어온 빛을 막지 않음), clear(유리처럼 비침)} */
  function draw(s) {
    const W = canvas.width, H = canvas.height, vp = M.mul(s.proj, s.view), hw = max(2, W >> 1), hh = max(2, H >> 1); if (!near || near.w !== W || near.h !== H) { drop(near); soft.forEach(drop); near = depth(W, H, false); soft = [plate(hw, hh), plate(hw, hh)]; }
    g.enable(g.DEPTH_TEST); g.disable(g.BLEND); g.disable(g.CULL_FACE); g.depthMask(true);
    const sun = (l, w) => M.mul(M.flat(w, w, .1, 14), M.look([2 + l[0] * 7, 2 + l[1] * 7, 1 + l[2] * 7], [2, 2, 1])), a = sun(s.l1, 3.6), b = sun(s.l2, 3.4);
    g.useProgram(only.p); only.set({t: s.t}); g.enable(g.POLYGON_OFFSET_FILL); g.polygonOffset(2, 4); for (const [m, v, skip] of [[m1, a, 'bare'], [m2, b, 'wall']]) { g.bindFramebuffer(g.FRAMEBUFFER, m.f); g.viewport(0, 0, m.w, m.h); g.clear(g.DEPTH_BUFFER_BIT); only.set({vp: v}); things(only, s.list, skip); } g.disable(g.POLYGON_OFFSET_FILL);
    g.bindFramebuffer(g.FRAMEBUFFER, near.f); g.viewport(0, 0, W, H); g.clear(g.DEPTH_BUFFER_BIT); only.set({vp}); things(only, s.list);
    g.disable(g.DEPTH_TEST); g.bindVertexArray(empty); g.viewport(0, 0, hw, hh); g.useProgram(corner.p); g.bindFramebuffer(g.FRAMEBUFFER, soft[0].f); bind(0, near.t); corner.set({depth: 0, back: flip(s.proj), px: [1 / W, 1 / H], k: s.proj[5] * .5}); g.drawArrays(g.TRIANGLES, 0, 3);
    g.useProgram(blur.p); g.bindFramebuffer(g.FRAMEBUFFER, soft[1].f); bind(0, soft[0].t); blur.set({a: 0, px: [1 / hw, 1 / hh]}); g.drawArrays(g.TRIANGLES, 0, 3);
    g.bindFramebuffer(g.FRAMEBUFFER, null); g.viewport(0, 0, W, H); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT); g.enable(g.DEPTH_TEST); g.useProgram(main.p); bind(0, soft[1].t); bind(1, m1.t); bind(2, m2.t); bind(3, pics);
    main.set({vp, eye: s.eye, l1: s.l1, l2: s.l2, s1: a, s2: b, ao: 0, m1: 1, m2: 2, pics: 3, size: [W, H], t: s.t, win: s.win, ...s.light}); things(main, s.list);
    g.enable(g.BLEND); g.depthMask(false); g.blendFunc(g.ONE, g.ONE_MINUS_SRC_ALPHA); things(main, s.list, '', true); g.blendFunc(g.ONE, g.ONE); g.bindVertexArray(empty);
    if (s.beam) { g.useProgram(shaft.p); shaft.set({vp, l: s.l2, win: s.win, c: s.beam}); g.drawArrays(g.TRIANGLES, 0, 72); }
    g.useProgram(halo.p); halo.set({v: s.view, p: s.proj}); for (const [at, r, c] of s.halos || []) { halo.set({at: [...at, r], c}); g.drawArrays(g.TRIANGLE_STRIP, 0, 4); }
    g.depthMask(true); g.disable(g.BLEND); g.bindVertexArray(null);
  }
  const flip = p => { const o = new Float32Array(16); o[0] = 1 / p[0]; o[5] = 1 / p[5]; o[11] = 1 / p[14]; o[12] = p[8] / p[0]; o[13] = p[9] / p[5]; o[14] = -1; o[15] = p[10] / p[14]; return o; };        // 원근 행렬을 거꾸로
  return {load, shape, picture, draw, parts, get head() { return head; }, g, lost: () => g.isContextLost()};
}
return {make, M, sub, dot, cross, unit, hex, mix, lin, clip};
})();
