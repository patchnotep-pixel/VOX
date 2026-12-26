"""말 속의 때를 읽고("내일 아침 7시 반", "10분 뒤", "평일마다"), 때를 말로 적는다. 시각은 한 번도 틀리면 안 되니까 AI에게 묻지 않는다."""
import datetime as dt
import re
import time
from dataclasses import dataclass, field

from .lang import HANGUL, L

DAY, WEEK = 86400, '월화수목금토일'


@dataclass
class When:
    """읽어 낸 때."""
    at: float = 0                                   # 처음 울릴 때. 0이면 시각을 말하지 않았다
    time: tuple = None                              # (시, 분). 되풀이할 때 쓴다
    days: list = field(default_factory=list)        # 되풀이하는 요일. 0이 월요일
    every: int = 0                                  # 몇 초마다 되풀이하는지
    after: int = 0                                  # 지금부터 몇 초 뒤라고 했는지
    spans: list = field(default_factory=list)       # 글에서 때를 말한 자리
    past: bool = False                              # 벌써 지난 때
    cannot: bool = False                            # 매달, 매년처럼 아직 못 하는 것
    said: bool = False                              # 오전인지 오후인지 말했는지
    day: bool = False                               # 날을 말했는지

    def rest(self, text, joint=' '):
        """때를 말한 부분을 뺀 나머지."""
        out, end = [], 0
        for a, b in sorted(self.spans):
            if a >= end:
                out.append(text[end:a])
            end = max(end, b)
        return re.sub(r'\s+', ' ', joint.join([*out, text[end:]])).strip()

    @property
    def start(self):
        return min((a for a, _ in self.spans), default=0)

    @property
    def end(self):
        return max((b for _, b in self.spans), default=0)


# ---------------------------------------------------------------- 숫자
_DIGIT = {c: i for i, c in enumerate('일이삼사오육칠팔구', 1)}
_NATIVE = {'한': 1, '하나': 1, '두': 2, '둘': 2, '세': 3, '셋': 3, '네': 4, '넷': 4, '다섯': 5, '여섯': 6, '일곱': 7, '여덟': 8, '여덜': 8, '아홉': 9, '열': 10, '스무': 20, '스물': 20, '반': .5}
_SINO = r'(?=[일이삼사오육칠팔구십백])(?:[이삼사오육칠팔구]?백\s?)?(?:[이삼사오육칠팔구]?십\s?)?[일이삼사오육칠팔구]?'
_ONES = r'(?:한|하나|두|둘|세|셋|네|넷|다섯|여섯|일곱|여덟|여덜|아홉)'
_HOURS = rf'(?:\d{{1,3}}|열\s?{_ONES}|스물\s?{_ONES}|열|스무|{_ONES}|{_SINO})'
_MINS = rf'(?:\d{{1,4}}|{_SINO}|{_ONES}|열)'


def number(word):
    word = re.sub(r'\s', '', word)
    if word.isdigit():
        return int(word)
    if word in _NATIVE:
        return _NATIVE[word]
    if word[0] in '열스' and (rest := word.removeprefix('열').removeprefix('스물').removeprefix('스무')) in _NATIVE:
        return (10 if word[0] == '열' else 20) + _NATIVE[rest]
    total, now = 0, 0
    for c in word:
        if c in _DIGIT:
            now = _DIGIT[c]
        elif c in '십백':
            total, now = total + (now or 1) * (10 if c == '십' else 100), 0
    return total + now


