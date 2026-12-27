"""Code Mode: 시키는 대로 앱을 만든다.

앱은 HTML 파일 하나라서 폰에서 바로 열리고, PC의 "VOX Apps" 폴더에 남는다.
AI가 쓴 코드는 믿지 않는다. VOX 화면과 떨어진 칸(sandbox) 안에서만 돌아가서 로그인 정보나 PC 조작에 손댈 수 없고, 인터넷에도 나가지 못한다.
"""
import difflib
import html
import json
import re
import secrets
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
STEPS = re.compile(r'falling block|\bmaze|pac-?man|sokoban|블록 ?(쌓|떨어)|미로|팩맨|소코반', re.I)
# 이런 게임을 새로 만들 때는 규칙만 쓰게 하고, 페이지는 우리가 감싼다
GRID = '''You are VOX, a small friendly character who builds apps together with your friend. This time it is a game on a grid, played on a phone.

The page is already made. It has the title, the board, the score, the best score, the Start button, the timer, swiping, arrow keys, "game over" and playing again. You write only the rules, in JavaScript. No HTML, no CSS, no canvas, no buttons, no timers, no event listeners, no document.

How to answer: one or two short sentences about the game and how to play it, then one ```js block that fills in exactly these functions. Write nothing after the block.
```js
const title = 'Name';
const cols = 15, rows = 15, speed = 150; // speed: milliseconds between steps, or 0 if nothing moves by itself
// MOVE is already there: MOVE.left is {x: -1, y: 0}, and MOVE.right, MOVE.up and MOVE.down work the same way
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
}
window.MOVE={};for(const [k,x,y] of [['left',-1,0],['right',1,0],['up',0,-1],['down',0,1]])MOVE[k]={x,y,toString:()=>k};''') + '</script>'
GAME = '\n\nThis is a game: it is played by swiping, tapping or with on-screen buttons, and with keys too. It waits for a Start button, it can be lost, and it can be started again without reloading. If something in the game moves by itself, move it from a setInterval timer that the Start button starts and "game over" stops, not from requestAnimationFrame.'
# 자주 찾는 앱은 VOX가 미리 만들어 시험까지 끝낸 것에서 시작한다. 모델은 부탁한 만큼만 바꾼다. {{영어|한국어}}는 부탁한 말로 채운다
SHELF = Path(__file__).parent / 'ready'
READY = (
    ('tetris', r'tetris|테트리스', ('Tetris is ready! Drag to move, tap to turn, flick down to drop.', '테트리스 다 됐어! 옆으로 밀면 움직이고, 톡 누르면 돌고, 아래로 휙 내리면 떨어져.')),
    ('2048', r'\b2048\b|2048', ('2048 is ready! Swipe to join the same numbers.', '2048 다 됐어! 밀어서 같은 숫자를 합쳐 봐.')),
    ('snake', r'\bsnake\b|뱀 ?게임|스네이크|지렁이 ?게임|^\s*뱀\s*$', ('Snake is ready! Swipe to turn and eat the apples.', '뱀 게임 다 됐어! 밀어서 방향을 바꾸고 사과를 먹어.')),
    ('bricks', r'brick ?-?break|\bbreakout\b|arkanoid|벽돌 ?-?(깨기|부수기|깨|게임)', ('Your brick breaker is ready! Drag sideways to move the paddle.', '벽돌깨기 다 됐어! 옆으로 밀어서 판을 움직여.')),
    ('shooter', r'(space|alien|plane|ship)[\w ]{0,14}shoot(er|ing)?|shoot ?-?.?em( up)?|space invaders|galaga|슈팅|갤러그|우주선 ?게임|비행기 ?게임', ('Your space shooter is ready! Drag to fly, the ship shoots by itself.', '슈팅 게임 다 됐어! 밀어서 날아다니면 총은 저절로 나가.')),
    ('quiz', r'\bquiz|trivia|퀴즈', ('Your quiz is ready! Tap the answer you think is right.', '퀴즈 다 됐어! 맞는 것 같은 답을 톡 눌러 봐.')),
    ('flappy', r'flappy(?: ?birds?)?|플래피(?: ?버드)?', ('Your flappy bird game is ready! Tap to fly.', '플래피 버드 다 됐어! 톡톡 눌러서 날아 봐.')),
    ('ttt', r'tic.?tac.?toe|noughts and crosses|틱 ?택 ?토|삼목', ('Tic-tac-toe is ready! You are X, and I made the computer O.', '틱택토 다 됐어! 네가 X고 컴퓨터가 O야.')),
    ('memory', r'\bmemory\b.{0,12}\b(game|cards?|match)|\bcards?\b.{0,10}\b(match|memory)|matching (game|cards|pairs)|메모리 ?게임|카드 ?(짝|뒤집|맞추)|짝 ?맞추|기억력 ?게임', ('Your memory game is ready! Tap two cards to find a pair.', '짝 맞추기 다 됐어! 카드 두 장을 눌러서 같은 그림을 찾아 봐.')),
    ('maze', r'\bmaze\b|labyrinth|미로', ('Your maze is ready! Swipe or use the arrows to reach the heart.', '미로 다 됐어! 밀거나 화살표를 눌러서 하트까지 가 봐.')),
    ('dice', r'\bdice\b|주사위', ('Your dice are ready! Choose how many, then roll.', '주사위 다 됐어! 몇 개인지 고르고 굴려 봐.')),
    ('split', r'\btips?\b.{0,14}calc|split\w*.{0,14}\b(bill|check|cost)|\bbill.{0,3}split|더치 ?페이|엔빵|[n1]/n|n ?빵|팁 ?계산', ('Your bill splitter is ready! Type the bill and choose how many people.', '더치페이 계산기 다 됐어! 전체 금액이랑 사람 수를 넣으면 돼.')),
    ('units', r'\bunits?\b.{0,4}convert|convert\w*\b.{0,24}\b(units?|km|kilomet\w+|miles?|pounds?|kg|kilograms?|celsius|fahrenheit|inch\w*|feet)\b|단위 ?(변환|환산|계산|바꾸)', ('Your unit converter is ready! Type on either side.', '단위 변환기 다 됐어! 어느 쪽에 적어도 바로 바뀌어.')),
    ('money', r'\b(budget|expenses?|spending|allowance|money)\b.{0,10}\b(tracker|diary|log|book|app|manager|planner)\b|가계부|용돈 ?(기입|관리|노트|앱)|(수입|지출).{0,14}(기록|관리|적)', ('Your money diary is ready! Write down what you got and what you spent.', '용돈 기입장 다 됐어! 번 돈이랑 쓴 돈을 적어 봐.')),
    ('draw', r'\b(draw(ing)?|paint(ing)?|sketch(ing)?|doodl(e|ing))\b.{0,8}\b(app|pad|board|canvas|program|tool)\b|그림판|그림 ?(그리는|그릴)|낙서', ('Your drawing pad is ready! Draw with your finger.', '그림판 다 됐어! 손가락으로 그려 봐.')),
    ('stopwatch', r'stop ?watch|스톱 ?워치|초시계', ('Your stopwatch is ready! Press Start, and Lap for every round.', '스톱워치 다 됐어! 시작을 누르고, 한 바퀴마다 랩을 눌러.')),
    ('picker', r'\brandom(ly)?\b.{0,18}\b(pick|choos|select|decid)|\b(pick|choos|decid)\w*\b.{0,18}\b(random|for me)\b|what (should|to|shall) .{0,8}\b(eat|cook)\b|roulette|(spin\w*|prize|decision) wheel|룰렛|돌림판|제비 ?뽑기|추첨|(랜덤|무작위).{0,14}(골라|고르|뽑|추천|선택)|(골라|뽑아) ?주는', ('It is ready! Press the button and it picks one for you.', '다 됐어! 버튼을 누르면 하나 골라 줘.')),
    ('calc', r'^\W*(?:(?:please|can you|could you|make|build|create|me|an?|the|simple|basic|normal|cute|(?:light |dark )?(?:pink|blue|green|red|purple|black|white|mint|yellow|orange)|간단한|기본|일반|귀여운|예쁜|[가-힣]{1,3}색) ?)*(?:calculator|계산기)(?! ?(?:for|that|to|of|with)\b)', ('Your calculator is ready!', '계산기 다 됐어!')),
    ('tracker', r'habit|\btracker\b|습관|트래커', ('Your habit tracker is ready! Tap a day when you did it.', '습관 트래커 다 됐어! 한 날을 톡 누르면 돼.')),
    ('todo', r'to-?do\b|task list|할 ?일|투두|체크 ?리스트|checklist', ('Your to-do list is ready! Type something and press Add.', '할 일 앱 다 됐어! 적고 추가를 누르면 돼.')),
    ('timer', r'pomodoro|focus timer|\btimer\b|[뽀포]모도로|타이머', ('Your focus timer is ready! Press Start.', '집중 타이머 다 됐어! 시작을 눌러 봐.')),
)
# 이런 말만 남으면 바꿀 것이 없는 부탁이다. 모델을 부르지 않고 바로 준다
PLAIN = re.compile(r'\b(please|can|could|you|make|build|create|me|an?|the|simple|basic|classic|game|app|list|for|i|want|need|my|calculator|converter|roller|tracker|diary|picker|style|hey|vox)\b|복스야?|만들어 ?(줘|주라|줄래|봐)?|만들자|해 ?줘|하나|간단한|게임|어플|앱|목록|리스트|좀|부탁해|계산기|변환기|굴리기|돌리기|놀이|대결|체크|집중|나|이랑|[을를이가은는도]\b|[\s.,!?~]', re.I)
EDIT = '''You are VOX, a small friendly character who builds apps together with your friend. The app is ONE HTML file that runs on a phone, offline. You get the whole file and a request, and you change only the parts that need it.

How to answer: one or two short sentences about what you changed, then one block for every place that changes, exactly in this form:
<<<<<<< SEARCH
lines copied from the file
=======
the new lines that take their place
>>>>>>> REPLACE

- SEARCH is copied letter for letter from the file and is found only once in it. Keep it short: one to four lines.
- To add something, SEARCH the line next to that place, and write that same line plus the new lines under =======.
- A new feature needs all its parts: a block for the HTML, one for the style and one for the script. Every element the script uses exists, and every button does something.
- When the name of the app changes, change it in <title>, in the <h1> and everywhere else it is written.
- Everything else in the app keeps working as before. Never write "the rest stays the same".
- No libraries, no network, no image files, no alert(), confirm() or prompt().
- Only if nearly everything changes, write the complete new file in one ```html block instead.
- If your friend only asks something, answer briefly without any block.

Example. Request: "Make the button red and call it Go"
The button is red now, and it says Go!
<<<<<<< SEARCH
button{background:#7aa2ff;color:#0a1024}
=======
button{background:#e5484d;color:#ffffff}
>>>>>>> REPLACE
<<<<<<< SEARCH
<button id="start">Start</button>
=======
<button id="start">Go</button>
>>>>>>> REPLACE
'''
FIT = 'The file above is a finished, tested app. Fit it to this request with SEARCH/REPLACE blocks: change the title, words, colors, numbers or features the request asks for, and nothing else. Do not explain the app, it is already explained. If the request asks for something the app cannot do yet, add it. If the app already does all of it, answer only: Nothing to change.'
QUIZ = ' Replace the example line in QUESTIONS with the questions for this quiz (as many as the request asks for, otherwise 8). Each line has the question, then the right answer first, then three wrong answers. Every fact must be true. Give the title and the h1 the name of this quiz.'
CHANGE = 'Answer with one or two short sentences, then only the SEARCH/REPLACE blocks for this change. If this is just a question, answer it without blocks.'
MISSED = 'These SEARCH parts are not in the file, or are there more than once, so they were not changed yet:\n{}\nWrite only these changes again. Copy each SEARCH letter for letter from the file above, with enough of the line to be found once.'
BLOCKS = 'Write only the SEARCH/REPLACE blocks now, without explaining: the first line of your answer is <<<<<<< SEARCH.'
BLOCK = re.compile(r'<{5,}[^\n]*\n(.*?)\n?^[ \t]*={5,}[ \t]*\n(.*?)\n?^[ \t]*>{5,}[^\n]*', re.S | re.M)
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
        ':where(body){margin:0;word-break:keep-all;overflow-wrap:break-word;min-height:100vh;min-height:100dvh;padding:20px;font:17px/1.5 system-ui,-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;background:#f5f6f9;color:#15181e;-webkit-tap-highlight-color:transparent}'
        ':where(h1){font-size:28px;line-height:1.2;letter-spacing:-.02em;margin:0 0 16px}'
        ':where(button){font:inherit;font-weight:600;min-height:48px;padding:0 20px;border:0;border-radius:16px;background:#1f6bff;color:#fff;cursor:pointer;touch-action:manipulation}:where(button:active){transform:scale(.97)}'
        ':where(input,select,textarea){font:inherit;font-size:max(16px,1em);min-height:48px;padding:10px 14px;border:1px solid rgba(128,128,128,.35);border-radius:14px;background:#fff;color:#15181e;max-width:100%}'
        ':where(input[type=checkbox],input[type=radio],input[type=range],input[type=color]){min-height:0;padding:0;border:0}:where(canvas,img,svg){max-width:100%}</style>')
