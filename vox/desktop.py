"""PC 조작. 정해진 기능만 있고, 어떤 인자도 셸을 거치지 않는다.

화면과 입력은 GNOME(Mutter)의 RemoteDesktop/ScreenCast D-Bus API를 직접 쓴다.
쓰는 동안 상단 바에 주황색 공유 표시가 뜨고, 거기서 언제든 끊을 수 있다.
"""
import io
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import quote_plus, urlsplit
from urllib.request import Request, urlopen

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gio, GLib, Gst  # noqa: E402
from PIL import Image, ImageChops  # noqa: E402

from . import lang
from .lang import L
from .terminal import Terminal  # noqa: E402

V = GLib.Variant
RD, SC = 'org.gnome.Mutter.RemoteDesktop', 'org.gnome.Mutter.ScreenCast'
IDLE_CLOSE = 90     # 마지막 조작 뒤 이만큼 지나면 화면·입력 세션을 닫는다


class ToolError(Exception):
    """사용자에게 그대로 말해도 되는 실패 이유."""


KEYS = {'ctrl': 29, 'alt': 56, 'shift': 42, 'super': 125, 'tab': 15, 'enter': 28, 'backspace': 14, 'esc': 1,
        'space': 57, 'left': 105, 'right': 106, 'up': 103, 'down': 108, 'home': 102, 'end': 107,
        'pageup': 104, 'pagedown': 109, 'delete': 111, 'insert': 110, 'printscreen': 99,
        '-': 12, '=': 13, '[': 26, ']': 27, ';': 39, "'": 40, '`': 41, '\\': 43, ',': 51, '.': 52, '/': 53}
KEYS.update({f'f{i}': 58 + i for i in range(1, 11)} | {'f11': 87, 'f12': 88})
KEYS.update({c: 2 + i for i, c in enumerate('1234567890')})
for _row, _start in (('qwertyuiop', 16), ('asdfghjkl', 30), ('zxcvbnm', 44)):
    KEYS.update({c: _start + i for i, c in enumerate(_row)})
KEY_ALIAS = {'control': 'ctrl', 'return': 'enter', '엔터': 'enter', 'escape': 'esc', 'del': 'delete', 'win': 'super',
             '스페이스': 'space', 'page_up': 'pageup', 'page_down': 'pagedown', 'arrowleft': 'left', 'arrowright': 'right',
             'arrowup': 'up', 'arrowdown': 'down', '컨트롤': 'ctrl', '쉬프트': 'shift', '알트': 'alt', '탭': 'tab'}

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
SEARCH = {'google': 'https://www.google.com/search?q=', 'youtube': 'https://www.youtube.com/results?search_query=',
          'naver': 'https://search.naver.com/search.naver?query=', 'duckduckgo': 'https://duckduckgo.com/?q=',
          'bing': 'https://www.bing.com/search?q='}
NAMES = {'google': ('Google', '구글'), 'youtube': ('YouTube', '유튜브'), 'naver': ('Naver', '네이버'), 'duckduckgo': ('DuckDuckGo', '덕덕고'), 'bing': ('Bing', '빙')}

# 부르는 이름 → .desktop 파일 이름에 들어 있는 낱말
APP_ALIAS = {'파이어폭스': 'firefox', '파폭': 'firefox', '크롬': 'chrome', '크로미움': 'chromium', '계산기': 'calculator',
             '메모장': 'texteditor', '텍스트편집기': 'texteditor', '편집기': 'texteditor', '에디터': 'texteditor',
             '파일': 'nautilus', '파일관리자': 'nautilus', '파일탐색기': 'nautilus', '탐색기': 'nautilus', '설정': 'gnome.settings',
             '터미널': 'ptyxis', '스팀': 'steam', '디스코드': 'discord', '스포티파이': 'spotify', '유니티': 'unityhub',
             '유니티허브': 'unityhub', '시계': 'clocks', '코드': 'code', '비주얼스튜디오코드': 'code', '카카오톡': 'kakaotalk',
             '사진뷰어': 'loupe', '이미지뷰어': 'loupe', '문서뷰어': 'papers', '시스템모니터': 'resources', '앱센터': 'snap-store',
             '지오메트리대시': 'geometry dash', '챗지피티앱': 'chatgpt', '문자표': 'characters', '리브레오피스': 'libreoffice',
             'calc': 'calculator', 'notepad': 'texteditor', 'notes': 'texteditor', 'editor': 'texteditor', 'gedit': 'texteditor', 'files': 'nautilus', 'filemanager': 'nautilus',
             'fileexplorer': 'nautilus', 'explorer': 'nautilus', 'finder': 'nautilus', 'settings': 'gnome.settings', 'systemsettings': 'gnome.settings', 'terminal': 'ptyxis',
             'clock': 'clocks', 'vscode': 'code', 'visualstudiocode': 'code', 'imageviewer': 'loupe', 'photoviewer': 'loupe', 'documentviewer': 'papers',
             'pdfviewer': 'papers', 'systemmonitor': 'resources', 'taskmanager': 'resources', 'appcenter': 'snap-store', 'appstore': 'snap-store', 'unity': 'unityhub'}
