'use strict';
/* JS 스킬을 돌리는 칸들(7.0.0). 서버가 보낸 run을 받으면 안 보이는 떼어 놓은 칸(/box/)을 만들고, 칸이 부탁하는 것을 서버에 그대로 전한다.
   칸에서 온 글은 믿지 않는다: 어느 칸에서 왔는지 확인하고, 크기를 자르고, 판단은 서버(vox/skilled.py)가 한다. */
const skillbox = (() => {
  const me = Math.random().toString(36).slice(2) + Date.now().toString(36);      // 같은 창이 두 군데 열려 있어도 한 곳에서만 돌게
  const runs = new Map(), post = body => fetch('do', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const tell = (run, more) => post({do: 'talk', m: {t: 'box', run, page: me, ...more}}).catch(() => {});
  const kill = run => { const f = runs.get(run); if (f) { f.remove(); runs.delete(run); } };
  async function start(m) {
    if (runs.has(m.run) || typeof m.code !== 'string') return;
    let r = {}; try { r = await (await post({do: 'box'})).json(); } catch { /* 창이 닫히는 중 */ }
    if (!r.url) return;
    const f = document.createElement('iframe');
    f.setAttribute('sandbox', 'allow-scripts'); f.referrerPolicy = 'no-referrer'; f.tabIndex = -1; f.title = 'skill'; f.setAttribute('aria-hidden', 'true');
    f.style.cssText = 'position:fixed;left:0;top:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none';
    runs.set(m.run, f);
    f.onload = () => { f.contentWindow.postMessage({t: 'run', code: m.code, input: m.input, lang: m.lang, limit: m.limit}, '*'); tell(m.run, {hi: true}); };
    f.src = r.url; document.body.append(f);
  }
  addEventListener('message', e => {
    for (const [run, f] of runs) {
      if (e.source !== f.contentWindow) continue;
      const d = e.data; if (!d || typeof d !== 'object') return;
      if (d.t === 'op') {
        let args = d.args ?? {}; try { if (JSON.stringify(args).length > 20000) args = {}; } catch { args = {}; }
        tell(run, {op: String(d.op).slice(0, 20), n: d.n | 0, args});
      } else if (d.t === 'end') {
        let value = d.value ?? null; try { if (JSON.stringify(value).length > 8000) value = String(value).slice(0, 8000); } catch { value = null; }
        tell(run, {end: true, ok: d.ok === true, value}); kill(run);
      }
      return;
    }
  });
  function told(m) {
    if (!m || typeof m !== 'object') return;
    if (m.t === 'run') start(m);
    else if (m.t === 'ret') runs.get(m.run)?.contentWindow?.postMessage({t: 'ret', n: m.n, ok: m.ok, value: m.value}, '*');
    else if (m.t === 'kill' && (!m.page || m.page === me)) kill(m.run);
  }
  return {told};
})();
