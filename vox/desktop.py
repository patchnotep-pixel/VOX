"""PC 조작에서 운영체제와 상관없는 부분. 정해진 기능만 있고, 어떤 인자도 셸을 거치지 않는다.
화면, 입력, 앱을 실제로 다루는 코드는 linux.py와 windows.py에 있다.
"""
import ipaddress
import json
import os
import re
import shutil
import socket
import sys
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote_plus, unquote, urlsplit
from urllib.request import Request, urlopen

from PIL import Image, ImageChops

from . import find, lang
from .find import flat
from .lang import L


def this_pc(protect=()):
    """지금 돌고 있는 운영체제에 맞는 Desktop."""
    if sys.platform == 'win32':
        from .windows import Desktop as Here
    else:
        from .linux import Desktop as Here
    from .trip import Shown, Trip
    pc = Here(protect)
    pc.trip = Trip(pc.screen)
    pc.screen = Shown(pc.screen, pc.trip)
    return pc


class ToolError(Exception):
    """사용자에게 그대로 말해도 되는 실패 이유."""


def combos(keys):
    """'win+r, enter' → [{'super', 'r'}, {'enter'}]"""
    return [frozenset(KEY_ALIAS.get(p, p) for p in re.split(r'\s*\+\s*', c.strip().lower())) for c in re.split(COMBO, keys.strip())[:6]]


def address(url):
    """말한 웹 주소를 (열 주소, 사이트 이름)으로. 웹 주소가 아니면 사이트 이름이 빈 글이다."""
    url = url.strip()
    if not re.match(r'[a-z][a-z0-9+.\-]*:', url, re.I):
        url = SITES.get(flat(url)) or 'https://' + url
    try:
        u = urlsplit(url)
        host = u.hostname or ''
    except ValueError:
        return url, ''
    # 역슬래시는 브라우저가 /로 읽어서, 여기서 본 사이트와 다른 곳이 열린다
    return url, host if u.scheme in ('http', 'https') and '.' in host and not u.username and not re.search(r'[\s\\]', url) else ''


def nearby(host):
    """인터넷이 아니라 이 PC나 집 안의 기기(공유기 등)를 가리키는 주소인지. 127.1이나 0x7f.0.0.1처럼 다르게 쓴 것도 브라우저처럼 읽는다."""
    host = unicodedata.normalize('NFKC', unquote(host)).replace('\u3002', '.').strip('.').lower()
    if host.endswith(('.local', '.localhost', '.localdomain', '.lan', '.home', '.home.arpa', '.internal', '.intranet', '.private', '.corp')):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        try:
            ip = ipaddress.ip_address(socket.inet_aton(host))
        except (OSError, ValueError):
            return False
    return not (getattr(ip, 'ipv4_mapped', None) or ip).is_global


COMBO = r'\s*,\s+|\s+then\s+'                  # 이어서 누를 키를 나누는 말
KEY_ALIAS = {'control': 'ctrl', 'return': 'enter', '엔터': 'enter', 'escape': 'esc', 'del': 'delete', 'win': 'super',
             '스페이스': 'space', 'page_up': 'pageup', 'page_down': 'pagedown', 'arrowleft': 'left', 'arrowright': 'right',
             'arrowup': 'up', 'arrowdown': 'down', '컨트롤': 'ctrl', '쉬프트': 'shift', '알트': 'alt', '탭': 'tab'}

# 누르면 명령을 칠 수 있는 창이 열리는 키, 그리고 앱을 찾아 켜는 화면이 열리는 키
RUN_KEYS = {frozenset(k.split()) for k in ('super r', 'super x', 'alt f2', 'ctrl alt t', 'ctrl `', 'ctrl shift `')}
FIND_KEYS = {frozenset(k.split()) for k in ('super', 'super s', 'super q', 'super a', 'super space', 'ctrl esc')}

BROWSER = {'new_tab': 'ctrl+t', 'close_tab': 'ctrl+w', 'reopen_tab': 'ctrl+shift+t', 'next_tab': 'ctrl+tab',
           'prev_tab': 'ctrl+shift+tab', 'back': 'alt+left', 'forward': 'alt+right', 'reload': 'ctrl+r', 'find': 'ctrl+f'}