BROWSERS = ('firefox', 'chrome', 'chromium', 'brave', 'edge', 'vivaldi')
TERMINALS = ('ptyxis', 'terminal', 'console', 'konsole', 'kgx', 'xterm', 'alacritty', 'kitty', 'ghostty')
# 저장 안 된 작업을 잃을 걱정이 거의 없는 앱은 묻지 않고 끈다
SAFE_CLOSE = ('calculator', 'firefox', 'nautilus', 'settings', 'clocks', 'loupe', 'papers', 'resources', 'spotify',
              'snap-store', 'chrome', 'chromium', 'characters', 'yelp', 'logs')

FOLDERS = {'문서': 'DOCUMENTS', '다운로드': 'DOWNLOAD', '바탕화면': 'DESKTOP', '사진': 'PICTURES', '음악': 'MUSIC',
           '동영상': 'VIDEOS', '비디오': 'VIDEOS', 'documents': 'DOCUMENTS', 'downloads': 'DOWNLOAD', 'download': 'DOWNLOAD',
           'desktop': 'DESKTOP', 'pictures': 'PICTURES', 'music': 'MUSIC', 'videos': 'VIDEOS'}
RISKY_WORDS = re.compile(r'결제|구매|주문|송금|이체|삭제|지우기|제거|탈퇴|해지|초기화|포맷|전송|보내기|게시|업로드|설치|'
                         r'로그아웃|pay|buy|purchase|order|delete|remove|erase|format|reset|send|submit|post|install|uninstall|transfer|publish|upload|check ?out|unsubscribe|log ?out|sign ?out', re.I)


def run(args, timeout=10, **kw):
    return subprocess.run(args, capture_output=True, timeout=timeout, check=True, stdin=subprocess.DEVNULL, **kw).stdout


def flat(s):
    return re.sub(r'[\s·_\-]+', '', s).lower()


