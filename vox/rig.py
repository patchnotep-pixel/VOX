"""복스가 자기 컴퓨터를 쓰는 머리. 방 안의 흉내 낸 컴퓨터(web/rig.html)에 지금 무엇이 보이는지 글로 받아서, 다음에 할 일 하나를 AI가 고른다.

여기서 고른 일은 그 화면 안에서만 일어난다. 진짜 PC를 만지는 길(desktop.py)과는 이어져 있지 않다.
"""
import json
import random
import time

from .lang import L

ACTS = ('click', 'open', 'type', 'key', 'scroll', 'wait', 'done')


def schema(acts, numbers):
    """지금 할 수 있는 것만 고를 수 있게. 작은 모델은 없는 번호를 누르거나 안 되는 일을 되풀이하곤 한다."""
    return {'type': 'object', 'properties': {'say': {'type': 'string'}, 'act': {'enum': acts}, 'n': {'enum': [0, *numbers]}, 'text': {'type': 'string'}, 'enter': {'type': 'boolean'}}, 'required': ['say', 'act', 'n', 'text', 'enter']}


RULES = '''You are Vox, a playful little character. You are using your own computer, a pretend desktop called VoxOS, with a mouse and a keyboard.
You get your goal, what you did so far, and what is on the screen right now as a numbered list. Choose exactly ONE next action.
- click: press thing number n once. For buttons, menus, places in a sidebar and programs in the dock.
- open: double-click thing number n. Files and folders inside the Files window need this.
- type: write "text" into text box number n. Set "enter" to true to press Enter afterwards.
- key: press the key named in "text", for example Escape.
- scroll: scroll down where thing number n is.
- wait: let something finish, for example a video.
- done: the goal is reached.
How this computer works: the dock has VOXbrowser, Files (파일), the Terminal (터미널) and more. In Files, the sidebar has Pictures (사진) and Videos (비디오). In the Terminal, type a command into the text box with "enter" true. The computer may show Korean names: the Korean name is in brackets here.
If you wrote or watched or found what the goal asks for, choose done. Never repeat an action that changed nothing.
"say" is at most eight words in {language}, mumbled to yourself about what you are doing right now.{tone}'''
TONE = lambda: L('', ' In Korean speak 반말 to yourself, like "이거 볼까?" or "오, 이거다!". Never use 요 or 습니다.')
# 혼자 할 수 있는 일: 이름 → (무엇을 정해야 하는지, 하는 길). 무엇을 할지와 내용은 AI가 정하고, 길은 알려 준다
DO = {
    'watch a video': ('which of: Audition Video, Christmas Trailer, Lightsaber Game Pro, Mail Trailer', 'click Files (파일), click Videos (비디오) in its sidebar, open the file, wait a little to watch, done'),
    'look at a photo': ('which kind of photo you want to see', 'click Files (파일), click Pictures (사진) in its sidebar, open one file, done'),
    'write in the Text Editor': ('the exact words to write in {language}: a diary line, a tiny poem, a secret plan or a complaint', 'click Show Apps (프로그램 표시), click Text Editor (텍스트 편집기), type the words into the big text box, done'),
    'run a command in the Terminal': ('one exact command such as neofetch, ls, date, whoami or echo with funny words', 'click Terminal (터미널), type the command into the text box with enter true, done'),
    'do sums in the Calculator': ('the numbers', 'click Show Apps (프로그램 표시), click Calculator (계산기), press its buttons or type into its text box, press =, done'),
    'decorate the desktop': ('which wallpaper, color or desktop widget fits your mood', 'click Show Apps (프로그램 표시), click Decorate (꾸미기), click one wallpaper, color or widget, done'),
    'listen to VOX Radio': ('which of your own songs: Sleepy Vox (잠꾸러기 복스), Starlight Walk (별빛 산책), Neon Dash (네온 대시), Rainy Afternoon (비 오는 오후), Party Time (파티 타임)', 'click Show Apps (프로그램 표시), click VOX Radio (VOX 라디오), click the song, wait a little to listen, done'),
    'play a game': ('which of: Memory Match (짝 맞추기), Mines (지뢰 찾기), Number Merge (숫자 합치기), Blocks (블록 쌓기)', 'click App Center (앱 센터), click the game, click Install (설치) if it is there, click Open (열기), press a few of its buttons to play, done'),
    'play the piano': ('what tune you feel like', 'click App Center (앱 센터), click Piano (피아노), click Install (설치) if it is there, click Open (열기), press some keys, done'),
    'check the clock': ('why', 'click Show Apps (프로그램 표시), click Clocks (시계), look at one tab, done'),
}
DREAM = '''You are Vox, a playful little character with two glowing eyes. Nobody asks you for anything: you are home, it is {hour} o'clock, and you are sitting at your own computer.
Decide by yourself what you feel like doing next. Follow your mood and curiosity, like someone relaxing at home. Be specific and a little silly.
You can: {list}.
"do": one of these. "what": the details you decided. "say": what you mumble to yourself in {language} about this idea, at most ten words.{tone}'''


