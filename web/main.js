'use strict';
(() => {
const $ = id => document.getElementById(id), body = document.body, caption = $('caption');
const now = () => performance.now(), wait = ms => new Promise(r => setTimeout(r, ms));
let ws, linked = false, tries = 0, ready = {}, server = 'idle', asking = null, quietVoice = false;
let calmAt = now(), restAt = now(), openUntil = 0, asleep = false, closing = false, side = 'normal', chatting = false;

// ------------------------------------------------ 화면 배치
function mode(name) { body.dataset.mode = name; if (name !== 'pin') body.removeAttribute('data-look'); layout(); }
function layout() {
  const v = window.visualViewport;
  body.style.setProperty('--h', (v ? v.height : innerHeight) + 'px');
  if (v) body.style.top = v.offsetTop + 'px';
  const flat = innerWidth > innerHeight, top = v ? v.offsetTop : 0, sheet = document.querySelector('.sheet.open'), pinned = body.dataset.mode === 'pin' && flat;
  body.classList.toggle('tight', !flat && (v ? v.height : innerHeight) < 500);
  let {left, top: y, width, height} = $('space').getBoundingClientRect();
  if (sheet) {                                          // 설정이 열려도 복스는 남은 자리에 앉아서 바뀌는 모습을 보여 준다
    left = 0; y = top + (flat ? 0 : 6); width = flat ? sheet.offsetLeft : innerWidth; height = (flat ? v?.height || innerHeight : sheet.offsetTop) - (flat ? 0 : 10);
    if (body.classList.contains('tight')) y = -400;       // 키보드가 올라와 자리가 없으면 잠깐 비켜 준다
  } else if (chatting && body.hasAttribute('data-empty') && !flat && height < 330) { y += 48; height -= 48; }
  else if (body.dataset.side === 'task' && !chatting) {               // 할 일이 펼쳐지면 그 아래로, 눕혔으면 그 왼쪽으로
    const list = $('tasks'), under = list.offsetTop + list.offsetHeight + top;
    if (flat) width = Math.min(width, list.offsetLeft - 10 - left); else { height -= Math.max(0, under - y); y = Math.max(y, under); }
  }
  if (body.hasAttribute('data-ring')) { face.sit({left: 0, top: top + 24, width: flat ? innerWidth * .5 : innerWidth, height: (v?.height || innerHeight) * (flat ? .9 : .46) - 24}); return; }
  if (body.dataset.mode !== 'pin') ({left, top: y, width, height} = pc.sit({left, top: y, width, height}, !!sheet));
  // 자막과 버튼은 얼굴 아래쪽과 조금 겹쳐도 괜찮아서 그만큼 크게 앉는다
  face.sit({left, top: y, width, height: Math.max(90, height + (pinned || sheet ? 0 : 8))});
}
const resized = new ResizeObserver(() => requestAnimationFrame(() => { body.style.setProperty('--foot', $('panel').offsetHeight + 'px'); layout(); }));
resized.observe($('panel')); resized.observe($('tasks'));
for (const e of ['resize', 'scroll']) window.visualViewport?.addEventListener(e, layout);
addEventListener('resize', () => layout());
body.addEventListener('scroll', () => { body.scrollLeft = body.scrollTop = 0; });       // 화면 밖에 숨은 판 때문에 화면이 밀리지 않게

let capTimer;
function say(text = '', {dim = false, ms = 0, list = false} = {}) {
  clearTimeout(capTimer); caption.classList.remove('gone');
  if (dim || list || !text) caption.textContent = text;
  else {                                                // 복스가 하는 말은 낱말이 하나씩 떠오르고, 짧은 말은 문장 단위로 줄을 바꾼다
    let n = 0; const gap = Math.min(.028, .6 / text.split(/\s+/).length), bit = (tag, kids) => { const e = document.createElement('span'); if (tag) e.className = tag; e.append(...kids); return e; };
    const words = part => part.split(/(\s+)/).filter(Boolean).map(w => { if (!w.trim()) return w; const e = bit('', [w]); e.style.setProperty('--d', (n++ * gap).toFixed(3) + 's'); return e; });
    const lines = text.length > 170 ? [text] : text.replace(/([.!?…]["'”’)]?)(\s+)|(\s*\n\s*)/g, (_, end = '', gap = '', line = '') => `${end}\0${gap}${line}\0`).split('\0');
    caption.replaceChildren(...lines.filter(Boolean).flatMap(x => !x.trim() ? [x] : lines.length > 1 ? [bit('line', words(x))] : words(x)));
  }
  caption.classList.toggle('dim', dim); caption.classList.toggle('list', list); caption.scrollTop = 0;
  if (ms && text) capTimer = setTimeout(() => { caption.classList.add('gone'); capTimer = setTimeout(() => say(), 350); }, ms);
}
function stir() { calmAt = restAt = now(); body.classList.remove('calm'); }

// ------------------------------------------------ 표정 27개 둘러보기 (주소 뒤에 ?preview)
if (location.search === '?preview') {
  let i = 0; const show = () => { const n = face.names[i]; face.set(n); say(`${i + 1} / ${face.names.length}  ${n}`, {dim: true}); };
  const next = d => { i = (i + d + face.names.length) % face.names.length; show(); };
  $('face').onclick = e => next(e.clientX < innerWidth / 3 ? -1 : 1);
  onkeydown = e => next(e.key === 'ArrowLeft' ? -1 : 1);
  mode('preview'); show(); return;
}

// ------------------------------------------------ 소리 내기
let ctx, out, meter, clips = [], speech = null, giggling = -1e4;
function audio() {
  if (!ctx) {
    ctx = new (window.AudioContext || window.webkitAudioContext)({latencyHint: 'interactive'});
    out = ctx.createDynamicsCompressor(); const gain = ctx.createGain(); gain.gain.value = 1.5 * (settings.v.volume ?? 100) / 100;
    meter = ctx.createAnalyser(); meter.fftSize = 512;
    gain.connect(out); out.connect(meter); meter.connect(ctx.destination); out.input = gain;
  }
  if (ctx.state !== 'running') ctx.resume().catch(() => {});
  return ctx;
}
function fanfare() {      // 배지를 받았을 때 짧게 세 음
  if (!ctx || ctx.state !== 'running' || quietVoice || settings.v.chimes === false) return;
  const t = ctx.currentTime;
  [784, 988, 1319].forEach((f, i) => { const o = ctx.createOscillator(), a = ctx.createGain(), at = t + i * .09; o.type = 'triangle'; o.frequency.setValueAtTime(f, at); a.gain.setValueAtTime(.0001, at); a.gain.exponentialRampToValueAtTime(.06, at + .015); a.gain.exponentialRampToValueAtTime(.0001, at + (i === 2 ? .5 : .16)); o.connect(a); a.connect(ctx.destination); o.start(at); o.stop(at + .55); });
}
function chirp(up = true) {
  if (!ctx || ctx.state !== 'running' || quietVoice || settings.v.chimes === false) return;
  const o = ctx.createOscillator(), a = ctx.createGain(), t = ctx.currentTime;
  o.frequency.setValueAtTime(up ? 620 : 880, t); o.frequency.exponentialRampToValueAtTime(up ? 930 : 620, t + .11);
  a.gain.setValueAtTime(.0001, t); a.gain.exponentialRampToValueAtTime(.07, t + .02); a.gain.exponentialRampToValueAtTime(.0001, t + .17);
  o.connect(a); a.connect(ctx.destination); o.start(t); o.stop(t + .2);
}
// 목소리 미리 듣기: 설정을 열 때 받아 두고, 누르는 순간 튼다. 다른 걸 누르면 앞의 소리는 끊긴다
const tape = {}; let demo = 0, demoOff = null;
const tapes = names => { for (const n of names) tape[n] ||= fetch(n).then(r => r.ok ? r.arrayBuffer() : Promise.reject()).catch(() => { delete tape[n]; }); };
async function play(name, on) {
  const c = audio(), me = ++demo; if (speech) send({t: 'played', id: speech.id}); hush(); tapes([name]); const raw = await tape[name];
  const clip = raw && await c.decodeAudioData(raw.slice(0)).catch(() => null); if (!clip || me !== demo) return;
  const n = c.createBufferSource(); n.buffer = clip; n.connect(out.input); clips.push(n); demoOff = () => { demoOff = null; on(false); }; on(true); stir(); face.set('happy');
  n.onended = () => { clips = clips.filter(x => x !== n); demoOff?.(); if (!clips.length) { face.react(0); if (server === 'idle' && !speech) rest(); } }; n.start();
}
function hush() { demoOff?.(); for (const c of clips) { c.onended = null; try { c.stop(); } catch {} } clips = []; speech = null; face.react(0); }
const wave = new Float32Array(512);
let loud = 0, shown = 0;
(function pulse() {
  requestAnimationFrame(pulse);
  if (loud > .005 || shown > .005) { shown += (loud - shown) * (loud > shown ? .5 : .16); loud *= .86; $('mic').style.setProperty('--v', shown.toFixed(3)); }     // 마이크 눈이 내 목소리만큼 커진다
  if (!clips.length) return;
  meter.getFloatTimeDomainData(wave); let s = 0; for (const v of wave) s += v * v;
  face.react(Math.min(1, Math.sqrt(s / wave.length) * 5.5));
})();
async function sound(buf) {
  const head = new DataView(buf), id = head.getUint32(0), end = head.getUint8(5) === 1, me = speech;
  if (id === 0xffffffff) {                              // 따라 웃는 소리
    if (ctx?.state !== 'running' || quietVoice || speech) return;
    const clip = await ctx.decodeAudioData(buf.slice(6)).catch(() => null); if (!clip) return;
    const n = ctx.createBufferSource(); n.buffer = clip; n.connect(out.input); clips.push(n); n.onended = () => { clips = clips.filter(c => c !== n); if (!clips.length) face.react(0); }; n.start(); return;
  }
  if (!me || me.id !== id) return;
  const order = me.chain = me.chain.then(async () => {
    let clip = null;
    if (buf.byteLength > 6 && ctx && ctx.state === 'running' && !quietVoice) try { clip = await ctx.decodeAudioData(buf.slice(6)); } catch {}
    if (speech !== me) return;
    if (clip) {
      const node = ctx.createBufferSource(); node.buffer = clip; node.connect(out.input);
      const at = Math.max(ctx.currentTime + .02, me.next || 0); me.next = at + clip.duration + .06; clips.push(node);
      node.onended = () => { clips = clips.filter(c => c !== node); if (!clips.length) face.react(0); if (me.done && !clips.length) finish(me); };
      node.start(at);
      if (!me.began) { me.began = true; setTimeout(() => speech === me && show(me), Math.max(0, (at - ctx.currentTime) * 1000)); }
    }
    if (end) { me.done = true; if (!clips.length) finish(me); }
  });
  return order;
}
const show = m => { restAt = now(); face.set(m.emotion === 'idle' ? 'speaking' : m.emotion); };
function finish(m) { if (speech !== m) return; speech = null; face.react(0); send({t: 'played', id: m.id}); }

// ------------------------------------------------ 듣기
let stream, source, node, starting = false, noise = .003, before = [], open = false, silent = 0, voiced = 0, wantMic = true;
function heard(chunk) {
  if (demoOff) { if (open) { open = false; voiced = 0; send({t: 'gate'}); } before = []; return; }      // 견본의 "나 복스야"를 나를 부른 말로 듣지 않게
  let s = 0; for (const v of chunk) s += v * v;
  const rms = Math.sqrt(s / chunk.length) / 32768, voice = rms > Math.max(.0035, noise * 2.4);
  if (voice) loud = Math.max(loud, Math.min(1, rms * 9));
  if (!voice || rms < noise) noise += (rms - noise) * (rms < noise ? .12 : .015);
  if (!clips.length && (server === 'listening' || openUntil > now())) face.react(Math.min(1, rms * 9));
  if (!open) {
    before.push(chunk); if (before.length > 30) before.shift();
    voiced = voice ? voiced + 1 : 0;
    if (voiced < 2) return;
    open = true; silent = 0; const all = new Int16Array(before.length * 320); before.forEach((c, i) => all.set(c, i * 320)); before = []; bytes(all.buffer);
    return;
  }
  bytes(chunk.buffer); silent = voice ? 0 : silent + 1;
  if (silent > 45) { open = false; voiced = 0; send({t: 'gate'}); }    // 조용하면 보내지 않아서 데이터를 아낀다
}
function micOff() {
  source?.disconnect(); node?.disconnect(); if (node) node.port.onmessage = null;
  stream?.getTracks().forEach(t => { t.onended = null; t.stop(); }); stream = source = node = null; open = false; before = []; voiced = 0;
  $('mic').classList.remove('live'); send({t: 'mic', on: false});
}
async function micOn() {
  if (stream || starting) return !!stream;
  starting = true;
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw Object.assign(new Error(), {name: 'Insecure'});
    if (navigator.audioSession) navigator.audioSession.type = 'play-and-record';   // 아이폰에서 큰 스피커로 나오게
    const got = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1}});
    if (document.hidden) { got.getTracks().forEach(t => t.stop()); return false; }
    stream = got; const ac = audio();
    if (!ac.micReady) { await ac.audioWorklet.addModule('mic.js'); ac.micReady = true; }
    if (ac.state !== 'running') await Promise.race([ac.resume(), wait(800)]);
    source = ac.createMediaStreamSource(stream); node = new AudioWorkletNode(ac, 'vox-mic', {numberOfOutputs: 1});
    node.port.onmessage = e => heard(e.data); source.connect(node); node.connect(ac.destination);
    stream.getAudioTracks()[0].onended = () => { micOff(); rest(); };
    $('mic').classList.add('live'); send({t: 'mic', on: true}); return true;
  } catch (e) {
    micOff();
    say(e.name === 'NotAllowedError' ? T.t('micno')
      : e.name === 'Insecure' ? T.t('michttps') : T.t('micfail'), {dim: true, ms: 9000});
    return false;
  } finally { starting = false; }
}
let lock;
async function keepOn() { try { if (settings.v.screen === false) { await lock?.release(); lock = null; } else if (!document.hidden && (!lock || lock.released)) lock = await navigator.wakeLock?.request('screen'); } catch {} }

// ------------------------------------------------ 연결
const send = m => { if (ws?.readyState === 1) ws.send(JSON.stringify(m)); };
const bytes = b => { if (ws?.readyState === 1 && ws.bufferedAmount < 262144) ws.send(b); };
function connect() {
  if (closing) return;
  clearTimeout(connect.timer); face.set(tries > 2 ? 'disconnected' : 'connecting');
  let opened = false; const sock = ws = wire.ws('/ws');
  sock.binaryType = 'arraybuffer';
  const slow = setTimeout(() => sock.readyState === 0 && sock.close(), 9000);
  sock.onopen = () => { opened = true; clearTimeout(slow); };
  sock.onmessage = e => { if (sock !== ws) return; sock.seen = now(); typeof e.data === 'string' ? told(JSON.parse(e.data)) : sound(e.data); };
  sock.onclose = async () => {
    clearTimeout(slow); if (sock !== ws || closing) return;
    const was = linked; linked = false; body.classList.remove('on'); hush(); asking = null;
    if (!opened && !was && !(await alive())) { tries++; }
    else if (!opened) { const ok = await alive(); if (ok) { pin(); return; } tries++; }   // 서버는 살아 있는데 거절 = 로그인 필요
    if (was) { alarm.quiet(); face.set('disconnected'); say(T.t('lost'), {dim: true}); }
    else if (wire.far && tries > 1) { const why = await wire.reach(); if (sock !== ws || closing) return; if (why) say(T.t('far_' + why), {dim: true}); }      // PC의 주소가 바뀌었을 수도 있다
    else if (tries === 3) say(T.t(location.host.endsWith('.trycloudflare.com') ? 'moved' : 'away'), {dim: true});
    connect.timer = setTimeout(connect, Math.min(8000, 700 * 1.7 ** tries));
  };
}
async function alive() { if (wire.far) return wire.alive(); try { const c = new AbortController(); setTimeout(() => c.abort(), 6000); return (await fetch('/style.css', {cache: 'no-store', signal: c.signal})).ok; } catch { return false; } }
setInterval(() => {
  if (!linked) return;
  if (ws.seen && now() - ws.seen > 14000) { ws.close(); return; }
  send({t: 'ping'});
}, 5000);

// ------------------------------------------------ Task Mode / Normal Mode, 그리고 어디서나 열 수 있는 메시지 창
let shield = -1e4;
function setSide(name) {
  side = name; body.dataset.side = name; $('tasks').setAttribute('aria-hidden', name !== 'task' || chatting);
  for (const b of $('menu').querySelectorAll('[data-pick]')) b.setAttribute('aria-checked', b.dataset.pick === name);
  if (name !== 'code') studio.show(false);
  chat.ideas();
  layout();
}
function talk(open) {
  if (chatting === open) return;
  chatting = open; body.toggleAttribute('data-chat', open); $('msg').setAttribute('aria-pressed', open); send({t: 'writing', on: open});
  if (!open) { studio.show(false); chat.close(); studio.sheet(false); $('say').blur(); }
  setSide(side); say(); if (open) chat.down();
}
function menu(open) { body.classList.toggle('veil', open); $('menu').classList.toggle('open', open); $('menu').setAttribute('aria-hidden', !open); $('more').setAttribute('aria-expanded', open); if (open) stir(); }
$('more').onclick = () => { audio(); menu(!$('menu').classList.contains('open')); };
$('menu').onclick = e => { const b = e.target.closest('button'); if (!b) return; audio(); if (b.id === 'toset') { menu(false); settings.open(); return; } if (b.id === 'topc') { menu(false); talk(false); pc.open(); return; } if (b.id === 'tomail') { menu(false); mail.open(); return; } if (b.id === 'toalarm') { menu(false); alarm.open(); return; } if (b.id === 'toskill') { menu(false); skill.open(); return; } if (b.id === 'tostore') { menu(false); store.open(); return; } if (b.id === 'tobadge') { menu(false); badge.open(); return; } if (b.id === 'tomind') { menu(false); mind.open(); return; } if (b.id === 'topanic') { menu(false); send({t: 'panic'}); face.set('surprised'); return; } if (b.id === 'todress') { menu(false); dress.open(); return; } setSide(b.dataset.pick); send({t: 'mode', mode: b.dataset.pick}); menu(false); if (b.dataset.pick === 'code') { talk(true); face.set('curious'); } if (b.dataset.pick === 'task') glanceTasks(); };
const glanceTasks = () => innerWidth > innerHeight ? face.look(.9, -.2) : face.look(.45, -1);
document.addEventListener('pointerdown', e => { if ($('menu').classList.contains('open') && !e.target.closest('#menu,#more')) { menu(false); e.stopPropagation(); e.preventDefault(); shield = now(); } }, true);
let swipe = null;       // 메뉴를 닫으려고 누른 손길이 복스를 깨우지 않게
$('tasks').addEventListener('pointerdown', e => { swipe = {x: e.clientX, y: e.clientY}; });
$('tasks').addEventListener('pointermove', e => { if (swipe && e.clientX - swipe.x > 70 && Math.abs(e.clientY - swipe.y) < 40) { swipe = null; setSide('normal'); send({t: 'mode', mode: 'normal'}); } });

// ------------------------------------------------ PC가 알려 준 것
function told(m) {
  if (['hello', 'settings', 'facts', 'status', 'pin', 'repo-bad', 'models', 'chat', 'safe', 'safe-log'].includes(m.t)) settings.told(m);
  if (m.shop) store.know(m.shop);
  if (m.t === 'store') { store.told(m); return; }
  if (m.t.startsWith('skill') || m.t.startsWith('market')) { skill.told(m); return; }
  if (m.t.startsWith('mind')) { mind.told(m); return; }
  if (m.t === 'panic') { navigator.vibrate?.(60); return; }
  if (m.t.startsWith('badge')) { badge.told(m); return; }
  if (m.t === 'hello' || m.t === 'bell') bells.told(m);
  if (m.t.startsWith('mail')) { mail.told(m); return; }
  if (m.t.startsWith('alarm') || m.t === 'ring') { alarm.told(m); return; }
  if (m.t === 'beat') { beat(m); return; }
  if (m.t === 'wheel') { wheelPin = m.size; return; }
  if (m.t === 'hello') wheelPin = m.wheel || 0;
  if (m.t === 'app' || m.t === 'hello' || m.t === 'chat') studio.told(m), chat.told(m); else chat.told(m), studio.told(m);
  if (m.t === 'hello') {
    const first = !linked; linked = true; body.classList.add('on'); tries = 0; ready = m.ready; server = m.state; asleep = false; send({t: 'sound', on: !quietVoice}); if (document.hidden) send({t: 'seen', on: false}); if (chatting) send({t: 'writing', on: true});
    look = false; pc.trip(!!m.away, !!m.see, true); pc.told({on: !!m.helm, held: !!m.held, hello: true}); mode('home'); stir(); say(); setSide(m.mode || 'normal'); pc.refresh(); chat.todo($('list'), m.tasks || []);
    if (m.mode === 'code' && !told.once) talk(true); told.once = true;
    if (first) greet(m.busy);
  } else if (m.t === 'state') {
    server = m.s; if (m.s !== 'sleeping') asleep = false; stir();
    if (m.s === 'wake') { chirp(); say(); openUntil = now() + 10000; }
    if (m.s === 'idle') { openUntil = 0; rest(); return; }
    if (m.s === 'sleeping') asleep = true;
    if (!speech?.began && !alarm.ringing) face.set(m.s);
    if (pc.away()) { if (m.label) pc.step(m.label); } else if (m.label) say(m.label, {dim: true});
  } else if (m.t === 'hear') { stir(); if (written()) say(m.text, {dim: true}); }
  else if (m.t === 'heard') { stir(); say(written() ? m.text : '', {dim: true}); openUntil = 0; }
  else if (m.t === 'say') {
    if (body.hasAttribute('data-big') && !m.hold && m.text) helm.note(m.text.length > 170 ? m.text.slice(0, 168) + '…' : m.text, Math.min(9000, 2400 + m.text.length * 60));      // 화면을 크게 보고 있으면 자막이 가려진다
    stir(); hush(); speech = {id: m.id, emotion: m.emotion, chain: Promise.resolve()};
    say(m.detail ? `${m.text}\n\n${m.detail}` : written() || m.hold || !m.parts ? m.text : '', {list: !!m.detail});
    if (!m.parts) { show(speech); speech = null; } else face.set(m.emotion === 'idle' ? 'speaking' : m.emotion);
  } else if (m.t === 'open') {
    // 말이 끝난 뒤 표정을 잠깐 남겼다가 다시 귀를 기울인다
    openUntil = now() + m.seconds * 1000; stir(); server = 'idle';
    const n = face.state; setTimeout(() => { if (server === 'idle' && face.state === n) rest(); }, 1500);
    clearTimeout(capTimer); capTimer = setTimeout(() => { if (server === 'idle') { caption.classList.add('gone'); capTimer = setTimeout(() => say(), 350); } }, 9000 + caption.textContent.length * 60);
  } else if (m.t === 'confirm') { look = false; asking = m.id; stir(); say(m.text); $('ques').firstElementChild.textContent = m.text; mode('ask'); face.set('confirmation'); }
  else if (m.t === 'trip') { stir(); pc.trip(m.on, m.see); }
  else if (m.t === 'helm') { stir(); pc.told(m); }
  else if (m.t === 'confirmed') { asking = null; mode('home'); say(); }
  else if (m.t === 'quiet') hush();
  else if (m.t === 'mode') setSide(m.mode);
  else if (m.t === 'tasks') { chat.todo($('list'), m.tasks); if (!speech && !chatting && m.tasks.some(x => x.state === 'doing')) glanceTasks(); }
  else if (m.t === 'code') { stir(); if (!chatting) say(T.t('writing', m.lines || 0), {dim: true}); }
  else if (m.t === 'laugh') { stir(); asleep = false; if (!speech && !asking) { face.set('laughing'); giggling = now(); setTimeout(() => face.state === 'laughing' && now() - giggling > 1900 && rest(), 2300); } }
  else if (m.t === 'hint') say(m.text, {dim: true, ms: 4000});
  else if (m.t === 'pong') {
    const was = ready; ready = m.ready;
    if (was.hear === 'loading' && ready.hear === 'ready' && stream) say(T.t('ears'), {dim: true, ms: 5000});
  } else if (m.t === 'replaced') { closing = true; linked = false; micOff(); hush(); pc.reset(); face.set('sleeping'); say(T.t('elsewhere'), {dim: true}); $('face').onclick = () => location.reload(); }
  else if (m.t === 'bye') { closing = true; linked = false; micOff(); hush(); pc.reset(); face.set('shutdown'); say(T.t('bye'), {dim: true}); setTimeout(() => { closing = false; tries = 3; connect(); }, 6000); }
}
const written = () => settings.v.captions !== false;
async function greet(busy) {
  face.set('wake'); await wait(650);
  if (busy || !linked) return;
  if (ctx && ctx.state === 'running' && wantMic) await micOn();
  rest();
  if (!stream) say(ctx ? '' : T.t('poke'), {dim: true});
  else say(ready.hear === 'ready' ? T.t(settings.v.wake === false ? 'talkfree' : 'call') : ready.hear === 'error' ? T.t('deaf') : T.t('earswait'), {dim: true, ms: 6000});
}
function rest() {
  if (!linked || speech || asking || now() - giggling < 1900 || alarm.ringing) return;
  if (dress.isOpen()) { restAt = now(); face.set('idle'); return; }
  server = 'idle';
  if (tune && groovy()) { face.set('groove'); return; }
  face.set(asleep ? 'sleeping' : openUntil > now() && stream ? 'listening' : stream ? 'idle' : 'muted');
}

// PC에서 노래가 나오면 폰의 복스도 같은 박자에 손가락을 튕긴다. 소리는 PC만 낸다
let tune = null, fading = 0, partner = null, skews = [];
const groovy = () => linked && !speech && !asking && !asleep && openUntil < now() && body.dataset.mode === 'home' && !body.hasAttribute('data-chat') && !dress.isOpen() && !mail.isOpen() && !alarm.isOpen() && !alarm.ringing;
function beat(m) {
  clearTimeout(fading); if (!m.on) { tune = null; face.groove(null); if (face.state === 'groove') rest(); return; }
  skews = [...skews.slice(-7), m.now - Date.now()]; const skew = Math.max(...skews);      // PC 시계와의 차이. 가장 빨리 온 소식이 가장 정확하다
  tune = {at: m.at - skew, every: m.every, n: m.n}; face.groove(tune); fading = setTimeout(() => beat({on: false}), 9000); if (server === 'idle' && groovy()) face.set('groove');
}
setInterval(() => {
  const on = linked && !document.hidden && body.dataset.mode === 'home'; if (on !== partner && linked) { partner = on; send({t: 'dance', on}); } if (!linked) partner = null;
}, 1000);

// 혼자 있을 때: 두리번 → 심심 → 졸림 → 잠
let glance = 0;
setInterval(() => {
  if (now() - calmAt > 7000) body.classList.add('calm');
  if (!linked || server !== 'idle' || speech || asking || asleep || document.hidden || body.dataset.mode !== 'home' || dress.isOpen() || mail.isOpen() || alarm.isOpen() || alarm.ringing) return;
  if (tune && groovy()) { restAt = now(); if (face.state !== 'groove') face.set('groove'); return; }
  const idle = now() - restAt, s = face.state;
  if (openUntil && openUntil < now()) { openUntil = 0; rest(); return; }
  if (openUntil > now()) return;
  const nap = (settings.v.doze ?? 4) * 60000;
  if (nap && idle > nap) { asleep = true; send({t: 'sleep'}); face.set('sleeping'); }
  else if (nap && idle > nap * .75) face.set('tired');
  else if (idle > (nap || 240000) * .42) face.set(idle % 24000 < 4000 ? 'looking' : 'bored');
  else if (idle > 15000 && now() > glance) { glance = now() + 16000 + Math.random() * 16000; face.set(Math.random() < .5 ? 'looking' : 'curious'); setTimeout(() => ['looking', 'curious'].includes(face.state) && rest(), 2600); }
  else if (!['idle', 'muted', 'looking', 'curious', 'blink'].includes(s) && face.age > 1600) rest();
}, 400);

// ------------------------------------------------ PIN
/* look: 로그인이 아니라 PC 화면을 보려고 PIN을 다시 묻는 중 */
let digits = '', checking = false, look = false, SIZE = 0;
let wheelPin = 0;                        // 조종 PIN의 자릿수. 없으면 0
function sized() { const want = look === 'drive' && wheelPin || +body.dataset.pin || 4; if (SIZE === want) return; SIZE = want; $('dots').replaceChildren(...Array.from({length: SIZE}, () => document.createElement('i'))); }
sized();
function pinLook(drive) { look = drive ? 'drive' : true; body.setAttribute('data-look', ''); mode('pin'); digits = ''; dots(); if (!pc.away()) face.set('curious'); say(T.t(drive ? wheelPin ? 'pinwheel' : 'pindrive' : 'pinagain'), {dim: true}); }
function lookDone() { look = false; mode('home'); say(); rest(); }
function pin(message = '') { look = false; body.removeAttribute('data-look'); pc.reset(); settings.close(); dress.close(); mail.close(); alarm.close(); skill.close(); store.close(); badge.close(); mind.close(); alarm.quiet(); talk(false); chat.close(); studio.sheet(false); menu(false); setSide('normal'); mode('pin'); digits = ''; dots(); face.set('curious'); say(message, {dim: true}); }
function dots() { sized(); [...$('dots').children].forEach((d, i) => d.classList.toggle('on', i < digits.length)); }
async function key(k) {
  if (checking) return;
  if (k === 'quit') { if (look) lookDone(); return; }
  if (k === 'back') { digits = digits.slice(0, -1); if (!digits) face.set('curious'); }
  else if (digits.length < SIZE) { digits += k; face.set('peeking'); face.pinch(); face.look((digits.length / SIZE - .6) * .8, .35); }      // 안 보는 척
  dots(); say();
  if (digits.length < SIZE) return;
  checking = true; $('keys').classList.add('busy'); audio(); keepOn();   // 마지막 숫자를 누른 손짓으로 소리를 켠다
  try {
    const r = await wire.http(look ? '/look' : '/pair', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(look === 'drive' ? {pin: digits, drive: true} : {pin: digits})});
    if (r.ok) { const got = await r.json(); if (got.token) wire.keep({token: got.token, device: got.device}); face.set('success'); $('dots').classList.add('right'); say(); await wait(520); $('dots').classList.remove('right'); if (look) { lookDone(); pc.allow(got); return; } tries = 0; connect(); return; }
    if (look && r.status === 401) { pin(); return; }
    const why = (await r.json().catch(() => ({}))).error; $('dots').classList.add('wrong'); face.set('skeptical'); setTimeout(() => $('dots').classList.remove('wrong'), 450);
    digits = ''; dots(); say(why || T.t('again'), {dim: true});
  } catch { digits = ''; dots(); face.set('disconnected'); say(T.t('unreachable'), {dim: true}); }
  finally { checking = false; $('keys').classList.remove('busy'); }
}
$('keys').addEventListener('click', e => { const b = e.target.closest('button'); if (b) key(b.dataset.key || b.textContent); });
addEventListener('keydown', e => { if (body.dataset.mode === 'pin' && !settings.isOpen()) { if (/^\d$/.test(e.key)) key(e.key); else if (e.key === 'Backspace') key('back'); } });

