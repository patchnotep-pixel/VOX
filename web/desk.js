'use strict';
/* PC의 VOX 앱 창. 상태는 앱(host.py)이 알려 주고, 여기서는 보여 주기만 한다. */
(() => {
const $ = id => document.getElementById(id), body = document.body, wait = ms => new Promise(r => setTimeout(r, ms));
const W = {
  hi: ['Hi, I\'m Vox.\nPick a PIN for your phone.', '안녕, 나 복스야.\n폰에서 쓸 PIN을 정해 줘.'], change: ['Pick a new PIN.\nYour phone will ask for it.', '새 PIN을 정해 줘.\n폰에서 다시 물어볼 거야.'], rule: ['6 to 8 digits.', '숫자 6~8자리.'],
  twice: ['Once more, so I get it right.', '확인하게 한 번 더 눌러 줘.'], differ: ['Those two were different. From the top.', '두 번호가 달라. 처음부터 다시.'], pinok: ['Got it. I didn\'t peek.', '좋아. 난 안 봤어.'], later: ['Cancel', '취소'],
  back: ['Delete', '지우기'], next: ['Next', '다음'],
  opening: ['Opening the door to the internet', '인터넷으로 나가는 문을 여는 중'], open: ['Type this into Safari on your iPhone.', '아이폰 Safari 주소창에 이걸 쳐 줘.'], openqr: ['Scan the code with your iPhone camera.', '아이폰 카메라로 QR 코드를 비춰 줘.'], phone: ['Your iPhone is here.', '아이폰이랑 연결됐어.'], copied: ['Copied.', '복사했어.'], copy: ['Copy the address', '주소 복사'],
  problem: ['Your phone can\'t reach me yet.', '아직 폰에서 들어올 수 없어.'], failed: ['I got stuck.', '하다가 막혔어.'], busy: ['Another Vox is already running on this PC.', '이 PC에 다른 복스가 이미 켜져 있어.'], busy2: ['It was started from a terminal. Turn it off and continue here?', '터미널에서 켠 거야. 그걸 끄고 여기서 이어 할까?'],
  again: ['Try again', '다시 해 보기'], way: ['Switch to Cloudflare Mode', 'Cloudflare 모드로 바꾸기'], ways: ['How to connect', '연결 방식'], ip: ['IP Mode', 'IP 모드'], cloud: ['Cloudflare Mode', 'Cloudflare 모드'], iptag: ['Caution', '주의'], cloudtag: ['Recommended', '권장'],
  app: ['Home screen app', '홈 화면 앱'], apptag: ['Alerts', '알림'], openapp: ['Scan the code, then add me to your home screen.', 'QR 코드를 비추고, 나를 홈 화면에 넣어 줘.'], apptip: ['The address on your phone never changes, and I can send you notifications while VOX is closed. For that, your PC leaves its address on heyvox.pages.dev, locked so that only your phone can open it. The PIN stays as it is.', '폰에서 여는 주소가 안 바뀌고, VOX를 닫아 둬도 알림이 와. 그러려고 PC 주소를 잠가서 heyvox.pages.dev에 맡겨 둬. 네 폰만 열어 볼 수 있고, PIN은 그대로 있어야 해.'],
  iptip: ['Your home\'s internet address (IP) is visible, and two doors on your router (80 and 1234) stay open. Strangers scanning the internet can get as far as the sign-in screen, though not in without your PIN. On some routers and internet providers it doesn\'t work at all.', '집 인터넷 주소(IP)가 그대로 보이고, 공유기에 문 두 개(80, 1234)를 열어 둬야 해. 인터넷을 훑고 다니는 낯선 사람이 로그인 화면까지는 올 수 있어. PIN을 모르면 못 들어와. 공유기나 통신사에 따라 아예 안 되기도 해.'],
  cloudtip: ['Works without touching the router, and your home\'s address stays hidden. What you say and see passes through Cloudflare\'s servers, and the address changes each time VOX starts.', '공유기를 안 건드려도 되고, 집 인터넷 주소도 안 보여. 대신 주고받는 게 Cloudflare 서버를 지나가고, 주소는 VOX를 켤 때마다 바뀌어.'], cloud2: ['With Cloudflare you can leave the router alone. What you say and see then passes through its servers.', 'Cloudflare로 하면 공유기를 안 건드려도 돼. 대신 주고받는 게 그 서버를 지나가.'], short: ['Your PIN is short. 6 digits or more is much safer.', 'PIN이 짧아. 6자리부터가 훨씬 안전해.'], take: ['Continue here', '여기서 이어 하기'], seelog: ['Show the log', '기록 보기'], bye: ['Bye. See you soon.', '안녕, 또 봐.'],
  fresh: ['Update to {}', '{}로 업데이트'], getting: ['Downloading {}%', '받는 중 {}%'], asking: ['Say yes to your PC', 'PC가 물어보면 허락해 줘'], restart: ['Coming right back', '금방 돌아올게'], gopage: ['Get {}', '{} 받으러 가기'], retry: ['Try the update again', '업데이트 다시 해 보기'], updated: ['I\'m {} now!', '나 이제 {}야!'],
  myapps: ['My apps', '내 앱'], wheelpin: ['Control PIN', '조종 PIN'], wheeltag: ['From anywhere', '밖에서도'], wheeltip: ['A second PIN, only for controlling this PC from your phone. With it you can take control from anywhere, without anyone pressing Yes at the PC. Without it, the PC asks each new phone. Tap again to remove it.', '폰으로 이 PC를 조종할 때만 쓰는 두 번째 PIN이야. 정해 두면 PC 앞에서 아무도 허락을 안 눌러도 밖에서 바로 조종할 수 있어. 없으면 새 폰마다 PC에서 물어봐. 다시 누르면 지워져.'], wheelask: ['Pick a PIN just for controlling.\nMake it different from your sign-in PIN.', '조종할 때만 쓸 PIN을 정해 줘.\n로그인 PIN이랑 다른 번호로.'], wheelok: ['Done! Now you can take the wheel from anywhere.', '됐어! 이제 밖에서도 조종할 수 있어.'], wheeloff: ['Control PIN removed.', '조종 PIN을 지웠어.'],
  steered: ['Your phone has the wheel', '폰에서 조종하는 중'], cut: ['Stop', '끊기'], undrive: ['Stop phones from controlling this PC', '폰으로 조종하는 허락 거두기'],
  check: ['Check for new versions', '새 버전 알아서 확인하기'], look: ['Check now', '지금 새 버전 있나 보기'], looking: ['Checking', '보는 중'], newest: ['This is the newest one', '이게 제일 새 거야'], away: ['Couldn\'t reach the site', '사이트에 못 갔어'],
  of: ['{} of {} GB', '{} / {}GB'], brain: ['Getting my brain', '머리를 받는 중'], nap: ['Resting. Say “Hey, Vox” and I\'ll wake up.', '쉬는 중이야. “헤이, 복스” 하고 부르면 깰게.'], waking: ['Waking up my brain. I can chat in a moment.', '머리를 깨우는 중이야. 조금 뒤면 대화할 수 있어.'], ears: ['Getting my ears and voice ready.', '귀랑 목소리를 준비하고 있어.'],
  tries: ['Someone typed a wrong PIN {} times.', '누가 PIN을 {}번 틀렸어.'], unseen: ['The outside check couldn\'t get in.', '바깥에서 확인해 보니 들어오지 못했어.'],
  fivemore: ['5 more minutes', '5분만 더'], fivelater: ['Again in 5 minutes', '5분 뒤에 다시'], imup: ['I\'m up', '일어났어'], no: ['No', '아니'], yes: ['Yes', '응'], ok: ['Got it', '알았어'], timesup: ['Time\'s up', '시간 다 됐어'],
  qr: ['QR code', 'QR 코드'], scan: ['Point your iPhone camera here', '아이폰 카메라로 비춰 줘'], pin: ['PIN', 'PIN'], desk: ['Desktop', 'Desktop'], deskon: ['Look at the bottom right of your screen!', '화면 오른쪽 아래를 봐!'], deskoff: ['Back in here.', '다시 여기로 들어왔어.'], more: ['More', '더 보기'], login: ['Open when I log in', '로그인하면 자동으로 켜기'], keep: ['Keep running when closed', '창을 닫아도 계속 켜 두기'], hands: ['Hands off (Vox won\'t touch the PC)', '손 떼기 (복스가 PC를 안 건드림)'], log: ['Show the log', '기록 보기'], quit: ['Turn off Vox', '복스 끄기'], sure: ['Click again to turn off', '한 번 더 누르면 꺼'], lang: ['Language', '언어'],
};
let s = {step: 'boot', ready: {}}, ko = document.documentElement.lang === 'ko', said = '', flash = 0;
const t = (k, ...x) => x.reduce((a, b) => a.replace('{}', b), W[k][ko ? 1 : 0]);
const send = async m => { try { return await (await fetch('do', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(m)})).json(); } catch { return {}; } };

// ------------------------------------------------ 자리
function layout() {
  body.style.setProperty('--h', innerHeight + 'px');
  if (s.ring || s.ask) { const flat = innerWidth > innerHeight; face.sit({left: 0, top: 24, width: innerWidth * (flat ? .5 : 1), height: innerHeight * (flat ? 1 : .46) - 48}); return; }
  let {left, top, width, height} = $('space').getBoundingClientRect(); const wide = innerWidth > 640, q = body.hasAttribute('data-qr');
  if (q && wide) width = $('qr').offsetLeft - 10; else if (q) { top = innerHeight; height = 200; }
  face.sit({left, top: top + 8, width, height: Math.max(120, height - 4)});
}
new ResizeObserver(() => requestAnimationFrame(layout)).observe($('foot'));
addEventListener('resize', layout);
function say(text, loud = false) {
  $('line').classList.toggle('loud', loud); if (text === said) return;
  said = text; $('line').textContent = text; $('line').classList.remove('swap'); void $('line').offsetWidth; $('line').classList.add('swap');
}

// ------------------------------------------------ 상태 그리기
const gb = n => (n / 1e9).toFixed(1), FACES = {boot: 'booting', setup: 'working', opening: 'connecting', open: 'idle', problem: 'confused', failed: 'sad', busy: 'curious', bye: 'shutdown'};
let mood = 0;
function draw() {
  if (body.dataset.step !== s.step) { body.dataset.step = s.step; mood = 0; if (s.step !== 'open') qr(false); }
  body.toggleAttribute('data-phone', s.step === 'open' && s.phone); body.dataset.eyes = s.eyes || 'blue'; face.style({eyes: s.eyes, hands: true, motion: 'normal', hat: s.hat, stickers: s.stickers, paws: s.paws});
  if (choosing) return;
  if (!s.pin && !['busy', 'bye', 'boot'].includes(s.step)) { pick(true); return; }
  const part = s.step === 'setup' ? s : s.step === 'open' && s.get ? s.get : null, load = part ? part.total ? 'part' : 'wait' : s.step === 'opening' ? 'wait' : '';
  load ? body.dataset.load = load : delete body.dataset.load;
  if (part?.total) { const v = Math.min(1, part.done / part.total); $('load').style.setProperty('--v', v.toFixed(4)); $('load').setAttribute('aria-valuenow', Math.round(v * 100)); }
  $('addr').firstElementChild.textContent = s.app?.on ? 'heyvox.pages.dev/app' : s.url; $('addr').classList.toggle('app', !!s.app?.on);
  if (s.step === 'setup') say(s.what + (s.what && !/[.…]$/.test(s.what) ? '…' : ''), true);
  else if (s.step === 'opening') say(s.what || t('opening'), true);
  else if (s.step === 'open' && performance.now() < loudly[1]) say(loudly[0], true);
  else if (s.step === 'open') s.phone ? say(t('phone'), true) : say(performance.now() < flash ? t('copied') : t(s.app?.on ? 'openapp' : s.url.includes('trycloudflare') ? 'openqr' : 'open'));
  else if (s.step === 'bye') say(t('bye'), true);
  else if (s.step === 'busy') say(t('busy'), true);
  else if (s.step !== 'boot') say(t(s.step), true);
  let note = '', hot = false; const bad = s.update?.stage === 'fail' && s.update.why;
  if (part?.total) note = (s.step === 'open' ? t('brain') + ' · ' : '') + (part.total > 5e7 ? t('of', gb(part.done), gb(part.total)) : Math.round(part.done / part.total * 100) + '%');
  else if (s.step === 'open') { if (s.stuck) { note = s.stuck; hot = true; } else if (s.tries) { note = t('tries', s.tries); hot = true; } else if (s.nap) note = t('nap'); else if (s.ready.mind === 'loading') note = t('waking'); else if (s.ready.hear === 'loading' || s.ready.voice === 'loading') note = t('ears'); else if (s.pin < 6) note = t('short'); }
  else if (s.step === 'problem' && !s.cloud) note = t('cloud2');
  if (bad) { note = bad; hot = true; }
  $('note').textContent = note; $('note').classList.toggle('hot', hot);
  const why = s.step === 'busy' ? [t('busy2')] : ['problem', 'failed'].includes(s.step) || s.step === 'open' && !s.phone ? s.lines || [] : [];
  $('why').replaceChildren(...why.map(x => { const e = document.createElement('li'); e.textContent = x; return e; }));
  $('act').textContent = t(s.step === 'busy' ? 'take' : 'again'); $('seelog').textContent = t('seelog'); $('seelog').hidden = s.step !== 'failed'; $('act').hidden = s.step === 'busy' && s.windows; $('way').hidden = s.step !== 'problem' || s.cloud; $('addr').classList.toggle('far', s.url.length > 24 && !s.app?.on);
  const nap = s.step === 'open' && s.nap;
  if (s.step === 'open' && s.phone && !(nap && ['idle', 'sleeping'].includes(s.face))) { if (face.state !== s.face) face.set(s.face); }
  else if (performance.now() > mood) face.set(nap ? 'sleeping' : FACES[s.step] || 'idle');
}
// 알람: 작은 복스가 없는 PC에서도 끌 수 있게 이 창에서도 보여 준다. 소리는 서버가 낸다
function toll(was) {
  const r = s.ring, q = !r && s.ask, on = !!(r || q); body.toggleAttribute('data-ring', on); $('ring').setAttribute('aria-hidden', !on); face.toll(r ? {off: r.now - Date.now(), soft: r.soft} : null); layout(); if (!on) { if (was) glad('happy', 1600); return; }
  menu(false); $('ringtime').textContent = q ? '' : r.kind === 'timer' ? t('timesup') : r.clock; $('ringline').textContent = q ? q.text : r.line; $('ringlater').textContent = t(q ? 'no' : r.kind === 'alarm' ? 'fivemore' : 'fivelater'); $('ringoff').textContent = t(q ? 'yes' : r.kind === 'alarm' ? 'imup' : 'ok'); if (q) glad('confirmation', 32000);
}
const answer = (ok, m) => () => { if (s.ring) send({do: 'talk', m}); else if (s.ask) send({do: 'talk', m: {t: 'confirm', id: s.ask.id, ok}}); };
$('ringoff').onclick = answer(true, {t: 'ring-off'}); $('ringlater').onclick = answer(false, {t: 'ring-later', minutes: 5});
// 새 버전: 버튼 하나로 받고, 설치하고, 다시 켠다
function fresh() {
  const u = s.update, b = $('renew'), k = u?.stage; b.hidden = !u; $('look').firstElementChild.textContent = t(s.looked && W[s.looked] ? s.looked : 'look'); if (!u) return;
  const v = k === 'get' ? Math.min(1, u.done / u.total) : k === 'ask' || k === 'restart' ? 1 : 0;
  b.querySelector('span').textContent = k === 'get' ? t('getting', Math.floor(v * 100)) : k === 'ask' ? t('asking') : k === 'restart' ? t('restart') : k === 'fail' ? t('retry') : t(u.able ? 'fresh' : 'gopage', u.v);
  b.classList.toggle('busy', ['get', 'ask', 'restart'].includes(k)); b.style.setProperty('--v', v);
}
function words() {
  for (const [id, k] of [['toqr', 'qr'], ['topin', 'pin'], ['todesk', 'desk'], ['app', 'app'], ['wheelpin', 'wheelpin'], ['myapps', 'myapps'], ['login', 'login'], ['keep', 'keep'], ['hands', 'hands'], ['check', 'check'], ['log', 'log'], ['quit', 'quit']]) $(id).querySelector('span').textContent = t(k);
  for (const [id, k] of [['addr', 'copy'], ['more', 'more'], ['tongue', 'lang'], ['toqr', 'qr'], ['topin', 'pin'], ['todesk', 'desk']]) $(id).setAttribute('aria-label', t(k));
  $('ways').setAttribute('aria-label', t('ways')); for (const b of $('ways').querySelectorAll('[data-way]')) b.firstElementChild.textContent = t(b.dataset.way); for (const b of $('menu').querySelectorAll('.tag')) b.textContent = t(b.dataset.tip + 'tag');
  $('helm').querySelector('span').textContent = t('steered'); $('helm').querySelector('button').textContent = t('cut'); $('undrive').firstElementChild.textContent = t('undrive');
  $('way').textContent = t('way'); $('qr').querySelector('figcaption').textContent = t('scan'); $('later').textContent = t('later');
  document.querySelector('[data-key=back]').setAttribute('aria-label', t('back')); document.querySelector('[data-key=next]').setAttribute('aria-label', t('next'));
  for (const b of $('tongue').children) b.setAttribute('aria-checked', b.dataset.lang === (ko ? 'ko' : 'en'));
}
function told(m) {
  const before = s; s = {...s, ...m};
  if ('lang' in m) { ko = m.lang === 'ko'; document.documentElement.lang = m.lang; words(); if (choosing) ask(); }
  if ('qr' in m || 'app' in m) paint(); $('app').setAttribute('aria-checked', !!s.app?.on); $('wheelpin').setAttribute('aria-checked', !!s.wheel);
  $('helm').hidden = !s.helm; $('undrive').hidden = !s.drivers;
  if ('ring' in m || 'ask' in m) toll(before.ring || before.ask);
  if (m.pin && kind === 'pin' && choosing && !busy && $('later').hidden) pick(false);       // 다른 곳에서 이미 정했다
  if (m.fresh) { cheer = m.fresh; } if (cheer && s.step === 'open' && !choosing) { const v = cheer; cheer = ''; loudly = [t('updated', v), performance.now() + 6000]; setTimeout(() => { glad('success', 2600); }, 700); setTimeout(draw, 6050); }
  if (before.update?.stage !== 'fail' && s.update?.stage === 'fail') glad('sad', 2600);
  $('todesk').hidden = !s.deskable; $('todesk').setAttribute('aria-pressed', !!s.desk); $('check').setAttribute('aria-checked', !!s.check); $('hands').setAttribute('aria-checked', !!s.handsoff); fresh(); $('login').setAttribute('aria-checked', !!s.login); for (const b of $('ways').querySelectorAll('[data-way]')) b.setAttribute('aria-checked', (b.dataset.way === 'cloud') === !!s.cloud); $('keep').setAttribute('aria-checked', !!s.keep); $('ver').textContent = 'VOX ' + (s.version || '');
  if (before.step !== 'open' && s.step === 'open' && before.step !== 'boot' && !choosing) glad('success', 1500);
  if (s.step === 'open' && (before.step !== 'open' || before.url !== s.url)) setTimeout(scan, 60);
  if (before.app && !before.app.on && s.app?.on && s.step === 'open' && !choosing) { menu(false); qr(true); glad('success', 1600); }
  if (!before.phone && s.phone) qr(false);
  if (!before.phone && s.phone) glad('happy', 1800); else if (before.nap && !s.nap && s.step === 'open') glad('wake', 900);
  draw();
}
function scan() { if (s.step === 'open' && (s.app?.on || s.url.includes('trycloudflare')) && !choosing && !s.phone) qr(true); }       // 긴 주소는 치지 않고 찍게
function glad(name, ms) { mood = performance.now() + ms; face.set(name); setTimeout(draw, ms + 30); }

// ------------------------------------------------ PIN 정하기: 두 번 눌러서 맞으면 저장
let kind = 'pin', choosing = false, cheer = '', loudly = ['', 0], digits = '', first = '', busy = false;
function pick(open, initial = !s.pin, what = 'pin') {
  kind = what;   choosing = open; body.toggleAttribute('data-pin', open); digits = first = ''; busy = false; menu(false); qr(false);
  if (open) { $('later').hidden = initial; face.set('curious'); ask(); } else { said = ''; mood = 0; draw(); setTimeout(scan, 60); }
  dots(); requestAnimationFrame(layout);
}
function ask() {
  if (first) { say(t('twice'), true); return; }
  const [a, b] = t(kind === 'wheel' ? 'wheelask' : s.pin ? 'change' : 'hi').split('\n');
  say(a + ' ' + b, true); $('line').replaceChildren(a, document.createElement('br'), b, Object.assign(document.createElement('small'), {textContent: t('rule')}));
}
function dots() {
  const n = Math.max(first ? first.length : 6, digits.length);
  while ($('dots').children.length < n) $('dots').append(document.createElement('i'));
  while ($('dots').children.length > n) $('dots').lastChild.remove();
  [...$('dots').children].forEach((d, i) => d.classList.toggle('on', i < digits.length));
  document.querySelector('[data-key=next]').disabled = digits.length < (first ? first.length : 6);
}
async function no(text) { $('dots').classList.add('wrong'); face.set('skeptical'); setTimeout(() => $('dots').classList.remove('wrong'), 450); digits = first = ''; dots(); say(text, true); }
async function key(k) {
  if (busy) return;
  if (k === 'back') { digits = digits.slice(0, -1); if (!digits) face.set('curious'); dots(); return; }
  if (k !== 'next') { if (digits.length < 8) { digits += k; face.set('peeking'); face.pinch(); face.look((digits.length / 8 - .6) * .8 + .3, .35); } dots(); return; }
  if (digits.length < 6) return;
  if (!first) {
    busy = true; const r = await send({do: 'check', pin: digits}); busy = false;
    if (r.error) { no(r.error); return; }
    first = digits; digits = ''; dots(); ask(); return;
  }
  if (first !== digits) { no(t('differ')); return; }
  busy = true; const r = await send({do: kind, pin: digits});
  if (r.error !== undefined) { busy = false; no(r.error); return; }
  $('dots').classList.add('right'); face.set('success'); say(t(kind === 'wheel' ? 'wheelok' : 'pinok'), true); await wait(kind === 'wheel' ? 1900 : 1100); $('dots').classList.remove('right'); if (kind === 'pin') s.pin = s.pin || digits.length; pick(false);
}
$('keys').addEventListener('click', e => { const b = e.target.closest('button'); if (b) key(b.dataset.key || b.textContent); b?.blur(); });
$('later').onclick = () => pick(false);
$('topin').onclick = () => pick(true, false);
$('myapps').onclick = () => { menu(false); apps.show(); };
$('wheelpin').onclick = async () => { if (!s.wheel) { pick(true, false, 'wheel'); return; } menu(false); await send({do: 'wheel', pin: ''}); loudly = [t('wheeloff'), performance.now() + 2600]; draw(); setTimeout(draw, 2650); };
// 데스크탑 모드: 복스가 창 밖으로 나가 화면 오른쪽 아래에 산다
$('todesk').onclick = () => { const on = !s.desk; send({do: 'desk', on}); loudly = [t(on ? 'deskon' : 'deskoff'), performance.now() + 3200]; draw(); setTimeout(draw, 3250); glad(on ? 'success' : 'happy', 1800); if (on) face.look(1, 1); $('todesk').blur(); };

// ------------------------------------------------ QR, 주소, 메뉴
function paint() {
  const c = $('qr').querySelector('canvas'), g = c.getContext('2d'), rows = (s.app?.on ? s.app.qr : s.qr) || [], n = rows.length + 8, k = 8; $('code').textContent = s.app?.on ? s.app.code : '';
  c.width = c.height = n * k; g.fillStyle = '#fff'; g.fillRect(0, 0, n * k, n * k); g.fillStyle = '#000';
  rows.forEach((row, y) => [...row].forEach((x, i) => { if (x === '1') g.fillRect((i + 4) * k, (y + 4) * k, k, k); }));
}
function qr(open) { body.toggleAttribute('data-qr', open); $('qr').setAttribute('aria-hidden', !open); $('toqr').setAttribute('aria-pressed', open); layout(); if (open) face.look(.9, 0); }
$('toqr').onclick = () => qr(!body.hasAttribute('data-qr'));
$('addr').onclick = async () => {
  const text = s.app?.on ? s.app.link : s.url; let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch { const e = document.createElement('textarea'); e.value = text; e.className = 'off'; body.append(e); e.select(); ok = document.execCommand('copy'); e.remove(); }
  if (ok) { flash = performance.now() + 1800; $('addr').classList.add('copied'); glad('happy', 1500); draw(); setTimeout(() => { $('addr').classList.remove('copied'); draw(); }, 1850); }
};
let armed = 0;
function menu(open) { body.classList.toggle('veil', open); $('menu').classList.toggle('open', open); $('menu').setAttribute('aria-hidden', !open); $('more').setAttribute('aria-expanded', open); if (!open) { tip(null); disarm(); document.activeElement?.blur(); } }
function disarm() { clearTimeout(armed); armed = 0; $('quit').classList.remove('hot'); $('quit').firstElementChild.textContent = t('quit'); }
$('more').onclick = () => menu(!$('menu').classList.contains('open'));
document.addEventListener('pointerdown', e => { if ($('menu').classList.contains('open') && !e.target.closest('#menu,#more')) { menu(false); e.stopPropagation(); e.preventDefault(); } }, true);
$('tongue').onclick = e => { const b = e.target.closest('button'); if (b) send({do: 'set', key: 'lang', value: b.dataset.lang}); };
$('app').onclick = () => { send({do: 'app', on: !s.app?.on}); };
$('login').onclick = () => send({do: 'login', on: !s.login});
function go(way) { const on = way === 'cloud'; menu(false); if (on !== !!s.cloud) send({do: 'cloud', on}); }
for (const b of $('ways').querySelectorAll('[data-way]')) b.onclick = () => go(b.dataset.way);
function tip(b) {
  $('tip').classList.toggle('open', !!b); if (!b) return;
  $('tip').textContent = t(b.dataset.tip + 'tip');
  const r = b.getBoundingClientRect(), edge = $('menu').getBoundingClientRect().right + 10, w = $('tip').offsetWidth, h = $('tip').offsetHeight, side = edge + w + 10 <= innerWidth;      // 자리가 있으면 메뉴 옆, 없으면 딱지 위
  const x = side ? edge : Math.min(innerWidth - w - 10, Math.max(10, r.left + r.width / 2 - w / 2)), y = side ? Math.min(innerHeight - h - 10, Math.max(10, r.top + r.height / 2 - 30)) : r.top - h - 10 > 6 ? r.top - h - 10 : r.bottom + 10;
  Object.assign($('tip').style, {left: x + 'px', top: y + 'px', transformOrigin: side ? '0 30px' : '50% 100%'});
}
for (const b of $('menu').querySelectorAll('.tag')) { b.onpointerenter = b.onfocus = () => tip(b); b.onpointerleave = b.onblur = () => tip(null); b.onclick = () => matchMedia('(hover:hover)').matches ? b.dataset.tip === 'app' ? $('app').click() : b.dataset.tip === 'wheel' ? tip(b) : go(b.dataset.tip) : tip(b); }
$('way').onclick = () => { send({do: 'cloud', on: true}); face.set('happy'); mood = performance.now() + 1500; };
$('check').onclick = () => send({do: 'auto', on: !s.check}); $('look').onclick = () => send({do: 'look'}); $('undrive').onclick = () => { menu(false); send({do: 'undrive'}); }; $('helm').querySelector('button').onclick = () => send({do: 'talk', m: {t: 'helm-cut'}});
$('renew').onclick = () => { if ($('renew').classList.contains('busy')) return; if (!s.update.able) { send({do: 'page'}); return; } send({do: 'update'}); glad('happy', 1600); };
$('keep').onclick = () => send({do: 'keep', on: !s.keep});
$('hands').onclick = () => { s.handsoff = !s.handsoff; $('hands').setAttribute('aria-checked', s.handsoff); send({do: 'talk', m: {t: 'handsoff', on: s.handsoff}}); };      /* PC 앞의 사람은 PIN 없이 켜고 끈다 */
$('log').onclick = $('seelog').onclick = () => { menu(false); send({do: 'log'}); };
$('quit').onclick = () => { if (armed) { menu(false); send({do: 'quit'}); return; } $('quit').classList.add('hot'); $('quit').firstElementChild.textContent = t('sure'); armed = setTimeout(disarm, 4000); };
$('act').onclick = () => { send({do: s.step === 'busy' ? 'takeover' : 'again'}); face.set('thinking'); mood = performance.now() + 1500; };

addEventListener('keydown', e => {
  if (e.key === 'Escape') { if ($('menu').classList.contains('open')) menu(false); else if (body.hasAttribute('data-qr')) qr(false); else if (choosing && !$('later').hidden) pick(false); return; }
  if (apps.isOpen || !choosing || e.ctrlKey || e.altKey || e.metaKey) return;
  if (/^\d$/.test(e.key)) key(e.key); else if (e.key === 'Backspace') key('back'); else if (e.key === 'Enter' && !e.target.closest('button')) key('next');
});
$('face').addEventListener('pointermove', e => face.look(2 * e.clientX / innerWidth - 1, 2 * e.clientY / innerHeight - .9));
document.addEventListener('pointerdown', e => face.look(2 * e.clientX / innerWidth - 1, 2 * e.clientY / innerHeight - .9), {capture: true, passive: true});
let taps = [];
$('face').onclick = () => { const n = performance.now(); taps = [...taps.filter(x => n - x < 1600), n]; if (taps.length >= 4) { taps = []; glad('laughing', 2200); } else if (!choosing) { face.blink(); } };

// 혼자 있을 때 가끔 두리번거린다
setInterval(() => { if (s.step === 'open' && !s.phone && !s.nap && !choosing && performance.now() > mood && Math.random() < .5) glad(Math.random() < .6 ? 'looking' : 'curious', 2400); }, 14000);

words(); layout();
// 처음 0.9초는 인사하는 모습을 보여 주고, 그동안 온 소식은 모았다가 온 차례대로 전한다
const feed = new EventSource('events'); let early = [];
setTimeout(() => { const all = early; early = null; all.forEach(told); }, 900);
feed.onmessage = e => { const m = JSON.parse(e.data); if (m.box) { skillbox.told(m.box); return; } early ? early.push(m) : told(m); };
})();