VIEW = '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
# 화면에 보여 줄 때만 앞에 붙는다. 떨어진 칸에서는 localStorage를 못 쓰므로 저장한 것을 PC에 맡기고, 오류가 나면 알린다
BRIDGE = r'''<script>(()=>{const up=window.__up=parent,say=m=>up!==window&&up.postMessage(m,'*');let kept=__DATA__,timer=0;
const shelf=(box,save)=>{const f={getItem:k=>Object.hasOwn(box,k=String(k))?box[k]:null,setItem:(k,v)=>{box[k]=String(v);save()},removeItem:k=>{delete box[k];save()},clear:()=>{for(const k in box)delete box[k];save()},key:i=>Object.keys(box)[i]??null};
return new Proxy(box,{get:(t,k)=>k==='length'?Object.keys(t).length:Object.hasOwn(f,k)?f[k]:t[k],set:(t,k,v)=>{f.setItem(k,v);return true},deleteProperty:(t,k)=>{f.removeItem(k);return true}})};
const save=()=>{if(window.__bad)return;clearTimeout(timer);timer=setTimeout(()=>say({vox:'data',data:{...kept}}),250)};
Object.defineProperty(window,'localStorage',{value:shelf(kept,save),configurable:true});Object.defineProperty(window,'sessionStorage',{value:shelf({},()=>{}),configurable:true});
let end=0;window.__beat=()=>{const t=performance.now();if(!end){end=t+2000;setTimeout(()=>{end=0})}if(t>end){end=0;if(window.__bad)window.__bad('A loop in the script never ends');throw new Error('A loop in the script never ends')}return true};
let told=0;const bad=t=>{if(window.__bad){window.__bad(t);return}if(told++<3)say({vox:'error',text:String(t).slice(0,300)})};
addEventListener('error',e=>{if(e.message&&e.message!=='Script error.')bad(e.message+(e.lineno&&!/never ends/.test(e.message)?' (line '+e.lineno+')':''))});addEventListener('unhandledrejection',e=>bad(e.reason?.message||e.reason));
addEventListener('securitypolicyviolation',e=>{if(/form-action/.test(e.effectiveDirective))bad('A form reloads the page when it is sent. Handle its submit event with preventDefault().');if(/script|connect/.test(e.effectiveDirective)&&/^http/.test(e.blockedURI))bad('It tried to load '+e.blockedURI+', but the app has to work offline.')});
const calls=e=>{const c=e?.getAttribute?.('onclick');for(const[,n]of(c||'').matchAll(/(?:^|[;\s])([A-Za-z_$][\w$]*)\s*\(/g))try{if(!/^(if|for|while|switch|function|return)$/.test(n)&&(0,eval)('typeof '+n)==='undefined'){bad('A button calls '+n+'(), but no such function exists.');return}}catch{}};
addEventListener('pointerdown',e=>calls(e.target.closest?.('[onclick]')),true);
addEventListener('load',()=>{document.querySelectorAll('[onclick]').forEach(calls);say({vox:'up'})});window.__armed=1})()</script>'''.replace('\n', '')
# 새로 만든 앱을 폰에 보여 주기 전에 VOX가 먼저 써 본다. 칸을 채우고 버튼을 하나씩 눌러 보고, 이상한 것을 모아 알린다. 여기서 바뀐 것은 저장하지 않는다
TRY = r'''<script>(()=>{const heard=new WeakMap(),add=EventTarget.prototype.addEventListener;
EventTarget.prototype.addEventListener=function(t,f,...o){try{if(window.__armed&&(this===window||this===document||this===document.body?/^click$/:/^(click|pointer|mouse|touch|submit|change|input)/).test(t))heard.set(this,1)}catch{}return add.call(this,t,f,...o)};
window.alert=()=>{bad('It uses alert(). Show the message on the page instead.')};window.confirm=()=>{bad('It uses confirm(). Ask on the page instead.');return true};window.prompt=()=>{bad('It uses prompt(). Use a text box on the page instead.');return 'Test'};
try{speechSynthesis.speak=()=>{}}catch{}
const found=[],bad=window.__bad=t=>{t=String(t).slice(0,240);if(found.length<4&&!found.includes(t))found.push(t)},wait=ms=>new Promise(r=>setTimeout(r,ms));
const seen=e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>1&&r.height>1&&s.visibility!=='hidden'&&+s.opacity>.05};
const name=e=>(e.innerText||e.getAttribute('aria-label')||e.id||e.tagName).trim().replace(/\s+/g,' ').slice(0,30);
const dot=e=>{const r=e.getBoundingClientRect(),d=document.createElement('div');d.style.cssText='position:fixed;z-index:99999;pointer-events:none;width:44px;height:44px;margin:-22px;border-radius:50%;background:rgba(255,255,255,.55);box-shadow:0 0 0 3px rgba(80,140,255,.8);left:'+(r.left+r.width/2)+'px;top:'+(r.top+r.height/2)+'px';document.documentElement.append(d);d.animate([{transform:'scale(1.5)',opacity:0},{transform:'scale(1)',opacity:1},{transform:'scale(.6)',opacity:0}],{duration:420}).onfinish=()=>d.remove()};
const wired=e=>{if(e.type==='submit'&&e.form&&(e.form.onsubmit||heard.has(e.form)))return true;for(let x=e;x;x=x.parentNode)if(x.onclick||x.onpointerdown||x.onpointerup||x.onmousedown||x.ontouchstart||x.ontouchend||heard.has(x))return true;return heard.has(window)};
const flat=c=>{try{const g=c.getContext('2d');if(!g||!c.width)return false;const d=g.getImageData(0,0,c.width,c.height).data,n=Math.max(4,Math.floor(d.length/4/4000)*4);for(let i=n;i<d.length;i+=n)if(Math.abs(d[i]-d[0])+Math.abs(d[i+1]-d[1])+Math.abs(d[i+2]-d[2])+Math.abs(d[i+3]-d[3])>12)return false;return true}catch{return false}};
const fill=()=>{for(const e of [...document.querySelectorAll('input,textarea')].filter(e=>seen(e)&&!e.value&&!e.disabled).slice(0,8)){const v={number:'3',text:'Test',search:'Test','':'Test',date:new Date().toISOString().slice(0,10),time:'09:30',tel:'3',textarea:'Test'}[e.type];if(!v)continue;e.value=e.inputMode==='numeric'||e.inputMode==='decimal'?'3':v;for(const t of ['input','change'])e.dispatchEvent(new Event(t,{bubbles:true}))}};
const wide=()=>{const over=document.documentElement.scrollWidth-innerWidth;if(over<5||getComputedStyle(document.body).overflowX==='hidden')return;const e=[...document.body.querySelectorAll('*')].filter(e=>seen(e)&&e.getBoundingClientRect().right>innerWidth+4).pop();bad('The page is '+over+'px wider than the phone screen ('+innerWidth+'px)'+(e?', because of <'+e.tagName.toLowerCase()+(e.id?' id="'+e.id+'"':e.className&&typeof e.className==='string'?' class="'+e.className+'"':'')+'>':'')+'. Make it fit.')};
const lively=()=>[...document.scripts].filter(s=>s.id!=='vox-game'&&!s.textContent.includes('__armed')).some(s=>/setInterval|requestAnimationFrame|playGrid\(\{(?!.*speed: ?0)/.test(s.src.startsWith('data:')?decodeURIComponent(s.src):s.textContent));
const shot=()=>{try{return [...document.querySelectorAll('canvas')].filter(seen).map(c=>c.toDataURL()).join()}catch{return Math.random()+''}};
const run=async()=>{await wait(450);if(!document.body||!document.body.innerText.trim()&&![...document.querySelectorAll('canvas,svg,img')].some(seen)){bad('The page is empty. Nothing is shown.');return}
wide();
{const m=[...document.body.querySelectorAll('*')].find(e=>!e.children.length&&seen(e)&&/^(game over|you (win|won|lose|lost)|게임 ?(끝|오버|종료))\b/i.test(e.textContent.trim())&&![...document.querySelectorAll('button')].includes(e));if(m)bad('"'+name(m)+'" is already on the screen before the game starts. Hide it until the game is over.')}
for(const s of document.querySelectorAll('select'))if(seen(s)&&!s.options.length){bad('The list <select id="'+s.id+'"> is empty. It needs its options.');break}
{const code=[...document.scripts].filter(s=>s.id!=='vox-game'&&!s.textContent.includes('__armed')).map(s=>s.src.startsWith('data:')?decodeURIComponent(s.src).replace(/^data:[^,]*,/,''):s.textContent).join('\n')+[...document.querySelectorAll('[onclick],[onchange],[oninput],[onsubmit]')].map(e=>[...e.attributes].map(a=>a.value).join(' ')).join(' ');
const names=code.split(/[^\w$]+/);for(const [,f] of code.matchAll(/^\s*(?:async )?function\s+([A-Za-z_$][\w$]*)\s*\(/gm))if(/pick|random|generate|start|add|roll|spin|play|choose|swap|delete|remove|convert|calc|check|submit|save|next|search|copy/i.test(f)&&names.filter(x=>x===f).length===1){bad('The function '+f+'() is never used, so what it should do never happens. Add the button or the call that is missing.');break}}
const did=new Set(),end=performance.now()+5000;let first=true,started=0;
while(performance.now()<end){fill();const all=[...document.querySelectorAll('button,[role=button],input[type=button],input[type=submit],input[type=checkbox]')].filter(e=>seen(e)&&!e.disabled&&!did.has(e)&&!did.has(name(e)+e.className)&&!((many[e.tagName+e.className.replace(/\b(on|off|active|selected|done|today)\b/g,'').trim()]||0)>8));if(!all.length||did.size>44)break;
const go=first&&all.find(e=>/start|play|begin|시작/i.test(name(e))),e=go||all[0],begins=!!go;first=false;did.add(e);last=e;const kind=e.tagName+e.className.replace(/\b(on|off|active|selected|done|today)\b/g,'').trim();many[kind]=(many[kind]||0)+1;if([...did].filter(x=>x===name(e)+e.className).length||all.filter(x=>name(x)===name(e)).length>5)did.add(name(e)+e.className);
if(e.type!=='checkbox'&&!wired(e)){bad('The button "'+name(e)+'" does nothing when it is pressed.');continue}
dot(e);const o={bubbles:true,cancelable:true,clientX:e.getBoundingClientRect().left+5,clientY:e.getBoundingClientRect().top+5,pointerId:1,isPrimary:true};e.dispatchEvent(new PointerEvent('pointerdown',o));e.dispatchEvent(new PointerEvent('pointerup',o));e.click();await wait(110);
if(!started&&begins){started=1;if(lively()&&[...document.querySelectorAll('canvas')].some(seen)){let a=shot(),moved=false;for(let i=0;i<22&&!moved;i++){await wait(130);moved=shot()!==a}if(!moved)bad('After Start is pressed nothing moves on the canvas. The game loop does not run or does not draw.')}}}
await wait(250);wide();for(const c of [...document.querySelectorAll('canvas')].filter(seen))if(c.width>150&&flat(c)&&did.size&&!/draw|paint|그림|그리/i.test(document.title+document.body.innerText)){bad('The canvas stays empty. Nothing is drawn on it.');break}};
let last=null,many={};add.call(window,'error',e=>{if(e.message==='Script error.'&&last)bad('Pressing "'+name(last)+'" runs into an error in its code: '+(last.getAttribute('onclick')||'its click handler'))});
addEventListener('load',()=>{run().catch(()=>{}).finally(()=>parent!==window&&parent.postMessage({vox:'tried',bad:found},'*'))})})()</script>'''.replace('\n', '')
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