# ---------------------------------------------------------------- 한국어
_HALF = r'오전|오후|아침|새벽|점심|대낮|낮|저녁|한밤중|한밤|밤'
_TIMES = re.compile(rf'(?<![가-힣\d:.])(?:({_HALF})\s*(?:에\s+)?)?({_HOURS})\s?시(?!간|대|작|험|청|장|내|골|계|즌|리즈|키|\s간|기)(?:\s*(?:({_MINS})\s?분(?!\s*(?:뒤|후|있다|이따|동안|간|마다))(\s*전)?|(\d{{2}})(?!\d)|(반)(?=에|쯤|까지|으로|이|은|정도|부터|마다|\s|[.,!?~]|$)|정각))?(?:\s*(?:쯤|정도|경|즈음))?(?:\s?(?:에는|에다|에|마다|까지|부터|으로|로|이|가))?(?=[\s.,!?~은는]|$)')
_COLON = re.compile(rf'(?<![\d:.])(?:({_HALF})\s*(?:에\s+)?)?([01]?\d|2[0-4])\s?:\s?([0-5]\d)(?![\d:])(?:\s*(?:쯤|정도|경))?(?:\s?(?:에는|에|마다|까지|부터|으로|로))?')
_NOON = re.compile(r'(?<![가-힣])(정오|자정)(?:\s*(?:쯤|정도))?(?:에|까지|마다)?')
_LONG = re.compile(rf'(?<![가-힣\d.])(?:({_HOURS}|반)\s?시간(?:\s?(반)(?![가-힣])|\s?(반)(?=\s?(?:뒤|후|마다|있다|이따|동안|정도|만|타이머|짜리)))?)?(?:\s*(?<![가-힣\d.])({_MINS})\s?분(?:\s?(반)(?![가-힣]))?)?(?:\s*(?<![가-힣\d.])({_MINS})\s?초)?')
_LATER = re.compile(r'\s*(?:정도|쯤|만)?\s*(?:뒤|후|있다가?|이따가?|지나면|지나서|지나고)(?:에는|에|쯤에|쯤|로)?')
_EACH = re.compile(r'\s*(?:마다|에\s*한\s*번(?:씩)?|간격으로)')
_AWAY = re.compile(r'(?<![가-힣\d])(\d{1,3}\s?일|하루|이틀|사흘|나흘|닷새|열흘|보름|일주일|\d\s?주일?|한\s?주|두\s?주|이\s?주|삼\s?주)\s*(?:뒤|후|있다가?|이따)(?:에)?')
_AWAYS = {'하루': 1, '이틀': 2, '사흘': 3, '나흘': 4, '닷새': 5, '열흘': 10, '보름': 15, '일주일': 7, '한주': 7, '두주': 14, '이주': 14, '삼주': 21}
_NEAR = re.compile(r'(?<![가-힣])(오늘|내일\s?모레|낼\s?모레|모레|글피|내일|낼)(?:은|에|은요)?(?=\s|\d|[,.!?~]|$|아침|점심|저녁|밤|새벽|오전|오후|낮)')
_NEARS = {'오늘': 0, '내일': 1, '낼': 1, '모레': 2, '내일모레': 2, '낼모레': 2, '글피': 3}
_DAILY = re.compile(r'(?<![가-힣])(?:매일(?:\s?매일|같이)?|날마다|하루도\s*빠짐없이|(아침|저녁|밤|새벽|점심)마다)(?:에)?')
_WEEKLY = re.compile(r'(?<![가-힣])(?:(매주|이번\s?주|다음\s?주|담\s?주|다다음\s?주|돌아오는|오는)\s*)?(평일|주중|주말|[월화수목금토일]요일(?:\s*(?:,|·|이랑|랑|하고|과|와|이나)?\s*[월화수목금토일]요일)*|(?:[월화수목금토일][\s,·]*(?:이랑|랑|하고|과|와)?\s*){1,6}[월화수목금토일]요일|(?:[월화수목금토일][\s,·]*){2,7}(?=\s|마다|에|$)|(?<=매주\s)[월화수목금토일](?=\s|마다|에))\s*(마다|에는|에|날)?(\s*(?:은|는)?\s*(?:빼고|제외하고|제외|말고))?')
_DATE = re.compile(r'(?<![가-힣\d.])(?:(\d{1,2})\s?월\s*)?(\d{1,2})\s?일(?!\s*(?:뒤|후|동안|간|전|차|정도|치|분|에\s*한|마다))(?:날)?(?:에)?(?=[\s,.]|$)')
_NEVER = re.compile(r'(?<![가-힣])(?:매달|매월|매년|해마다|달마다|격주|격일|이틀에\s*한\s*번|하루\s*걸러)')
_MEAL = r'(?!\s*(?:밥|먹|식사|약속|메뉴|준비|회의|모임|운동|뉴스|노래|산책|약|에\s*먹|에\s*마))'
_LOOSE = re.compile(rf'(?<![가-힣])(오전|오후|아침|새벽|저녁|밤){_MEAL}(?:에)?(?=\s|$)')