// ------------------------------------------------ 손길
let taps = [];
$('face').onclick = async e => {
  if (!linked || now() - shield < 500) return;
  audio(); keepOn(); stir();
  if (alarm.ringing) { send({t: 'tap'}); return; }
  if (asking) return;
  taps = [...taps.filter(t => now() - t < 1600), now()];
  if (taps.length >= 4) { taps = []; server = 'idle'; face.set(Math.random() < .7 ? 'laughing' : 'angry'); send({t: 'boop'}); return; }
  if (!stream && !starting) { wantMic = true; if (!(await micOn())) { rest(); return; } }
  send({t: 'tap'});
};
$('face').addEventListener('pointermove', e => face.look(2 * e.clientX / innerWidth - 1, 2 * e.clientY / innerHeight - .9));
$('face').addEventListener('pointerdown', e => face.look(2 * e.clientX / innerWidth - 1, 2 * e.clientY / innerHeight - .9));
$('mic').onclick = async () => { audio(); stir(); if (stream) { wantMic = false; micOff(); openUntil = 0; chirp(false); rest(); } else { wantMic = true; keepOn(); if (await micOn()) { chirp(); say(T.t(settings.v.wake === false ? 'talkfree' : 'call'), {dim: true, ms: 4000}); } rest(); } };
$('sound').onclick = () => { audio(); stir(); quietVoice = !quietVoice; $('sound').classList.toggle('quiet', quietVoice); send({t: 'sound', on: !quietVoice}); if (quietVoice && speech) { const m = speech; hush(); send({t: 'played', id: m.id}); } };
$('msg').onclick = () => { audio(); stir(); talk(!chatting); if (chatting) { $('say').focus(); face.set('curious'); } else rest(); };
$('ques').onclick = $('ask').onclick = e => { const b = e.target.closest('button'); if (b && asking) { audio(); send({t: 'confirm', id: asking, ok: b.dataset.ok === '1'}); asking = null; hush(); say(); mode('home'); face.set('thinking'); } };