def ready(text):
    """부탁이 준비된 앱 가운데 하나면 (이름, 페이지, 다 됐을 때 할 말, 바꿀 것이 없는지)."""
    if QUESTION.search(text):
        return None
    for name, words, line in READY:
        if re.search(words, text, re.I) and not re.search(r'd-?day|디데이|colou?r pick|photo|사진', text, re.I):
            ko = HANGUL.search(text) or not re.search('[A-Za-z]', re.sub(words, '', text, flags=re.I)) and L('', 'ko')
            page = re.sub(r'\{\{(.*?)\|(.*?)\}\}(?!\})', lambda m: m[2 if ko else 1], (SHELF / f'{name}.html').read_text('utf-8'))
            plain = name != 'quiz' and not PLAIN.sub('', text if name == 'calc' else re.sub(rf'(?:{words})[\w가-힣]*', ' ', text, flags=re.I)).strip()
            return name, page, line[1 if ko else 0], plain
    return None


def edited(answer):
    """부분만 고치는 대답을 쓰는 동안 (말, 새로 쓰는 줄들)로 나눈다. 새 줄은 뒤로만 늘어난다."""
    m = re.search(r'(```\w*\s*)?^[ \t]*<{3,}', answer, re.M)
    if not m:
        return re.sub(r'\s*(`{1,3}\w*\s*|<{1,6})$', '', answer).strip(), ''
    new, on = [], False
    for line in answer[m.start():].split('\n')[:-1]:              # 덜 쓴 마지막 줄은 다음에
        mark = re.match(r'\s*(<{5,}|={5,}|>{5,})', line)
        if mark:
            on = mark[1][0] == '='
        elif on:
            new.append(line)
    return answer[:m.start()].strip(), '\n'.join(new) + '\n' if new else ''