def _days(word):
    if word in ('평일', '주중'):
        return [0, 1, 2, 3, 4]
    if word == '주말':
        return [5, 6]
    letters = [WEEK.index(c) for c in re.sub(r'요일|이랑|하고|이나|[^월화수목금토일]', '', word)]
    return sorted(set(letters)) if len(set(letters)) == len(letters) and ('요일' in word or letters == sorted(letters)) and (len(letters) != 2 or letters[1] != 6 or letters[0] == 5 or '요일' in word) else []      # 화일, 금일은 요일이 아니다


def _length(m):
    """(초, 있는지). "한 시간 반", "3분 20초"."""
    hour, half, half2, minute, half3, second = m.groups()
    total = (number(hour) * 3600 if hour else 0) + (1800 if half or half2 else 0) + (number(minute) * 60 if minute else 0) + (30 if half3 else 0) + (number(second) if second else 0)
    return int(total)


def _korean(text, now, wake, loose):
    w, base = When(), dt.datetime.fromtimestamp(now)
    if m := _NEVER.search(text):
        w.cannot = True
        w.spans.append(m.span())
        return w
    clock = _TIMES.search(text) or _COLON.search(text)
    noon = None if clock else _NOON.search(text)
    lengths = [m for m in _LONG.finditer(text) if m.group().strip() and not (clock and m.start() < clock.end() and clock.start() < m.end())]
    for m in lengths:
        if e := _EACH.match(text, m.end()):
            w.every = _length(m)
        elif e := _LATER.match(text, m.end()):
            w.after = _length(m)
        elif loose:
            w.after, e = _length(m), re.compile(r'\s?(?:정도|쯤|만|짜리|동안|으로|로)?').match(text, m.end())
        else:
            continue
        w.spans.append((m.start() + len(m.group()) - len(m.group().lstrip()), e.end()))
        break
    if m := re.search(r'(?<![가-힣])(?:매\s?시간(?:마다)?|매시\s*정각(?:마다|에)?)', text):
        w.every = 3600
        w.spans.append(m.span())
    if w.every:
        w.at = now + w.every
        return w
    if w.after:
        w.at = now + w.after
        return w
    # ---- 날
    day, repeat, half = None, False, ''
    if m := _DAILY.search(text):
        w.days, repeat, half = list(range(7)), True, m[1] or ''
        w.spans.append(m.span())
    for m in _WEEKLY.finditer(text):
        days, which = _days(m[2]), re.sub(r'\s', '', m[1] or '')
        if not days:
            continue
        w.spans.append(m.span())
        if m[4]:                                     # "주말 빼고 매일"
            w.days, repeat = [d for d in (w.days or range(7)) if d not in days], True
        elif which == '매주' or m[3] == '마다' or len(days) > 1 and not which:
            w.days, repeat = days, True
        else:
            ahead = (days[0] - base.weekday()) % 7
            if which in ('다음주', '담주'):
                ahead = 7 - base.weekday() + days[0]
            elif which == '다다음주':
                ahead = 14 - base.weekday() + days[0]
            day = ahead
    if day is None and not repeat:
        if m := _AWAY.search(text):
            key = re.sub(r'\s', '', m[1])
            day = _AWAYS.get(key) or int(re.match(r'\d+', key)[0]) * (7 if '주' in key else 1)
            w.spans.append(m.span())
        elif m := _NEAR.search(text):
            day = _NEARS[re.sub(r'\s', '', m[1])]
            w.spans.append(m.span())
        elif (m := _DATE.search(text)) and 1 <= int(m[2]) <= 31 and (not m[1] or 1 <= int(m[1]) <= 12):
            day = _date(base, int(m[1]) if m[1] else 0, int(m[2]))
            if day is not None:
                w.spans.append(m.span())
    w.day = day is not None or repeat
    # ---- 시각
    if noon:
        h, m_, half = (12, 0, '낮') if noon[1] == '정오' else (24, 0, '밤')
        w.spans.append(noon.span())
    elif clock:
        w.spans.append(clock.span())
        half = clock[1] or half
        if clock.re is _TIMES:
            h, m_ = number(clock[2]), 0
            if clock[3]:
                m_ = number(clock[3])
            elif clock[5]:
                m_ = int(clock[5])
            elif clock[6]:
                m_ = 30
            if clock[4]:
                h, m_ = h - 1 if h > 1 else 12, 60 - m_
        else:
            h, m_ = int(clock[2]), int(clock[3])
        if h > 24 or m_ > 59:
            return None
        if not half and (m := _LOOSE.search(text)):
            half = m[1]
            w.spans.append(m.span())
    else:
        if day is not None and _AWAY.search(text):      # "이틀 뒤에"는 지금과 같은 시각
            w.at = (base + dt.timedelta(days=day)).timestamp()
        elif (m := _LOOSE.search(text)) and w.day:
            w.spans.append(m.span())
        return w
    return _settle(w, base, h, m_, {'오전': 'am', '아침': 'am', '새벽': 'am', '오후': 'pm', '점심': 'noon', '낮': 'noon', '대낮': 'noon', '저녁': 'eve', '밤': 'night', '한밤': 'night', '한밤중': 'night'}.get(half, ''), day, wake)


