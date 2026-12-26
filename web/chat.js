'use strict';
// 메시지 창: 말로 했든 글로 했든 모든 대화가 여기 쌓이고, PC 일도 여기서 시킬 수 있다. 모델도 여기서 고른다.
const chat = (() => {
  const $ = id => document.getElementById(id), box = $('thread'), field = $('say');
  let tools, send, live = null, busy = false, asking = false, model = '', board = null;
  const el = (tag, name, text) => { const e = document.createElement(tag); if (name) e.className = name; if (text) e.textContent = text; return e; };

  const draw = (d, name = '') => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); if (name) s.setAttribute('class', name); p.setAttribute('d', d); s.append(p); return s; };

  // 모델이 쓴 글은 HTML로 넣지 않고 글자로만 그린다. 제목, 목록, 표, 인용, 링크, 굵게, `코드`, 코드 상자만 모양을 낸다.
  function inline(to, text) {
    for (const part of text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>()"'`]*[^\s<>()"'`.,!?:;])/)) {
      let m;
      if (/^`.+`$/.test(part)) to.append(el('code', '', part.slice(1, -1)));
      else if (/^\*\*.+\*\*$/.test(part)) inline(to.appendChild(el('b')), part.slice(2, -2));
      else if ((m = part.match(/^\[(.+)\]\((https?:.+)\)$/)) || /^https?:\/\//.test(part)) { const a = el('a', '', m ? m[1] : part); a.href = m ? m[2] : part; a.target = '_blank'; a.rel = 'noopener noreferrer'; to.append(a); }
      else if (part) to.append(part);
    }
  }
  function code(text) {
    const box = el('div', 'code'), pre = el('pre'), b = el('button', 'copy'); pre.append(el('code', '', text)); b.type = 'button'; b.setAttribute('aria-label', T.t('copy'));
    b.append(draw('M9 9h10.5v10.5H9zM5.5 15H4.5V4.5H15v1', 'no'), draw('m5 12.5 4.5 4.5L19 7.5', 'ok'));
    b.onclick = async () => { try { await navigator.clipboard.writeText(text); b.classList.add('did'); b.setAttribute('aria-label', T.t('copied')); setTimeout(() => { b.classList.remove('did'); b.setAttribute('aria-label', T.t('copy')); }, 1600); } catch {} };
    box.append(pre, b); return box;
  }
  const cells = line => line.trim().replace(/^\||\|$/g, '').split('|').map(x => x.trim());
  function paint(to, text) {
    to.replaceChildren(); const lines = text.replace(/\s+$/, '').split('\n'); let p = null, lists = [];
    const over = () => { p = null; lists = []; };
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i]; let m;
      if (/^\s*```/.test(line)) { const body = []; while (++i < lines.length && !/^\s*```/.test(lines[i])) body.push(lines[i]); over(); to.append(code(body.join('\n'))); }
      else if (!line.trim()) p = null;
      else if (m = line.match(/^\s*#{1,6}\s+(.*)/)) { over(); inline(to.appendChild(el('h3')), m[1].replace(/\*\*/g, '')); }
      else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { over(); to.append(el('hr')); }
      else if (line.includes('|') && /^\s*\|?\s*:?-{2,}[\s:|-]*$/.test(lines[i + 1] || '') && lines[i + 1].includes('|')) {
        over(); const t = el('table'), wrap = el('div', 'grid'); let r = t.insertRow(); for (const c of cells(line)) inline(r.appendChild(el('th')), c);
        for (i += 2; i < lines.length && lines[i].includes('|'); i++) { r = t.insertRow(); for (const c of cells(lines[i])) inline(r.appendChild(el('td')), c); } i--; wrap.append(t); to.append(wrap);
      }
      else if (m = line.match(/^(\s*)(?:([-*•])|(\d{1,3})[.)])\s+(.*)/)) {
        const deep = m[1].length, kind = m[3] ? 'ol' : 'ul'; p = null;
        while (lists.length && deep < lists[lists.length - 1].deep) lists.pop();
        let last = lists[lists.length - 1];
        if (!last || deep > last.deep + 1 || last.kind !== kind) {
          if (last && deep <= last.deep + 1) { lists.pop(); last = lists[lists.length - 1]; }
          const list = el(kind); if (m[3] && m[3] !== '1') list.start = +m[3]; (last ? last.item : to).append(list); lists.push(last = {deep, kind, list});
        }
        last.item = last.list.appendChild(el('li')); inline(last.item, m[4]);
      }
      else if (m = line.match(/^\s*>\s?(.*)/)) { if (p?.tagName !== 'BLOCKQUOTE') { over(); p = to.appendChild(el('blockquote')); } else p.append('\n'); inline(p, m[1]); }
      else if (lists.length && /^\s/.test(line)) { const li = lists[lists.length - 1].item; li.append('\n'); inline(li, line.trim()); }
      else { lists = []; if (p?.tagName !== 'P') p = to.appendChild(el('p')); else p.append('\n'); inline(p, line); }
    }
  }
  const near = () => box.scrollHeight - box.scrollTop - box.clientHeight < 90;
  const down = () => { box.scrollTop = box.scrollHeight; };
  const far = () => document.body.classList.toggle('far', box.scrollHeight - box.scrollTop - box.clientHeight > 260);
  // 아직 아무 말도 없을 때 눌러 볼 수 있는 말
  const coding = () => document.body.dataset.side === 'code', hint = () => T.t(bag.any() && !coding() ? 'give' : !coding() ? 'message' : studio.app ? 'change' : 'build');
  function ideas() { field.placeholder = hint(); $('ideas').replaceChildren(...(coding() ? T.builds() : T.examples()).slice(0, 6).map(x => { const b = el('button', '', x); b.type = 'button'; return b; })); }
  function turn(role, text, more) {
    const stick = near(), d = role === 'app' ? studio.card(more) : el('div', role); if (role === 'assistant') paint(d, text); else if (role === 'user' && more?.files?.length) { d.classList.add('has'); d.append(bag.cards(more.files)); if (text) d.append(el('span', 'said', text)); } else if (role !== 'app') d.append(text);
    live && live !== d && role !== 'assistant' ? box.insertBefore(d, live) : box.append(d); if (stick || role === 'user') down(); return d;
  }
  // 일하는 중에는 멈추기 버튼이 되고, Task Mode에서 글을 쓰면 할 일을 더 시키는 보내기 버튼으로 돌아온다
  const full = () => !!field.value.trim() || bag.any() && !coding(), halting = () => busy && !(document.body.dataset.side !== 'normal' && full());
  function working(on) { busy = on; const h = halting(); $('send').classList.toggle('stop', h); $('send').classList.toggle('full', full()); $('send').classList.toggle('soon', bag.soon); $('send').setAttribute('aria-label', T.t(h ? 'halt' : 'send')); }
  // 할 일 목록. 옆 패널과 대화 안에서 같이 쓴다
  function todo(list, items) {
    if (items.length < list.children.length || items.some((x, i) => list.children[i] && list.children[i].dataset.text !== x.text)) list.replaceChildren();
    items.forEach((x, i) => {
      let li = list.children[i];
      if (!li) { li = el('li'); li.dataset.text = x.text; const s = el('span', '', x.text); s.append(el('small')); li.append(el('i'), s); list.append(li); }
      if (li.className !== x.state && x.state === 'doing' && list.id) setTimeout(() => { const pane = $('tasks'); pane.scrollTo({top: Math.max(0, li.offsetTop - pane.clientHeight / 2), behavior: 'smooth'}); }, 60);
      li.className = x.state; li.querySelector('small').textContent = x.note || ''; li.setAttribute('aria-label', `${x.text}, ${T.t(x.state)}`);
    });
  }
  function tasks(items) {
    if (!items.length) return;
    const stick = near(), same = board && board.first === items[0].text && items.length >= board.children.length && board.isConnected && !board.over;
    if (!same) { board = el('ol', 'jobs'); board.first = items[0].text; live ? box.insertBefore(board, live) : box.append(board); }
    todo(board, items); board.over = items.every(x => x.state === 'done'); if (stick) down();
  }
  function waiting() { if (!live) { live = turn('assistant', ''); live.classList.add('wait'); live.raw = ''; } working(true); }
  function rest() { working(false); if (live && live.classList.contains('wait')) { live.remove(); live = null; } }
  function label(text) { if (live && live.classList.contains('wait')) live.textContent = text || ''; }
  function picks(items) {                  // 바로 눌러서 대답할 수 있는 말
    const d = el('div', 'picks'); d.append(...items.map(x => { const b = el('button', '', x); b.type = 'button'; return b; })); d.onmousedown = e => e.preventDefault();      // 키보드가 내려가면서 단추가 손가락 밑에서 달아나지 않게
    d.onclick = e => { const b = e.target.closest('button'); if (b) { tools.audio(); d.remove(); send({t: 'text', text: b.textContent}); } };
    box.append(d); down();
  }
  function grow() { field.style.height = 'auto'; field.style.height = Math.min(field.scrollHeight, 130) + 'px'; }

  // ---------------------------------------------- 모델
  function name(m) { model = m ?? model; $('model').querySelector('span').textContent = model.replace(/:latest$/, '') || T.t('pickmodel'); }
  function sheet(open, text = '') { if (open === $('models').classList.contains('open')) return; document.body.classList.toggle('deep', open); $('models').classList.toggle('open', open); $('models').setAttribute('aria-hidden', !open); if (open) { note(text); $('models').querySelector('.body').scrollTop = 0; send({t: 'models'}); } else $('which').blur(); tools.layout(); }
  function note(text) { $('pullnote').textContent = text; }
  function row(m, kind) {
    const b = el('button', kind); b.dataset.name = m.name; const s = el('span'); s.append(m.name.replace(/:latest$/, ''), el('small', '', [m.note, m.gb + 'GB'].filter(Boolean).join(' · ')));
    b.append(s); if (kind === 'have') { b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', m.name === model); b.append(draw('m5 12.5 4.5 4.5L19 7.5')); } else b.append(el('em', '', T.t('pull')));
    return b;
  }
  function progress(p) {
    $('pull').hidden = !p; $('offer').classList.toggle('busy', !!p);
    if (p) { $('pull').querySelector('span').textContent = p.name.replace(/:latest$/, ''); $('pull').querySelector('small').textContent = p.total ? `${p.percent}% · ${p.done} / ${p.total}GB` : T.t('checking'); $('pull').querySelector('i').style.transform = `translateX(${p.percent - 100}%)`; }
    $('model').classList.toggle('pulling', !!p); $('model').style.setProperty('--p2', p ? p.percent + '%' : '0%');
  }
  function models(m) {
    if (!m.pull && $('model').classList.contains('pulling') && m.current !== model) setTimeout(() => sheet(false), 900);   // 다 받았으면 저절로 닫는다
    $('modtitle').textContent = T.t(m.code ? 's_code' : 's_chat'); $('other').hidden = !!m.code; $('getnew').hidden = !!m.code && !m.offer.length;
    name(m.current); $('have').replaceChildren(...m.have.map(x => row(x, 'have'))); $('offer').replaceChildren(...m.offer.map(x => row(x, 'offer')));
    progress(m.pull); if (m.error) note(m.error);
  }

  function init(t) {
    tools = t; send = tools.send; bag.init({audio() {}, ...t, note: text => turn('note', text), changed: () => { field.placeholder = hint(); working(busy); }}); ideas();
    new MutationObserver(() => { if (document.body.toggleAttribute('data-empty', !box.children.length) !== init.empty) { init.empty = !box.children.length; tools.layout(); } far(); }).observe(box, {childList: true}); document.body.toggleAttribute('data-empty', init.empty = true);
    let low = true, tall = 0;                 // 맨 아래를 보고 있었으면, 키보드나 단추 줄이 오르내려도 맨 아래를 지킨다
    box.addEventListener('scroll', () => { if (box.clientHeight === tall) low = near(); far(); }, {passive: true});
    new ResizeObserver(() => { tall = box.clientHeight; if (low) down(); far(); }).observe(box);
    $('down').onclick = () => box.scrollTo({top: box.scrollHeight, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth'}); $('down').addEventListener('pointerdown', e => e.preventDefault());
    $('ideas').onclick = e => { const b = e.target.closest('button'); if (b) { tools.audio(); send({t: 'text', text: b.textContent}); } }; $('ideas').addEventListener('pointerdown', e => e.preventDefault());
    field.addEventListener('input', () => { bag.cancel(); grow(); working(busy); });
    field.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && matchMedia('(hover:hover)').matches) { e.preventDefault(); $('compose').requestSubmit(); } });
    $('compose').onsubmit = e => {
      e.preventDefault(); tools.audio(); if (halting()) { send({t: 'tap'}); return; }
      const text = field.value.trim(), files = coding() ? [] : bag.ids(); if (!text && !files.length && !bag.any()) return;
      if (!coding() && bag.busy()) { bag.soon ? bag.cancel() : bag.when(() => $('compose').requestSubmit()); working(busy); return; }       // 다 올라가면 저절로 보낸다
      field.value = ''; grow(); working(busy); send({t: 'text', text, ...(files.length ? {files} : {})});
    };
    box.addEventListener('click', () => { if (!String(getSelection())) field.blur(); });       // 대화를 톡 누르면 키보드를 내린다
    $('send').addEventListener('pointerdown', e => e.preventDefault());        // 보내도 키보드가 내려가지 않게
    $('model').onclick = () => { tools.audio(); sheet(!$('models').classList.contains('open')); }; $('modshut').onclick = () => sheet(false);
    addEventListener('keydown', e => { if (e.key === 'Escape') sheet(false); });
    $('fresh').onclick = () => { tools.audio(); send({t: 'new'}); };
    $('models').onclick = e => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.className === 'have') { name(b.dataset.name); send({t: 'model', name: b.dataset.name}); setTimeout(() => sheet(false), 160); }
      else if (b.className === 'offer') { note(''); send({t: 'pull', name: b.dataset.name}); }
      else if (b.id === 'cancel') send({t: 'pull-stop'});
    };
    $('get').onsubmit = e => { e.preventDefault(); const v = $('which').value.trim(); if (!v) return; $('which').value = ''; $('which').blur(); note(''); send({t: 'pull', name: v}); };
    document.addEventListener('pointerdown', e => { if ($('models').classList.contains('open') && !e.target.closest('#models,#model')) { sheet(false); e.preventDefault(); e.stopPropagation(); tools.shield(); } }, true);
  }
  // PC가 보낸 것. 창이 닫혀 있어도 받아 두어서, 언제 열어도 하던 이야기가 그대로 있다
  function told(m) {
    bag.told(m);
    if (m.t === 'heard') for (const d of box.querySelectorAll('.picks')) d.remove();
    if (m.t === 'hello' || m.t === 'chat') { asking = false; box.replaceChildren(); live = board = null; for (const x of m.chat || m.items || []) turn(x.role, x.text, x); if ((m.tasks || []).some(x => x.state !== 'done')) tasks(m.tasks); if (m.busy) { waiting(); if (m.draft) { live.raw = m.draft; live.classList.remove('wait'); paint(live, m.draft); } } else working(false); down(); if (m.model !== undefined) name(m.model); ideas(); }
    else if (m.t === 'heard') { asking = false; live?.remove(); live = null; turn('user', m.text, m); waiting(); field.placeholder = hint(); }
    else if (m.t === 'picks') picks(m.items);
    else if (m.t === 'wait') waiting();
    else if (m.t === 'app') field.placeholder = hint();
    else if (m.t === 'bit') {
      if (!live && !m.text.trim()) { if (m.end) working(false); return; }
      if (!live) { live = turn('assistant', ''); live.raw = ''; }
      const stick = near(); live.raw += m.text; if (live.raw.trim()) { live.classList.remove('wait'); paint(live, live.raw); }
      if (m.end) { if (!live.raw.trim()) live.remove(); live = null; working(false); } if (stick) down();
    } else if (m.t === 'state') { if (m.label) label(m.label); else if (m.s === 'thinking') label(''); else if (m.s === 'idle' && !asking) rest(); }
    else if (m.t === 'tasks') tasks(m.tasks);
    else if (m.t === 'turn') turn(m.role, m.text);
    else if (m.t === 'say') {
      if (m.shown || m.aside) return;
      const text = m.detail ? `${m.text}\n\n${m.detail}` : m.text;
      if (m.hold) { const d = turn('assistant', text); if (live) box.insertBefore(d, live); return; }       // 물어보는 말. 하던 일은 이어진다
      live?.remove(); live = null; working(false); turn('assistant', text);
    }
    else if (m.t === 'quiet') { if (!asking) rest(); }                    // 대답을 누르면 읽던 질문만 멈추고 하던 일은 이어진다
    else if (m.t === 'confirm') asking = true;
    else if (m.t === 'confirmed') { if (asking) { asking = false; m.end ? rest() : waiting(); } }
    else if (m.t === 'hint') turn('note', m.text);
    else if (m.t === 'hear') field.placeholder = m.text;
    else if (m.t === 'warming') { $('model').querySelector('span').dataset.w = T.t('warming'); $('model').classList.toggle('warming', m.on); }
    else if (m.t === 'models') models(m);
    else if (m.t === 'pull') { if (m.error) { note(m.error); if (!$('models').classList.contains('open')) turn('note', m.error); } else progress(m); }
  }
  return {init, told, todo, paint, down, turn, draw, code, ideas, open: text => sheet(true, text), close: () => sheet(false)};
})();