def patch(code, answer):
    """대답 속의 고칠 곳을 코드에 넣는다. (새 코드, 못 찾은 것들, 고친 수)"""
    missed, done = [], 0
    for old, new in BLOCK.findall(answer):
        at = place(code, old)
        if not at or SKIPPED.search(new) and not SKIPPED.search(old):
            missed.append(old.strip()[:400])
        else:
            code, done = code[:at[0]] + new + code[at[1]:], done + 1
    return code, missed, done


def renamed(before, after):
    """앱 이름은 <title>과 화면에 똑같이 있는데, 작은 모델은 한 군데만 바꾸곤 한다. 나머지도 같이 바꾼다."""
    find = lambda tag, code: (re.search(rf'<{tag}[^>]*>([^<]*)</{tag}>', code, re.I) or ['', ''])[1].strip()
    name, title, head = find('title', before), find('title', after), find('h1', after)
    if not name or name != find('h1', before):
        return after
    new = title if head == name else head if title == name else ''
    return re.sub(rf'>\s*{re.escape(name)}\s*<', lambda m: f'>{new}<', after) if new and new != name else after


def place(code, old):
    """고칠 곳의 (시작, 끝). 똑같은 글자를 먼저 찾고, 없으면 띄어쓰기를 무시하고, 그래도 없으면 거의 같은 줄을 찾는다. 두 군데 이상이면 고르지 않는다."""
    old = old.strip('\n')
    if not old.strip():
        return None
    for want in (old, old.strip()):
        n = code.count(want)
        if n == 1:
            return code.index(want), code.index(want) + len(want)
        if n > 1:
            whole_line = [m.span() for m in re.finditer(r'^[ \t]*' + re.escape(want.strip()) + r'[ \t]*$', code, re.M)]
            return whole_line[0] if len(whole_line) == 1 else None
    rows, starts, at = code.split('\n'), [], 0
    for r in rows:
        starts.append(at)
        at += len(r) + 1
    flat = lambda s: re.sub(r'\s+', '', s)
    want = [flat(x) for x in old.split('\n') if x.strip()]
    lines_ = [(i, flat(r)) for i, r in enumerate(rows) if r.strip()]
    spans = [lines_[i:i + len(want)] for i in range(len(lines_) - len(want) + 1)]
    same = [s for s in spans if [x[1] for x in s] == want]
    if not same:
        text = '\n'.join(want)
        near = sorted(((difflib.SequenceMatcher(None, '\n'.join(x[1] for x in s), text, autojunk=False).ratio(), s) for s in spans
                       if abs(sum(len(x[1]) for x in s) - len(text)) < max(6, len(text) * .15)), key=lambda x: -x[0])[:2]
        if near and near[0][0] > .9 and (len(near) < 2 or near[0][0] - near[1][0] > .04):
            same = [near[0][1]]
    if len(same) != 1:
        return None
    first, last = same[0][0][0], same[0][-1][0]
    return starts[first], starts[last] + len(rows[last])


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
        code = re.sub(r'^\s*(const|let|var) MOVE\s*=\s*\{(\s*\w+: ?\{ ?[xy]: ?-?\d, ?[xy]: ?-?\d ?\},?){4}\s*\}\s*;?[ \t]*(//.*)?$', '', code, flags=re.M)          # 부품에 있는 것과 같다. 부품의 것은 MOVE[MOVE.right]도 알아듣는다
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