def _date(base, month, day):
    """다음에 오는 그 날짜가 며칠 뒤인지."""
    for n in range(0, 800):
        d = base.date() + dt.timedelta(days=n)
        if d.day == day and (not month or d.month == month):
            return n
    return None


def _settle(w, base, h, m, half, day, wake):
    """오전인지 오후인지 말하지 않았으면, 날을 말했을 때는 보통 그 시각에 할 법한 쪽으로, 아니면 다음에 먼저 오는 쪽으로 정한다."""
    w.said, extra = bool(half) or h > 12 or h == 0, 0
    if h == 24 or half == 'night' and h == 12:
        h, extra = 0, 1
    elif half == 'am' and h == 12:
        h = 0
    elif half in ('pm', 'eve') and h < 12 or half == 'noon' and h < 8 or half == 'night' and 5 < h < 12:
        h += 12
    elif half == 'night' and h < 6:
        extra = 1
    elif not half and 1 <= h <= 12 and not w.said:
        if w.days or day:
            h = h % 12 + (12 if h == 12 or h < (4 if wake else 7) else 0)
        else:                                       # 오늘이거나 날을 말하지 않았다: 다음에 먼저 오는 쪽
            for ahead in (h % 12, h % 12 + 12, None):
                if ahead is None:
                    h = h % 12 + (0 if wake or h > 6 else 12)
                elif base.replace(hour=ahead, minute=m, second=0, microsecond=0) > base:
                    h = ahead
                    break
    w.time = (h, m)
    if w.days:
        if extra:                                   # "매일 밤 12시"는 다음 날 0시다
            w.days = sorted((d + 1) % 7 for d in w.days)
        w.at = upcoming(w.time, w.days, base.timestamp())
        return w
    first = base.replace(hour=h, minute=m, second=0, microsecond=0) + dt.timedelta(days=(day or 0) + extra)
    if first <= base:
        if extra:
            first += dt.timedelta(days=1)
        elif day is None:
            first += dt.timedelta(days=1)
        else:
            w.past = True
    w.at = first.timestamp()
    return w


def upcoming(at, days, now=None):
    """되풀이하는 알람이 다음에 울릴 때. 시계가 한 시간 당겨지거나 밀리는 나라에서도 벽시계의 시각에 맞춘다."""
    now = time.time() if now is None else now
    base = dt.datetime.fromtimestamp(now)
    for n in range(0, 9):
        d = (base + dt.timedelta(days=n)).replace(hour=at[0], minute=at[1], second=0, microsecond=0)
        if (not days or d.weekday() in days) and d.timestamp() > now + .5:
            return d.timestamp()
    return 0


