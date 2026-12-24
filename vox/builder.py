"""Code Mode: 시키는 대로 앱을 만든다.

앱은 HTML 파일 하나라서 폰에서 바로 열리고, PC의 "VOX Apps" 폴더에 남는다.
AI가 쓴 코드는 믿지 않는다. VOX 화면과 떨어진 칸(sandbox) 안에서만 돌아가서 로그인 정보나 PC 조작에 손댈 수 없고, 인터넷에도 나가지 못한다.
"""
import html
import json
import re
import secrets
import shutil
import time
from pathlib import Path
from urllib.parse import quote

from .desktop import ToolError
from .lang import HANGUL, L

RULES = '''You are VOX, a small friendly character who builds apps together with your friend. Every app is ONE HTML file that opens on a phone.

How to answer
- If your friend wants something built or changed: write one or two short sentences about what you made or changed and how to use it, then the complete file in one ```html block. Write nothing after the block.
- If your friend only asks something or chats: answer briefly, without a code block.
- Never leave a part out. No "the rest stays the same", no TODO, no placeholder. When you change an app, everything else in it keeps working as before.

The app
- Plain HTML, CSS and JavaScript in that one file, starting with <!doctype html>, with a short <title> that names the app.
- No libraries, no CDN, no web fonts, no image or sound files and no network requests, because it runs offline. Draw with CSS, inline SVG, canvas or emoji.
- Phone first: it fits a screen 390px wide without scrolling sideways, and everything can be tapped with a thumb.
- It looks designed: one clear color theme (always set both the background and the text color), one accent color, generous spacing, rounded corners, big readable numbers, short transitions, and one obvious main action. Put the content in a centered column, max-width 480px.
- Build exactly what was asked and make that work really well. No extra panels, settings or features nobody asked for. Every button says in words what it does. A box for adding something has a button next to it, because phones hide the Enter key.
- What people enter is kept in localStorage, so it is still there next time. Empty, wrong and zero input is handled.
- Never use alert(), confirm() or prompt(). Show messages, results and "game over" on the page itself.
- Before you answer, read the request again and check that everything it asks for is in the app, that every element the script uses exists, and that every button does something.
'''
# 작은 모델은 빈 종이보다 틀이 있을 때 훨씬 제대로 만든다
FRAME = '''

Start the new app from this frame. Keep its order (page first, script last) and its class names, pick colors that suit the app, and replace the content.
```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Name</title>
<style>
:root{--bg:#10131f;--card:#1b2033;--text:#f4f6fc;--dim:#9aa4bf;--accent:#7aa2ff;--ink:#0a1024}
body{background:var(--bg);color:var(--text)}
main{max-width:480px;margin:0 auto;display:grid;gap:14px}
.card{background:var(--card);border-radius:22px;padding:18px}
.row{display:flex;gap:10px;align-items:center}
.row>input{flex:1;min-width:0}
.big{font-size:60px;font-weight:750;letter-spacing:-.03em;line-height:1;text-align:center;font-variant-numeric:tabular-nums}
.dim{color:var(--dim)}
input,select,textarea{background:var(--card);color:var(--text);border:0}
button{background:var(--accent);color:var(--ink)}
button.quiet{background:var(--card);color:var(--text)}
canvas{width:100%;border-radius:22px;background:var(--card);touch-action:none}
</style>
</head>
<body>
<main>
<h1>Name</h1>
</main>
<script>
</script>
</body>
</html>
```'''
# 칸을 따라 움직이는 게임(뱀, 테트리스, 2048, 미로…). 타이머와 밀기를 직접 짜게 하면 자주 멈추거나 바로 끝나서, 그 부분은 VOX가 만든 부품으로 넣어 준다
STEPS = re.compile(r'snake|tetris|falling block|2048|\bmaze|pac-?man|sokoban|뱀|스네이크|테트리스|블록 ?(쌓|떨어)|미로|팩맨|소코반', re.I)
# 이런 게임을 새로 만들 때는 규칙만 쓰게 하고, 페이지는 우리가 감싼다
GRID = '''You are VOX, a small friendly character who builds apps together with your friend. This time it is a game on a grid, played on a phone.

The page is already made. It has the title, the board, the score, the best score, the Start button, the timer, swiping, arrow keys, "game over" and playing again. You write only the rules, in JavaScript. No HTML, no CSS, no canvas, no buttons, no timers, no event listeners, no document.

How to answer: one or two short sentences about the game and how to play it, then one ```js block that fills in exactly these functions. Write nothing after the block.
```js
const title = 'Name';
const cols = 15, rows = 15, speed = 150; // speed: milliseconds between steps, or 0 if nothing moves by itself
const MOVE = { left: {x: -1, y: 0}, right: {x: 1, y: 0}, up: {x: 0, y: -1}, down: {x: 0, y: 1} };
let score = 0; // shown on the page by itself. your other variables and helper functions go here too

function reset() { // set every variable back to the start
}
function step() { // move everything one cell. return 'over' when the game is lost
}
function turn(way) { // the player swiped 'left', 'right', 'up' or 'down', so MOVE[way] is the new direction. a move that is not allowed is ignored
}
function draw() { // called after every step. the empty board is already there, so paint only the filled cells: paint(x, y, color) or paint(x, y, color, text)
}
```
paint() is already there. The game starts in the middle of the board, moving, with room ahead. Things move one cell at a time, never diagonally. Positions are whole cells: x from 0 to cols-1, y from 0 to rows-1, and y grows downward. Pick a few colors that look good on a dark board.
'''
MORE = '\n\nThis game uses playGrid(), which is already in the file and makes the board, the score, the best score, the Start button, the timer, swiping, keys and "game over". Leave those to it, keep the playGrid({...}) line, and change the rules in reset(), step(), turn(way) and draw(). In draw(), paint(x, y, color, text) fills one cell.'
# 저장할 때 파일에 들어가는 부품. 오류 줄 번호가 밀리지 않게 한 줄이다
ARCADE = '<script id="vox-game">' + re.sub(r'\n\s*', '', r'''
function playGrid(o){
const ko=/[가-힣]/.test(document.title+document.body.innerText),W=o.cols||15,H=o.rows||15,box=document.getElementById('game')||document.querySelector('main')||document.body,key='best-'+document.title;
const add=(to,tag,css,text)=>{const e=document.createElement(tag);e.style.cssText=css;if(text)e.textContent=text;to.append(e);return e};
const top=add(box,'div','display:flex;justify-content:space-between;margin:0 2px 10px;font-weight:700;font-variant-numeric:tabular-nums');
const now=add(top,'span',''),best=add(top,'span','opacity:.6');
const c=add(box,'canvas','display:block;width:100%;aspect-ratio:'+W+'/'+H+';border-radius:20px;touch-action:none');
box.style.cssText+=';width:100%;margin:0 auto;max-width:max(210px,calc((100vh - 250px)*'+W/H+'))';
const note=add(box,'p','text-align:center;opacity:.75;margin:12px 0'),b=add(box,'button','display:block;width:100%');
const S=Math.max(20,Math.floor(720/Math.max(W,H))),g=c.getContext('2d');c.width=W*S;c.height=H*S;
let timer=0,on=false,from=null,top_=+localStorage.getItem(key)||0,n=0;
const points=x=>{n=+x||0;now.textContent=(ko?'점수 ':'Score ')+n;if(n>top_){top_=n;localStorage.setItem(key,n)}best.textContent=(ko?'최고 ':'Best ')+top_};
const cell=(x,y,color,text)=>{x=Math.round(x);y=Math.round(y);if(x<0||y<0||x>=W||y>=H)return;const p=S*.05;g.fillStyle=color||'#7aa2ff';g.beginPath();g.roundRect?g.roundRect(x*S+p,y*S+p,S-2*p,S-2*p,S*.24):g.rect(x*S+p,y*S+p,S-2*p,S-2*p);g.fill();
if(text!==undefined&&text!==''){const t=String(text);g.fillStyle='#fff';g.font='700 '+S*(t.length>2?.9/t.length+.08:.48)+'px system-ui,sans-serif';g.textAlign='center';g.textBaseline='middle';g.fillText(t,x*S+S/2,y*S+S/2)}};
const paint=()=>{g.clearRect(0,0,c.width,c.height);g.fillStyle='rgba(127,140,180,.16)';g.fillRect(0,0,c.width,c.height);o.draw(cell,points);if(o.score)points(o.score())};
const over=()=>{on=false;clearInterval(timer);note.textContent=ko?'게임 끝!':'Game over!';b.textContent=ko?'다시 하기':'Play again'};
const run=(f,x)=>{if(!on)return;const r=f&&f.call(o,x);if(on)paint();if(r==='over')over()};
const play=()=>{o.reset();on=true;points(0);paint();clearInterval(timer);if(o.speed)timer=setInterval(()=>run(o.step),o.speed);b.textContent=ko?'처음부터':'Restart';note.textContent=ko?'밀어서 움직여':'Swipe to move'};
const swipe=e=>{if(!from)return;const x=e.clientX-from[0],y=e.clientY-from[1];if(Math.max(Math.abs(x),Math.abs(y))<24)return;from=o.speed?[e.clientX,e.clientY]:null;run(o.turn,Math.abs(x)>Math.abs(y)?(x>0?'right':'left'):(y>0?'down':'up'))};
b.onclick=play;c.addEventListener('pointerdown',e=>{from=[e.clientX,e.clientY];try{c.setPointerCapture(e.pointerId)}catch{}});c.addEventListener('pointermove',swipe);c.addEventListener('pointerup',e=>{swipe(e);from=null});
addEventListener('keydown',e=>{const d={ArrowLeft:'left',ArrowRight:'right',ArrowUp:'up',ArrowDown:'down'}[e.key];if(d){e.preventDefault();run(o.turn,d)}});
window.paint=cell;o.reset();points(0);paint();b.textContent=ko?'시작':'Start';note.textContent=ko?'밀어서 움직여':'Swipe to move'
}''') + '</script>'
GAME = '\n\nThis is a game: it is played by swiping, tapping or with on-screen buttons, and with keys too. It waits for a Start button, it can be lost, and it can be started again without reloading. If something in the game moves by itself, move it from a setInterval timer that the Start button starts and "game over" stops, not from requestAnimationFrame.'
PLAY = 'Write one or two sentences, then the ```js block with title, cols, rows, speed and the functions reset, step, turn and draw, all written out.'
ASKED = 'This is only a question, so change nothing. Answer it in one or two sentences, without any code.'
FIRST = 'Build all of this. In your sentences, name every feature and button the request asks for, one by one. Then write the complete file with each of them in it, working.'
TONGUE = {'en': 'The words inside the app, and your own sentences, are in English.', 'ko': 'The words inside the app are in Korean. Your own sentences are in casual, friendly Korean (반말), for example "할 일 앱 만들었어. 아래 칸에 적으면 돼!".'}
REMIND = '(To change the app, answer with one or two short sentences and then the whole updated file in one ```html block. Only if this is just a question, answer it without code.)'
AGAIN = '(Write the whole updated file now in one ```html block, complete from <!doctype html> to </html>, with nothing skipped or shortened.)'
# 앱을 바꿔 달라는 말이 아니라 묻는 말. 이럴 때만 코드 없는 대답을 그대로 받는다
QUESTION = re.compile(r'^(?!.*(\b(can|could|would|will) you\b|(줄|할|만들|넣을|바꿀|고칠|뺄|지울) 수 있|줄래|줘|주라|해 ?봐)).*(\?\s*$|왜|(뭐야|뭐지|어떻게|어디|언제|누구|인가|나요|니|냐|고마워|안녕|좋아|좋네|최고)[\s.!~]*$)|^\s*(what|why|how|who|when|where|which|is|are|does|did|can i|thanks?|thank you|hi|hello|hey)\b(?!.*\byou (make|add|change)\b)', re.I | re.S)
# 모델이 모양을 안 잡아 준 곳만 채우는 기본 모양. :where()라서 모델이 쓴 CSS가 항상 이긴다. 한 줄이라 오류의 줄 번호가 밀리지 않는다
BASE = ('<style id="vox-base">:where(*,*::before,*::after){box-sizing:border-box}:where(html){-webkit-text-size-adjust:100%}'
        ':where(body){margin:0;min-height:100vh;min-height:100dvh;padding:20px;font:17px/1.5 system-ui,-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;background:#f5f6f9;color:#15181e;-webkit-tap-highlight-color:transparent}'
        ':where(h1){font-size:28px;line-height:1.2;letter-spacing:-.02em;margin:0 0 16px}'
        ':where(button){font:inherit;font-weight:600;min-height:48px;padding:0 20px;border:0;border-radius:16px;background:#1f6bff;color:#fff;cursor:pointer;touch-action:manipulation}:where(button:active){transform:scale(.97)}'
        ':where(input,select,textarea){font:inherit;font-size:max(16px,1em);min-height:48px;padding:10px 14px;border:1px solid rgba(128,128,128,.35);border-radius:14px;background:#fff;color:#15181e;max-width:100%}'
        ':where(input[type=checkbox],input[type=radio],input[type=range],input[type=color]){min-height:0;padding:0;border:0}:where(canvas,img,svg){max-width:100%}</style>')
