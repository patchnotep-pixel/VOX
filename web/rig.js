'use strict';
/* 복스의 컴퓨터. 방의 컴퓨터를 누르거나 위의 단추를 누르면 화면이 다가오면서 켜진다. 안에서 도는 데스크톱(rig.html)은 떼어 놓은 칸(sandbox)에 있어서 VOX나 진짜 PC에는 손댈 수 없다.
   방으로 돌아가도 컴퓨터는 켜진 채로 숨겨 둔다(6.1.1). 집 창을 닫았다 열어도 VoxOS가 끄기 전 화면과 앱을 기억해서 바로 이어 한다. */
(() => {
  const W = {comp: ['Vox\'s computer', '복스 컴퓨터'], back: ['Back to the room', '방으로 돌아가기'], wait: ['Turning on…', '켜는 중…'], ask: ['Ask Vox to use it', '복스한테 시켜 봐'], halt: ['Stop', '그만'], hmm: ['Let me see…', '어디 보자…'], yours: ['Your turn!', '네가 해!'], tired: ['That\'s enough for now.', '이제 그만할래.'], later: ['I\'m busy with something else.', '지금 다른 일 하는 중이야.'], full: ['Vox\'s computer is too full to save this.', '복스 컴퓨터가 꽉 차서 저장하지 못했어.']};
  const $ = id => document.getElementById(id), t = k => W[k][room.ko ? 1 : 0], el = (tag, id) => Object.assign(document.createElement(tag), {id}), ask = m => fetch('do', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(m)}).then(r => r.json()).catch(() => ({}));
  const box = el('section', 'rig'), bar = el('header', 'rigbar'), back = document.createElement('button'), note = el('p', 'rigwait'), form = el('form', 'rigask'), say = el('input', 'rigsay'), go = document.createElement('button'), line = el('p', 'rigline'); let frame = null, token = '', busy = false, near = 0, userAt = -1e9, job = null, count = 0, quiet = 0, hushing = 0, rest = 3500, lately = [], last = null;      // rest: 이만큼 조용하면 복스가 스스로 뭔가 하기 시작한다. lately: 요즘 혼자 한 일
  back.type = 'button'; back.innerHTML = '<svg viewBox="0 0 24 24"><path d="M14.500 6 8.500 12l6 6"/></svg><span></span>'; say.maxLength = 200; say.autocomplete = 'off'; go.type = 'submit'; go.innerHTML = '<svg viewBox="0 0 24 24"><path class="go" d="M12 19V5.500M6 11l6-6 6 6"/><rect class="halt" x="7" y="7" width="10" height="10" rx="2.500"/></svg>'; form.append(say, go); line.setAttribute('role', 'status'); bar.append(back, form); box.append(bar, note, line); box.inert = true; document.body.append(box);
  $('comp').innerHTML = '<svg viewBox="0 0 24 24"><rect x="3.500" y="4.500" width="17" height="11.500" rx="2.500"/><path d="M12 16v3.500M8 19.500h8"/></svg><span></span>';
  function words() { $('comp').lastChild.textContent = t('comp'); say.placeholder = t('ask'); say.setAttribute('aria-label', t('ask')); go.setAttribute('aria-label', t(job ? 'halt' : 'ask')); back.lastChild.textContent = t('back'); note.textContent = t('wait'); box.setAttribute('aria-label', t('comp')); }
  async function open() {
    if (busy || room.edit || box.classList.contains('on')) return; words(); if (frame) { show(); return; } busy = true;
    const r = await ask({do: 'rig'}); busy = false; if (!r.url || frame) return; token = r.token; frame = document.createElement('iframe'); frame.setAttribute('sandbox', 'allow-scripts allow-forms allow-modals allow-pointer-lock'); frame.referrerPolicy = 'no-referrer'; frame.title = t('comp'); frame.onload = () => { frame?.classList.add('up'); frame?.focus(); }; frame.src = r.url + (room.ko ? '#ko' : '');
    box.append(frame); show();
  }
  function show() { const pc = room.set.find(o => o.id === 'pc'), at = pc ? room.flat([pc.seen[0], pc.seen[1], pc.seen[2] + .25]) : [innerWidth / 2, innerHeight / 2]; box.style.transformOrigin = `${at[0]}px ${at[1]}px`; quiet = near = performance.now(); rest = 9500; if (frame) { frame.style.visibility = ''; reply({vox: 'seen', on: true}); } box.inert = false; box.classList.add('on'); setTimeout(() => { if (box.classList.contains('on')) { document.body.classList.add('rig'); frame?.focus(); } }, 420); }
  // ------------------------------------------------ 복스가 쓰는 중. 화면을 보고 → AI에게 알리고 → 고른 대로 한 가지 하고 → 다시 본다
  const hand = m => frame?.contentWindow.postMessage({vox: 'hand', ...m}, '*'), tell = (text, ms = 0) => { line.textContent = text; line.classList.toggle('on', !!text); clearTimeout(hushing); if (ms) hushing = setTimeout(() => line.classList.remove('on'), ms); };
  function start(goal = '') { if (!frame) return; stop(); job = {id: 'r' + ++count, goal, own: !goal, did: [], n: 0, was: '', stuck: false, due: 0, tried: [], often: {}}; box.classList.add('vox'); words(); tell(t('hmm')); hand({go: 'look', tidy: !goal}); }
  function stop(text = '', ms = 5000 + Math.random() * 5000) {      // 하나 끝나면 조금 쉬었다가 또 하고 싶은 걸 찾는다
    rest = ms; if (job) { clearTimeout(job.due); job = null; hand({go: 'stop'}); } box.classList.remove('vox'); quiet = performance.now(); words(); tell(text, 2200); }
  function seen(m) {
    if (!job) return; const now = JSON.stringify([m.seen?.title, m.seen?.text, m.seen?.things]); job.stuck = job.n > 0 && (now === job.was || m.ok === false); job.was = now; if (!job.stuck) job.tried = []; else if (job.last) job.tried.push(job.last); if (++job.n > (job.most || 18) || job.tried.length > 4) { stop(t('tired')); return; }
    const mine = job; job.due = setTimeout(() => job === mine && stop(t('tired')), 70000); ask({do: 'talk', m: {t: 'rig', id: job.id, own: job.own, goal: job.goal, seen: m.seen, did: job.did, stuck: job.stuck, tried: [...job.tried, ...Object.values(job.often).filter(x => x[2] > 1).map(x => x.slice(0, 2))], lately}}); last = m;
  }
  function heard(m) {
    if (m.t !== 'rig' || !job || m.id !== job.id) return; clearTimeout(job.due); job.goal = m.goal || job.goal; if (m.say) tell(m.say);
    if (m.act === 'wish') { lately = [...lately.slice(-7), job.goal.split('. How:')[0]]; job.most = 11; job.n = 0; const mine = job; setTimeout(() => { if (job === mine) { job.was = ''; seen(last); } }, 1500); return; }      // 하고 싶은 게 생겼다. 이제 한 걸음씩
    if (m.act === 'done') { const said = m.say; stop('', last?.seen?.video ? 16000 : undefined); if (said) tell(said, 4200); return; } if (m.act === 'later' || m.act === 'stop') { stop(m.act === 'later' ? '' : m.say || t('tired'), 30000); return; }
    { const k = `${m.act} ${m.name} ${m.act === 'type' ? m.text : ''}`, x = job.often[k] ??= [m.act, m.name || '', 0]; x[2]++; }      // 같은 일을 두 번 했으면 이번 일에서는 더 못 고른다. 눌렀다 껐다만 되풀이하곤 한다
    job.last = [m.act, m.name || '']; job.did.push(`${m.act}${m.name ? ` "${m.name}"` : ''}${m.act === 'type' || m.act === 'key' ? ` ${JSON.stringify(m.text)}` : ''}${job.stuck ? ' (after a try that changed nothing)' : ''}`); hand({go: 'act', act: m.act, n: m.n, text: m.text, enter: m.enter});
  }
  form.onsubmit = e => { e.preventDefault(); const text = say.value.trim(); if (!text) { if (job) stop(); return; } say.value = ''; say.blur(); start(text); };
  setInterval(() => { if (frame && !job && box.classList.contains('on') && frame.classList.contains('up') && performance.now() - quiet > rest && performance.now() - near < 300000 && !document.hidden && !say.value && document.activeElement !== say) start(); }, 2000);      // 아무도 안 쓰면 복스가 혼자 논다. 화면을 보고 있고 5분 안에 누가 만졌을 때만: 아무도 없는데 AI를 계속 부르지 않는다
  for (const type of ['pointerdown', 'keydown']) addEventListener(type, e => { if (e.isTrusted) near = performance.now(); }, {capture: true, passive: true});
  function close() { if (!box.classList.contains('on')) return; stop(); tell(''); document.body.classList.remove('rig'); box.classList.remove('on'); box.inert = true; reply({vox: 'seen', on: false}); room.hurry(1500); setTimeout(() => { if (frame && !box.classList.contains('on')) frame.style.visibility = 'hidden'; }, 320); $('comp').focus(); }      // 방으로 돌아가도 끄지 않고 숨겨 둔다
  back.onclick = close; $('comp').onclick = () => { $('comp').blur(); open(); };
  // ------------------------------------------------ 컴퓨터 안에서 온 부탁. 그 칸(frame)에서 온 것만 듣는다
  const reply = m => frame?.contentWindow.postMessage(m, '*'), keep = (tok, raw) => { const data = Object.fromEntries(Object.entries(raw).map(([k, v]) => [String(k), String(v)])); if (JSON.stringify(data).length >= 2000000) { tell(t('full'), 5000); return; } ask({do: 'app-keep', token: tok, data}).then(r => { if (r.ok === false) tell(t('full'), 5000); }); };
  addEventListener('message', e => {
    const m = e.data; if (!frame || e.source !== frame.contentWindow || !m || typeof m !== 'object') return;
    if (m.vox === 'hand') { if (m.user) { quiet = near = userAt = performance.now(); rest = 25000; if (job) stop(t('yours'), 25000); } else if (m.seen) seen(m); return; }
    if (m.vox === 'busy') { quiet = near = performance.now(); rest = 25000; if (job) stop(t('yours'), 25000); return; }      // 컴퓨터 안의 앱이나 웹페이지를 쓰는 중
    if (m.vox === 'data' && m.data && typeof m.data === 'object') keep(token, m.data);
    else if (m.vox === 'appdata' && typeof m.token === 'string' && m.token !== token && m.data && typeof m.data === 'object') keep(m.token, m.data);      // 컴퓨터 안에서 연 내 앱이 저장해 달라고 한 것
    else if (m.vox === 'myapps') ask({do: 'apps'}).then(r => reply({vox: 'myapps-list', items: (r.items || []).map(x => ({id: x.id, title: x.title, when: x.when}))}));
    else if (m.vox === 'myapp') ask({do: 'app-run', id: String(m.id), inside: true}).then(r => reply({vox: 'myapp-open', n: m.n, title: String(m.title || ''), url: r.url ? new URL(r.url, location.href).href : '', token: r.token || ''}));
    else if (m.vox === 'peek' && typeof m.url === 'string') ask({do: 'web-peek', url: m.url}).then(r => reply({vox: 'peeked', id: m.id, ok: r.ok !== false, frame: !!r.frame, url: r.url || m.url}));
    else if (m.vox === 'web-out' && typeof m.url === 'string' && !job && performance.now() - userAt < 3000) ask({do: 'open-web', url: m.url});      // 진짜 브라우저는 사람이 방금 누른 때만. 복스는 못 연다
  });
  const was = room.told; room.told = () => { was?.(); words(); }; words(); window.rig = {open, close, start, heard};
})();