# ---------------------------------------------------------------- 영어
_WORDS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60, 'ninety': 90, 'a couple of': 2, 'a few': 3}
_TENS = r'(?:twenty|thirty|forty|fifty)(?:[\s-](?:one|two|three|four|five|six|seven|eight|nine))?'
_EN_N = rf'(?:\d{{1,4}}|a couple of|a few|{_TENS}|an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fifteen|sixty|ninety)'
_EN_H = r'(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)'
_NAMES = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
_WD = r'(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?s?'
_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']
_EN_LONG = re.compile(rf'\b(?:(half) an? hour|({_EN_N})[\s-]*(?:(and a half)\s+)?(hour|hr|minute|min|second|sec|day|week)s?(?:\s+(and a half)\b)?(?:\s*(?:and|,)?\s*({_EN_N})[\s-]*(minute|min|second|sec)s?)?)\b', re.I)
_EN_CLOCK = re.compile(rf"""(?:\b(at|by|for|around|about|to)\s+(?:about\s+|around\s+)?)?(?<![\d:.])\b(?:(half past|quarter past|quarter after|quarter to|quarter till|quarter of)\s+({_EN_H})|({_EN_N})\s+(?:minutes?\s+)?(past|after|to|till|before)\s+({_EN_H})|({_EN_H})(?:\s?[:.]\s?([0-5]\d)|\s+([0-5]\d|(?:o'?h?\s)?five|ten|fifteen|{_TENS}))?)\b(?:\s*(a\.?\s?m\b\.?|p\.?\s?m\b\.?|o['’]?\s?clock))?(?!\s*(?:%|percent|minutes?|mins?|hours?|hrs?|seconds?|secs?|days?|weeks?|times?|people|of\b|st\b|nd\b|rd\b|th\b))""", re.I)
_EN_NOON = re.compile(r'\b(?:at\s+|by\s+)?(noon|midday|midnight)\b', re.I)
_EN_HALF = re.compile(r'\b(?:(?:in|at|during)\s+(?:the\s+)?|this\s+|(?<=tomorrow\s)|(?<=every\s)|(?<=each\s)|(?<=day\s))?(morning|afternoon|evening|night|tonight)\b', re.I)
_EN_DAILY = re.compile(r'\b(?:every\s?day|each day|daily|every (?:single )?day|(?:every|each) (?=morning|afternoon|evening|night))\b|\b(?:every|each) (?=morning|afternoon|evening|night)', re.I)
_EN_WEEK = re.compile(rf'\b(?:(every|each|next|this|on|coming)\s+)?(week\s?days?|week\s?ends?|{_WD}(?:\s*(?:,|and|&|,\s*and)\s*{_WD})*)(?![a-z])', re.I)
_EN_NEAR = re.compile(r'\b(the day after tomorrow|day after tomorrow|tomorrow|today|tonight)\b', re.I)
_EN_DATE = re.compile(r'\b(?:on\s+)?(?:(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)(?:\s+of\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)?|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?)\b(?!:)', re.I)
_EN_NEVER = re.compile(r'\b(?:every (?:month|year|other (?:day|week))|monthly|yearly|biweekly)\b', re.I)
_UNIT = {'h': 3600, 'm': 60, 's': 1, 'd': DAY, 'w': 7 * DAY}


def _en_number(word):
    word = re.sub(r"^o'?h?\s", '', word.lower().strip())
    if word.isdigit():
        return int(word)
    if word in _WORDS:
        return _WORDS[word]
    return sum(_WORDS.get(x, 0) for x in re.split(r'[\s-]+', word)) or (13 if word == 'thirteen' else 0)


def _en_length(m):
    if m[1]:
        return 1800
    unit = _UNIT[m[4][0].lower()]
    return int(_en_number(m[2]) * unit + (unit / 2 if m[3] or m[5] else 0) + (_en_number(m[6]) * _UNIT[m[7][0].lower()] if m[6] else 0))