VIEW = '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
# 화면에 보여 줄 때만 앞에 붙는다. 떨어진 칸에서는 localStorage를 못 쓰므로 저장한 것을 PC에 맡기고, 오류가 나면 알린다
BRIDGE = r'''<script>(()=>{const say=m=>parent!==window&&parent.postMessage(m,'*');let kept=__DATA__,timer=0;
const shelf=(box,save)=>{const f={getItem:k=>Object.hasOwn(box,k=String(k))?box[k]:null,setItem:(k,v)=>{box[k]=String(v);save()},removeItem:k=>{delete box[k];save()},clear:()=>{for(const k in box)delete box[k];save()},key:i=>Object.keys(box)[i]??null};
return new Proxy(box,{get:(t,k)=>k==='length'?Object.keys(t).length:Object.hasOwn(f,k)?f[k]:t[k],set:(t,k,v)=>{f.setItem(k,v);return true},deleteProperty:(t,k)=>{f.removeItem(k);return true}})};
const save=()=>{clearTimeout(timer);timer=setTimeout(()=>say({vox:'data',data:{...kept}}),250)};
Object.defineProperty(window,'localStorage',{value:shelf(kept,save),configurable:true});Object.defineProperty(window,'sessionStorage',{value:shelf({},()=>{}),configurable:true});
let end=0;window.__beat=()=>{const t=performance.now();if(!end){end=t+2000;setTimeout(()=>{end=0})}if(t>end){end=0;throw new Error('A loop in the script never ends')}return true};
let told=0;const bad=t=>{if(told++<3)say({vox:'error',text:String(t).slice(0,300)})};
addEventListener('error',e=>{if(e.message&&e.message!=='Script error.')bad(e.message+(e.lineno&&!/never ends/.test(e.message)?' (line '+e.lineno+')':''))});addEventListener('unhandledrejection',e=>bad(e.reason?.message||e.reason));
addEventListener('securitypolicyviolation',e=>{if(/script|connect/.test(e.effectiveDirective)&&/^http/.test(e.blockedURI))bad('It tried to load '+e.blockedURI+', but the app has to work offline.')});
const calls=e=>{const c=e?.getAttribute?.('onclick');for(const[,n]of(c||'').matchAll(/(?:^|[;\s])([A-Za-z_$][\w$]*)\s*\(/g))try{if(!/^(if|for|while|switch|function|return)$/.test(n)&&(0,eval)('typeof '+n)==='undefined'){bad('A button calls '+n+'(), but no such function exists.');return}}catch{}};
addEventListener('pointerdown',e=>calls(e.target.closest?.('[onclick]')),true);
addEventListener('load',()=>{document.querySelectorAll('[onclick]').forEach(calls);say({vox:'up'})})})()</script>'''.replace('\n', '')
GUARD = ("sandbox allow-scripts allow-forms allow-modals allow-pointer-lock; default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' data:; style-src 'unsafe-inline'; "
         "img-src data: blob:; media-src data: blob:; font-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'")