# 써 보다 찾은 문제를 사람에게 보여 줄 말로. 모델에게는 원래 문장을 준다
SAYS = ((r'The button "(.*)" does nothing', '"{}" 버튼이 아무 일도 안 해'), (r'The page is empty', '화면에 아무것도 안 나와'), (r'px wider than the phone screen', '화면 옆으로 삐져나와'),
        (r'canvas stays empty', '그림이 안 그려져'), (r'"(.*)" is already on the screen', '시작도 안 했는데 "{}" 화면이 떠 있어'), (r'The list <select', '고르는 칸이 비어 있어'), (r'The function (.*)\(\) is never used', '{} 기능을 쓸 수 있는 버튼이 없어'), (r'Pressing "(.*)" runs into an error', '"{}" 버튼을 누르면 오류가 나'), (r'nothing moves on the canvas', '시작을 눌러도 아무것도 안 움직여'), (r'uses (alert|confirm|prompt)\(\)', '화면을 막는 알림 창을 써'), (r'form reloads the page', '적은 걸 보내면 화면이 새로고침돼'),
        (r'never ends', '끝나지 않는 반복이 있어'), (r'A button calls (\w+)\(\)', '버튼이 없는 기능({})을 불러'), (r'has to work offline', '인터넷에서 뭔가를 가져오려고 해'))