# ================================================================ 화면과 입력
class Screen:
    def __init__(self):
        Gst.init(None)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.loop = GLib.MainLoop()
        threading.Thread(target=self.loop.run, daemon=True).start()
        self.lock = threading.RLock()
        self.session = self.stream = self.node = None
        self.size = (0, 0)
        self.offset = (0, 0)
        self.clip = ''
        self.pasted = threading.Event()
        self.subs = []
        self.used = 0
        GLib.timeout_add_seconds(15, self._idle)

    def call(self, name, path, iface, method, args=None, timeout=5000):
        return self.bus.call_sync(name, path, iface, method, args, None, 0, timeout, None).unpack()

    def locked(self):
        try:
            return self.call('org.gnome.ScreenSaver', '/org/gnome/ScreenSaver', 'org.gnome.ScreenSaver', 'GetActive')[0]
        except GLib.Error:
            return False

    def _idle(self):
        if self.session and time.monotonic() - self.used > IDLE_CLOSE:
            self.close()
        return True

    def open(self):
        with self.lock:
            self.used = time.monotonic()
            if self.session:
                return
            if self.locked():
                raise ToolError(L('The PC screen is locked, so I can\'t use the screen or mouse right now. Unlock it on the PC.', 'PC 화면이 잠겨 있어서 지금은 화면이나 마우스를 쓸 수 없어. PC에서 잠금을 풀어 줘.'))
            try:
                session = self.call(RD, '/org/gnome/Mutter/RemoteDesktop', RD, 'CreateSession')[0]
                sid = self.call(RD, session, 'org.freedesktop.DBus.Properties', 'Get',
                                V('(ss)', (RD + '.Session', 'SessionId')))[0]
                cast = self.call(SC, '/org/gnome/Mutter/ScreenCast', SC, 'CreateSession',
                                 V('(a{sv})', ({'remote-desktop-session-id': V('s', sid)},)))[0]
                stream = self.call(SC, cast, SC + '.Session', 'RecordMonitor',
                                   V('(sa{sv})', ('', {'cursor-mode': V('u', 1)})))[0]
                got = threading.Event()

                def added(*a):
                    self.node = a[5].unpack()[0]
                    got.set()
                sub = self.bus.signal_subscribe
                self.subs = [sub(SC, SC + '.Stream', 'PipeWireStreamAdded', stream, None, 0, added),
                             sub(RD, RD + '.Session', 'Closed', session, None, 0, lambda *a: self._gone()),
                             sub(RD, RD + '.Session', 'SelectionTransfer', session, None, 0, self._transfer)]
                self.call(RD, session, RD + '.Session', 'Start')
                if not got.wait(4):
                    raise ToolError(L('The screen connection wasn\'t ready.', '화면 연결이 준비되지 않았어.'))
                params = self.call(SC, stream, 'org.freedesktop.DBus.Properties', 'Get',
                                   V('(ss)', (SC + '.Stream', 'Parameters')))[0]
                self.size = params.get('size', (0, 0))
                self.call(RD, session, RD + '.Session', 'EnableClipboard', V('(a{sv})', ({},)))
                self.session, self.stream = session, stream
            except GLib.Error as e:
                self._gone()
                raise ToolError(L('I couldn\'t start GNOME screen control. You need to be logged in to the standard Ubuntu desktop (GNOME).', 'GNOME 화면 제어를 시작하지 못했어. Ubuntu 기본 데스크톱(GNOME)에 로그인돼 있어야 해.')) from e

    def _gone(self):
        for s in self.subs:
            self.bus.signal_unsubscribe(s)
        self.subs, self.session, self.stream, self.node = [], None, None, None

    def close(self):
        with self.lock:
            if self.session:
                try:
                    self.call(RD, self.session, RD + '.Session', 'Stop')
                except GLib.Error:
                    pass
                self._gone()

    def rd(self, method, args=None):
        self.open()
        try:
            return self.call(RD, self.session, RD + '.Session', method, args)
        except GLib.Error as e:
            self._gone()
            raise ToolError(L('The input connection dropped. Can you say that again?', '입력 연결이 끊겼어. 다시 말해 줄래?')) from e

    # ---------------------------------------------------- 클립보드(한글 입력용)
    def _transfer(self, *a):
        mime, serial = a[5].unpack()
        ok = False
        try:
            _, fds = self.bus.call_with_unix_fd_list_sync(RD, self.session, RD + '.Session', 'SelectionWrite',
                                                          V('(u)', (serial,)), None, 0, 3000, None, None)
            with os.fdopen(fds.get(0), 'wb') as f:
                f.write(self.clip.encode())
            ok = True
        except (GLib.Error, OSError):
            pass
        try:
            self.call(RD, self.session, RD + '.Session', 'SelectionWriteDone', V('(ub)', (serial, ok)))
        except (GLib.Error, TypeError):
            pass
        if ok:
            self.pasted.set()

    def keys(self, combo):
        codes = []
        for part in re.split(r'\s*\+\s*', combo.strip().lower()):
            part = KEY_ALIAS.get(part, part)
            if part not in KEYS:
                raise ToolError(L(f'I don\'t know the "{part}" key.', f'"{part}" 키는 몰라.'))
            codes.append(KEYS[part])
        with self.lock:
            for code in codes:
                self.rd('NotifyKeyboardKeycode', V('(ub)', (code, True)))
                time.sleep(.012)
            for code in reversed(codes):
                self.rd('NotifyKeyboardKeycode', V('(ub)', (code, False)))
        time.sleep(.06)

    def paste(self, text, terminal=False):
        """한/영 상태와 상관없이 정확히 들어가도록 붙여넣기로 입력한다."""
        with self.lock:
            self.open()
            self.clip = text
            self.pasted.clear()
            self.rd('SetSelection', V('(a{sv})', ({'mime-types': V('as', ['text/plain;charset=utf-8', 'text/plain',
                                                                         'UTF8_STRING'])},)))
            time.sleep(.08)
            self.keys('ctrl+shift+v' if terminal else 'ctrl+v')
            if not self.pasted.wait(1.5):
                raise ToolError(L('It looks like no text box is selected. Click one first.', '글자를 받을 입력창이 선택돼 있지 않은 것 같아. 먼저 입력창을 눌러 줘.'))
            time.sleep(.15)

    # ---------------------------------------------------- 마우스
    def point(self, x, y):
        fresh = not self.session
        self.open()
        if fresh:
            time.sleep(.3)          # 새 가상 마우스가 등록되기 전에 누르면 첫 클릭이 사라진다
        for dx, wait in ((6, .06), (2, .06), (0, .14)):
            self.rd('NotifyPointerMotionAbsolute', V('(sdd)', (self.stream, float(x) - dx, float(y))))
            time.sleep(wait)

    def move(self, dx, dy):
        self.rd('NotifyPointerMotionRelative', V('(dd)', (float(dx), float(dy))))

    def button(self, which='left'):
        code = 0x111 if which == 'right' else 0x110
        for _ in range(2 if which == 'double' else 1):
            for down in (True, False):
                self.rd('NotifyPointerButton', V('(ib)', (code, down)))
                time.sleep(.03)
            time.sleep(.05)

    def scroll(self, steps):
        for _ in range(abs(steps)):
            self.rd('NotifyPointerAxisDiscrete', V('(ui)', (0, 1 if steps > 0 else -1)))
            time.sleep(.025)

    # ---------------------------------------------------- 캡처
    def shot(self):
        with self.lock:
            self.open()
            pipe = Gst.parse_launch(f'pipewiresrc path={self.node} num-buffers=1 always-copy=true ! videoconvert ! '
                                    'video/x-raw,format=RGB ! appsink name=out max-buffers=1 sync=false')
            sink = pipe.get_by_name('out')
            pipe.set_state(Gst.State.PLAYING)
            try:
                sample = sink.emit('try-pull-sample', 5 * Gst.SECOND) if hasattr(sink, 'emit') else None
                if not sample:
                    raise ToolError(L('I couldn\'t capture the screen.', '화면을 가져오지 못했어.'))
                info = sample.get_caps().get_structure(0)
                w, h = info.get_value('width'), info.get_value('height')
                ok, m = sample.get_buffer().map(Gst.MapFlags.READ)
                data = bytes(m.data)
                sample.get_buffer().unmap(m)
            finally:
                pipe.set_state(Gst.State.NULL)
            self.size = (w, h)
            return Image.frombytes('RGB', (w, h), data, 'raw', 'RGB', len(data) // h)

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


# ================================================================ 창 정보(접근성 버스, 읽기 전용)
class Windows:
    def __init__(self, bus):
        self.bus, self.a11y = bus, None

    def _connect(self):
        addr = self.bus.call_sync('org.a11y.Bus', '/org/a11y/bus', 'org.a11y.Bus', 'GetAddress',
                                  None, None, 0, 1000, None).unpack()[0]
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        self.a11y = Gio.DBusConnection.new_for_address_sync(addr, flags, None, None)
        self.a11y.set_exit_on_close(False)

    def _ask(self, name, path, iface, method, args=None):
        return self.a11y.call_sync(name, path, iface, method, args, None, 0, 400, None).unpack()[0]

    def list(self):
        """[(앱, 창 제목, 활성 여부)]. 접근성 정보를 주지 않는 앱은 빠진다."""
        out = []
        try:
            if not self.a11y or self.a11y.is_closed():
                self._connect()
            acc, prop = 'org.a11y.atspi.Accessible', 'org.freedesktop.DBus.Properties'
            for name, path in self._ask('org.a11y.atspi.Registry', '/org/a11y/atspi/accessible/root', acc, 'GetChildren'):
                try:
                    app = self._ask(name, path, prop, 'Get', V('(ss)', (acc, 'Name')))
                    if app == 'gnome-shell':
                        continue
                    for wn, wp in self._ask(name, path, acc, 'GetChildren'):
                        state = self._ask(wn, wp, acc, 'GetState')
                        out.append((app, self._ask(wn, wp, prop, 'Get', V('(ss)', (acc, 'Name'))), bool(state[0] >> 1 & 1)))
                except GLib.Error:
                    pass
        except GLib.Error:
            self.a11y = None
        return out

    def active(self):
        return next(((a, t) for a, t, on in self.list() if on), None)


# ================================================================ 도구
class Desktop:
    def __init__(self, protect=()):
        self.screen = Screen()
        self.windows = Windows(self.screen.bus)
        self.home = Path.home().resolve()
        self.protect = [Path(p).resolve() for p in protect]
        self.terminal = Terminal(self.clean_env(), self.home)
        self.last = None             # 마지막에 만진 파일과 그때
        self.inhibit()

    def inhibit(self):
        """VOX가 켜져 있는 동안 절전과 자동 잠금을 막는다. 종료하면 저절로 풀린다."""
        try:
            self.screen.call('org.gnome.SessionManager', '/org/gnome/SessionManager', 'org.gnome.SessionManager',
                             'Inhibit', V('(susu)', ('vox', 0, L('VOX is waiting for remote requests', 'VOX가 원격 명령을 기다리는 중'), 4 | 8)))
        except GLib.Error:
            pass

    # ------------------------------------------------ 앱
    def apps(self):
        return [a for a in Gio.AppInfo.get_all() if a.should_show()]

    def match_app(self, name):
        q = flat(re.sub(r'^the\s+|\s*(앱|프로그램|어플|\s(app|program|application|window))$', '', name.strip(), flags=re.I))
        want = APP_ALIAS.get(q, q)
        best = None
        for a in self.apps():
            ident = (a.get_id() or '').removesuffix('.desktop').lower()
            names = {flat(a.get_name() or ''), flat(a.get_display_name() or ''), flat(ident), flat(ident.split('.')[-1])}
            score = 3 if flat(want) in names else 2 if want in ident or flat(want) in flat(ident) else \
                1 if len(want) > 2 and any(flat(want) in n for n in names) else 0
            if score and (not best or score > best[0]):
                best = (score, a)
        return best and best[1]

    def running(self, app):
        """앱에 속한 프로세스 중 대표 PID들."""
        ident = (app.get_id() or '').removesuffix('.desktop')
        exe = Path((app.get_executable() or '').strip('"')).name
        snap = ident.split('_')[0] if '_' in ident else None
        found = []
        for p in Path('/proc').glob('[0-9]*'):
            try:
                if p.stat().st_uid != os.getuid() or p.name == str(os.getpid()):
                    continue
                cg = (p / 'cgroup').read_text()
                cg_name = cg.replace('\\x2d', '-').rsplit('/', 1)[-1].strip()
                argv = (p / 'cmdline').read_bytes().split(b'\0')
                base = os.path.basename(argv[0].decode(errors='replace')) if argv[0] else ''
                hit = (f'app-gnome-{ident}-' in cg_name or f'app-{ident}-' in cg_name or f'-{ident}@' in cg_name
                       or (snap and cg_name.startswith(f'snap.{snap}.')) or (base == exe and exe not in ('env', 'sh', 'bash', 'python3', 'snap', 'gjs', 'flatpak')))
                if hit and not any(x.startswith(b'--type=') for x in argv):
                    found.append(int(p.name))
            except (OSError, ValueError):
                pass
        inside = set(found)
        def parent(pid):
            try:
                return int(re.search(r'^PPid:\s+(\d+)', Path(f'/proc/{pid}/status').read_text(), re.M)[1])
            except (OSError, TypeError):
                return 0
        return [pid for pid in found if parent(pid) not in inside]

    def open_app(self, name):
        key = flat(name)
        if key in SITES and not self.match_app(name):
            return self.open_url(SITES[key])
        app = self.match_app(name)
        if not app:
            raise ToolError(L(f'"{name}" doesn\'t seem to be installed on this PC.', f'"{name}" 앱은 이 PC에 안 깔려 있는 것 같아.'))
        title = app.get_display_name()
        if self.running(app):
            self.focus(app)
            return L(f'{title} was already open, so I brought it to the front', f'{title}은(는) 이미 켜져 있어서 앞으로 가져왔음')
        self.launch(app)
        end = time.monotonic() + 15
        while not self.running(app):
            if time.monotonic() > end:
                raise ToolError(L(f'I started {title}, but it didn\'t open within 15 seconds.', f'{title}을(를) 실행했는데 15초가 지나도 켜지지 않았어.'))
            time.sleep(.3)
        time.sleep(1.2)
        return L(f'{title} opened', f'{title} 켜짐')

    @staticmethod
    def clean_env():
        return {k: v for k, v in os.environ.items() if not k.startswith(('VOX_', 'PYTHON', 'OLLAMA', 'TMUX', 'CLAUDE')) and k not in ('VIRTUAL_ENV', 'LD_LIBRARY_PATH')}

    @staticmethod
    def launch(app, uris=()):
        """VOX와 분리해서 실행한다. VOX를 꺼도 켜 둔 앱은 그대로 남는다."""
        proc = subprocess.Popen(['gio', 'launch', app.get_filename(), *uris], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True, env=Desktop.clean_env(), cwd=Path.home())
        try:
            if proc.wait(8):
                raise ToolError(L(f'I couldn\'t start {app.get_display_name()}.', f'{app.get_display_name()} 실행에 실패했어.'))
        except subprocess.TimeoutExpired:
            pass

    def focus(self, app):
        """이미 떠 있는 창을 앞으로. GNOME은 외부 앱의 창 활성화를 막아서, 사람처럼 검색해서 전환한다."""
        now = self.windows.active()
        ident = flat((app.get_id() or '').removesuffix('.desktop'))
        if now and (flat(now[0]) in ident or ident.split('.')[-1] in flat(now[0])):
            return
        self.screen.keys('super')
        time.sleep(.55)
        self.screen.paste(app.get_name())
        time.sleep(.8)
        self.screen.keys('enter')
        time.sleep(.6)

    def close_app(self, name):
        app = self.match_app(name)
        if not app:
            raise ToolError(L(f'I couldn\'t find an app called "{name}".', f'"{name}" 앱을 못 찾았어.'))
        title, pids = app.get_display_name(), self.running(app)
        if not pids:
            raise ToolError(L(f'{title} isn\'t open right now.', f'{title}은(는) 지금 켜져 있지 않아.'))
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        end = time.monotonic() + 6
        while time.monotonic() < end:
            time.sleep(.25)
            if not self.running(app):
                return L(f'{title} closed', f'{title} 꺼짐')
        raise ToolError(L(f'I asked {title} to close, but it\'s still open. It may be asking whether to save.', f'{title}에 종료 요청을 보냈는데 아직 안 꺼졌어. 저장할지 묻는 창이 떠 있을 수 있어.'))

    # ------------------------------------------------ 웹
    def open_url(self, url):
        url = url.strip()
        if not re.match(r'[a-z][a-z0-9+.\-]*:', url, re.I):
            url = SITES.get(flat(url)) or 'https://' + url
        u = urlsplit(url)
        if u.scheme not in ('http', 'https') or not u.hostname or '.' not in u.hostname or u.username or re.search(r'\s', url):
            raise ToolError(L('That isn\'t a web address I can open.', '열 수 있는 웹 주소가 아니야.'))
        app = Gio.AppInfo.get_default_for_uri_scheme('https')
        if not app:
            raise ToolError(L('There\'s no default browser.', '기본 브라우저가 없어.'))
        had = self.running(app)
        self.launch(app, [url])
        time.sleep(1.2 if had else 3.5)
        if had:
            self.focus(app)
        return L(f'Opened {u.hostname} in {app.get_display_name()}', f'{app.get_display_name()}에서 {u.hostname} 열림')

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
            self._player(name, 'Pause')                     # 듣던 것과 겹치지 않게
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
        return bool(now and any(t in flat(now[0]) for t in TERMINALS))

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
        for combo in re.split(r'\s*,\s+|\s+then\s+', keys.strip())[:6]:
            self.screen.keys(combo)
        return L(f'Pressed {keys}', f'{keys} 누름')

    def scroll(self, direction, amount=5):
        self.screen.scroll(max(4, min(40, abs(int(amount or 5)))) * (1 if direction == 'down' else -1))
        return (L('Scrolled down', '아래로') if direction == 'down' else L('Scrolled up', '위로')) + L('', ' 스크롤함')

    def move_mouse(self, dx, dy):
        self.screen.move(max(-4000, min(4000, int(dx))), max(-4000, min(4000, int(dy))))
        return L('Moved the mouse', '마우스를 옮겼음')

    # ------------------------------------------------ 파일
    def folder(self, role):
        path = GLib.get_user_special_dir(getattr(GLib.UserDirectory, 'DIRECTORY_' + role))
        path = Path(path).resolve() if path else self.home
        if path == self.home:
            path = self.home / {'DOWNLOAD': 'Downloads'}.get(role, role.capitalize())
        return path

    def path(self, name, must=True):
        parts = [p.strip() for p in name.strip().strip('"\'').replace('\\', '/').split('/')]
        if parts and parts[0] == '':
            if not Path(name).is_relative_to(self.home):
                raise ToolError(L('I can only work with files in your home folder.', '홈 폴더 안의 파일만 다룰 수 있어.'))
            parts = list(Path(name).relative_to(self.home).parts)
        parts = [p for p in parts if p not in ('', '.', '~')]
        base = self.home
        if parts:
            head = re.sub(r'^the\s+|\s*(폴더|디렉토리|\s(folder|directory))$', '', parts[0], flags=re.I).lower()
            if head in FOLDERS:
                base, parts = self.folder(FOLDERS[head]), parts[1:]
            elif head in ('홈', 'home'):
                parts = parts[1:]
        if any(p.startswith('.') for p in parts):
            raise ToolError(L('I don\'t touch hidden or parent folders.', '숨김 폴더나 상위 폴더는 다루지 않아.'))
        full = base.joinpath(*parts)
        real = full.resolve()
        if not real.is_relative_to(self.home) or any(p.startswith('.') for p in real.relative_to(self.home).parts):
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
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('snap', 'node_modules', '__pycache__', 'Library')
                       and not os.path.islink(os.path.join(root, d))]
            for n in dirs + files:
                if not n.startswith('.') and all(w in flat(n) for w in words):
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
        items = sorted((x for x in p.iterdir() if not x.name.startswith('.')), key=lambda x: -x.lstat().st_mtime)
        if not items:
            return L(f'The {self.show(p)} folder is empty', f'{self.show(p)} 폴더는 비어 있음')
        more = L(f'\n(and {len(items) - 30} more)', f'\n(외 {len(items) - 30}개)') if len(items) > 30 else ''
        return L(f'{len(items)} items in {self.show(p)}, newest first:\n', f'{self.show(p)} 안의 항목 {len(items)}개, 최근 순:\n') + '\n'.join(x.name + ('/' if x.is_dir() else '') for x in items[:30]) + more

    def open_file(self, path):
        p = self.path(path)
        if p.is_file() and (os.access(p, os.X_OK) or p.suffix.lower() in ('.desktop', '.sh', '.py', '.appimage', '.run', '.deb')):
            raise ToolError(L('I don\'t run programs or scripts remotely.', '실행 파일이나 스크립트는 원격으로 실행하지 않아.'))
        app = Gio.File.new_for_path(str(p)).query_default_handler(None) if p.exists() else None
        if not app:
            raise ToolError(L('There\'s no app that can open this file.', '이 파일을 열 앱이 없어.'))
        self.launch(app, [p.as_uri()])
        self.last = p, time.monotonic()
        time.sleep(1.5)
        return L(f'Opened {self.show(p)} ({app.get_display_name()})', f'{self.show(p)} 열림 ({app.get_display_name()})')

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
        if '/' not in path.strip('/'):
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

    def _target(self, src, target):
        d = self.path(target, must=False)
        if d.is_dir():
            d = d / src.name
        elif not d.suffix and src.is_file() and src.suffix:
            d = d.with_name(d.name + src.suffix)
        if d.exists():
            raise ToolError(L(f'{self.show(d)} already exists, so I stopped.', f'{self.show(d)}이(가) 이미 있어서 멈췄어.'))
        d.parent.mkdir(parents=True, exist_ok=True)
        return d

    def move_file(self, source, target):
        s = self.path(source)
        if '/' not in target:
            target = str(s.with_name(target))
        d = self._target(s, target)
        shutil.move(str(s), str(d))
        self.last = d, time.monotonic()
        return L(f'Moved {self.show(s)} → {self.show(d)}', f'{self.show(s)} → {self.show(d)} 옮김')

    def copy_file(self, source, target):
        s = self.path(source)
        d = self._target(s, target)
        if shutil.disk_usage(self.home).free < 2 * (s.stat().st_size if s.is_file() else 1 << 30):
            raise ToolError(L('There isn\'t enough disk space.', '디스크 공간이 부족해.'))
        shutil.copytree(s, d, symlinks=True) if s.is_dir() else shutil.copy2(s, d)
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
        if p == self.home or p in {self.folder(r) for r in FOLDERS.values()}:
            raise ToolError(L('I can\'t throw away a standard folder.', '기본 폴더는 버릴 수 없어.'))
        try:
            Gio.File.new_for_path(str(p)).trash(None)
        except GLib.Error as e:
            raise ToolError(L('I couldn\'t move it to the trash.', '휴지통으로 옮기지 못했어.')) from e
        return L(f'Moved {self.show(p)} to the trash', f'{self.show(p)} 휴지통으로 옮김')

    # ------------------------------------------------ 소리, 미디어, 시스템
    def volume(self, action, percent=0):
        sink = '@DEFAULT_AUDIO_SINK@'
        p = max(0, min(100, int(percent or 0)))
        try:
            if action in ('mute', 'unmute'):
                run(['wpctl', 'set-mute', sink, '1' if action == 'mute' else '0'])
            else:
                run(['wpctl', 'set-mute', sink, '0'])
                value = f'{p}%' if action == 'set' else f'{p or 10}%' + ('+' if action == 'up' else '-')
                run(['wpctl', 'set-volume', '-l', '1.0', sink, value])
            now = run(['wpctl', 'get-volume', sink]).decode()
        except (OSError, subprocess.SubprocessError) as e:
            raise ToolError(L('I couldn\'t change the sound.', '소리 장치를 조절하지 못했어.')) from e
        level = round(float(re.search(r'[\d.]+', now)[0]) * 100)
        return L('the sound is off', '소리를 껐음') if 'MUTED' in now else L(f'the volume is {level}% now', f'소리 크기 지금 {level}%')

    def _player(self, name, method):
        self.screen.bus.call_sync(name, '/org/mpris/MediaPlayer2', 'org.mpris.MediaPlayer2.Player', method, None, None, 0, 2000, None)

    def players(self, only=None):
        """재생할 수 있는 앱들. 지금 재생 중인 것이 앞에 온다."""
        found = []
        for name in self.screen.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'ListNames')[0]:
            if name.startswith('org.mpris.MediaPlayer2.'):
                try:
                    status = self.screen.call(name, '/org/mpris/MediaPlayer2', 'org.freedesktop.DBus.Properties', 'Get',
                                              V('(ss)', ('org.mpris.MediaPlayer2.Player', 'PlaybackStatus')), 1000)[0]
                except GLib.Error:
                    continue
                if only in (None, status):
                    found.append((status != 'Playing', name))
        return [name for _, name in sorted(found)]

    def media(self, action):
        players = self.players()
        if not players:
            raise ToolError(L('Nothing is playing right now.', '지금 재생 중인 노래나 영상이 없어.'))
        try:
            self._player(players[0], {'play': 'Play', 'pause': 'Pause', 'next': 'Next', 'previous': 'Previous'}[action])
        except GLib.Error as e:
            raise ToolError(L('The app that\'s playing didn\'t accept that.', '재생 중인 앱이 그 동작을 받아 주지 않았어.')) from e
        return {'play': L('Playing', '재생함'), 'pause': L('Paused', '멈췄음'), 'next': L('Skipped to the next one', '다음으로 넘김'), 'previous': L('Went back to the previous one', '이전으로 돌아감')}[action]

    def system_info(self):
        mem = dict(re.findall(r'^(\w+):\s+(\d+)', Path('/proc/meminfo').read_text(), re.M))
        total, free = int(mem['MemTotal']) / 1048576, int(mem['MemAvailable']) / 1048576
        disk = shutil.disk_usage(self.home)
        up = float(Path('/proc/uptime').read_text().split()[0])
        out = [time.strftime(L('Current time %Y-%m-%d %H:%M', '현재 시각 %Y-%m-%d %H:%M')), L(f'{free:.1f}GB of memory free (using {total - free:.1f}GB of {total:.0f}GB)', f'메모리 남은 공간 {free:.1f}GB (전체 {total:.0f}GB 중 {total - free:.1f}GB 사용 중)'),
               L(f'{disk.free / 1e9:.0f}GB of disk free / {disk.total / 1e9:.0f}GB total', f'디스크 남은 공간 {disk.free / 1e9:.0f}GB / 전체 {disk.total / 1e9:.0f}GB'),
               L(f'CPU use about {min(100, os.getloadavg()[0] / os.cpu_count() * 100):.0f}%', f'CPU 사용률 약 {min(100, os.getloadavg()[0] / os.cpu_count() * 100):.0f}%'), L(f'On for {int(up // 3600)} h {int(up % 3600 // 60)} min', f'켜진 지 {int(up // 3600)}시간 {int(up % 3600 // 60)}분')]
        try:
            t, used, tot = run(['nvidia-smi', '--query-gpu=temperature.gpu,memory.used,memory.total',
                                '--format=csv,noheader,nounits']).decode().split('\n')[0].split(', ')
            out.append(L(f'Graphics card {float(t):.0f}°C, memory {int(used) / 1024:.1f}GB / {int(tot) / 1024:.0f}GB', f'그래픽카드 온도 {float(t):.0f}도, 메모리 {int(used) / 1024:.1f}GB / {int(tot) / 1024:.0f}GB'))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        for h in Path('/sys/class/hwmon').glob('hwmon*'):
            try:
                if (h / 'name').read_text().strip() in ('k10temp', 'coretemp'):
                    out.append(L(f'CPU {int((h / "temp1_input").read_text()) // 1000}°C', f'CPU 온도 {int((h / "temp1_input").read_text()) // 1000}도'))
            except (OSError, ValueError):
                pass
        return '\n'.join(out)

    def power(self, action):
        cmd = {'shutdown': ['systemctl', 'poweroff'], 'restart': ['systemctl', 'reboot'], 'suspend': ['systemctl', 'suspend'],
               'lock': ['loginctl', 'lock-session']}[action]
        threading.Timer(4 if action != 'lock' else 0, lambda: subprocess.run(cmd, stdin=subprocess.DEVNULL)).start()
        return {'shutdown': L('The PC will shut down soon', '곧 PC가 꺼짐'), 'restart': L('The PC will restart soon', '곧 PC가 다시 시작됨'), 'suspend': L('The PC will go to sleep soon', '곧 절전 상태가 됨'), 'lock': L('Locked the screen', '화면을 잠갔음')}[action]

    # ------------------------------------------------ 위험한 작업인지
    def risk(self, step):
        """승인이 필요하면 사용자에게 물어볼 말을, 아니면 None."""
        do = step['do']
        if do == 'power':
            return {'shutdown': L('Shut down the PC? You\'ll lose me too.', 'PC를 끌까? 끄면 나랑 연결도 끊겨.'), 'restart': L('Restart the PC? You\'ll need to run start.sh again to get me back.', 'PC를 다시 시작할까? 다시 켜져도 start.sh를 실행해야 나를 만날 수 있어.'),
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
            if app and self.running(app) and not any(s in (app.get_id() or '').lower() for s in SAFE_CLOSE):
                return L(f'Close {app.get_display_name()}? Unsaved work could be lost.', f'{app.get_display_name()} 끌까? 저장 안 한 게 있으면 사라질 수 있어.')
        if do == 'open_app' and (app := self.match_app(step['name'])) and any(t in (app.get_id() or '').lower() for t in TERMINALS):
            return L('Open the terminal?', '터미널을 열까?')
        if do in ('type_text', 'press_keys') and self.terminal_active():
            what = step.get('text') or step.get('keys')
            return L(f'A terminal window is in front. Type "{what[:120]}" into it?', f'지금 터미널 창이 앞에 있어. 거기에 "{what[:120]}" 넣을까?')
        if do == 'press_keys' and re.search(r'alt\s*\+\s*f4|delete|ctrl\s*\+\s*q', step['keys'], re.I):
            return L(f'Press {step["keys"]}? It could close a window or delete something.', f'{step["keys"]} 누를까? 창이 닫히거나 뭔가 지워질 수 있어.')
        if do == 'click' and RISKY_WORDS.search(step['target']):
            return L(f'Click "{step["target"]}"?', f'"{step["target"]}" 누를까?')
        return None