START = re.compile(r'```[ \t]*(?:html?|HTML)?[ \t]*\n(?=\s*<)|(?=<!doctype html|<html[\s>])', re.I)
SKIPPED = re.compile(r'(<!--|//|/\*)[^\n]{0,40}(\b(rest|remaining|remainder) of (the |your )?\w+|\b(existing|previous|other|same) (code|styles?|scripts?|css|javascript|js|html|content|functions?|as before)\b|(나머지|기존|이전)[^\n]{0,20}(그대로|동일|코드|생략))', re.I)
MOST = 26000                             # 이보다 긴 앱(글자 수)은 작은 모델이 다시 쓰지 못한다


def parse(answer, rules=False):
    """대답을 (말, 코드)로 나눈다. 쓰는 도중에도 부르므로, 코드 상자가 막 열리는 중이면 그 글자는 아직 말로 보여 주지 않는다."""
    m = START.search(answer) or rules and re.search(r'```[ \t]*(?:js|javascript)?[ \t]*\n', answer, re.I)
    if not m:
        return re.sub(r'\s*(`{1,3}\w*\s*|<!?\w{0,7})$', '', answer).lstrip(), ''
    return answer[:m.start()].strip(), re.split(r'\n?```', answer[m.end():], maxsplit=1)[0]