def _english(text, now, wake, loose):
    w, base = When(), dt.datetime.fromtimestamp(now)
    if m := _EN_NEVER.search(text):
        w.cannot = True
        w.spans.append(m.span())
        return w
    if m := re.search(r'\b(?:every hour|hourly|each hour|every half hour|every half an hour)\b', text, re.I):
        w.every = 1800 if 'half' in m[0].lower() else 3600
        w.spans.append(m.span())
        w.at = now + w.every
        return w
    away = None
    for m in _EN_LONG.finditer(text):
        before, after = re.search(r'\b(in|every|each|for|after)\s+(?:about\s+|around\s+|just\s+|the\s+next\s+)?$', text[:m.start()], re.I), re.match(r'\s+(?:from now|later)\b', text[m.end():], re.I)
        how = (before[1].lower() if before else '') or ('in' if after else '')
        a, b = before.start() if before else m.start(), m.end() + (after.end() if after else 0)
        if how in ('every', 'each'):
            w.every = _en_length(m)
        elif how == 'in' or how == 'after' and not re.match(r'\s+\w', text[m.end():]) or loose:
            if (m[4] or 'h')[0].lower() in 'dw' and not loose:
                away = _en_length(m) // DAY
            else:
                w.after = _en_length(m)
        else:
            continue
        w.spans.append((a, b))
        break
    if w.every or w.after:
        w.at = now + (w.every or w.after)
        return w
    # ---- 날
    day, repeat, half = away, False, ''
    if m := _EN_DAILY.search(text):
        w.days, repeat = list(range(7)), True
        w.spans.append(m.span())
    for m in _EN_WEEK.finditer(text):
        word, how = m[2].lower(), (m[1] or '').lower()
        if re.match(r'week\s?day', word):
            days = [0, 1, 2, 3, 4]
        elif word.startswith('week'):
            days = [5, 6]
        else:
            days = sorted({_NAMES.index(x[:3]) for x in re.findall(_WD, word)})
        if word in ('sun', 'sat', 'wed', 'mon', 'fri') and not how:
            continue
        w.spans.append(m.span())
        if how in ('every', 'each') or word.endswith('s') and not word.endswith('tues') or len(days) > 1 and how not in ('next', 'this', 'coming'):
            w.days, repeat = days, True
        else:
            day = (days[0] - base.weekday()) % 7
            if how == 'next':
                day = day + 7 if day and day <= 6 - base.weekday() else day or 7
    if day is None and not repeat:
        if m := _EN_NEAR.search(text):
            day = {'tomorrow': 1, 'today': 0, 'tonight': 0}.get(m[1].lower(), 2)
            half = 'tonight' if m[1].lower() == 'tonight' else ''
            w.spans.append(m.span())
        elif m := _EN_DATE.search(text):
            month = (m[2] or m[3] or '').lower()[:3]
            day = _date(base, _MONTHS.index(month) + 1 if month else 0, int(m[1] or m[4]))
            if day is not None:
                w.spans.append(m.span())
    w.day = day is not None or repeat
    if m := _EN_HALF.search(text):
        if m[1].lower() != 'tonight':
            half = half or m[1].lower()
            w.spans.append(m.span())
    # ---- 시각
    noon = _EN_NOON.search(text)
    clock = None
    for m in _EN_CLOCK.finditer(text):
        plain = not (m[8] or m[10] or m[2] or m[5])
        if plain and not loose and (not m[1] or m[1].lower() in ('for', 'to') and not wake):
            continue
        if m[5] and not m[1] and not re.fullmatch(r'\d+|five|ten|twenty|twenty[\s-]five', m[4], re.I):
            continue
        if any(a < m.end() and m.start() < b for a, b in w.spans):
            continue
        clock = m
        break
    if noon:
        h, mi, half = (24, 0, 'night') if noon[1].lower() == 'midnight' else (12, 0, 'noon')
        w.spans.append(noon.span())
    elif clock:
        m, mi = clock, 0
        w.spans.append(m.span())
        if m[2]:
            h, how = _en_number(m[3]), m[2].lower()
            mi = 30 if how.startswith('half') else 15 if 'past' in how or 'after' in how else 45
            h = h - (mi == 45) or 12
        elif m[5]:
            h, mi = _en_number(m[6]), _en_number(m[4])
            if m[5].lower() in ('to', 'till', 'before'):
                h, mi = h - 1 or 12, 60 - mi
        else:
            h, mi = _en_number(m[7]), int(m[8]) if m[8] else _en_number(m[9]) if m[9] else 0
        if h > 24 or mi > 59:
            return None
        tag = re.sub(r'[^a-z]', '', (m[10] or '').lower())
        half = {'am': 'am', 'pm': 'pm'}.get(tag) or half
    else:
        if away:
            w.at = (base + dt.timedelta(days=away)).timestamp()
        return w
    return _settle(w, base, h, mi, {'am': 'am', 'pm': 'pm', 'morning': 'am', 'afternoon': 'pm', 'evening': 'eve', 'night': 'night', 'tonight': 'night', 'noon': 'noon'}.get(half, ''), day, wake)


