"""알람과 루틴에 관한 말을 알아듣고, 때가 되면 PC와 폰에서 함께 울린다. 정해진 말투로 알아들으니 AI가 쉬고 있어도 된다."""
import asyncio
import hashlib
import os
import re
import time

from . import when
from .alarm import RATE, Alarms, Bell
from .desktop import ToolError
from .lang import HANGUL, L, words
from .link import tell

HOW = re.compile(r'어떻게|방법|뭐야\s*\??$|왜|기능|\bhow (?:do|can|to|does)\b|\bwhy\b|\bwhat is\b', re.I)
BUILD = re.compile(r'앱|어플|프로그램|사이트|페이지|게임|위젯|코드|\b(?:app|website|web ?page|game|widget|code|program)\b', re.I)
WAKE = re.compile(r'깨워|깨우|모닝\s*콜|기상\s*(?:알람|시켜)|알람|얼람|자명종|\bwake me\b|\bwake-?up\b|\balarm\b|\bget me up\b', re.I)
TIMER = re.compile(r'타이머|카운트\s*다운|(?:시간\s*)?(?:재|세)\s*(?:줘|줄래|봐|주라)|\btimer\b|\bcount\s?down\b', re.I)
SET = re.compile(r'맞춰|맞추|설정|해\s*(?:줘|줄래|주라|놔|둬|주세요)|켜|만들|추가|걸어|잡아|부탁|깨워|깨우|울려|재\s*(?:줘|줄래|봐|주라)|\b(?:set|make|add|create|start|wake|need|give|put|get)\b', re.I)
THINGS = r'알람|알림|타이머|루틴|리마인더|\balarms?\b|\btimers?\b|\breminders?\b|\broutines?\b'
ABOUT = re.compile(THINGS, re.I)
DROP = re.compile(r'(?:꺼|끄|지워|지우|취소|삭제|없애|멈춰|그만|빼)\S*(?:\s*(?:줘|줄래|주라|버려|봐|주세요))?[.!~]*$|\b(?:cancel|delete|remove|turn off|stop|clear|switch off|get rid of)\b', re.I)
LIST = re.compile(r'뭐\s*(?:있|가|야)|무슨|몇\s*(?:개|시)|있어|있니|있나|있지|목록|보여|알려|확인|언제|남았|얼마나|\b(?:what|any|list|show|how (?:long|much|many)|do i have|when|check|left)\b', re.I)
MOVE = re.compile(r'바꿔|바꾸|변경|옮겨|늦춰|늦추|늦게|당겨|미뤄|미루|뒤로|일찍|\b(?:change|move|make|push|switch|delay|postpone) ', re.I)
BY = re.compile(r'(?P<late>늦춰|늦추|늦게|미뤄|미루|뒤로|늘려|늘리|추가|연장|더\s|\b(?:later|back|delay|postpone|extend|add|more)\b)|(?P<soon>당겨|일찍|빨리|줄여|줄이|\b(?:earlier|sooner|shorten|less|forward)\b)', re.I)
ALL = re.compile(r'전부|모두|다\s|싹|\ball\b|\bevery(?:thing)?\b', re.I)
INFO = r'날씨|뉴스|기온|온도|미세\s*먼지|주가|주식|환율|비트코인|코인|시세|교통|운세|점수|경기\s*결과|순위|메일|편지|weather|news|temperature|stocks?|price|exchange rate|score|forecast|traffic|mail|letters?'
TELL = r'(?:알려|말해|말\s해|얘기해|이야기해|불러|상기시켜|상기|리마인드|일러|귀띔|챙겨)'
PLEASE = r'(?:줘|줄래|주라|주세요|줄\s*수|달라|다오|줘요|주기|주고|주면)'
REMIND = re.compile(rf'^(?P<what>.*?)(?P<how>(?:으|이)?라고|다고|자고|는\s?거|은\s?거|운\s?거|을\s?거|\s거|기)?(?:를|을)?\s*(?:(?:꼭|좀|다시|한\s?번|나한테|나에게|잊지\s?않게|안\s?잊게|까먹지\s?않게|안\s?까먹게)\s*)*(?:{TELL}\s*{PLEASE}|{TELL}$|(?<=라고)\s*(?:좀\s*)?해\s*{PLEASE}|(?<=자고)\s*해\s*{PLEASE}|(?<=라고\s)해\s*{PLEASE})', re.S)
PEP = re.compile(rf'^(?P<what>.*?)\s*(?:나한테\s*|나에게\s*|좀\s*)*(?:물어\s?봐|확인해|체크해|혼내|잔소리\s*(?:좀\s*)?해|칭찬\s*(?:좀\s*)?해|응원\s*(?:좀\s*)?해|격려\s*(?:좀\s*)?해|재촉\s*(?:좀\s*)?해|다그쳐)\s*{PLEASE}[.!~]*$', re.S)      # "숙제했는지 물어봐 줘"처럼 그때 말을 걸어 달라는 말
REMIND_EN = re.compile(r"^(?P<before>.*?)\b(?:remind me|tell me|don'?t let me forget|let me know|nudge me|give me a reminder|set a reminder|alert me|notify me|ping me)\b\s*(?:(?P<how>to|that|about|of|for|when|it'?s time to)\b)?\s*(?P<what>.*)$", re.I | re.S)
TO = re.compile(r'(?<!나)(?<!저)(?:한테|에게|께)\s')
PASTED = re.compile(r'아까|어제|지난|방금|전에|그저께|\b(?:yesterday|last|earlier|ago)\b', re.I)
MODIFIED = re.compile(r'^\S*(?:하는|있는|시작하는|나오는|열리는|끝나는|방송하는|가는|오는|되는|던|은|한|된|온|본|산|쓴|찍은|만든|받은|저장한|예약한)\s+\S')
ORDER = re.compile(r'(?:켜|꺼|끄|틀|열|닫|줄여|줄이|키워|키우|높여|높이|낮춰|낮추|올려|올리|내려|내리|찾|검색|재생|멈춰|멈추|보여|읽어|실행|들어가|잠가|잠그|재시작|다시\s*시작|재부팅|종료|눌러|시작|정리|옮겨|적어|써|만들|알려|말해|닦|비워|해)\S*(?:\s*(?:줘|줄래|주라|주세요|놔|둬|봐|줘요))?[.!~]*$')
PEP_EN = re.compile(r'^(?:please\s+|can you\s+|could you\s+)?(?P<what>(?:ask me|yell at me|scold me|cheer me on|check on me|nag me|check (?:if|whether) i)\b.*)$', re.I | re.S)
ORDER_EN = re.compile(r'^(?:please\s+|can you\s+|could you\s+)?(?:open|play|turn|start|stop|pause|close|show|search|find|launch|run|go to|read|tell|shut|restart|lock|put|set|mute|unmute|check|clean|write|make|resume|say|give)\b', re.I)
POWER = re.compile(r'(?:컴퓨터|피시|피씨|pc|노트북|우분투|윈도우)\S*\s*(?:좀\s*)?(?:꺼|끄|종료|재시작|다시\s*시작|재부팅|잠|절전)|\b(?:shut\s?down|turn off|restart|reboot|power off|lock|sleep)\b.{0,14}\b(?:computer|pc|laptop|machine)\b', re.I)
CHAIN = re.compile(r'^(?P<first>.*(?:켜|끄|틀|열|닫|줄이|키우|높이|낮추|올리|내리|찾|하|재생하|멈추|보여주|적|만들|들어가)고(?:\s*나서)?|.*그리고)\s*$')
WHEN_SAID = re.compile(r'^(?:앞으로\s*|이제부터\s*|이제\s*)?(?:내가\s*)?["“‘\']?(?P<phrase>[^"”’\'\n]{1,30}?)["”’\']?\s*(?:이?라고|하고|이?라\s*그러면|이?라\s*말)\s*(?:말)?\s*(?:하면|했을\s*때|할\s*때|하거든)\s*,?\s*(?P<steps>.{2,})$', re.S)
WHEN_SAID_EN = re.compile(r'^(?:from now on,?\s+)?(?:when(?:ever)?|if)\s+i\s+say\s+["“]?(?P<phrase>[^"”,\n]{1,40}?)["”]?\s*(?:,|:|then\b)\s*(?:then\s+)?(?P<steps>.{3,})$', re.I | re.S)
ROUTINE = re.compile(r'^(?:["“‘\']?(?P<phrase>[^"”’\'\n]{1,24}?)["”’\']?\s*(?:이?라는\s*)?)?루틴(?:을|를|으로|에)?\s*(?:좀\s*|하나\s*|새로\s*)*(?:만들|추가|저장|등록|짜|정해)\S*(?:\s*(?:줘|줄래|주라|놔|둬|주세요))?\s*[.,:!]*\s*(?P<steps>.*)$|^(?:please\s+)?(?:make|create|add|set up|new)\s+(?:a\s+|an\s+|me\s+a\s+)?(?:new\s+)?(?:["“]?(?P<en>[^"”,:\n]{2,30}?)["”]?\s+)?routine(?:\s+(?:called|named)\s+["“]?(?P<en2>[^"”,:\n]{2,30}?)["”]?)?\s*(?:$|[:,.]|that|to\b)\s*(?P<ensteps>.*)$', re.I | re.S)
OFF = re.compile(r'^\W*(?:알았|알겠|응|어+|네|넵|꺼|끄|그만|멈춰|스톱|스탑|됐어|일어났|일어날게|일어나|깼|확인|오케이|고마워|땡큐|조용|시끄|알람|타이머|잘\s*잤|ok\b|okay|stop|off\b|got it|thanks|thank you|i\'?m (?:up|awake)|dismiss|turn (?:it|the|that)|shut up|enough|alarm)', re.I)
LATER = re.compile(r'분만|조금만|좀만|쫌만|나중에|이따|다시\s*(?:알려|깨워|울려)|더\s*(?:잘|자고)|졸려|\bsnooze\b|\blater\b|more min|few minutes|five more|\d+ more', re.I)
LINK = re.compile(r'(?:니까|어서|아서|여서|해서|돼서|거든|는데|은데|인데|거라서|라서)(?:\s|$)')
STEM = tuple('하가오자사쓰끄키보나시기우내빼주타르리치지배서떠뜨대비추꾸차두띄펴매새깨개떼캐패해켜') + ('마시', '챙기')
ENDS = [('틀어', '틀기'), ('켜', '켜기'), ('꺼', '끄기'), ('열어', '열기'), ('닫아', '닫기'), ('줄여', '줄이기'), ('키워', '키우기'), ('높여', '높이기'), ('낮춰', '낮추기'), ('올려', '올리기'), ('내려', '내리기'), ('알려', '알려 주기'), ('보여', '보여 주기'), ('찾아', '찾기'), ('읽어', '읽기'), ('멈춰', '멈추기'), ('말해', '말해 주기'), ('적어', '적기'), ('써', '쓰기'), ('만들어', '만들기'), ('들어가', '들어가기'), ('눌러', '누르기'), ('잠가', '잠그기'), ('해', '하기')]