def ruled(code):
    """페이지 없이 게임 규칙만 왔는지"""
    return not code.lstrip().startswith('<') and all(re.search(rf'function\s+{f}\b|\b{f}\s*=', code) for f in ('reset', 'step', 'draw'))


def whole(code):
    if ruled(code):
        return code.count('{') == code.count('}')
    return bool(re.search(r'</html>\s*$', code.strip(), re.I)) or bool(re.search(r'</(body|script)>\s*$', code.strip(), re.I))


def tidy(code):
    """기본 모양과 폰 화면 크기를 넣는다."""
    code = code.strip()
    if ruled(code):                                     # 게임 규칙만 왔다. 시작시키는 줄을 붙이고 페이지로 감싼다
        m = re.search(r'''^\s*(?:const|let|var)\s+title\s*=\s*(["'`])(.*?)\1''', code, re.M)
        name = html.escape(m[2]) if m else L('Game', '게임')
        has = lambda x: re.search(rf'function\s+{x}\b|\b{x}\s*=', code)
        parts = [x if has(x) else f'{x}: {n}' for x, n in (('cols', 15), ('rows', 15), ('speed', 150))] + ['reset', 'step', *(['turn'] if has('turn') else []), 'draw', *(['score: () => score'] if has('score') else [])]
        code = re.sub(r'^\s*playGrid\(.*', '', code, flags=re.M | re.S).rstrip() + f"\nplayGrid({{{', '.join(parts)}}});"
        code = FRAME[FRAME.index('<!doctype'):FRAME.rindex('\n```')].replace('Name', name).replace('</h1>\n', '</h1>\n<div id="game"></div>\n').replace('<script>\n', '<script>\n' + code + '\n')
    if not re.match(r'<!doctype', code, re.I):
        code = '<!doctype html>\n' + code
    if re.search(r'(?<![\w$.])\$\(\s*[\'"`][\w-]', code) and not re.search(r'(function\s+\$|\$\s*=)', code):       # $를 쓰면서 만들지는 않는 일이 잦다
        code = re.sub(r'<script(?![^>]*\bsrc)[^>]*>', lambda m: m[0] + 'const $=id=>document.getElementById(id);', code, count=1, flags=re.I)
    add = ('' if re.search(r'name=["\']?viewport', code, re.I) else VIEW) + ('' if 'id="vox-base"' in code else BASE)
    if 'playGrid(' in code and not re.search(r'function\s+playGrid|playGrid\s*=', code):
        add += ARCADE
    m = re.search(r'<head[^>]*>', code, re.I) or re.search(r'<html[^>]*>', code, re.I) or re.match(r'<!doctype[^>]*>', code, re.I)
    return code[:m.end()] + add + code[m.end():] + '\n'