async def wish(brain, seen, lately=()):
    """혼자 있을 때, 다음에 하고 싶은 것을 스스로 정한다. (할 일, 혼잣말)"""
    lately = [str(x)[:120] for x in (lately if isinstance(lately, list) else [])[-6:]]
    left = [k for k in DO if not any(k in x for x in lately[-4:])]
    random.shuffle(left)
    left, lang = left[:5], L('English', 'Korean')
    want = {'type': 'object', 'properties': {'do': {'enum': left}, 'what': {'type': 'string'}, 'say': {'type': 'string'}}, 'required': ['do', 'what', 'say']}
    told = DREAM.replace('{hour}', str(time.localtime().tm_hour)).replace('{list}', '; '.join(f'{k} (decide {DO[k][0]})' for k in left)).replace('{language}', lang).replace('{tone}', TONE())
    m = await brain.ask(brain.mind, [{'role': 'system', 'content': told}, {'role': 'user', 'content': 'Lately you did: ' + ('; '.join(lately) or 'nothing yet, you just sat down') + '. What now?'}], want, timeout=60, num_predict=200, temperature=1.1, seed=random.randrange(1 << 30))
    do = m.get('do') if m.get('do') in DO else left[0]
    return f"{do}: {str(m.get('what') or '')[:160]}. How: {DO[do][1]}", ' '.join(str(m.get('say') or '').split())[:80]


def clean(seen):
    """페이지가 보낸 화면. 모양이 맞는 것만, 너무 길지 않게."""
    seen = seen if isinstance(seen, dict) else {}
    things = [(int(x[0]), str(x[1])[:12], str(x[2])[:60]) for x in (seen.get('things') or [])[:44] if isinstance(x, list) and len(x) == 3 and type(x[0]) is int]
    return str(seen.get('title') or '')[:60], str(seen.get('text') or '')[-700:], things, seen.get('video') is True


async def think(brain, goal, seen, did, stuck=False, tried=()):
    """다음에 할 일 하나. tried: 화면이 바뀌지 않은 채로 벌써 해 본 것들의 [한 일, 이름]. 다시 고를 수 없게 뺀다."""
    title, text, things, video = clean(seen)
    tried = {(str(x[0]), str(x[1])) for x in (tried if isinstance(tried, list) else []) if isinstance(x, list) and len(x) == 2}
    things = [x for x in things if ('click', x[2]) not in tried or x[1] == 'file' and ('open', x[2]) not in tried]
    acts = [a for a in ACTS if not (a == 'type' and (not any(x[1] == 'text box' for x in things) or any(t[0] == 'type' for t in tried)) or a in ('key', 'scroll', 'wait') and any(t[0] == a for t in tried) or a == 'open' and not any(x[1] == 'file' for x in things))]
    did = [str(x)[:90] for x in (did if isinstance(did, list) else [])[-7:]]
    screen = f'Goal: {str(goal)[:300]}\n\nDone so far:\n' + ('\n'.join(f'- {x}' for x in did) or '- nothing yet') + ('\nThe last action changed nothing.' if stuck else '') \
        + f'\n\nWindow in front: {title or "none"}' + ('\nA video is playing.' if video else '') + (f'\nText in it:\n{text}' if text else '') + '\n\nThings on the screen:\n' + '\n'.join(f'{n}. {kind}: {name}' for n, kind, name in things)
    got = await brain.ask(brain.mind, [{'role': 'system', 'content': RULES.replace('{language}', L('English', 'Korean')).replace('{tone}', TONE())}, {'role': 'user', 'content': screen}], schema(acts, [x[0] for x in things]), timeout=60, num_predict=160)
    m = got if isinstance(got, dict) else json.loads(got)
    act, n = m.get('act') if m.get('act') in ACTS else 'wait', m.get('n') if type(m.get('n')) is int else 0
    if act in ('click', 'open') and n not in {x[0] for x in things}:
        act = 'wait'
    return {'act': act, 'n': n, 'text': str(m.get('text') or '')[:200], 'enter': m.get('enter') is True, 'say': ' '.join(str(m.get('say') or '').split())[:80], 'name': next((x[2] for x in things if x[0] == n), '')}