KITCHEN = re.compile(r'^(?P<name>(?:컵|봉지)?라면|짜파게티|(?:계란|달걀)(?:\s?삶기)?|파스타|국수|만두|피자|녹차|홍차|커피|양치(?:질)?|낮잠|스트레칭|명상|플랭크|찜질|마스크\s?팩|쉬는\s?시간|뽀모도로)\s*(?P<long>\S*\s?\S*(?:분|초|시간)(?:\s?반)?)(?:\s?만)?[!.]?$')      # "라면 3분"


def named(order):
    """시키는 말을 할 일 이름으로. "뉴스 틀어 줘" → "뉴스 틀기"."""
    s = re.sub(r'[.!~\s]+$', '', order)
    if not HANGUL.search(s):
        return re.sub(r'^(?:please|can you|could you)\s+', '', s, flags=re.I)[:60]
    s = re.sub(r'\s*(?:좀\s*)?(?:줘요?|줄래|주라|주세요|놔|둬|봐)$', '', re.sub(r'\s*좀(?=\s)', '', s)).strip()
    for a, b in ENDS:
        if s.endswith(a):
            return (s[:-len(a)] + b)[-60:]
    return s[:60]


def jong(c):
    """받침. 0이면 없고 8이면 ㄹ."""
    return (ord(c) - 0xAC00) % 28 if '가' <= c <= '힣' else 0


def reminder(what, how):
    """부탁한 말에서 (이름, 그때 할 말, 깔끔하게 알아들었는지). "약 먹으라고" → ("약 먹기", "약 먹을 시간이야!")."""
    what, how = re.sub(r'^(?:나한테|나에게|나|좀|꼭)\s+', '', what.strip(' ,."“”‘’\'')), (how or '').replace(' ', '')
    what = re.sub(r'\s*(?:잊지\s?않게|까먹지\s?않게|안\s?까먹게|안\s?잊게|꼭|좀|다시|한\s?번)\s*$', '', what)
    if not what:
        return '', '', True
    if LINK.search(what):
        return re.split(r'\s*\S*' + LINK.pattern, what)[-1].strip()[:60], '', False
    last = what[-1]
    if how in ('라고', '으라고', '이라고'):
        if how == '으라고' or how == '라고' and (last in STEM or jong(last) == 8 and last not in '일말길늘'):
            stem = what + '을' if how == '으라고' else what if jong(last) else what[:-1] + chr(ord(last) + 8) if '가' <= last <= '힣' else what
            return f'{what}기', f'{stem} 시간이야!', True
        return what, f'{what}{"이야" if jong(last) else "야"}!', True
    if how == '자고':
        return f'{what}기', f'{what}자!', True
    if how == '다고':
        m = re.match(r'(.*?)\s*(있|가야\s?한|가야\s?된|간|해야\s?한|해야\s?된|한|시작한|온|된)$', what)
        if m and m[1]:
            return m[1], m[1] + (' 있어!' if m[2] == '있' else ' 갈 시간이야!' if '가' in m[2] or m[2] == '간' else ' 시작해!' if m[2] == '시작한' else ' 할 시간이야!' if '한' in m[2] or '해야' in m[2] else ' 시간이야!'), True
        return f'{what}다', f'{what}다고 알려 달랬지? 지금이야!', True
    if how.endswith('거') or how == '기':
        body = what + (how[:-1] if how != '기' else '기')
        return body.strip()[:60], f'{body}{" 거" if how != "기" else ""} 잊지 마!', True
    what = re.sub(r'(?<=[가-힣])(?:을|를|은|는|이|가)$', '', what) if len(what) > 2 else what
    return what, f'{what} 시간이야!', len(what) < 16


def reminder_en(how, what):
    what, how = re.sub(r'\s+', ' ', what).strip(' ,.!"“”'), (how or '').lower()
    if not what:
        return '', '', True
    yours = re.sub(r"\bi'm\b", "you're", re.sub(r'\bmyself\b', 'yourself', re.sub(r'\bme\b', 'you', re.sub(r'\bmy\b', 'your', re.sub(r'\bi\b', 'you', what, flags=re.I), flags=re.I), flags=re.I), flags=re.I), flags=re.I)
    name = what[:1].upper() + what[1:60]
    if how in ('to', "it's time to", 'its time to'):
        return name, f'Time to {yours}!', True
    if how == 'that':
        return name, yours[:1].upper() + yours[1:] + '!', True
    return name, f'Don\'t forget {yours}!', len(what) < 40