def shown(code):
    """스크립트를 data: 주소로 바꿔 넣는다. 떨어진 칸에서 난 오류를 사파리는 "Script error."로만 알려 주는데, 이러면 내용과 줄 번호가 나온다."""
    def swap(m):
        if re.search(r'\bsrc\s*=|type\s*=\s*["\']?(?!module|text/javascript|application/javascript)', m[1], re.I) or not m[2].strip():
            return m[0]
        return f'<script{m[1]} src="data:text/javascript;charset=utf-8,{quote(chr(10) * code[:m.start(2)].count(chr(10)) + guarded(m[2]))}"></script>'
    return re.sub(r'<script([^>]*)>(.*?)</script\s*>', swap, code, flags=re.I | re.S)


def guarded(js):
    """끝나지 않는 반복은 폰 화면을 통째로 얼린다. while과 for의 조건에 시계를 끼워, 2초 넘게 안 끝나면 오류로 바꾼다. 글자, 주석, 정규식 안은 건드리지 않는다."""
    i, n, last, stack, out = 0, len(js), '', [], []           # stack: 열린 괄호마다 (반복문 종류, 세미콜론 수)
    word = ''
    while i < n:
        c = js[i]
        if c in '"\'`' or js.startswith('//', i) or js.startswith('/*', i) or c == '/' and (last in '(,=:[!&|?{};+-*%<>~^' or word in ('return', 'typeof', 'case', 'in', 'of')):
            m = re.compile({'"': r'"(?:\\.|[^"\\\n])*"', "'": r"'(?:\\.|[^'\\\n])*'", '`': r'`(?:\\.|[^`\\])*`'}.get(c) or (r'//[^\n]*' if js.startswith('//', i) else r'/\*.*?\*/' if js.startswith('/*', i) else r'/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-z]*'), re.S).match(js, i)
            if not m:
                return js
            out.append(m[0])
            if not m[0].startswith(('//', '/*')):
                last, word = 'x', ''
            i = m.end()
            continue
        m = re.compile(r'[A-Za-z_$][\w$]*').match(js, i)
        if m:
            word, last, i = '' if last == '.' else m[0], 'x', m.end()
            out.append(m[0])
            continue
        if c == '(':
            stack.append([word, 0])
            out.append('(__beat()&&(' if word == 'while' else '(')
        elif c == ')':
            if not stack:
                return js
            kind = stack.pop()
            out.append('))' if kind[0] == 'while' else ')')
        elif c == ';' and stack and stack[-1][0] == 'for':
            stack[-1][1] += 1
            empty = re.match(r'\s*;', js[i + 1:])
            out.append(';__beat()' + ('' if empty else '&&(') if stack[-1][1] == 1 else ';' if stack[-1][1] > 2 or js[:i].rstrip().endswith(';') else ');')
        else:
            out.append(c)
        if not c.isspace():
            last, word = c, ''
        i += 1
    return js if stack else ''.join(out)