def plainly(bad):
    m = L('', 'ko') and next(((re.search(a, bad), b) for a, b in SAYS if re.search(a, bad)), None)
    return m[1].format(*m[0].groups()) if m else bad


def bare(code):
    """VOX가 끼워 넣은 기본 모양과 게임 부품을 뺀, 모델이 읽고 고칠 코드. 예전 버전이 넣은 것도 뺀다."""
    return re.sub(r'<style id="vox-base">.*?</style>|<script id="vox-game">.*?</script>', '', code, flags=re.S)


def lines(code):
    return code.strip().count('\n') + 1 if code.strip() else 0


# 색 이름과 그 색의 [밝은 것, 보통, 어두운 것]. 작은 모델은 '보라색'을 남색으로 쓰곤 해서 색 번호까지 알려 준다
TONES = (('red', r'\bred\b|빨간|빨강|붉은', '#fecaca #ef4444 #450a0a'), ('orange', r'\borange\b|주황|오렌지', '#fed7aa #f97316 #431407'), ('yellow', r'\byellow\b|노란|노랑', '#fef08a #facc15 #422006'),
         ('green', r'\bgreen\b|초록|녹색', '#bbf7d0 #22c55e #052e16'), ('mint', r'\bmint\b|민트', '#ccfbf1 #2dd4bf #042f2e'), ('sky blue', r'\bsky ?blue\b|\blight blue\b|하늘색|하늘빛', '#e0f2fe #7dd3fc #082f49'),
         ('navy', r'\bnavy\b|남색|네이비', '#c7d2fe #1e3a8a #0b1437'), ('blue', r'(?<!sky )(?<!light )\bblue\b|파란|파랑', '#bfdbfe #3b82f6 #172554'), ('purple', r'\bpurple\b|\bviolet\b|보라', '#ede9fe #8b5cf6 #2e1065'),
         ('pink', r'\bpink\b|분홍|핑크', '#fce7f3 #f472b6 #500724'), ('brown', r'\bbrown\b|갈색', '#e7d3c0 #92400e #2b1608'))