def understand(text, now=None):
    """때나 루틴에 관한 말이면 무엇을 할지, 아니면 None. do: add 적기, ask 되묻기, list 보기, drop 지우기, move 바꾸기, on 켜기, routine 루틴 만들기, no 못 함."""
    text = re.sub(r'\s+', ' ', text).strip()
    if not text or len(text) > 400:
        return None
    ko, now = bool(HANGUL.search(text)), time.time() if now is None else now
    if len(text) > 7 and not HOW.search(text) and not text.endswith('?') and ((m := WHEN_SAID.match(text)) and not re.search(r'뭐|누가|엄마|아빠', m['phrase']) and not TO.search(m['phrase'] + ' ') and re.search(r'(?:줘|줄래|주라|해|기|자|라|놔|둬|주세요)[.!~]*$', text) or (m := WHEN_SAID_EN.match(text))):
        return {'do': 'routine', 'phrase': m['phrase'].strip(), 'steps': m['steps'].strip()}
    if (m := ROUTINE.match(text)) and not BUILD.search(text):
        phrase = (m['phrase'] or m['en'] or m['en2'] or '').strip()
        return {'do': 'routine', 'phrase': '' if phrase.lower() in ('새', '새로운', '나만의', 'new', 'my') else phrase, 'steps': (m['steps'] or m['ensteps'] or '').strip()}
    if (m := KITCHEN.match(text)) and (w := when.find(m['long'], now, False, True)) and w.after:
        return {'do': 'add', 'item': {'kind': 'timer', 'at': w.at, 'long': w.after, 'name': m['name']}}
    about, wake, timer = ABOUT.search(text), WAKE.search(text), TIMER.search(text)
    if (wake or timer or about) and (BUILD.search(text) or HOW.search(text) or re.search(r'소리|벨|\bsound\b', text)):
        return None
    w = when.find(text, now, bool(wake), bool(timer) and not re.search(r'시에', text))
    rest = w.rest(text) if w else text
    if about and (MOVE.search(text) or timer and BY.search(rest)) and (got := moving(text, now)):
        return got
    if about and DROP.search(rest) and not re.search(r'(?:끄|꺼)\S*라고', rest):
        return {'do': 'drop', 'when': w, 'kind': kind_of(text), 'all': bool(ALL.search(rest)), 'name': label(rest)}
    if about and not (w and (w.at or w.after or w.every)) and LIST.search(rest) and not (SET.search(rest) and re.search(r'맞춰|맞추|설정|추가|\bset\b|\badd\b', rest, re.I)):
        return {'do': 'list', 'kind': kind_of(text), 'show': bool(re.search(r'보여|목록|열어|\bshow\b|\blist\b|\bopen\b', text, re.I))}
    if about and w and w.day and not w.at and LIST.search(rest):
        return {'do': 'list', 'kind': kind_of(text), 'show': False}
    if timer and not wake:
        if w and (w.after or w.at) and not w.past:
            return {'do': 'add', 'item': {'kind': 'timer', 'at': w.at, 'long': w.after or round(w.at - now), 'name': label(rest)}}
        if '타이머' in text or 'timer' in text.lower():
            return {'do': 'ask', 'what': 'timer', 'item': {'kind': 'timer', 'name': label(rest)}} if SET.search(text) or len(text) < 8 else None
        return None
    if wake and re.search(r'어제|그제|그저께|\byesterday\b', text, re.I) and SET.search(text):
        return {'do': 'past', 'when': w}
    if wake and (SET.search(text) or w or len(text) < 8) and not PASTED.search(text):
        item = {'kind': 'alarm', 'name': label(rest), 'steps': tail(rest)}
        if w and w.cannot:
            return {'do': 'no'}
        if w and w.past:
            return {'do': 'past', 'when': w}
        if w and w.every:
            return {'do': 'add', 'item': {**item, 'kind': 'note', 'every': w.every, 'at': w.at}}
        if w and w.at:
            return {'do': 'add', 'item': {**item, 'at': w.at, 'time': w.time, 'days': w.days, 'long': w.after}, 'said': w.said, 'on': '켜' in rest and not w.after}
        return {'do': 'ask', 'what': 'alarm', 'item': item, 'when': w} if SET.search(text) else None
    # ---- 알려 달라는 말, 그때 해 달라는 말
    if not w or not (w.at or w.cannot or w.day and not w.at) or PASTED.search(text) or len(text) > 200:
        return None
    before, first = text[:w.start], ''
    if ko and (m := CHAIN.match(before)) and not re.search(r'라고|다고', before):
        first = re.sub(r'\s*그리고\s*$', '', m['first']).strip()        # "노래 틀고 10분 뒤에 알려 줘": 앞의 일은 지금, 뒤의 일은 그때
        rest = w.rest(text)[len(' '.join(m['first'].split())):].strip(' ,') if text.startswith(m['first']) else rest
    elif not ko and (m := re.match(r'^(.*?\S)\s*(?:,|\band\b(?: then)?|\bthen\b)\s*$', before, re.I)) and ORDER_EN.match(m[1]):
        first, rest = m[1], w.rest(text)[len(m[0].rstrip()):].strip(' ,')
    if ko:
        m = REMIND.match(rest)
        if m and TO.search(m['what'] + ' '):
            return None                                      # 다른 사람이나 클로드한테 전해 달라는 말
        if not m and (w.after or w.at) and (p := PEP.match(rest)) and not TO.search(p['what'] + ' '):
            name = re.sub(r'^(?:나한테|나에게|나|내가)\s+|\s*(?:는지|은지|인지|냐고|나|고|면|으면)$', '', p['what'].strip()).strip()
            return {'do': 'add', 'item': {**{'at': w.at, 'time': w.time, 'days': w.days, 'every': w.every, 'long': w.after}, 'kind': 'note', 'name': name[:40], 'line': f'네가 부탁한 거야! “{rest}”'[:90]}, 'first': '', 'clean': False, 'said': w.said, 'asked': text} if not (w.past or w.cannot) else None
        info = m and not m['how'] and re.search(rf'(?:{INFO})\S*\s*(?:좀\s*)?$', m['what'].strip(), re.I)
        if m and not info:
            name, line, clean = reminder(m['what'], m['how'])
        elif info or ORDER.search(rest) or w.after and re.search(rf'{PLEASE}[.!~]*$', rest) and not re.search(r'(?:건데|거야|거니까|니까|는데|거든|려고|텐데)(?:\s|$)', rest):
            after = text[w.end:].lstrip()
            if not (w.after or w.every or re.search(r'에|마다|면|쯤|때|로', text[w.start:w.end + 2])) or MODIFIED.match(after) or not w.at and not w.cannot or w.past:
                return None
            if not w.after and not w.every and not re.search(r'(?:에|마다|쯤|정각|때)(?:는|다)?\s*$', text[:w.end].rstrip()) and not re.match(r'(?:되면|이\s*되면)', after):
                return None                                  # "7시 뉴스 틀어 줘"는 지금 할 일이다
            m = None
        else:
            return None
    else:
        if (p := PEP_EN.match(rest)) and w.at and not (w.past or w.cannot):
            name = re.sub(r'^(?:ask me|yell at me|scold me|cheer me on|check on me|nag me|check)\s*(?:if|whether|about)?\s*(?:i(?:\'m)?\s+)?', '', p['what'], flags=re.I).strip(' .!?')
            return {'do': 'add', 'item': {'at': w.at, 'time': w.time, 'days': w.days, 'every': w.every, 'long': w.after, 'kind': 'note', 'name': name[:40].capitalize(), 'line': f'You asked me to: {rest}'[:90]}, 'first': '', 'clean': False, 'said': w.said, 'asked': text}
        m = REMIND_EN.match(rest)
        info = m and re.match(rf"^(?:the |today's |how the |what the |my )*(?:{INFO})\b", m['what'], re.I)
        if m and not info and (m['how'] or not m['what'] or re.search(r'remind|forget|nudge|alert|notify|ping', rest, re.I)):
            name, line, clean = reminder_en(m['how'], m['what'])
        elif ORDER_EN.match(rest):
            m = None
        else:
            return None
    if w.cannot:
        return {'do': 'no'}
    if w.past:
        return {'do': 'past', 'when': w}
    base = {'at': w.at, 'time': w.time, 'days': w.days, 'every': w.every, 'long': w.after}
    if m:
        if not w.at:
            return {'do': 'ask', 'what': 'note', 'item': {'kind': 'note', 'name': name, 'line': line}, 'when': w}
        return {'do': 'add', 'item': {**base, 'kind': 'note', 'name': name, 'line': line}, 'first': first, 'clean': clean, 'said': w.said, 'asked': text}
    return {'do': 'add', 'item': {**base, 'kind': 'routine', 'name': named(rest), 'steps': [rest]}, 'first': first, 'said': w.said, 'power': bool(POWER.search(rest))}