SITES = {'유튜브': 'https://www.youtube.com', '네이버': 'https://www.naver.com', '구글': 'https://www.google.com',
         '지메일': 'https://mail.google.com', '넷플릭스': 'https://www.netflix.com', '인스타그램': 'https://www.instagram.com',
         '인스타': 'https://www.instagram.com', '트위터': 'https://x.com', '깃허브': 'https://github.com',
         '챗지피티': 'https://chatgpt.com', '클로드': 'https://claude.ai', '디시': 'https://www.dcinside.com',
         '나무위키': 'https://namu.wiki', '네이버지도': 'https://map.naver.com', '쿠팡': 'https://www.coupang.com',
         '유튜브뮤직': 'https://music.youtube.com', '멜론': 'https://www.melon.com', '치지직': 'https://chzzk.naver.com',
         'youtube': 'https://www.youtube.com', 'youtubemusic': 'https://music.youtube.com', 'google': 'https://www.google.com', 'gmail': 'https://mail.google.com',
         'googlemaps': 'https://maps.google.com', 'netflix': 'https://www.netflix.com', 'instagram': 'https://www.instagram.com', 'twitter': 'https://x.com',
         'x': 'https://x.com', 'github': 'https://github.com', 'chatgpt': 'https://chatgpt.com', 'claudewebsite': 'https://claude.ai', 'wikipedia': 'https://www.wikipedia.org',
         'reddit': 'https://www.reddit.com', 'amazon': 'https://www.amazon.com', 'naver': 'https://www.naver.com', 'twitch': 'https://www.twitch.tv', 'facebook': 'https://www.facebook.com'}
SITE_HOSTS = {urlsplit(u).hostname for u in SITES.values()}

SEARCH = {'google': 'https://www.google.com/search?q=', 'youtube': 'https://www.youtube.com/results?search_query=',
          'naver': 'https://search.naver.com/search.naver?query=', 'duckduckgo': 'https://duckduckgo.com/?q=',
          'bing': 'https://www.bing.com/search?q='}
NAMES = {'google': ('Google', '구글'), 'youtube': ('YouTube', '유튜브'), 'naver': ('Naver', '네이버'), 'duckduckgo': ('DuckDuckGo', '덕덕고'), 'bing': ('Bing', '빙')}

FOLDERS = {'문서': 'DOCUMENTS', '다운로드': 'DOWNLOAD', '바탕화면': 'DESKTOP', '사진': 'PICTURES', '음악': 'MUSIC',
           '동영상': 'VIDEOS', '비디오': 'VIDEOS', 'documents': 'DOCUMENTS', 'downloads': 'DOWNLOAD', 'download': 'DOWNLOAD',
           'desktop': 'DESKTOP', 'pictures': 'PICTURES', 'music': 'MUSIC', 'videos': 'VIDEOS'}
RISKY_WORDS = re.compile(r'결제|구매|주문|송금|이체|삭제|지우기|제거|탈퇴|해지|초기화|포맷|전송|보내기|게시|업로드|설치|'
                         r'로그아웃|pay|buy|purchase|order|delete|remove|erase|format|reset|send|submit|post|install|uninstall|transfer|publish|upload|check ?out|unsubscribe|log ?out|sign ?out', re.I)


class Sight:
    """화면을 보는 공통 동작. shot()은 운영체제마다 다르다."""

    def shot(self):
        raise NotImplementedError

    def close(self):
        pass

    def grab(self, wide, wait=.4):
        """폰에 보여 줄 장면 하나. 폭은 wide를 넘지 않는다. wait초 안에 바뀐 게 없으면 None."""
        time.sleep(.1)
        image = self.shot()
        return image if image.width <= wide else image.resize((wide, round(image.height * wide / image.width / 2) * 2), Image.BILINEAR)

    def ungrab(self):
        pass

    def settle(self, limit=6.0):
        """페이지나 창이 다 그려질 때까지 기다렸다가 화면을 돌려준다."""
        end = time.monotonic() + limit
        before = self.shot().resize((192, 108))
        while time.monotonic() < end:
            time.sleep(.45)
            image = self.shot()
            small = image.resize((192, 108))
            diff = ImageChops.difference(before, small).convert('L')
            if sum(diff.histogram()[12:]) < 192 * 108 * .012:
                return image
            before = small
        return self.shot()


