'use strict';
// Chat Mode: 글로 하는 대화창과 모델 고르기
const chat = (() => {
  const $ = id => document.getElementById(id), box = $('thread'), field = $('say');
  let send, live = null, busy = false, model = '', removing = 0;
  const el = (tag, name, text) => { const e = document.createElement(tag); if (name) e.className = name; if (text) e.textContent = text; return e; };

  // 모델이 쓴 글은 HTML로 넣지 않고 글자로만 그린다. 굵게, `코드`, 코드 상자, 목록 정도만 모양을 낸다.
  function inline(to, text) {
    for (const part of text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/)) {
      if (/^\*\*.+\*\*$/.test(part)) to.append(el('b', '', part.slice(2, -2))); else if (/^`.+`$/.test(part)) to.append(el('code', '', part.slice(1, -1))); else if (part) to.append(part);
    }
  }
  function paint(to, text) {
    to.replaceChildren();
    text.split(/```/).forEach((part, i) => {
      if (i % 2) { const pre = el('pre'); pre.append(el('code', '', part.replace(/^[\w+#-]*\n/, '').replace(/\n$/, ''))); to.append(pre); return; }
      const p = el('p'); part.trim().split('\n').forEach((line, n) => {
        const head = line.match(/^#{1,6}\s+(.*)/); if (n) p.append('\n');
        if (head) p.append(el('b', '', head[1].replace(/\*\*/g, ''))); else inline(p, line.replace(/^(\s*)[*-]\s+/, '$1• '));
      });
      if (p.childNodes.length) to.append(p);
    });
  }
  const near = () => box.scrollHeight - box.scrollTop - box.clientHeight < 90;
  const down = () => { box.scrollTop = box.scrollHeight; };
  function turn(role, text) {
    const stick = near(), d = el('div', role); role === 'assistant' ? paint(d, text) : d.append(text);
    box.append(d); if (stick || role === 'user') down(); return d;
  }
  function working(on) { busy = on; $('send').classList.toggle('stop', on); $('send').setAttribute('aria-label', T.t(on ? 'halt' : 'send')); }
  function grow() { field.style.height = 'auto'; field.style.height = Math.min(field.scrollHeight, 130) + 'px'; }

  // ---------------------------------------------- 모델
  function name(m) { model = m || model; $('model').querySelector('span').textContent = model.replace(/:latest$/, ''); }
  function sheet(open) { document.body.classList.toggle('veil', open); $('models').classList.toggle('open', open); $('models').setAttribute('aria-hidden', !open); if (open) { note(''); send({t: 'models'}); } else $('which').blur(); }
  function note(text) { $('pullnote').textContent = text; }
  function row(m, kind) {
    const b = el('button', kind); b.dataset.name = m.name; const s = el('span'); s.append(m.name.replace(/:latest$/, ''), el('small', '', [m.note, m.gb + 'GB'].filter(Boolean).join(' · ')));
    b.append(s); if (kind === 'have') { b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', m.name === model); const i = $('menu').querySelector('svg').cloneNode(true); b.append(i); } else b.append(el('em', '', T.t('pull')));
    return b;
  }
  function progress(p) {
    $('pull').hidden = !p; $('offer').classList.toggle('busy', !!p);
    if (p) { $('pull').querySelector('span').textContent = p.name.replace(/:latest$/, ''); $('pull').querySelector('small').textContent = p.total ? `${p.percent}% · ${p.done} / ${p.total}GB` : T.t('checking'); $('pull').querySelector('i').style.transform = `scaleX(${p.percent / 100})`; }
    $('model').classList.toggle('pulling', !!p); $('model').style.setProperty('--p', p ? p.percent + '%' : '0%');
  }
  function models(m) {
    if (!m.pull && $('model').classList.contains('pulling') && m.current !== model) setTimeout(() => sheet(false), 900);   // 다 받았으면 저절로 닫는다
    name(m.current); $('have').replaceChildren(...m.have.map(x => row(x, 'have'))); $('offer').replaceChildren(...m.offer.map(x => row(x, 'offer')));
    progress(m.pull); if (m.error) note(m.error);
  }

  function init(tools) {
    send = tools.send;
    field.addEventListener('input', grow);
    field.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && matchMedia('(hover:hover)').matches) { e.preventDefault(); $('compose').requestSubmit(); } });
    $('compose').onsubmit = e => {
      e.preventDefault(); tools.audio(); if (busy) { send({t: 'tap'}); return; }
      const text = field.value.trim(); if (!text) return; field.value = ''; grow(); send({t: 'text', text});
    };
    box.addEventListener('click', () => { if (!String(getSelection())) field.blur(); });       // 대화를 톡 누르면 키보드를 내린다
    $('send').addEventListener('pointerdown', e => e.preventDefault());        // 보내도 키보드가 내려가지 않게
    $('model').onclick = () => { tools.audio(); sheet(!$('models').classList.contains('open')); };
    $('fresh').onclick = () => { tools.audio(); send({t: 'new'}); };
    $('models').onclick = e => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.className === 'have') { name(b.dataset.name); send({t: 'model', name: b.dataset.name}); setTimeout(() => sheet(false), 160); }
      else if (b.className === 'offer') { note(''); send({t: 'pull', name: b.dataset.name}); }
      else if (b.id === 'cancel') send({t: 'pull-stop'});
    };
    $('get').onsubmit = e => { e.preventDefault(); const v = $('which').value.trim(); if (!v) return; $('which').value = ''; $('which').blur(); note(''); send({t: 'pull', name: v}); };
    document.addEventListener('pointerdown', e => { if ($('models').classList.contains('open') && !e.target.closest('#models,#model')) { sheet(false); e.preventDefault(); e.stopPropagation(); } }, true);
  }
  // PC가 보낸 것. 대화창이 처리했으면 true
  function told(m) {
    if (m.t === 'hello' || m.t === 'chat') { box.replaceChildren(); live = null; working(!!m.busy); for (const x of m.chat || m.items || []) turn(x.role, x.text); down(); if (m.model) name(m.model); }
    else if (m.t === 'heard') { turn('user', m.text); live = turn('assistant', ''); live.classList.add('wait'); live.raw = ''; working(true); field.placeholder = T.t('message'); }
    else if (m.t === 'bit') {
      if (!live) { live = turn('assistant', ''); live.raw = ''; }
      const stick = near(); live.raw += m.text; if (live.raw.trim()) { live.classList.remove('wait'); paint(live, live.raw); }
      if (m.end) { if (!live.raw.trim()) live.remove(); live = null; working(false); } if (stick) down();
    } else if (m.t === 'turn') turn(m.role, m.text);
    else if (m.t === 'say') { if (!m.shown) { if (live) { live.remove(); live = null; } working(false); turn('assistant', m.detail ? `${m.text}\n\n${m.detail}` : m.text); } }
    else if (m.t === 'quiet') working(false);
    else if (m.t === 'hear') field.placeholder = m.text;
    else if (m.t === 'warming') { $('model').querySelector('span').dataset.w = T.t('warming'); $('model').classList.toggle('warming', m.on); }
    else if (m.t === 'models') models(m);
    else if (m.t === 'pull') { if (m.error) { note(m.error); if (!$('models').classList.contains('open')) turn('note', m.error); } else progress(m); }
  }
  return {init, told, open: () => sheet(true), close: () => sheet(false)};
})();