def moving(text, now):
    """"7시 알람 8시로 바꿔 줘": 앞의 때는 어느 알람인지, 뒤의 때는 어디로 옮길지. "30분 늦춰 줘"는 얼마나 옮길지."""
    m = re.match(r'^(?P<a>.*?(?:알람|얼람|알림|리마인더|타이머)\S*)\s*(?P<b>.+)$', text) if HANGUL.search(text) else re.match(r'^(?P<a>.*?\b(?:alarm|timer|reminder)s?)\s+(?:(?:to|by|back|forward|for|from)\s+)*(?P<b>.+)$', text, re.I)
    a, b = (m['a'], m['b']) if m else (text, '')
    if re.match(r'^\d{1,2}(?::\d\d)?\W*$', b):
        b = 'at ' + b
    if q := re.match(r'^(.+?)(?:에서|\sto)\s+(.+)$', b):
        a, b = f'{a} {q[1]}', q[2]
    source, to = when.find(a, now, True, True), when.find(b, now, True, True) if b else None
    if not to or not (to.at or to.after):
        source, to = None, source
    if not to or not (to.at or to.after) or to.past or to.cannot:
        return None
    got = {'do': 'move', 'when': source, 'to': to, 'kind': kind_of(text), 'name': label(source.rest(a) if source else a)}
    return {**got, 'by': to.after * (1 if by['late'] else -1)} if to.after and (by := BY.search(text)) else got


def kind_of(text):
    return 'timer' if re.search(r'타이머|\btimer', text, re.I) else 'routine' if re.search(r'루틴|\broutine', text, re.I) else 'note' if re.search(r'알림|리마인더|\breminder', text, re.I) else 'alarm' if re.search(r'알람|\balarm', text, re.I) else ''


def label(rest):
    """"회의 알람 맞춰 줘"에서 "회의"."""
    if HANGUL.search(rest):
        m = re.match(r'^(.{1,24}?)\s*(?:알람|타이머|알림|루틴)', rest) or re.match(r'^(.{1,24}?)\s*(?:재|세)\s*(?:줘|줄래|봐|주라)', rest) \
            or re.match(r'^(?:알람|타이머)\s+((?!.*(?:줘|줄래|봐|해|켜|꺼|시작|부탁|맞춰|맞춤|세팅|설정|재|고|요|어|아|지|까|자|돼|라|려|게|만|(?:맞추|켜|끄|재|세|하|만들|걸|돌리|울리|시작하)기|취소|삭제|정지|중지|종료|멈춰|그만|끝|목록|확인|언제|몇|남은|얼마)$)[가-힣]{1,8}(?:\s[가-힣]{1,8})?)$', rest)
        name = re.sub(r'(?:^|\s)(?:내|나|그|저|좀|하나|새|다시|기상|깨우는|맞춰\s?둔|전부|모두|다|아까|방금)(?=\s|$)|(?:이?라는|용)$|[,.!]', '', m[1]).strip() if m else ''
        return '' if LINK.search(name + ' ') or re.search(r'(?:줘|고|에|로)$', name) else name
    m = re.search(r'\b(?:timer|alarm|reminder|routine)s?\s+(?:called|named|for(?: the| my)?|labeled)\s+([a-z][\w\' ]{1,24})$', rest, re.I) or re.search(r'\b(?:my|the|a|an)\s+([a-z][\w\']{2,16})\s+(?:timer|alarm|routine)\b', rest, re.I)
    name = m[1].strip() if m else ''
    return '' if name.lower() in ('new', 'next', 'last', 'current', 'the', 'first', 'all') else name[:1].upper() + name[1:]


def tail(rest):
    """"깨우고 날씨 알려 줘"처럼 알람을 끈 다음에 할 일."""
    m = re.search(r'(?:깨우고|깨운\s*다음에?|깨워\s*주고|일어나면|알람\s*(?:울리고|끄면|맞추고))\s*(?:나서\s*)?,?\s*(\S.+)$', rest) or re.search(r'\b(?:wake me(?: up)?|get me up|alarm)\b\s*(?:,\s*)?(?:and(?: then)?|then)\s+(\S.+)$', rest, re.I)
    return [m[1]] if m and (ORDER.search(m[1]) or ORDER_EN.match(m[1])) else []


def pieces(text):
    """AI가 쉬고 있을 때 여러 일을 말투로 나눈다."""
    cut = re.split(r'\s*,\s*(?:그리고\s*|and\s+)?|\s+그리고\s+|(?<=[가-힣]고)\s+(?:나서\s+)?|\s+(?:and then|then|and)\s+', text)
    return [x for x in ((c[:-1] + '기' if c.endswith('고') and len(c) > 3 else named(c)) if HANGUL.search(c) else c.strip(' .!') for c in map(str.strip, cut)) if len(x) > 1][:12]


