'use strict';
/* 복스네 집에 놓을 수 있는 것과 고를 수 있는 색. 집 안(room.js)과 바탕화면의 작은 집(home.js)이 함께 쓴다.
   저장하는 모양: {wall, paper, floor, quilt, patch, roof, things: [[이름, x, y, 방향, 더]]}. x와 y는 25cm 칸, 벽에 거는 것은 y가 높이. host.py가 같은 규칙으로 한 번 더 확인한다. */
const house = (() => {
  // 눈 색: 밝은 색, 가운데 색, 어두운 색 (face.js와 같다)
  const DYES = {blue: ['#00c7ff', '#0081ff', '#003bff'], mint: ['#5dffd6', '#00d9a3', '#008f78'], violet: ['#cdb0ff', '#8f5bff', '#4d1cf0'], pink: ['#ffaed8', '#ff5aa8', '#d61a74'], amber: ['#ffe07a', '#ffae1a', '#f56a00'], white: ['#ffffff', '#dbe6f6', '#8ea6c6'], ruby: ['#ff9aa8', '#ff2d55', '#b0002a'], lime: ['#e6ff8a', '#9be01c', '#4f9a00'], sunset: ['#ffc38a', '#ff7a3d', '#d6301a'], gold: ['#fff1a8', '#ffcc33', '#c98a00'], ice: ['#e8fdff', '#9fe9ff', '#4bb5e6'], galaxy: ['#ffb8f2', '#a35cff', '#3b1fbf']};
  // 벽: [바탕, 무늬]. eyes는 눈 색을 따라간다
  const EYEWALL = {blue: ['#3b5599', '#4d6bb8'], mint: ['#2c7568', '#3b9080'], violet: ['#5c4a99', '#7460b5'], pink: ['#a0517f', '#bd6b99'], amber: ['#94683d', '#b07f50'], white: ['#66728a', '#7d8aa3'], ruby: ['#8f3d4b', '#a8525f'], lime: ['#5a7a2c', '#6f913c'], sunset: ['#94523a', '#ad684c'], gold: ['#8f7a3a', '#a8904c'], ice: ['#4b7a8c', '#5f91a3'], galaxy: ['#4d3a8c', '#6450a8']};
  const WALLS = {eyes: null, navy: ['#324682', '#435a9e'], violet: ['#5c4a99', '#7460b5'], rose: ['#cf6f92', '#e698b3'], forest: ['#3a7859', '#4e9470'], night: ['#1c1f52', '#4b50a8'], sand: ['#bba687', '#cfbd9f'], snow: ['#cfd6e4', '#e6ebf4']};
  const PAPERS = ['plain', 'stripe', 'dot', 'star', 'heart', 'cloud', 'leaf', 'check', 'berry'];
  // 바닥: [무늬 번호, 색, 색]
  const FLOORS = {oak: [0, '#a8713f', '#c28a55'], walnut: [0, '#5e3a24', '#7a4e32'], birch: [0, '#c9a984', '#dcc3a2'], blush: [0, '#c98a80', '#e0a79c'], tile: [1, '#dfe4ee', '#596680'], carpet: [2, '#5a6484', '#5a6484'], grass: [3, '#3f8f45', '#6cc15a'], space: [4, '#0c0d2a', '#3a1f6d']};
  const QUILTS = {eyes: null, blue: '#2f6bff', violet: '#8a5cf6', pink: '#ff6b9f', green: '#3fbf80', sky: '#2fd3ff', yellow: '#ffc53d', cream: '#f1ebe2'}, PATCH = ['none', 'star', 'heart', 'dot'];
  const ROOFS = {eyes: null, blue: '#2f5bff', violet: '#8a5cf6', pink: '#e0457b', green: '#2f9e63', red: '#d9534a', orange: '#ffab1f', grey: '#5a6480'};
  // 가구: 차지하는 칸 [가로, 세로], 위에 올릴 수 있는 높이, 벽에 거는 것인지, 바닥에 까는 것인지, 작은 것인지(다른 것 위에 올라간다)
  const THINGS = {
    bed: {size: [7, 10]}, sofa: {size: [7, 4]}, bean: {size: [3, 3]}, chair: {size: [2, 2]}, desk: {size: [5, 3], top: .735}, pc: {size: [2, 2], small: true}, tv: {size: [6, 2]}, stand: {size: [2, 2], top: .525}, shelf: {size: [4, 2], top: 1.2},
    lamp: {size: [1, 1], small: true}, floorlamp: {size: [2, 2]}, mushroom: {size: [1, 1], small: true}, fish: {size: [1, 1], small: true}, plant: {size: [2, 2]}, cactus: {size: [1, 1], small: true}, teddy: {size: [1, 1], small: true}, berry: {size: [2, 2]}, rocket: {size: [2, 2]}, tree: {size: [4, 4]}, gift: {size: [1, 1], small: true},
    rug: {size: [7, 7], flat: true}, mat: {size: [8, 5], flat: true}, frame: {wall: [2.4, 2.4]}, clock: {wall: [1.8, 1.8]}, garland: {wall: [8, 1.2]},
  }, MOST = 40;
  const START = {wall: 'eyes', paper: 'star', floor: 'oak', quilt: 'eyes', patch: 'none', roof: 'eyes', things: [['bed', 1, 0, 0], ['stand', 9, 0, 0], ['lamp', 9.5, .5, 0], ['rug', 7, 7, 0], ['desk', 0, 11, 3], ['pc', .5, 12.5, 3], ['chair', 3, 12, 1], ['plant', 14, 0, 0], ['frame', 12.3, 5.1, 0, 40]]};
  // 집에 있는 동안 컴퓨터를 하는 시간인지. 7분씩 번갈아 자고 논다. 시계만 보고 정해서 집 밖과 집 안이 늘 같다
  const fun = h => Math.floor(Date.now() / 420000) % 2 === 1 && read(h).things.some(t => t[0] === 'pc');
  // 한 번에 바꾸는 방들
  const SETS = {
    start: START,
    berry: {wall: 'rose', paper: 'heart', floor: 'blush', quilt: 'pink', patch: 'heart', roof: 'pink', things: [['bed', 1, 0, 0], ['stand', 8, 0, 0], ['lamp', 8.5, .5, 0], ['shelf', 11, 0, 0], ['teddy', 12, .5, 0], ['berry', 13, 5, 0], ['berry', 10, 11, 0], ['bean', 0, 12, 3], ['rug', 8, 8, 0], ['frame', 9.4, 5.6, 0, 10], ['frame', 3, 6.8, 1, 32]]},
    forest: {wall: 'forest', paper: 'leaf', floor: 'grass', quilt: 'green', patch: 'none', roof: 'green', things: [['bed', 1, 0, 0], ['stand', 8, 0, 0], ['mushroom', 8.5, .5, 0], ['plant', 0, 14, 0], ['plant', 14, 0, 0], ['cactus', 11, 1, 0], ['mushroom', 13, 6, 0], ['mushroom', 14.5, 7.5, 0], ['bean', 10, 8, 0], ['frame', 12, 5.4, 0, 26], ['frame', 3, 6.6, 1, 43]]},
    space: {wall: 'night', paper: 'star', floor: 'space', quilt: 'sky', patch: 'star', roof: 'blue', things: [['bed', 1, 0, 0], ['stand', 8, 0, 0], ['fish', 8.5, .5, 0], ['rocket', 12, 1, 0], ['desk', 0, 11, 3], ['pc', .5, 12.5, 3], ['chair', 3, 12, 1], ['rug', 7, 7, 0], ['floorlamp', 14, 9, 0], ['frame', 9.4, 5.6, 0, 38], ['clock', 3, 6.8, 1]]},
    winter: {wall: 'navy', paper: 'dot', floor: 'walnut', quilt: 'cream', patch: 'none', roof: 'red', things: [['bed', 1, 0, 0], ['stand', 8, 0, 0], ['lamp', 8.5, .5, 0], ['tree', 11, 0, 0], ['gift', 11, 4.5, 0], ['gift', 12.5, 5, 0], ['gift', 14, 4.5, 0], ['mat', 6, 9, 0], ['teddy', 9.5, 11, 0], ['plant', 0, 14, 0], ['garland', 5, 8.6, 0], ['frame', 9.4, 5.6, 0, 36], ['clock', 3, 6.8, 1]]},
  };
  const read = h => { const o = {...START, ...(h && typeof h === 'object' ? h : {})}; o.things = (Array.isArray(o.things) ? o.things : START.things).filter(t => Array.isArray(t) && THINGS[t[0]]); if (!o.things.some(t => t[0] === 'bed')) o.things = [START.things[0], ...o.things]; return o; };
  const light = (h, k) => '#' + [1, 3, 5].map(i => Math.round(Math.min(255, parseInt(h.slice(i, i + 2), 16) * (1 - k) + 255 * k)).toString(16).padStart(2, '0')).join('');
  // PC의 시각에 따른 하늘. day 낮(0~1), dusk 해 뜰 때와 질 때(0~1)
  const {exp, max, min} = Math, soft = p => { p = max(0, min(1, p)); return p * p * (3 - 2 * p); };
  const hour = () => { const d = new Date(), q = /[?&]at=([\d.]+)/.exec(location.search); return q ? +q[1] : d.getHours() + d.getMinutes() / 60; };
  const sun = h => ({day: soft((h - 6.6) / 1.5) * (1 - soft((h - 17.2) / 1.7)), dusk: .95 * max(exp(-(((h - 7) / .75) ** 2)), exp(-(((h - 18.1) / .95) ** 2)))});
  return {fun, hour, sun, DYES, WALLS, PAPERS, FLOORS, QUILTS, PATCH, ROOFS, THINGS, MOST, SETS, START, read, light,
    wall: (h, eyes) => WALLS[h.wall] || EYEWALL[eyes] || EYEWALL.blue, quilt: (h, eyes) => QUILTS[h.quilt] || (DYES[eyes] || DYES.blue)[1], roof: (h, eyes) => ROOFS[h.roof] || (DYES[eyes] || DYES.blue)[1]};
})();