def lines(code):
    return code.strip().count('\n') + 1 if code.strip() else 0


class Studio:
    KEEP = 40

    def __init__(self, root=None):
        self.root = root or Path.home() / 'VOX Apps'
        self.new()
        self.keys = {}                   # 열어 볼 주소에 붙는 비밀 글자 → (앱 폴더, 버전)

    def new(self):
        self.dir, self.turns, self.title, self.id, self.at, self.last, self.rules = None, [], '', '', 0, 0, False

    # -------------------------------------------- 저장
    def _meta(self, d):
        try:
            m = json.loads((d / '.vox/app.json').read_text())
            if isinstance(m['id'], str) and (d / 'index.html').is_file() and int(m['at']) <= int(m['last']):
                return m
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def list(self):
        found = []
        for d in self.root.iterdir() if self.root.is_dir() else ():
            m = self._meta(d) if d.is_dir() and not d.is_symlink() else None
            if m:
                found.append({'id': m['id'], 'title': str(m.get('title') or d.name)[:60], 'v': m['last'], 'when': (d / 'index.html').stat().st_mtime, 'dir': d})
        return sorted(found, key=lambda x: -x['when'])

    def find(self, ident):
        return next((x['dir'] for x in self.list() if x['id'] == ident), None)

    def open(self, ident):
        d = self.find(ident)
        if not d:
            raise ToolError(L('That app isn\'t in the VOX Apps folder anymore.', '그 앱은 이제 VOX Apps 폴더에 없어.'))
        m = self._meta(d)
        self.dir, self.id, self.title, self.at, self.last = d, ident, str(m.get('title') or d.name)[:60], int(m['at']), int(m['last'])
        self.turns = [x for x in m.get('turns') or [] if isinstance(x, dict) and x.get('role') in ('user', 'assistant', 'app')][-80:]

    def note(self, role, text, **more):
        self.turns = [*self.turns, {'role': role, 'text': text, **more}][-80:]
        self._save()

    def _save(self):
        if self.dir and self.dir.is_dir():
            new = self.dir / '.vox/app.new'
            new.write_text(json.dumps({'id': self.id, 'title': self.title, 'at': self.at, 'last': self.last, 'turns': self.turns}, ensure_ascii=False, indent=1))
            new.replace(self.dir / '.vox/app.json')

    def keep(self, code):
        """새 버전으로 저장한다. 예전 버전은 지우지 않아서 언제든 돌아갈 수 있다."""
        m = re.search(r'<title[^>]*>(.*?)</title>', code, re.I | re.S)
        name = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>|&[#\w]+;', ' ', m[1] if m else '')).strip()[:40] or L('My app', '내 앱')
        if not self.dir or not self.dir.is_dir():
            safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]', ' ', name).strip(' .') or 'App'
            d, n = self.root / safe, 2
            while d.exists():
                d, n = self.root / f'{safe} {n}', n + 1
            (d / '.vox').mkdir(parents=True)
            self.dir, self.id, self.at, self.last = d, secrets.token_hex(6), 0, 0
        self.title = name
        self.last += 1
        self.at = self.last
        (self.dir / f'.vox/{self.at}.html').write_text(code)
        (self.dir / 'index.html').write_text(code)
        (self.dir / f'.vox/{self.last - self.KEEP}.html').unlink(missing_ok=True)
        self._save()

    def go(self, v):
        """다른 버전으로. 되돌리기와 다시 하기가 모두 이것이다."""
        file = self.dir and self.dir / f'.vox/{int(v)}.html'
        if not file or not file.is_file():
            raise ToolError(L('That version isn\'t here anymore.', '그 버전은 이제 없어.'))
        (self.dir / 'index.html').write_text(file.read_text())
        self.at = int(v)
        self._save()

    def code(self):
        try:
            return (self.dir / 'index.html').read_text() if self.dir else ''
        except (OSError, UnicodeDecodeError) as e:
            raise ToolError(L('I can\'t open this app\'s file.', '이 앱의 파일을 못 열겠어.')) from e

    def store(self, data):
        """앱이 localStorage에 넣은 것. 글자만, 200KB까지."""
        if self.dir and self.dir.is_dir() and isinstance(data, dict) and all(isinstance(v, str) for v in data.values()):
            text = json.dumps(data, ensure_ascii=False)
            if len(text) < 200_000:
                (self.dir / '.vox/data.json').write_text(text)

    # -------------------------------------------- 보여 주기
    def view(self):
        """화면에 띄울 앱. 주소의 비밀 글자는 로그인한 기기에만 알려 준다."""
        if not self.dir:
            return None
        key = secrets.token_urlsafe(24)
        self.keys = dict([*self.keys.items()][-30:]) | {key: (self.dir, self.at)}
        return {'id': self.id, 'title': self.title, 'v': self.at, 'back': (self.dir / f'.vox/{self.at - 1}.html').is_file(), 'forth': self.at < self.last, 'lines': lines(self.code()), 'url': f'/app/{key}'}

    def page(self, key):
        d, v = self.keys.get(key, (None, 0))
        try:
            now = self.dir == d and self.at == v
            code = (d / ('index.html' if now else f'.vox/{v}.html')).read_text()
        except (OSError, TypeError, UnicodeDecodeError):
            return None
        try:
            data = json.loads((d / '.vox/data.json').read_text())
        except (OSError, ValueError):
            data = {}
        bridge = BRIDGE.replace('__DATA__', json.dumps(data).replace('<', '\\u003c').replace('\u2028', '').replace('\u2029', ''))
        m = re.search(r'<head[^>]*>', code, re.I) or re.search(r'<html[^>]*>', code, re.I) or re.match(r'\s*<!doctype[^>]*>', code, re.I)
        at = m.end() if m else 0
        return code[:at] + bridge + shown(code)[at:]

    # -------------------------------------------- 모델에게 할 말
    def ask(self, text, again=False):
        """규칙 + 지금까지 나눈 말 + 지금 앱의 코드 + 이번 부탁."""
        code = self.code().replace(BASE, '').replace(ARCADE, '')
        if len(code) > MOST:
            raise ToolError(L('This app has grown too long for me to change. Start a new one for the next idea.', '이 앱은 너무 길어져서 내가 더 고치기 어려워. 다음 건 새 앱으로 만들자.'))
        said, turns = [], [x for x in self.turns if x['role'] != 'app'][-9:]
        if turns and turns[-1]['role'] == 'user':          # 이번 부탁은 코드와 함께 맨 끝에
            turns.pop()
        for x in turns:
            if said and said[-1]['role'] == x['role']:
                said[-1]['content'] += '\n' + x['text'][:600]
            else:
                said.append({'role': x['role'], 'content': x['text'][:600]})
        while said and said[0]['role'] != 'user':
            said.pop(0)
        if said and said[-1]['role'] == 'user':            # 만들다 멈춘 부탁은 다음 부탁과 섞지 않는다
            said.pop()
        if code:                                           # 지난 대답이 코드를 준 모양이어야, 이번에도 말만 하지 않고 코드를 준다
            if not said:
                said = [{'role': 'user', 'content': 'Show me the app as it is now.'}, {'role': 'assistant', 'content': ''}]
            said[-1]['content'] = f"{said[-1]['content']}\n\n```html\n{code.strip()}\n```".strip()
        self.rules = bool(not code and STEPS.search(text) and not QUESTION.search(text))           # 이번 대답은 게임 규칙만 온다
        if self.rules:
            system, end = GRID, '\n\n' + PLAY
        else:
            system = RULES + ('' if code else FRAME) + (MORE if 'playGrid(' in code else GAME if not code and re.search('game|게임', text, re.I) else '')
            end = '\n\n' + (AGAIN if again else ASKED if QUESTION.search(text) else REMIND if code else FIRST)
        tongue = TONGUE['ko' if HANGUL.search(text) or not re.search('[A-Za-z]', text) and L('', 'ko') else 'en']
        return [{'role': 'system', 'content': f'{system}\n{tongue}'}, *said,
                {'role': 'user', 'content': f'{text}{end}'}]

    def drop(self, ident, trash):
        d = self.find(ident)
        if d:
            trash(d)
            if d == self.dir:
                self.new()