class Rings:
    """Talk에 섞어 쓴다."""
    LOUD, WAITS = {'alarm': 300, 'timer': 150, 'note': 200}, 90

    def rings(self, home):
        self.alarms = Alarms(home, self._due, self._soon, self.alarms_show)
        self.bell, self.ringing, self.tolling, self.since = Bell(), None, None, 0
        self.waiting_time, self.newest = None, ('', 0)         # 몇 시인지 되물은 알람, 방금 적은 알람과 그때
        self.voices, self.trusted = home / 'alarms', False

    # -------------------------------------------- 말로 시키기
    async def clockwork(self, text):
        """알아들었으면 True, 앞부분만 지금 할 일이면 그 말, 아니면 False."""
        now = time.monotonic()
        if self.ringing:
            if LATER.search(text) and len(text) < 50:
                w = when.find(text, loose=True)
                await self.ring_end('later', w.after if w and w.after else 300)
                return True
            await self.ring_end('off')                      # 다른 말을 했으면 깨어 있는 것이다. 끄고 그 말을 듣는다
            if OFF.match(text) and len(text) < 30:
                return True
        if x := self.alarms.called(text):
            self.alarms.note(x, 'phrase')
            await self.carry(x['steps'][0], True, x)
            return True
        waiting, self.waiting_time = self.waiting_time, None
        got = understand(text)
        if waiting and now < waiting['until'] and not got and len(text) < 40:
            item, day = waiting['item'], waiting['day']
            w = when.find(f'{day} {text}' if day else text, wake=item['kind'] == 'alarm', loose=True)
            if w and w.at and not w.past:
                await self.keep({**item, 'at': w.at, 'time': w.time if not w.after else None, 'days': w.days, 'long': w.after or (round(w.at - time.time()) if item['kind'] == 'timer' else 0)})
                return True
        if not got:
            return await self._amend(text) if self.newest[0] and now - self.newest[1] < 120 and len(text) < 30 else False
        what = got['do']
        if what == 'no':
            await self.say(L('I can only repeat by day of the week for now, not by month or year.', '아직은 요일로만 되풀이할 수 있어. 매달이나 매년은 못 해.'), 'sad')
        elif what == 'past':
            await self.say(L(f'That\'s already past. Did you mean tomorrow?', f'그건 벌써 지났어. 내일 말하는 거야?'), 'confused')
        elif what == 'ask':
            w = got.get('when')
            self.waiting_time = {'item': got['item'], 'until': now + 60, 'day': text[w.start:w.end] if w and w.day else ''}
            await self.say({'timer': L('How long should I set it for?', '몇 분으로 맞출까?'), 'alarm': L('What time should I wake you?', '몇 시에 깨워 줄까?')}.get(got['what'], L('What time should I tell you?', '몇 시에 알려 줄까?')), 'curious')
        elif what == 'routine':
            await self.learn_routine(got['phrase'], got['steps'])
        elif what == 'list':
            await self.recite(got['kind'], got['show'])
        elif what in ('drop', 'move'):
            await self.alter(got)
        elif what == 'add':
            item = got['item']
            if got.get('on') and (old := next((x for x in self.alarms.list if x['kind'] == 'alarm' and not x['on'] and x['time'] and tuple(x['time']) == item['time']), None)):
                self.alarms.switch(old, True)                # 꺼 둔 알람을 다시 켜 달라는 말
                await self.alarms_show()
                await self.say(L(f'Turned it back on. {self.promise(old)}', f'다시 켰어. {self.promise(old)}'), 'happy')
                return True
            if got.get('power') and not await self.confirm(L(f'I\'ll do this {when.spell(item["at"])}: {item["name"]}. Then I\'ll wait only 30 seconds before I do it. Okay?', f'{when.spell(item["at"])}에 “{item["name"]}” 할게. 그때는 30초만 기다렸다가 그냥 해도 돼?')):
                await self.say(L('Okay, I won\'t.', '알았어, 안 할게.'), 'idle')
                return True
            x = await self.keep({**item, 'sure': bool(got.get('power'))}, quiet=bool(got.get('first')))
            if x and got.get('clean') is False:
                asyncio.create_task(self._polish(x['id'], got['asked']))
            if got.get('first'):
                return got['first']
        return True

    async def keep(self, item, quiet=False):
        x = self.alarms.put({**item, 'id': item.get('id') or None})
        if not x:
            await self.say(L('I can\'t keep any more. Delete a few first.', '더는 못 적어. 몇 개 지우고 다시 말해 줘.'), 'sad')
            return None
        self.newest = x['id'], time.monotonic()
        await self.alarms_show()
        await self.say(self.promise(x), 'happy')
        return x

    def promise(self, x):
        """언제 무엇을 할지. 잘못 알아들었으면 바로 알 수 있게 때를 꼭 말한다."""
        left, name = x['at'] - time.time(), x['name']
        if x['kind'] == 'timer':
            return L(f'{when.length(x["long"])}, starting now!', f'{when.length(x["long"])} 잴게. 시작!')
        if x['every']:
            each = when.length(x['every'])
            return L(f'I\'ll remind you every {each}.', f'{each}마다 알려 줄게.')
        if x['long'] and x['kind'] != 'routine':
            return L(f'Okay, in {when.length(x["long"])}!', f'응, {when.length(x["long"])} 뒤에 {"깨울게" if x["kind"] == "alarm" else "알려 줄게"}!')
        at = L(f'{when.repeat(x["days"])} at {when.clock(*x["time"])}', f'{when.repeat(x["days"])} {when.clock(*x["time"])}') if x['days'] else when.spell(x['at'])
        soon = L(f' That\'s in {when.length(left)}.', f' {when.length(left)} 남았어.') if not x['days'] and 3600 <= left < 86400 else ''
        if x['kind'] == 'routine':
            return L(f'Okay, {at}: {name}.', f'응, {at}에 “{name}” 할게.')
        if x['kind'] == 'alarm':
            return L(f'I\'ll wake you {at}.{soon}', f'응, {at}에 깨울게.{soon}') if not name else L(f'{name} alarm set {at}.{soon}', f'응, {at}에 {name} 알람 울릴게.{soon}')
        return L(f'Okay, I\'ll remind you {at}.', f'응, {at}에 알려 줄게.')

    async def quick(self, text):
        """여러 일을 시켰을 때 그 가운데 알람이나 타이머가 있으면 AI 없이 바로 한다. 했으면 한 일을, 아니면 빈칸."""
        got = understand(text)
        if not got or got['do'] != 'add' or got.get('power') or got.get('first'):
            return ''
        x = self.alarms.put({**got['item'], 'id': None})
        if x:
            await self.alarms_show()
        return self.promise(x) if x else ''

    async def _amend(self, text):
        """방금 적은 것을 고치는 말: "아니 8시로", "저녁으로 바꿔 줘", "취소"."""
        x = self.alarms.get(self.newest[0])
        if not x:
            return False
        bare = re.sub(r'^\W*(?:아니+야?|아냐|앗|잠깐만?|어|no+|wait|actually|sorry)[\s,.!]+', '', text, flags=re.I)
        if re.fullmatch(r'(?:그거\s*)?(?:취소|지워|없던\s*(?:걸로|일로))\s*(?:해)?\s*(?:줘|줄래)?[.!]*|(?:cancel|delete|remove)(?: (?:it|that))?[.!]*|never ?mind[.!]*', bare, re.I):
            self.alarms.drop(x['id'])
            self.newest = '', 0
            await self.alarms_show()
            await self.say(L('Okay, cancelled.', '응, 취소했어.'), 'idle')
            return True
        shift = re.match(r'^(?:그거\s*)?(오전|오후|아침|저녁|밤|낮|새벽)(?:으로|로)(?:\s*(?:바꿔|해|변경해)\s*(?:줘|줄래)?)?[.!]*$', bare) or re.match(r'^(?:make it |i meant )?(?:in the )?(am|pm|morning|evening|afternoon|night)[.!]*$', bare, re.I)
        w = None if shift else when.find(bare, wake=x['kind'] == 'alarm', loose=True) if bare != text or re.search(r'(?:으로|로)\s*(?:바꿔|해|변경|고쳐)|\bmake it\b|\bchange\b|\binstead\b', bare, re.I) else None
        if shift and x['time']:
            late, (h, m) = shift[1].lower() in ('오후', '저녁', '밤', '낮', 'pm', 'evening', 'afternoon', 'night'), x['time']
            at = [h % 12 + (12 if late else 0), m]
            await self._moved(x, {'time': at, 'at': 0, 'days': x['days']})
            return True
        if w and w.at and not w.past and not re.sub(r'(?:으로|로|바꿔|해|변경해?|고쳐|줘|줄래|make it|change it to|instead|to)|[\s.,!]', '', w.rest(bare), flags=re.I):
            await self._moved(x, self.moved_to(x, w))
            return True
        return False

    @staticmethod
    def moved_to(x, w):
        """x를 w로 옮기면 바뀌는 것. 오전인지 오후인지 말하지 않았으면 원래 것을 따르고, 날을 말하지 않았으면 그날에 둔다."""
        if w.after or not w.time:
            return {'time': w.time, 'at': w.at, 'days': [], 'long': w.after}
        (h, m), days, base = w.time, w.days or ([] if w.day else x['days']), w.at if w.day else x['at']
        if x['time'] and not w.said:
            h = h % 12 + (12 if x['time'][0] >= 12 else 0)
        at = time.mktime((*time.localtime(base)[:3], h, m, 0, 0, 0, -1)) if base and not days else 0
        return {'time': [h, m], 'at': at if at > time.time() else 0, 'days': days, 'every': 0}

    @staticmethod
    def shifted(x, by):
        """조금 늦추거나 당긴다."""
        if not x['time'] or x['every']:
            return {'at': max(time.time() + 1, x['at'] + by), 'long': max(1, x['long'] + by)}
        n, at = (x['time'][0] * 60 + x['time'][1] + round(by / 60)) % 1440, x['at'] + by
        return {'time': [n // 60, n % 60], 'at': at if x['at'] and not x['days'] and at > time.time() else 0}

    async def _moved(self, x, new):
        fixed = self.alarms.put({**x, **new, 'on': True})
        self.newest = x['id'], time.monotonic()
        await self.alarms_show()
        await self.say(L(f'Changed. {self.promise(fixed)}', f'바꿨어. {self.promise(fixed)[2:].strip() if self.promise(fixed).startswith("응,") else self.promise(fixed)}'), 'happy')

    def matching(self, got):
        """말한 것이 어느 알람인지."""
        kinds = {'alarm': ('alarm', 'note'), 'note': ('note', 'alarm'), 'timer': ('timer',), 'routine': ('routine',)}.get(got['kind'], ())
        some = [x for x in self.alarms.list if x['kind'] in kinds]
        w, name = got.get('when'), re.sub(r'\s', '', got.get('name') or '')
        if name and (hit := [x for x in some if name in re.sub(r'\s', '', x['name'] + x['phrase'])]):
            return hit
        if w and w.time:
            near = [x for x in some if x['time'] and x['time'][1] == w.time[1] and (x['time'][0] == w.time[0] or not w.said and x['time'][0] % 12 == w.time[0] % 12)]
            return [x for x in near if not w.day or w.days == x['days'] or not w.days and x['at'] and abs(x['at'] - w.at) < 60] or near
        if w and w.after:
            return [x for x in some if abs(x['long'] - w.after) < 1]
        return some if got.get('all') else [x for x in some if x['kind'] == got['kind']] or some

    async def alter(self, got):
        some = self.matching(got)
        if not some:
            await self.say(L('I don\'t have one like that.', '그런 건 안 적혀 있어.'), 'confused')
            return
        if got['do'] == 'move':
            live = [x for x in some if x['on']] or some
            if len(live) > 1:
                await self.pick_one(live)
                return
            await self._moved(live[0], self.shifted(live[0], got['by']) if got.get('by') else self.moved_to(live[0], got['to']))
            return
        if len(some) > 1 and not got['all'] and not (got.get('when') and got['when'].time):
            live = [x for x in some if x['on']]
            if len(live) != 1:
                await self.pick_one(some)
                return
            some = live
        if len(some) > 1 and not await self.confirm(L(f'Delete all {len(some)} of them?', f'{len(some)}개 전부 지울까?')):
            await self.say(L('Okay, I\'ll keep them.', '알았어, 그대로 둘게.'), 'idle')
            return
        self.alarms.drop(*(x['id'] for x in some))
        await self.alarms_show()
        await self.say(L('Done, it\'s off.', '응, 껐어.') if len(some) == 1 else L('All gone.', '전부 지웠어.'), 'idle')

    async def pick_one(self, some):
        await self.send(t='alarm-open', tab='routines' if some[0]['kind'] == 'routine' else 'alarms')
        await self.say(L(f'There are {len(some)}: ', f'{len(some)}개가 있어. ') + ', '.join(self.brief(x) for x in some[:4]) + L('. Which one?', '. 어느 거?'), 'curious')

    @staticmethod
    def brief(x):
        """목록을 읽어 줄 때의 한마디."""
        left = x['at'] - time.time()
        if x['kind'] == 'timer' or x['again']:
            return L(f'{x["name"] or "a timer"} with {when.length(left)} left', f'{x["name"] or "타이머"} {when.length(left)} 남음')
        if x['kind'] == 'routine' and not x['at']:
            return x['phrase'] or x['name']
        at = L(f'every {when.length(x["every"])}', f'{when.length(x["every"])}마다') if x['every'] else (L(f'{when.repeat(x["days"])} at {when.clock(*x["time"])}', f'{when.repeat(x["days"])} {when.clock(*x["time"])}') if x['days'] else when.spell(x['at']) if x['at'] else when.clock(*x['time']) if x['time'] else '')
        return f'{at} {x["name"]}'.strip() + ('' if x['on'] else L(' (off)', ' (꺼 둠)'))

    async def recite(self, kind, show):
        some = [x for x in sorted(self.alarms.list, key=lambda x: x['at'] or 1e12) if (x['kind'] == kind or kind == 'alarm' and x['kind'] in ('alarm', 'note') or kind == 'note' and x['kind'] == 'note')]
        live = [x for x in some if x['on']]
        if show or len(live) > 4:
            await self.send(t='alarm-open', tab='routines' if kind == 'routine' else 'alarms')
        if not live:
            await self.say({'timer': L('No timer is running.', '돌고 있는 타이머는 없어.'), 'routine': L('No routines yet. Say something like: when I say “study time”, open Notes and play some music.', '아직 루틴이 없어. “공부 시작이라고 하면 메모장 켜고 노래 틀어 줘”처럼 말해 봐.')}.get(kind, L('No alarms are set.', '맞춰 둔 알람은 없어.')), 'idle')
        elif len(live) == 1:
            x = live[0]
            await self.say(L(f'Just one: {self.brief(x)}.', f'하나 있어. {self.brief(x)}.') if kind != 'timer' else L(f'{when.length(x["at"] - time.time())} left.', f'{when.length(x["at"] - time.time())} 남았어.'), 'happy')
        else:
            await self.say(L(f'You have {len(live)}: ', f'{len(live)}개 있어. ') + ', '.join(self.brief(x) for x in live[:4]) + L(', and more.' if len(live) > 4 else '.', ', 그리고 더 있어.' if len(live) > 4 else '.'), 'happy')

    # -------------------------------------------- 루틴
    async def learn_routine(self, phrase, steps):
        if not phrase or not steps:
            await self.send(t='alarm-open', tab='routines', new=phrase or True)
            await self.say(L('Let\'s make one! Write what you\'ll say and what I should do.', '좋아, 만들자! 뭐라고 부를지랑 할 일을 적어 줘.') if self.ws and not self.near else L('Tell me like this: when I say “study time”, open Notes and play some music.', '이렇게 말해 줘. “공부 시작이라고 하면 메모장 켜고 노래 틀어 줘.”'), 'curious')
            return
        todo = []
        if self.brain.ready:
            try:
                todo = await self.brain.split(steps)
            except (ToolError, KeyError, ValueError):
                pass
        todo = todo or pieces(steps)
        old = next((x for x in self.alarms.list if x['kind'] == 'routine' and re.sub(r'\W', '', x['phrase'].lower()) == re.sub(r'\W', '', phrase.lower())), None)
        x = self.alarms.put({**(old or {}), 'id': old['id'] if old else None, 'kind': 'routine', 'phrase': phrase, 'name': phrase, 'steps': todo or [steps]})
        if not x:
            await self.say(L('I can\'t keep any more. Delete a few first.', '더는 못 적어. 몇 개 지우고 다시 말해 줘.'), 'sad')
            return
        await self.alarms_show()
        await self.say(L(f'Got it! When you say “{phrase}”, I\'ll do this: ', f'외웠어! “{phrase}”{"이라고" if jong(phrase[-1]) else "라고"} 하면 이렇게 할게. ') + ', '.join(x['steps']) + '.', 'happy')

    async def carry(self, text, aloud, x=None):
        """시킨 말이나 루틴을 한다."""
        if x and not self.brain.ready:
            await self.say(L('I\'m still waking up. My AI model is loading, so give me a moment.', '아직 머리가 덜 깼어. AI 모델을 준비하고 있으니까 조금만 기다려 줘.'), 'tired')
            return
        steps = x['steps'] if x else ()
        if len(steps) > 1:
            answer = await self.brain.work(x['name'] or x['phrase'], [self.brain.item(s) for s in steps], [], self, True)
        elif x and (said := await self.quick(text)):
            answer = 'happy', said, ''
        else:
            answer = await self.brain.handle(text, self)
        if answer is False:
            return
        if not answer:                      # 메시지 창에서 PC에 시킬 일이 아니면 길게 대화한다
            await self.chat(text, aloud)
            return
        emotion, line, detail = answer
        await self.say(line, emotion, detail)
        self.follow_up()

    async def start_routine(self, x, timed=False, how=None):
        """때가 되었거나 화면에서 눌러서 시작하는 루틴. 하던 일이 있으면 끝나기를 기다린다."""
        how = how or ('time' if timed else 'button')
        for _ in range(1200):
            if not (self.job or self.speaking or self.asking or self.ringing or self.mode == 'code' and self.building):
                break
            await asyncio.sleep(.5)
        else:
            self.alarms.lost(x, time.time())
            self.alarms.note(x, how, 'missed')
            await self.alarms_show()
            return
        self.alarms.note(x, how)
        self.stir()
        clock = time.localtime()
        self.job = asyncio.create_task(self._run(f'{when.clock(clock.tm_hour, clock.tm_min)} · {x["name"]}' if timed else x['phrase'] or x['name'], True, steps=x))

    async def countdown(self, question):
        """미리 허락받은 일. 30초 안에 그만두라고 하지 않으면 한다."""
        tell('ask', on=True, text=question)                        # 데스크탑 모드가 꺼져 있어도 PC 앞에 있는 사람이 볼 수 있게
        self.bell.ring(b'', True)
        try:
            return await self.confirm(question + L('\nI\'ll do it in 30 seconds unless you say no.', '\n아무 말 없으면 30초 뒤에 할게.'), 30, True)
        finally:
            self.bell.hush()
            tell('ask', on=False)

    async def _polish(self, ident, asked):
        """이름을 깔끔하게 못 뽑은 알림은 AI가 한마디를 다시 쓴다. 못 하면 그대로 둔다."""
        for _ in range(60):
            if not (self.job or self.speaking):
                break
            await asyncio.sleep(.5)
        if not self.brain.ready or self.resting:
            return
        try:
            say = words()
            msgs = [{'role': 'system', 'content': say.NUDGE}]
            for q, a in say.NUDGE_SHOTS:
                msgs += [{'role': 'user', 'content': q}, {'role': 'assistant', 'content': a}]
            out = await self.brain.ask(self.brain.mind, [*msgs, {'role': 'user', 'content': asked}], {'type': 'object', 'required': ['name', 'line'], 'properties': {'name': {'type': 'string'}, 'line': {'type': 'string'}}})
            x = self.alarms.get(ident)
            if x and 0 < len(out['name']) <= 40 and 0 < len(out['line']) <= 90:
                x.update(name=out['name'].strip(), line=out['line'].strip())
                self.alarms.save()
                await self.alarms_show()
        except (ToolError, KeyError, TypeError, ValueError):
            pass

    # -------------------------------------------- 울리기
    def spoken(self, x):
        """그때 할 말."""
        at = time.localtime(x['at'] or time.time())
        clock, name = when.clock(at.tm_hour, at.tm_min), x['name']
        if x['again']:
            return L('Time\'s up! Really get up now!', '이제 진짜 일어나!') if x['kind'] == 'alarm' else x['line'] or L(f'Here I am again! {name}', f'다시 왔어! {name}')
        if x['kind'] == 'timer':
            return L(f'{name}: time\'s up!' if name else f'{when.length(x["long"])} is up!', f'{name} 다 됐어!' if name else f'{when.length(x["long"])} 다 됐어!')
        if x['kind'] == 'alarm':
            return L(f'It\'s {clock}! ', f'{clock}야! ') + (L(f'{name}!', f'{name} 시간이야!') if name else L('Time to wake up!', '일어날 시간이야!') if 4 <= at.tm_hour < 12 else L('Your alarm is ringing!', '알람 울린다!'))
        return x['line'] or (L(f'Don\'t forget: {name}!', f'{name} 잊지 마!') if name else L('You asked me to tell you now!', '알려 달라고 했지? 지금이야!'))

    def _voice(self, x):
        s = self.set
        return self.voices / (hashlib.sha256(f'{s["voice"]}|{s["speed"]}|{s["natural"]}|{s["lang"]}|{self.spoken(x)}'.encode()).hexdigest()[:24] + '.mp3')

    async def _soon(self, x):
        """곧 울린다. 할 말을 미리 소리로 만들어 둔다."""
        if x['kind'] == 'routine':
            if x['at'] - time.time() < 75:
                self.stir()                                 # AI가 쉬고 있으면 제때 할 수 있게 깨워 둔다
            return
        asyncio.create_task(self._record(x))

    async def _record(self, x):
        file = self._voice(x)
        if file.exists() or self.speech.tts_state != 'ready':
            return
        if self.set['natural'] and self.speech.natural_state != 'ready':
            self.speech.wake()
            for _ in range(80):
                if self.speech.natural_state == 'ready' or time.time() > x['at'] - 6:
                    break
                await asyncio.sleep(.5)
        try:
            sound = await asyncio.get_running_loop().run_in_executor(self.speech.say_pool, self.speech.speak, self.spoken(x))
            self.voices.mkdir(mode=0o700, exist_ok=True)
            for old in sorted(self.voices.glob('*.mp3'), key=lambda f: f.stat().st_mtime)[:-30]:
                old.unlink()
            file.write_bytes(sound)
        except Exception as e:                      # noqa: BLE001 — 목소리가 없어도 종은 울린다
            print(L('Speech error:', '음성 합성 오류:'), type(e).__name__)

    async def _due(self, x):
        if x['kind'] == 'routine':
            asyncio.create_task(self.start_routine(x, True))
        else:
            await self.ring(x)

    def ring_view(self):
        x = self.ringing
        return {'on': True, 'id': x['id'], 'kind': x['kind'], 'name': x['name'], 'line': self.spoken(x), 'clock': when.clock(*time.localtime(x['at'] or time.time())[3:5]), 'time': '{}:{:02}'.format(*time.localtime(x['at'] or time.time())[3:5]), 'soft': x['kind'] == 'note', 'from': self.since * 1000, 'now': time.time() * 1000}

    async def ring(self, x):
        if self.ringing:                            # 울리는 중에 또 때가 됐다. 앞의 것은 들은 것으로 친다
            await self.ring_end('next')
        self.ringing, self.asleep, self.since = x, False, time.time()
        if self.state == 'sleeping':
            await self.face('idle')
        await self.send(t='ring', **self.ring_view())
        tell('ring', **self.ring_view())                       # 데스크탑 모드가 꺼져 있어도 앱 창이 복스를 불러낸다
        self.tolling = asyncio.create_task(self._toll(x))
        asyncio.create_task(self._call(x))

    async def _call(self, x):
        """폰에서 VOX를 닫아 두었으면 알림으로 부른다. 누가 끌 때까지 몇 번 더."""
        for rest in (0,) if x['kind'] == 'note' else (0, 20, 30, 45, 60):
            await asyncio.sleep(rest)
            if self.ringing is not x:
                return
            self.ding('alarm', self.spoken(x), f'ring-{x["id"]}', 600)

    async def _toll(self, x):
        """누가 끌 때까지 울린다. 아무도 없으면 알람은 몇 번 더, 나머지는 놓쳤다고 적어 둔다."""
        soft, file = x['kind'] == 'note', self._voice(x)
        voice = await asyncio.to_thread(lambda: file.read_bytes() if file.exists() else b'')
        restore = await asyncio.to_thread(self._loud, soft)
        try:
            if soft:
                for n in range(3):
                    if n:
                        await self.send(t='ring', **self.ring_view())      # 폰에서도 한 번 더
                    self.bell.ring(voice, True)
                    await asyncio.sleep(self.LOUD['note'] / 3)
            else:
                self.bell.ring(voice)
                await asyncio.sleep(self.LOUD[x['kind']])
        finally:
            self.bell.hush()
            if restore:
                await asyncio.shield(asyncio.to_thread(restore))
        if self.ringing is x:
            self.tolling = None
            await self.ring_end('gone')

    def _loud(self, soft):
        """소리가 꺼져 있거나 아주 작으면 울리는 동안만 키운다. 되돌리는 함수를 준다. 살짝 알릴 때는 건드리지 않는다."""
        try:
            level, muted = self.brain.pc.level()
            if soft or not muted and level >= 25:
                return None
            self.brain.pc.volume('set', max(level, 40))

            def back():
                try:
                    if abs(self.brain.pc.level()[0] - max(level, 40)) < 3:      # 그사이 사람이 바꿨으면 그대로 둔다
                        self.brain.pc.volume('set', level)
                        if muted:
                            self.brain.pc.volume('mute')
                except (ToolError, OSError, ValueError):
                    pass
            return back
        except (ToolError, OSError, ValueError, AttributeError, TypeError):
            return None

    async def ring_end(self, how, seconds=300):
        """how: off 껐다, later 조금 뒤에 다시, gone 아무도 끄지 않았다, next 다음 것이 울린다."""
        x, self.ringing = self.ringing, None
        if not x:
            return
        if self.tolling:
            self.tolling.cancel()
            self.tolling = None
        self.bell.hush()
        await self.send(t='ring', on=False, how=how, kind=x['kind'], seconds=seconds, now=time.time() * 1000)
        tell('ring', on=False)
        if how == 'later' or how == 'gone' and x['kind'] == 'alarm' and x['n'] < 3:
            self.alarms.later(x, seconds)
            if how == 'later':
                self._aside(L(f'Just {when.length(seconds)}!', f'딱 {when.length(seconds)}이야!'), 'tired')
        elif how == 'gone':
            self.alarms.lost(x, x['at'] or time.time())
        elif how == 'off':
            if x['kind'] == 'alarm' and 4 <= time.localtime().tm_hour < 12 and not x['steps']:
                self._aside(L('Good morning!', '좋은 아침!'), 'happy')
            if x['steps']:
                asyncio.create_task(self.start_routine({**x, 'name': x['name'] or L('After the alarm', '알람 끄고 할 일')}, True))
        await self.alarms_show()

    def _aside(self, line, emotion):
        if self.ws and not (self.job or self.speaking or self.asking or self.voicing and not self.voicing.done()) and self.mode != 'code':
            self.hushed = self.paper
            self.voicing = asyncio.create_task(self.say(line, emotion, aside=True))

    # -------------------------------------------- 화면에서 누른 것
    RINGS = {'alarms', 'alarm-set', 'alarm-on', 'alarm-drop', 'alarm-seen', 'timer', 'ring-off', 'ring-later', 'routine', 'routines-pause'}
    CUE_GAP = {'start': 0, 'phone': 1800, 'download': 60}      # 같은 루틴이 같은 까닭으로 다시 돌기까지 기다리는 초

    async def cue(self, kind):
        """조건 루틴(7.0.0). 자동화를 멈춰 두었으면 돌리지 않는다."""
        if not getattr(self, 'alarms', None) or self.alarms.paused:
            return
        last = getattr(self, 'cue_last', None) or {}
        self.cue_last = last
        for x in self.alarms.cued(kind):
            if kind == 'start' and (x['id'], kind) in last or time.time() - last.get((x['id'], kind), 0) < self.CUE_GAP[kind]:
                continue
            last[(x['id'], kind)] = time.time()
            asyncio.create_task(self.start_routine(x, how=kind))

    async def cues(self):
        """VOX가 켜질 때와 다운로드 폴더를 지켜본다. 다운로드 폴더는 8초마다 이름만 본다."""
        for _ in range(900):
            if self.brain.ready:
                break
            await asyncio.sleep(1)
        await self.cue('start')
        seen, part = None, re.compile(r'\.(part|crdownload|tmp|download|partial)$|^\.', re.I)
        while True:
            await asyncio.sleep(8)
            try:
                where = self.brain.pc.folder('DOWNLOAD')      # 루틴을 만들기 전에 온 파일로 착각하지 않게 늘 한 장 찍어 둔다
                now = {e.name for e in os.scandir(where) if e.is_file() and not part.search(e.name)}
                if seen is not None and now - seen and self.alarms.cued('download'):
                    await asyncio.sleep(3)              # 다 받을 때까지 조금 기다린다
                    await self.cue('download')
                seen = now
            except Exception as e:                      # noqa: BLE001 — 폴더를 못 봐도 다른 알람은 돈다
                print(f'· cue: {type(e).__name__} {e}', flush=True)
                await asyncio.sleep(30)

    async def alarms_show(self):
        await self.send(t='alarms', **self.alarms.view())

    async def ring_message(self, m):
        t, x = m['t'], self.alarms.get(m.get('id')) if isinstance(m.get('id'), str) else None
        if t == 'ring-off':
            await self.ring_end('off')
            return
        if t == 'ring-later':
            minutes = m.get('minutes')
            await self.ring_end('later', minutes * 60 if type(minutes) is int and 1 <= minutes <= 60 else 300)
            return
        if t == 'alarm-set' and isinstance(m.get('item'), dict):
            new = {k: m['item'].get(k) for k in ('id', 'kind', 'name', 'time', 'days', 'steps', 'phrase', 'on', 'when')}
            old = self.alarms.get(new['id']) if isinstance(new['id'], str) else None
            if new['kind'] != 'timer' and not self.alarms.put({**new, 'every': old['every'] if old and not new['time'] else 0, 'at': old['at'] if old and (old['every'] and not new['time'] or old['time'] == new['time'] and old['days'] == new['days'] and new['on']) else 0, 'long': old['long'] if old else 0,
                                                               'line': old['line'] if old and old['name'] == ' '.join(str(new['name'] or '').split()) else '', 'sure': bool(old and old['sure'] and old['steps'] == new['steps'])}):
                await self.send(t='hint', text=L('I couldn\'t save that.', '저장하지 못했어.'))
        elif t == 'alarm-on' and x:
            self.alarms.switch(x, m.get('on') is True)
        elif t == 'alarm-drop' and x:
            self.alarms.drop(x['id'])
        elif t == 'alarm-seen':
            self.alarms.missed = []
            self.alarms.save()
        elif t == 'timer' and type(m.get('seconds')) in (int, float) and 1 <= m['seconds'] <= 86400:
            self.alarms.put({'id': None, 'kind': 'timer', 'at': time.time() + m['seconds'], 'long': m['seconds'], 'name': m.get('name')})
        elif t == 'routines-pause':
            self.alarms.paused = m.get('on') is True
            self.alarms.save()
            if getattr(self, 'shield', None):
                self.shield.ledger.add('phone', {'what': L('Paused all routines', '루틴 모두 멈춤') if self.alarms.paused else L('Routines run again', '루틴 다시 돌림')}, 'setting')
        elif t == 'routine' and x and x['steps'] and not self.job:
            asyncio.create_task(self.start_routine(x))
            return
        await self.alarms_show()