addEventListener('online', () => { if (!linked && body.dataset.mode !== 'pin') { tries = 0; connect(); } });      // 와이파이와 LTE를 오갈 때 바로 다시 잇는다
document.addEventListener('visibilitychange', () => {
  pc.refresh(); send({t: 'seen', on: !document.hidden});      // 화면에 없을 때만 알림을 보낸다
  if (document.hidden) { wantMic = wantMic && (!!stream || starting || !ctx); micOff(); hush(); face.set('shutdown'); }
  else { stir(); keepOn(); if (ctx) audio(); if (!linked) { if (body.dataset.mode !== 'pin') { tries = 0; connect(); } else face.set('curious'); } else { if (now() - (ws.seen || 0) > 12000) ws.close(); else greet(false); } }
});
document.addEventListener('gesturestart', e => e.preventDefault());
document.addEventListener('dblclick', e => e.preventDefault());

// 어디를 누르든 복스가 그쪽을 본다
document.addEventListener('pointerdown', e => face.look(2 * e.clientX / innerWidth - 1, 2 * e.clientY / innerHeight - .9), {capture: true, passive: true});
// 판의 머리를 잡고 끌어내리면 닫힌다
function drag(sheet, close) {
  const head = sheet.querySelector('header'); let from = null;
  head.addEventListener('pointerdown', e => { if (e.target.closest('button') || innerWidth > innerHeight) return; from = {y: e.clientY, at: now()}; head.setPointerCapture(e.pointerId); sheet.classList.add('held'); });
  head.addEventListener('pointermove', e => { if (!from) return; const d = e.clientY - from.y; sheet.style.setProperty('--drag', (d > 0 ? d : d / 6) + 'px'); });
  const drop = e => { if (!from) return; const d = e.clientY - from.y, quick = d / Math.max(1, now() - from.at) > .55; from = null; sheet.classList.remove('held'); sheet.style.removeProperty('--drag'); if (d > 110 || d > 30 && quick) close(); };
  head.addEventListener('pointerup', drop); head.addEventListener('pointercancel', drop);
}
drag($('settings'), settings.close); drag($('models'), chat.close); drag($('apps'), () => studio.sheet(false)); drag($('dress'), dress.close); drag($('mail'), mail.close); drag($('alarm'), alarm.close);