# ================================================================ 도구
class Desktop:
    ALIAS, TERMINALS, SAFE_CLOSE = {}, (), ()

    def __init__(self, protect=()):
        self.home = Path.home().resolve()
        self.protect = [Path(p).resolve() for p in protect]
        self.english = {}            # 한국어로 들은 앱 이름 → 영어 이름들
        self.last = None             # 마지막에 만진 파일과 그때
        self.sought = -99            # 실행 창이나 앱 찾기를 연 때

    # ------------------------------------------------ 앱
    def alias(self, want, apps):
        """부르는 말이 정해진 앱(메모장, 설정 등). 같은 앱이 PC마다 다른 이름으로 있으면 앞에서부터 찾는다."""
        for x in self.ALIAS[want].split('|'):
            best = max(((2 if flat(x) in names | {flat(ident), flat(ident.split('.')[-1])} else 1 if x in ident or flat(x) in flat(ident) else 0, -n, a) for n, (a, names, ident) in enumerate(apps)), default=(0, 0, None), key=lambda b: b[:2])
            if best[0]:
                return best[2]
        return None

    def match_app(self, name, near=False):
        """메뉴에 있는 앱 중에서. 듣고 바꾼 영어 이름(self.english)으로도 찾는다. near: 못 찾았을 때 비슷한 이름만 알려 준다."""
        apps = [(a, {flat(a.get_name() or ''), flat(a.get_display_name() or '')}, (a.get_id() or '').removesuffix('.desktop').lower()) for a in self.apps()]
        wants = find.spellings(name, self.english.get(flat(name), ()))
        full = [(a, [a.get_name() or '', a.get_display_name() or '', i.split('.')[-1]], i) for a, _, i in apps]
        if near:
            return find.near([(a, n[:2], i) for a, n, i in full], wants)
        sure = find.pick(full, wants[:1], 95)                       # 이름이 똑같은 앱이 있으면 그게 먼저다
        return sure or next((a for w in wants if flat(w) in self.ALIAS and (a := self.alias(flat(w), apps))), None) or find.pick(full, wants)

    def dig(self, name):
        """메뉴에 없는 앱을 설치 폴더에서 찾는다. 운영체제마다 다르다."""
        return None

    def stuck(self, app):
        """켜려던 바로가기가 고장 났다는 창이 떴으면 닫고 True."""
        return False

    def starting(self, app):
        """창은 아직 없지만 프로그램이 돌고 있는지. 켤 때 업데이트부터 하는 앱이 있다."""
        return False

    def open_app(self, name):
        key = flat(name)
        app = self.match_app(name)
        if not app and key in SITES:
            return self.open_url(SITES[key])
        app = app or self.dig(name)
        if not app:
            maybe = self.match_app(name, near=True)
            raise ToolError(L(f'I couldn\'t find "{name}" on this PC. I checked the app list and the program folders.', f'"{name}" 앱을 이 PC에서 못 찾았어. 앱 목록이랑 설치 폴더까지 봤는데 없어.') + (L(f' Did you mean {maybe}?', f' 혹시 {maybe} 말하는 거야?') if maybe else ''))
        for again in (True, False):
            title = app.get_display_name()
            if self.running(app):
                self.focus(app)
                return L(f'{title} was already open, so I brought it to the front', f'{title}은(는) 이미 켜져 있어서 앞으로 가져왔음')
            self.launch(app)
            end, broken = time.monotonic() + 15, False
            while not self.running(app) and not (broken := self.stuck(app)):
                if time.monotonic() > end:
                    if self.starting(app):
                        return L(f'{title} is starting. Its window isn\'t up yet, it may be updating first', f'{title} 켜는 중. 창은 아직 안 떴는데, 업데이트부터 하는 중일 수 있음')
                    raise ToolError(L(f'I started {title}, but it didn\'t open within 15 seconds.', f'{title}을(를) 실행했는데 15초가 지나도 켜지지 않았어.'))
                time.sleep(.3)
            if not broken:
                time.sleep(1.2)
                self.appeared(app)
                return L(f'{title} opened', f'{title} 켜짐')
            app = self.dig(name) if again else None
            if not app:
                break
        raise ToolError(L(f'The shortcut for {title} points to a file that\'s gone. It probably needs to be installed again.', f'{title} 바로가기는 있는데 진짜 파일이 없어졌어. 다시 설치해야 할 것 같아.'))

    def appeared(self, app):
        """방금 켠 앱의 창이 떴다. 뒤에 숨어 있으면 앞으로 가져온다."""

    def close_app(self, name):
        app = self.match_app(name)
        if not app:
            raise ToolError(L(f'I couldn\'t find an app called "{name}".', f'"{name}" 앱을 못 찾았어.'))
        title, pids = app.get_display_name(), self.running(app)
        if not pids:
            raise ToolError(L(f'{title} isn\'t open right now.', f'{title}은(는) 지금 켜져 있지 않아.'))
        self.end(app, pids)
        end = time.monotonic() + 6
        while time.monotonic() < end:
            time.sleep(.25)
            if not self.running(app):
                return L(f'{title} closed', f'{title} 꺼짐')
        raise ToolError(L(f'I asked {title} to close, but it\'s still open. It may be asking whether to save.', f'{title}에 종료 요청을 보냈는데 아직 안 꺼졌어. 저장할지 묻는 창이 떠 있을 수 있어.'))

    # ------------------------------------------------ 웹
    def open_url(self, url):
        url, host = address(url)
        if not host:
            raise ToolError(L('That isn\'t a web address I can open.', '열 수 있는 웹 주소가 아니야.'))
        name = self.browse(url)
        return L(f'Opened {host} in {name}', f'{name}에서 {host} 열림')

    def web_search(self, query, site='google'):
        self.open_url(SEARCH.get(site, SEARCH['google']) + quote_plus(query))
        return L(f'Opened the {NAMES[site][0]} search results for "{query}"', f'{NAMES[site][1]}에서 "{query}" 검색 결과를 열었음')

    def play_video(self, query):
        """유튜브에서 찾아 바로 튼다. 광고가 섞인 화면을 눌러 고르는 대신 검색 결과의 진짜 영상 주소를 열고, 재생되는지까지 확인한다."""
        ask = Request(SEARCH['youtube'] + quote_plus(query) + '&sp=EgIQAQ%253D%253D', headers={'User-Agent': 'Mozilla/5.0', 'Accept-Language': L('en', 'ko')})
        try:
            with urlopen(ask, timeout=10) as r:
                page = r.read(6_000_000).decode('utf-8', 'replace')
        except OSError as e:
            raise ToolError(L('I can\'t reach YouTube.', '유튜브에 연결이 안 돼.')) from e
        hit = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})".{0,3000}?"title":\{"runs":\[\{"text":("(?:[^"\\]|\\.)*")', page)
        if not hit:
            raise ToolError(L(f'I couldn\'t find a "{query}" video on YouTube.', f'유튜브에서 "{query}" 영상을 못 찾았어.'))
        title = json.loads(hit[2])[:80]
        for name in self.players('Playing'):
            self.play_control(name, 'pause')                     # 듣던 것과 겹치지 않게
        self.open_url('https://www.youtube.com/watch?v=' + hit[1])
        for press in (False, True, True):
            if press:
                self.screen.keys('k')                       # 브라우저가 자동 재생을 막았을 때
            end = time.time() + 6
            while time.time() < end:
                if self.players('Playing'):
                    return L(f'Playing "{title}" on YouTube', f'유튜브에서 "{title}" 재생 중')
                time.sleep(.25)
        raise ToolError(L(f'I opened "{title}", but it didn\'t start playing.', f'"{title}" 영상을 열었는데 재생이 시작되지 않았어.'))

    def browser(self, action):
        self.screen.keys(BROWSER[action])
        return {'new_tab': L('Opened a new tab', '새 탭을 열었음'), 'close_tab': L('Closed the tab', '탭을 닫았음'), 'reopen_tab': L('Reopened the closed tab', '닫은 탭을 다시 열었음'), 'next_tab': L('Went to the next tab', '다음 탭으로 이동'),
                'prev_tab': L('Went to the previous tab', '이전 탭으로 이동'), 'back': L('Went back', '뒤로 이동'), 'forward': L('Went forward', '앞으로 이동'), 'reload': L('Reloaded the page', '새로고침함'),
                'find': L('Opened find on the page', '페이지에서 찾기를 열었음')}[action]

    # ------------------------------------------------ 입력
    def terminal_active(self):
        now = self.windows.active()
        return bool(now and any(t in flat(now[0]) for t in self.TERMINALS))

    def launcher(self):
        """실행 창이나 시작 메뉴처럼, 친 글자가 프로그램 실행으로 이어지는 곳이 앞에 있는지. 운영체제마다 다르다."""
        return False

    def unseen(self):
        """어떤 창이 앞에 있는지 모르는데 그게 터미널일 수도 있는지."""
        return False

    def type_text(self, text, enter=False):
        text = re.sub(r'[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]', '', text)[:4000]
        if not text:
            raise ToolError(L('There\'s nothing to type.', '입력할 글자가 없어.'))
        self.screen.paste(text, self.terminal_active())
        if enter:
            time.sleep(.1)
            self.screen.keys('enter')
        return L(f'Typed "{text[:60]}"', f'"{text[:60]}" 입력함') + (L(' (and pressed Enter)', ' (엔터까지)') if enter else '')

    def press_keys(self, keys):
        for combo in re.split(COMBO, keys.strip())[:6]:
            self.screen.keys(combo)
        if any(c in RUN_KEYS | FIND_KEYS for c in combos(keys)):
            self.sought = time.monotonic()
        return L(f'Pressed {keys}', f'{keys} 누름')

    def scroll(self, direction, amount=5):
        self.screen.scroll(max(4, min(40, abs(int(amount or 5)))) * (1 if direction == 'down' else -1))
        return (L('Scrolled down', '아래로') if direction == 'down' else L('Scrolled up', '위로')) + L('', ' 스크롤함')

    def move_mouse(self, dx, dy):
        self.screen.move(max(-4000, min(4000, int(dx))), max(-4000, min(4000, int(dy))))
        return L('Moved the mouse', '마우스를 옮겼음')

    # ------------------------------------------------ 파일
    @staticmethod
    def secret(part):
        """다루지 않는 이름: 숨김 파일과 설정 폴더."""
        return part.startswith('.')

    def folder(self, role):
        return self.special(role)

    def path(self, name, must=True):
        parts = [p.strip() for p in name.strip().strip('"\'').replace('\\', '/').split('/')]
        if parts and (parts[0] == '' or re.fullmatch('[A-Za-z]:', parts[0])):
            whole = Path(name.strip().strip('"\''))
            if not whole.is_relative_to(self.home):
                raise ToolError(L('I can only work with files in your home folder.', '홈 폴더 안의 파일만 다룰 수 있어.'))
            parts = list(whole.relative_to(self.home).parts)
        parts = [p for p in parts if p not in ('', '.', '~')]
        base = self.home
        if parts:
            head = re.sub(r'^the\s+|\s*(폴더|디렉토리|\s(folder|directory))$', '', parts[0], flags=re.I).lower()
            if head in FOLDERS:
                base, parts = self.folder(FOLDERS[head]), parts[1:]
            elif head in ('홈', 'home'):
                parts = parts[1:]
        if any(self.secret(p) for p in parts):
            raise ToolError(L('I don\'t touch hidden or parent folders.', '숨김 폴더나 상위 폴더는 다루지 않아.'))
        full = base.joinpath(*parts)
        real = full.resolve()
        if not real.is_relative_to(self.home) or any(self.secret(p) for p in real.relative_to(self.home).parts):
            raise ToolError(L('I can only work with files in your home folder.', '홈 폴더 안의 파일만 다룰 수 있어.'))
        if any(real == p or p.is_relative_to(real) and real != self.home or real.is_relative_to(p) for p in self.protect):
            raise ToolError(L('I won\'t touch the folder VOX is using.', 'VOX가 쓰고 있는 폴더는 건드리지 않을게.'))
        if must and not real.exists():
            found = self.guess(real.stem)           # 말로는 정확한 경로를 대기 어려우니 이름으로 찾아본다
            if not found:
                raise ToolError(L(f'"{self.show(real)}" doesn\'t exist.', f'"{self.show(real)}"이(가) 없어.'))
            return found
        return real

    def latest(self):
        """"그 메모"처럼 이름 없이 가리킬 때 쓰는, 30분 안에 마지막으로 만진 파일."""
        return self.last[0] if self.last and time.monotonic() - self.last[1] < 1800 and self.last[0].exists() else None

    def guess(self, name):
        """이름이 똑같은 파일이 있거나, 비슷한 게 딱 하나뿐이면 그 파일."""
        name = re.sub(r'[_-]+', ' ', name).strip()
        word = re.sub(r'^(the|my)\s+|\s*(메모|파일|문서|폴더|노트|\s(note|memo|file|document|folder))$', '', name, flags=re.I)
        hits = self.find(word, 8) if word else []
        if not hits and (short := re.sub(r'(?<=\w{3})(note|memo|file)$', '', word, flags=re.I)) != word:       # shoppingnote → shopping
            word, hits = short, self.find(short, 8)
        same = [p for p in hits if flat(p.stem) in (flat(word), flat(name))]
        return same[0] if len(same) == 1 or same and len({p.name for p in same}) == 1 else hits[0] if len(hits) == 1 else None

    def show(self, p):
        """사용자에게 보여 줄 경로."""
        for name, role in FOLDERS.items():
            if bool(re.match('[가-힣]', name)) != (lang.code == 'ko'):
                continue
            base = self.folder(role)
            if base != self.home and p.is_relative_to(base):
                return '/'.join([L(name.capitalize(), name), *p.relative_to(base).parts])
        return str(p.relative_to(self.home)) if p != self.home else L('Home', '홈')

    def find(self, name, limit=20):
        words = [flat(w) for w in re.sub(r'^(the|my)\s+|(파일|폴더|문서|\s(file|folder|document))$', '', name.strip(), flags=re.I).split()] or [flat(name)]
        hits, end = [], time.monotonic() + 6
        for root, dirs, files in os.walk(self.home):
            dirs[:] = [d for d in dirs if not self.secret(d) and d not in ('snap', 'node_modules', '__pycache__', 'Library')
                       and not os.path.islink(os.path.join(root, d))]
            for n in dirs + files:
                if not self.secret(n) and all(w in flat(n) for w in words):
                    hits.append(Path(root) / n)
            if time.monotonic() > end:
                break
        def rank(p):
            try:
                return (flat(p.stem) not in words, len(p.parts), -p.stat().st_mtime)
            except OSError:
                return (True, 99, 0)
        return sorted(hits, key=rank)[:limit]

    def find_files(self, name):
        hits = self.find(name)
        if not hits:
            raise ToolError(L(f'I couldn\'t find a file with "{name}" in its name.', f'이름에 "{name}"이(가) 들어간 파일을 못 찾았어.'))
        return '\n'.join(self.show(p) + ('/' if p.is_dir() else '') for p in hits)

    def list_folder(self, path):
        p = self.path(path)
        if not p.is_dir():
            raise ToolError(L('That\'s a file, not a folder.', '폴더가 아니라 파일이야.'))
        items = sorted((x for x in p.iterdir() if not self.secret(x.name)), key=lambda x: -x.lstat().st_mtime)
        if not items:
            return L(f'The {self.show(p)} folder is empty', f'{self.show(p)} 폴더는 비어 있음')
        more = L(f'\n(and {len(items) - 30} more)', f'\n(외 {len(items) - 30}개)') if len(items) > 30 else ''
        return L(f'{len(items)} items in {self.show(p)}, newest first:\n', f'{self.show(p)} 안의 항목 {len(items)}개, 최근 순:\n') + '\n'.join(x.name + ('/' if x.is_dir() else '') for x in items[:30]) + more

    def open_file(self, path):
        p = self.path(path)
        if p.is_file() and self.runnable(p):
            raise ToolError(L('I don\'t run programs or scripts remotely.', '실행 파일이나 스크립트는 원격으로 실행하지 않아.'))
        name = self.show_file(p)
        self.last = p, time.monotonic()
        time.sleep(1.5)
        return L(f'Opened {self.show(p)}', f'{self.show(p)} 열림') + (f' ({name})' if name else '')

    def read_file(self, path):
        p = self.path(path)
        if not p.is_file():
            raise ToolError(L('That isn\'t a file.', '파일이 아니야.'))
        self.last = p, time.monotonic()
        data = p.open('rb').read(12000)
        if b'\0' in data:
            raise ToolError(L('It isn\'t a text file, so I can\'t read it. I could open it and look at the screen.', '글자로 된 파일이 아니라서 읽을 수 없어. 열어서 화면으로 볼 수는 있어.'))
        for enc in ('utf-8', 'cp949'):
            try:
                return data.decode(enc, 'strict' if enc == 'utf-8' and len(data) < 12000 else 'replace')[:3500] or L('(empty file)', '(빈 파일)')
            except UnicodeDecodeError:
                pass
        raise ToolError(L('I couldn\'t read the text in that file.', '파일의 글자를 읽지 못했어.'))

    def write_file(self, path, text, append=False):
        if '/' not in path.replace('\\', '/').strip('/'):
            path = L('Documents/', '문서/') + path
        p = self.path(path, must=False)
        if not p.suffix:
            p = p.with_name(p.name + '.txt')
        if append and not p.exists():
            p = self.guess(p.stem) or p
        if p.suffix.lower() not in ('.txt', '.md', '.csv', '.json', '.log', '.srt'):
            raise ToolError(L('I can only create text files (txt, md, csv and so on).', '글자 파일(txt, md, csv 등)만 만들 수 있어.'))
        p.parent.mkdir(parents=True, exist_ok=True)
        text = text.replace('\\n', '\n').rstrip() + '\n'
        if append and p.exists():
            there = {x.strip() for x in p.read_text(encoding='utf-8', errors='replace').splitlines()}
            text = '\n'.join(x for x in text.rstrip().split('\n') if x.strip() not in there) + '\n' if set(map(str.strip, text.split('\n'))) - there - {''} else text       # 있던 줄까지 다시 적지 않는다
            with p.open('a', encoding='utf-8') as f:
                f.write(text)
            self.last = p, time.monotonic()
            return L(f'Added to the end of {self.show(p)}', f'{self.show(p)} 뒤에 덧붙였음')
        try:
            with p.open('x', encoding='utf-8') as f:
                f.write(text)
        except FileExistsError:
            raise ToolError(L(f'{self.show(p)} already exists, so I didn\'t overwrite it.', f'{self.show(p)}이(가) 이미 있어서 덮어쓰지 않았어.')) from None
        self.last = p, time.monotonic()
        return L(f'Created {self.show(p)}', f'{self.show(p)} 만들었음')

    def keep(self, what, folder, name):
        """받은 파일(Path)이나 새로 쓴 글을 폴더에 넣는다. 같은 이름이 있으면 덮어쓰지 않고 번호를 붙인다."""
        base = self.path(folder, must=False)
        if base.exists() and not base.is_dir():
            raise ToolError(L(f'{self.show(base)} is a file, not a folder.', f'{self.show(base)}은(는) 폴더가 아니라 파일이야.'))
        base.mkdir(parents=True, exist_ok=True)
        name = name.lstrip('.') or L('file', '파일')
        stem, end = Path(name).stem, Path(name).suffix
        for n in range(1, 1000):
            p = base / (name if n == 1 else f'{stem} ({n}){end}')
            if p.exists() or p.is_symlink():
                continue
            if isinstance(what, str):
                with p.open('x', encoding='utf-8') as f:
                    f.write(what.rstrip() + '\n')
            elif what.is_dir():
                shutil.copytree(what, p, symlinks=True)
            else:
                shutil.copyfile(what, p)                         # 내용만. 실행할 수 있다는 표시는 따라오지 않는다
            p.chmod(0o755 if p.is_dir() else 0o644)
            self.last = p, time.monotonic()
            return p
        raise ToolError(L('There are too many files with that name already.', '같은 이름이 너무 많아.'))

    def _target(self, src, target):
        d = self.path(target, must=False)
        if d.is_dir():
            d = d / src.name
        elif not d.suffix and src.is_file() and src.suffix:
            d = d.with_name(d.name + src.suffix)
        if src.is_dir() and d.is_relative_to(src):               # 자기 안에 복사하면 끝없이 겹쳐 복사한다
            raise ToolError(L(f'I can\'t put {self.show(src)} inside itself.', f'{self.show(src)}을(를) 그 안에 넣을 수는 없어.'))
        if d.exists():
            raise ToolError(L(f'{self.show(d)} already exists, so I stopped.', f'{self.show(d)}이(가) 이미 있어서 멈췄어.'))
        d.parent.mkdir(parents=True, exist_ok=True)
        return d

    @staticmethod
    def size(p):
        return p.stat().st_size if p.is_file() else sum(os.lstat(os.path.join(r, f)).st_size for r, _, files in os.walk(p) for f in files)

    def fixed(self, p):
        """바탕화면이나 문서처럼 PC가 정해 놓고 쓰는 폴더, 또는 그걸 품은 폴더인지."""
        return any(f.resolve().is_relative_to(p) for f in (self.home, *map(self.folder, FOLDERS.values())))

    def move_file(self, source, target):
        s = self.path(source)
        if '/' not in target.replace('\\', '/'):
            target = str(s.with_name(target))
        if self.fixed(s):
            raise ToolError(L('I can\'t move a standard folder.', '기본 폴더는 옮길 수 없어.'))
        d = self._target(s, target)
        try:
            shutil.move(str(s), str(d))
        except OSError as e:
            raise ToolError(L(f'I couldn\'t move all of {self.show(s)}. Please check both places.', f'{self.show(s)}을(를) 다 옮기지 못했어. 두 곳을 확인해 줘.')) from e
        self.last = d, time.monotonic()
        return L(f'Moved {self.show(s)} → {self.show(d)}', f'{self.show(s)} → {self.show(d)} 옮김')

    def copy_file(self, source, target):
        s = self.path(source)
        d = self._target(s, target)
        try:
            if shutil.disk_usage(d.parent).free < self.size(s) + (1 << 30):
                raise ToolError(L('There isn\'t enough disk space.', '디스크 공간이 부족해.'))
            shutil.copytree(s, d, symlinks=True) if s.is_dir() else shutil.copy2(s, d)
        except OSError as e:
            raise ToolError(L(f'I couldn\'t copy all of {self.show(s)}.', f'{self.show(s)}을(를) 다 복사하지 못했어.')) from e
        self.last = d, time.monotonic()
        return L(f'Copied {self.show(s)} → {self.show(d)}', f'{self.show(s)} → {self.show(d)} 복사함')

    def make_folder(self, path):
        p = self.path(path, must=False)
        if p.exists():
            raise ToolError(L(f'The {self.show(p)} folder already exists.', f'{self.show(p)} 폴더가 이미 있어.'))
        p.mkdir(parents=True)
        return L(f'Created the {self.show(p)} folder', f'{self.show(p)} 폴더 만들었음')

    def trash_file(self, path):
        p = self.path(path)
        if self.fixed(p):
            raise ToolError(L('I can\'t throw away a standard folder.', '기본 폴더는 버릴 수 없어.'))
        self.bin(p)
        return L(f'Moved {self.show(p)} to the trash', f'{self.show(p)} 휴지통으로 옮김')

    # ------------------------------------------------ 소리, 미디어, 시스템
    def media(self, action):
        players = self.players()
        if not players:
            raise ToolError(L('Nothing is playing right now.', '지금 재생 중인 노래나 영상이 없어.'))
        self.play_control(players[0], action)
        return {'play': L('Playing', '재생함'), 'pause': L('Paused', '멈췄음'), 'next': L('Skipped to the next one', '다음으로 넘김'), 'previous': L('Went back to the previous one', '이전으로 돌아감')}[action]

    def power(self, action):
        threading.Timer(4 if action != 'lock' else 0, self.do_power, [action]).start()
        return {'shutdown': L('The PC will shut down soon', '곧 PC가 꺼짐'), 'restart': L('The PC will restart soon', '곧 PC가 다시 시작됨'), 'suspend': L('The PC will go to sleep soon', '곧 절전 상태가 됨'), 'lock': L('Locked the screen', '화면을 잠갔음')}[action]

    # ------------------------------------------------ 위험한 작업인지
    def risk(self, step):
        """승인이 필요하면 사용자에게 물어볼 말을, 아니면 None."""
        do = step['do']
        if do == 'power':
            return {'shutdown': L('Shut down the PC? You\'ll lose me too.', 'PC를 끌까? 끄면 나랑 연결도 끊겨.'), 'restart': L('Restart the PC? I\'ll be back once someone logs in and VOX opens again.', 'PC를 다시 시작할까? 누가 PC에 로그인해서 VOX가 다시 켜져야 나를 만날 수 있어.'),
                    'suspend': L('Put the PC to sleep? You can\'t wake it from outside.', '절전으로 바꿀까? 그러면 밖에서는 다시 못 깨워.'), 'lock': L('Lock the screen? I can\'t use the screen or mouse while it\'s locked.', '화면을 잠글까? 잠그면 화면이랑 마우스는 못 써.')}[step['action']]
        if do == 'trash_file':
            try:
                return L(f'Move {self.show(self.path(step["path"]))} to the trash?', f'{self.show(self.path(step["path"]))}, 휴지통에 버릴까?')
            except ToolError:
                return None                      # 없는 파일이면 실행 단계에서 이유를 말한다
        if do == 'move_file':
            return None                          # 덮어쓰지 않으므로 되돌릴 수 있다
        if do == 'close_app':
            app = self.match_app(step['name'])
            if app and self.running(app) and not any(s in (app.get_id() or '').lower() for s in self.SAFE_CLOSE):
                return L(f'Close {app.get_display_name()}? Unsaved work could be lost.', f'{app.get_display_name()} 끌까? 저장 안 한 게 있으면 사라질 수 있어.')
        if do == 'open_app':
            app = self.match_app(step['name'])
            names = [(app.get_id() or '').lower()] if app else [flat(w) for w in find.spellings(step['name'], self.english.get(flat(step['name']), ()))]       # 메뉴에 없으면 설치 폴더에서 이 이름으로 찾는다
            if any(t in n for n in names for t in self.TERMINALS):
                return L('Open the terminal?', '터미널을 열까?')
        if do == 'open_url' and nearby(address(step['url'])[1]):
            return L(f'This address is on your PC or your home network, not on the internet. Open it?\n{step["url"][:200]}', f'인터넷이 아니라 네 PC나 집 네트워크 안의 주소야. 열까?\n{step["url"][:200]}')
        if do in ('type_text', 'press_keys') and self.terminal_active():
            what = step.get('text') or step.get('keys')
            return L(f'A terminal window is in front. Type "{what[:120]}" into it?', f'지금 터미널 창이 앞에 있어. 거기에 "{what[:120]}" 넣을까?')
        pressed = combos(step['keys']) if do == 'press_keys' else []
        if any(c in RUN_KEYS for c in pressed) or any(c in FIND_KEYS for c in pressed[:-1]):
            return L(f'Press {step["keys"]}? It opens a place where commands and programs can be started.', f'{step["keys"]} 누를까? 명령이나 프로그램을 실행할 수 있는 창이 열려.')
        if do == 'type_text' or any('enter' in c for c in pressed):
            what = (step.get('text') or step.get('keys'))[:120]
            if time.monotonic() - self.sought < 3 or self.launcher():
                return L(f'What I type now could start a program or run a command. Type "{what}"?', f'지금 여기에 치면 프로그램이나 명령이 실행될 수 있어. "{what}" 넣을까?')
            if self.unseen():
                return L(f'I can\'t tell which window is in front, and it could be a terminal. Type "{what}"?', f'어떤 창이 앞에 있는지 안 보이는데 터미널일 수도 있어. "{what}" 넣을까?')
        if do == 'press_keys' and re.search(r'alt\s*\+\s*f4|delete|ctrl\s*\+\s*q', step['keys'], re.I):
            return L(f'Press {step["keys"]}? It could close a window or delete something.', f'{step["keys"]} 누를까? 창이 닫히거나 뭔가 지워질 수 있어.')
        if do == 'click' and RISKY_WORDS.search(step['target']):
            return L(f'Click "{step["target"]}"?', f'"{step["target"]}" 누를까?')
        return None