def find(text, now=None, wake=False, loose=False):
    """글에서 때를 찾는다. wake: 깨워 달라는 말인지(오전 쪽으로 본다), loose: "3분"처럼 뒤에 아무 말이 없어도 길이로 볼지(타이머, 되물은 말의 대답). 때 이야기가 없으면 None."""
    now, text = time.time() if now is None else now, text[:600]
    w = (_korean if HANGUL.search(text) or not re.search(r'[a-z]', text, re.I) else _english)(text, now, wake, loose)
    return w if w and (w.spans or w.at) else None


# ---------------------------------------------------------------- 때를 말로
def clock(h, m):
    if h == 24:
        h = 0
    half = '밤' if h == 0 or h > 20 else '새벽' if h < 6 else '아침' if h < 11 else '오전' if h == 11 else '낮' if h == 12 else '오후' if h < 18 else '저녁'
    return L(f'{h % 12 or 12}{f":{m:02d}" if m else ""} {"AM" if h < 12 else "PM"}', f'{half} {h % 12 or 12}시{" 반" if m == 30 else f" {m}분" if m else ""}')


def spell(at, now=None):
    """"내일 아침 7시", "tomorrow at 7 AM"."""
    now = time.time() if now is None else now
    d, today = dt.datetime.fromtimestamp(at), dt.datetime.fromtimestamp(now)
    ahead = (d.date() - today.date()).days - (1 if d.hour == 0 and L(False, True) else 0)      # 한국말로 내일 0시는 "오늘 밤 12시"다
    named = d - dt.timedelta(days=1) if d.hour == 0 and L(False, True) else d
    day = L('today', '오늘') if ahead <= 0 else L('tomorrow', '내일') if ahead == 1 else L('', '모레') if ahead == 2 and L(False, True) else L(named.strftime('%A'), WEEK[named.weekday()] + '요일') if ahead < 7 else L(f'{named:%B} {named.day}', f'{named.month}월 {named.day}일')
    if ahead <= 0 and L(d.hour >= 18, False):
        day = 'tonight'
    return L(f'{"on " if ahead > 1 else ""}{day} at {clock(d.hour, d.minute)}', f'{day} {clock(d.hour, d.minute)}')


def repeat(days):
    """"평일마다", "every weekday"."""
    days = sorted(set(days))
    if len(days) == 7:
        return L('every day', '매일')
    if days == [0, 1, 2, 3, 4]:
        return L('on weekdays', '평일')
    if days == [5, 6]:
        return L('on weekends', '주말')
    names = [dt.date(2024, 1, 1 + d).strftime('%A') for d in days]
    return L('every ' + (', '.join(names[:-1]) + ' and ' if len(names) > 1 else '') + names[-1], '매주 ' + (f'{WEEK[days[0]]}요일' if len(days) == 1 else ', '.join(WEEK[d] for d in days) + '요일'))


def length(seconds, short=False):
    """"8시간 20분", "1 minute 30 seconds"."""
    s = max(0, round(seconds))
    if s >= DAY * 2 - 1800:
        n = round(s / DAY)
        return L(f'{n} days', f'{n}일')
    if s >= 3600:
        s = round(s / 60) * 60                      # 몇 시간이나 남았으면 초는 말하지 않는다
    parts = [(s // 3600, L('hour', '시간')), (s % 3600 // 60, L('minute', '분')), (s % 60, L('second', '초'))]
    return ' '.join(L(f'{n} {u}{"s" if n > 1 else ""}', f'{n}{u}') for n, u in parts if n) or L('0 seconds', '0초')