settings.init({send, layout, tapes, demo: play, shield: () => { shield = now(); }, run: text => { audio(); send({t: 'text', text}); }, models: () => { talk(true); chat.open(); }, apply: v => {
  face.style(v); dress.draw(); body.dataset.text = v.text; body.dataset.eyes = v.eyes; if (out) out.input.gain.value = 1.5 * v.volume / 100; keepOn(); pc.paint(); layout();
}});
bells.init({send, draw: settings.redraw});
pc.init({wheel: () => wheelPin > 0, send, layout, rest, say: text => say(text), hushed: text => { if (caption.textContent.replace(/\s+/g, ' ') === text) say(); }, linked: () => linked, busy: () => checking, pin: pinLook, audio: () => { audio(); keepOn(); stir(); }});
mail.init({send, layout, rest, shield: () => { shield = now(); }});
skill.init({send, layout, mail: () => mail.open()}); store.init({send, layout}); mind.init({send, layout});
badge.init({send, layout, chime: fanfare, cheer: () => { if (server !== 'idle' || speech || alarm.ringing || asleep) return; face.set('happy'); const n = face.state; setTimeout(() => { if (server === 'idle' && face.state === n) rest(); }, 2600); }});
alarm.init({send, layout, rest, audio: () => { stir(); return audio(); }, out: () => out.input, clear: () => { hush(); menu(false); settings.close(); dress.close(); mail.close(); studio.sheet(false); }, shield: () => { shield = now(); }});
dress.init({layout, rest, stir, shield: () => { shield = now(); }});
chat.init({send, layout, hold: what => what ? face.carry(what) : face.carrying !== 'letter' && face.carry(''), shield: () => { shield = now(); }, audio: () => { audio(); keepOn(); stir(); }});
studio.init({send, layout, talk, shield: () => { shield = now(); }, audio: () => { audio(); keepOn(); stir(); }});
$('say').addEventListener('focus', () => { if (matchMedia('(hover:none)').matches) body.classList.add('typing'); layout(); });
$('say').addEventListener('blur', () => { body.classList.remove('typing'); layout(); });
layout(); if (wire.far) wire.open({say: text => say(text, {dim: true}), face: name => face.set(name), mode}).then(connect); else setTimeout(connect, 900);
})();
