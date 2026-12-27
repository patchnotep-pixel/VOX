'use strict';
/* PC에서 여는 내 앱: Code Mode에서 만든 앱의 목록과, 떼어 놓은 칸(sandbox)에서 도는 앱 하나. 대화 창과 VOX 앱 창이 함께 쓴다. 앱의 주소는 host.py가 그때그때 새로 준다. */
const apps = (() => {
  const W = {title: ['My apps', '내 앱'], none: ['No apps yet. Open Code Mode on your phone and ask for one.', '아직 없어. 폰에서 Code Mode를 열고 하나 만들어 달라고 해 봐.'], close: ['Close', '닫기'], back: ['All apps', '목록으로'], now: ['just now', '방금'], bad: ['This app ran into a problem: ', '앱에 문제가 생겼어: ']};
  const ko = () => document.documentElement.lang === 'ko', t = k => W[k][ko() ? 1 : 0], el = (tag, cls = '', text = '') => Object.assign(document.createElement(tag), {className: cls, textContent: text});
  const ask = m => fetch('do', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(m)}).then(r => r.json()).catch(() => ({}));
  const box = el('section', 'apps'), head = el('header'), h = el('h1'), back = el('button', 'back'), shut = el('button', 'shut'), list = el('div', 'list'), stage = el('div', 'stage'), note = el('p', 'oops'); let frame = null, token = '', off = 0;
  back.type = shut.type = 'button'; back.innerHTML = '<svg viewBox="0 0 24 24"><path d="M14.500 6 8.500 12l6 6"/></svg>'; shut.innerHTML = '<svg viewBox="0 0 24 24"><path d="M7 7l10 10M17 7 7 17"/></svg>';
  box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.inert = true; note.setAttribute('role', 'status'); head.append(back, h, shut); box.append(head, list, stage, note); document.body.append(box);
  const when = s => { const d = Date.now() / 1000 - s; return d < 90 ? t('now') : new Intl.RelativeTimeFormat(ko() ? 'ko' : 'en', {numeric: 'auto'}).format(-Math.round(d < 5400 ? d / 60 : d < 129600 ? d / 3600 : d / 86400), d < 5400 ? 'minute' : d < 129600 ? 'hour' : 'day'); };
  function clear() { frame?.remove(); frame = null; token = ''; note.textContent = ''; box.classList.remove('run'); h.textContent = t('title'); }
  async function show() {
    clear(); back.setAttribute('aria-label', t('back')); shut.setAttribute('aria-label', t('close')); box.classList.add('on'); box.inert = false; box.setAttribute('aria-label', t('title')); const r = await ask({do: 'apps'}); if (!box.classList.contains('on') || frame) return;
    list.replaceChildren(...(r.items || []).map(x => { const b = el('button'), i = el('i', '', [...x.title][0] || '·'), s = el('span'); b.type = 'button'; let n = 0; for (const c of x.title) n = (n * 31 + c.codePointAt(0)) % 360; i.style.setProperty('--hue', n); s.append(el('b', '', x.title), el('small', '', when(x.when))); b.append(i, s); b.onclick = () => open(x); return b; })); if (!r.items?.length) list.append(el('p', '', t('none'))); (list.querySelector('button') || shut).focus();
  }
  async function open(x) {
    const r = await ask({do: 'app-run', id: x.id}); if (!r.url) { show(); return; } clear(); token = r.token; h.textContent = x.title; frame = el('iframe'); frame.setAttribute('sandbox', 'allow-scripts allow-forms allow-modals allow-pointer-lock'); frame.referrerPolicy = 'no-referrer'; frame.title = x.title; frame.src = r.url; stage.append(frame); box.classList.add('run'); frame.focus();
  }
  function hide() { clear(); box.classList.remove('on'); box.inert = true; }
  back.onclick = show; shut.onclick = hide; addEventListener('keydown', e => { if (e.key === 'Escape' && box.classList.contains('on')) { e.stopPropagation(); frame ? show() : hide(); } }, true);
  addEventListener('message', e => {               // 지금 띄운 칸에서 온, 정해진 모양의 것만 받는다
    const m = e.data; if (!frame || e.source !== frame.contentWindow || !m || typeof m !== 'object') return;
    if (m.vox === 'error' && typeof m.text === 'string') { note.textContent = t('bad') + m.text.slice(0, 160); clearTimeout(off); off = setTimeout(() => { note.textContent = ''; }, 6000); }
    else if (m.vox === 'data' && m.data && typeof m.data === 'object') { const data = Object.fromEntries(Object.entries(m.data).map(([k, v]) => [String(k), String(v)])); if (JSON.stringify(data).length < 2000000) ask({do: 'app-keep', token, data}); }
  });
  return {show, hide, get isOpen() { return box.classList.contains('on'); }, name: () => t('title')};
})();