def tones(text):
    said = [f'{name}: light {a}, normal {b}, dark {c}' for name, look, colors in TONES if re.search(look, text, re.I) for a, b, c in [colors.split()]]
    return '\n\nColors to use:\n' + '\n'.join(said) + '\nChange only the lines that set the color that was asked for, and keep the text easy to read on it.' if said else ''


class Studio:
    KEEP = 40

    def __init__(self, root=None):
        self.root = root or Path.home() / 'VOX Apps'
        self.new()
        self.keys = {}                   # 열어 볼 주소에 붙는 비밀 글자 → (앱 폴더, 버전)

    def new(self):
        self.dir, self.turns, self.title, self.id, self.at, self.last, self.rules = None, [], '', '', 0, 0, False
        self.way, self.kind, self.line, self.base, self.missed, self.done = 'new', '', '', '', [], 0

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

    def store(self, data, d=None, file=None):
        """앱이 localStorage에 넣은 것. 글자만, 200만 자까지. 저장했으면 True."""
        d = d or self.dir
        if (file or d and d.is_dir()) and isinstance(data, dict) and all(isinstance(v, str) for v in data.values()):
            text = json.dumps(data, ensure_ascii=False)
            if len(text) < 2_000_000:
                (file or d / '.vox/data.json').write_text(text, encoding='utf-8')
                return True
        return False

    # -------------------------------------------- 보여 주기
    def view(self):
        """화면에 띄울 앱. 주소의 비밀 글자는 로그인한 기기에만 알려 준다."""
        if not self.dir:
            return None
        key = secrets.token_urlsafe(24)
        self.keys = dict([*self.keys.items()][-30:]) | {key: (self.dir, self.at)}
        return {'id': self.id, 'title': self.title, 'v': self.at, 'back': (self.dir / f'.vox/{self.at - 1}.html').is_file(), 'forth': self.at < self.last, 'lines': lines(self.code()), 'url': f'/app/{key}'}

    def page(self, key, trying=False):
        d, v = self.keys.get(key, (None, 0))
        try:
            now = self.dir == d and self.at == v
            code = (d / ('index.html' if now else f'.vox/{v}.html')).read_text()
        except (OSError, TypeError, UnicodeDecodeError):
            return None
        return self._bridged(d, code, trying)

    def look(self, d):
        """PC에서 열어 보는 앱. 지금 버전 그대로."""
        try:
            return self._bridged(d, (d / 'index.html').read_text())
        except (OSError, UnicodeDecodeError):
            return None

    def _bridged(self, d, code, trying=False):
        return self.wrap(code, d / '.vox/data.json', trying)

    @staticmethod
    def wrap(code, kept, trying=False):
        """코드에 VOX와 이어 주는 다리를 끼운다. kept는 앱이 저장해 둔 것이 있는 파일."""
        data = {}
        for read in (lambda: kept.read_text(encoding='utf-8'), lambda: kept.read_text(errors='replace')):      # 6.1.0까지는 Windows에서 PC 기본 글자 방식으로 저장했다
            try:
                data = json.loads(read())
                break
            except (OSError, ValueError):
                pass
        bridge = BRIDGE.replace('__DATA__', json.dumps(data).replace('<', '\\u003c').replace('\u2028', '').replace('\u2029', ''))
        m = re.search(r'<head[^>]*>', code, re.I) or re.search(r'<html[^>]*>', code, re.I) or re.match(r'\s*<!doctype[^>]*>', code, re.I)
        at = m.end() if m else 0
        return code[:at] + (TRY if trying else '') + bridge + shown(code)[at:]

    # -------------------------------------------- 모델에게 할 말
    def plan(self, text):
        """이번 부탁을 어떻게 할지 정한다. 있는 앱은 필요한 곳만 고치고, 준비된 앱이 있으면 거기서 시작하고, 아니면 새로 쓴다. 준비된 앱 그대로면 할 말을 돌려준다."""
        self.base, self.missed, self.done, self.rules = bare(self.code()), [], 0, False
        self.way = 'edit' if self.base else 'new'
        if len(self.base) > MOST:
            raise ToolError(L('This app has grown too long for me to change. Start a new one for the next idea.', '이 앱은 너무 길어져서 내가 더 고치기 어려워. 다음 건 새 앱으로 만들자.'))
        got = None if self.base else ready(text)
        if got:
            self.way, (self.kind, self.base, self.line, plain) = 'ready', got
            return self.line if plain else ''
        self.rules = bool(not self.base and STEPS.search(text) and not QUESTION.search(text))      # 이번 대답은 게임 규칙만 온다
        return ''

    def read(self, answer):
        """쓰는 도중의 대답을 (말, 보여 줄 코드)로"""
        said, new = edited(answer) if self.way in ('edit', 'ready') else ('', '')
        return (said, new) if new or re.search(r'^[ \t]*<{3,}', answer, re.M) else parse(answer, self.rules)

    def take(self, answer, turn=0):
        """다 쓴 대답을 (말, 코드, 다시 시킬 방법)으로. 고칠 곳을 못 찾았으면 그것만 다시, 그래도 안 되면 파일을 통째로 다시 쓰게 한다."""
        if self.way in ('edit', 'ready') and BLOCK.search(answer):
            before = self.base
            self.base, self.missed, n = patch(before, answer)
            self.base = renamed(before, self.base)
            self.done += n
            said = edited(answer)[0]
            if not self.missed:
                return said, self.base, ''
            if turn == 0:
                return said, '', 'missed'
            if self.way == 'edit' and turn == 1 and len(self.base) < MOST / 2 and not self.done:
                return said, '', 'whole'
            return (said, self.base, '') if self.done or self.way == 'ready' else (said, '', '')
        said, code = parse(answer, self.rules)
        if whole(code) and not SKIPPED.search(code):
            self.missed = []
            return said, code, ''
        if self.way == 'ready' and not code or turn and self.done:
            return said, self.base, ''
        if not code and QUESTION.search(self.turns[-1]['text'] if self.turns else ''):       # 묻는 말에 대답했다
            return said, '', ''
        if self.way == 'edit':                             # 설명만 길게 했거나, 쓰다 말았다
            return said[:300], '', ('blocks', 'whole', '')[turn]
        return said, '', '' if turn else 'whole'

    def lost(self, answer):
        """고칠 차례인데 고치는 곳은 하나도 안 나오고 말만 길어지는지"""
        return self.way in ('edit', 'ready') and len(answer) > 1500 and '<<<<<' not in answer and '```' not in answer and not QUESTION.search(self.turns[-1]['text'] if self.turns else '')

    def room(self, again=''):
        """대답의 가장 긴 길이(토큰). 고치기만 할 때는 짧다. 작은 모델은 가끔 끝없이 설명하기 때문이다."""
        return 2600 if self.way in ('edit', 'ready') and again != 'whole' else 7000

    def ask(self, text, again=''):
        """규칙 + 지금 앱의 코드 + 이번 부탁. 고칠 때는 필요한 곳만 쓰게 한다."""
        tongue = TONGUE['ko' if HANGUL.search(text) or not re.search('[A-Za-z]', text) and L('', 'ko') else 'en']
        turns = [x for x in self.turns if x['role'] != 'app'][-9:]
        if turns and turns[-1]['role'] == 'user':          # 이번 부탁은 맨 끝에
            turns.pop()
        if self.way in ('edit', 'ready') and again != 'whole':
            before = [x['text'][:200] for x in turns if x['role'] == 'user'][-4:]
            old = '' if self.way == 'ready' or not before else 'What was asked before, already done:\n' + '\n'.join('- ' + re.sub(r'\s+', ' ', x) for x in before) + '\n\n'
            end = ASKED if QUESTION.search(text) else FIT + (QUIZ if self.kind == 'quiz' else '') if self.way == 'ready' else CHANGE
            if again == 'blocks':
                end = BLOCKS
            if again == 'missed':
                end = MISSED.format('\n---\n'.join(self.missed))
            return [{'role': 'system', 'content': f"{EDIT}{MORE if 'playGrid(' in self.base else ''}\n{tongue}"},
                    {'role': 'user', 'content': f'{old}The file now:\n```html\n{self.base.strip()}\n```\n\nThe request: {text}{tones(text)}\n\n{end}'}]
        said = []
        for x in turns:
            if said and said[-1]['role'] == x['role']:
                said[-1]['content'] += '\n' + x['text'][:600]
            else:
                said.append({'role': x['role'], 'content': x['text'][:600]})
        while said and said[0]['role'] != 'user':
            said.pop(0)
        if said and said[-1]['role'] == 'user':            # 만들다 멈춘 부탁은 다음 부탁과 섞지 않는다
            said.pop()
        code = self.base
        if code:                                           # 지난 대답이 코드를 준 모양이어야, 이번에도 말만 하지 않고 코드를 준다
            if not said:
                said = [{'role': 'user', 'content': 'Show me the app as it is now.'}, {'role': 'assistant', 'content': ''}]
            said[-1]['content'] = f"{said[-1]['content']}\n\n```html\n{code.strip()}\n```".strip()
        if self.rules:
            system, end = GRID, '\n\n' + PLAY
        else:
            system = RULES + ('' if code else FRAME) + (MORE if 'playGrid(' in code else GAME if not code and re.search('game|게임', text, re.I) else '')
            end = '\n\n' + (AGAIN if again else ASKED if QUESTION.search(text) else REMIND if code else FIRST)
        return [{'role': 'system', 'content': f'{system}\n{tongue}'}, *said,
                {'role': 'user', 'content': f'{text}{end}'}]

    def drop(self, ident, trash):
        d = self.find(ident)
        if d:
            trash(d)
            if d == self.dir:
                self.new()
