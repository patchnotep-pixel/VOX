"""리눅스(GNOME)에서 PC를 다루는 부분.

화면과 입력은 GNOME(Mutter)의 RemoteDesktop/ScreenCast D-Bus API를 직접 쓴다.
쓰는 동안 상단 바에 주황색 공유 표시가 뜨고, 거기서 언제든 끊을 수 있다.
"""
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gio, GLib, Gst  # noqa: E402
from PIL import Image  # noqa: E402

from . import desktop, find  # noqa: E402
from .desktop import KEY_ALIAS, Sight, ToolError, flat  # noqa: E402
from .lang import L  # noqa: E402
from .terminal import Tmux  # noqa: E402

V = GLib.Variant
RD, SC = 'org.gnome.Mutter.RemoteDesktop', 'org.gnome.Mutter.ScreenCast'
IDLE_CLOSE = 90     # 마지막 조작 뒤 이만큼 지나면 화면·입력 세션을 닫는다

KEYS = {'ctrl': 29, 'alt': 56, 'shift': 42, 'super': 125, 'tab': 15, 'enter': 28, 'backspace': 14, 'esc': 1,
        'space': 57, 'left': 105, 'right': 106, 'up': 103, 'down': 108, 'home': 102, 'end': 107,
        'pageup': 104, 'pagedown': 109, 'delete': 111, 'insert': 110, 'printscreen': 99,
        '-': 12, '=': 13, '[': 26, ']': 27, ';': 39, "'": 40, '`': 41, '\\': 43, ',': 51, '.': 52, '/': 53}
KEYS.update({f'f{i}': 58 + i for i in range(1, 11)} | {'f11': 87, 'f12': 88})
KEYS.update({c: 2 + i for i, c in enumerate('1234567890')})
for _row, _start in (('qwertyuiop', 16), ('asdfghjkl', 30), ('zxcvbnm', 44)):
    KEYS.update({c: _start + i for i, c in enumerate(_row)})
# 부르는 이름 → .desktop 파일 이름에 들어 있는 낱말
APP_ALIAS = {'파이어폭스': 'firefox', '파폭': 'firefox', '크롬': 'chrome', '크로미움': 'chromium', '계산기': 'calculator',
             '메모장': 'texteditor', '텍스트편집기': 'texteditor', '편집기': 'texteditor', '에디터': 'texteditor',
             '파일': 'nautilus', '파일관리자': 'nautilus', '파일탐색기': 'nautilus', '탐색기': 'nautilus', '설정': 'gnome.settings',
             '터미널': 'ptyxis', '스팀': 'steam', '디스코드': 'discord', '스포티파이': 'spotify', '유니티': 'unityhub',
             '유니티허브': 'unityhub', '시계': 'clocks', '코드': 'code', '비주얼스튜디오코드': 'code', '카카오톡': 'kakaotalk',
             '사진뷰어': 'loupe', '이미지뷰어': 'loupe', '문서뷰어': 'papers', '시스템모니터': 'resources', '앱센터': 'snap-store',
             '로블록스': 'sober|roblox', '로블': 'sober|roblox', 'roblox': 'sober|roblox', '지오메트리대시': 'geometry dash', '챗지피티앱': 'chatgpt', '문자표': 'characters', '리브레오피스': 'libreoffice',
             'calc': 'calculator', 'notepad': 'texteditor', 'notes': 'texteditor', 'editor': 'texteditor', 'gedit': 'texteditor', 'files': 'nautilus', 'filemanager': 'nautilus',
             'fileexplorer': 'nautilus', 'explorer': 'nautilus', 'finder': 'nautilus', 'settings': 'gnome.settings', 'systemsettings': 'gnome.settings', 'terminal': 'ptyxis',
             'clock': 'clocks', 'vscode': 'code', 'visualstudiocode': 'code', 'imageviewer': 'loupe', 'photoviewer': 'loupe', 'documentviewer': 'papers',
             'pdfviewer': 'papers', 'systemmonitor': 'resources', 'taskmanager': 'resources', 'appcenter': 'snap-store', 'appstore': 'snap-store', 'unity': 'unityhub'}
BROWSERS = ('firefox', 'chrome', 'chromium', 'brave', 'edge', 'vivaldi')
# 열기만 해도 프로그램이 실행되거나 설치되는 파일
RUNS = {'.desktop', '.sh', '.bash', '.zsh', '.fish', '.csh', '.py', '.pyw', '.pyc', '.pyz', '.appimage', '.run', '.bin', '.bundle', '.elf', '.out', '.deb', '.rpm', '.snap', '.flatpak', '.flatpakref',
        '.flatpakrepo', '.jar', '.jnlp', '.exe', '.msi', '.bat', '.cmd', '.com', '.scr', '.pif', '.ps1', '.vbs', '.vbe', '.wsf', '.hta', '.lnk', '.reg', '.service', '.apk', '.docm', '.xlsm', '.pptm', '.xlam', '.dotm'}
RUN_KINDS = {'application/x-executable', 'application/x-pie-executable', 'application/x-sharedlib', 'application/x-shellscript', 'application/x-desktop', 'application/x-java-archive', 'application/java-archive', 'application/x-java-jnlp-file',
             'application/x-ms-dos-executable', 'application/x-msdownload', 'application/vnd.microsoft.portable-executable', 'application/x-msi', 'application/x-ms-shortcut', 'application/vnd.appimage', 'application/x-iso9660-appimage',
             'application/vnd.debian.binary-package', 'application/x-deb', 'application/x-rpm', 'application/vnd.flatpak', 'application/vnd.flatpak.ref', 'application/vnd.flatpak.repo', 'application/vnd.snap', 'application/vnd.android.package-archive'}
LAUNCHERS = {'ulauncher', 'albert', 'synapse', 'kupfer', 'rofi', 'wofi', 'cerebro'}
BLIND = {'alacritty', 'kitty', 'foot', 'wezterm-gui', 'xterm', 'urxvt', 'st', 'rio', 'contour', 'terminology'}      # 창 정보를 안 주는 터미널
TERMINALS = ('ptyxis', 'terminal', 'console', 'konsole', 'kgx', 'xterm', 'alacritty', 'kitty', 'ghostty')
# 저장 안 된 작업을 잃을 걱정이 거의 없는 앱은 묻지 않고 끈다
SAFE_CLOSE = ('calculator', 'firefox', 'nautilus', 'settings', 'clocks', 'loupe', 'papers', 'resources', 'spotify',
              'snap-store', 'chrome', 'chromium', 'characters', 'yelp', 'logs')


STEAM = ('.steam/steam', '.local/share/Steam', '.var/app/com.valvesoftware.Steam/.local/share/Steam', 'snap/steam/common/.local/share/Steam')


class Program:
    """메뉴에 없는데 찾아낸 앱. 실행 파일이거나 스팀 게임이다."""

    def __init__(self, name, open, folder=''):
        self.name, self.open, self.folder = name, str(open), str(folder)

    def get_name(self):
        return self.name

    get_display_name = get_name

    def get_id(self):
        return self.open if '://' in self.open else Path(self.open).name

    def get_executable(self):
        return '' if '://' in self.open else self.open

    def should_show(self):
        return True


def run(args, timeout=10, **kw):
    return subprocess.run(args, capture_output=True, timeout=timeout, check=True, stdin=subprocess.DEVNULL, **kw).stdout


# ================================================================ 화면과 입력
class Screen(Sight):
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

    def shell(self):
        """창이 아니라 GNOME 자체가 글자를 받고 있는지: 실행 창(alt+f2)이나 활동 화면. 알아낼 수 없으면 그렇다고 본다."""
        prop = 'org.freedesktop.DBus.Properties'
        try:
            if self.bus.call_sync('org.gnome.Shell', '/org/gnome/Shell', prop, 'Get', V('(ss)', ('org.gnome.Shell', 'OverviewActive')), None, 0, 1000, None).unpack()[0]:
                return True
            if not self.a11y or self.a11y.is_closed():
                self._connect()
            acc = 'org.a11y.atspi.Accessible'
            for name, path in self._ask('org.a11y.atspi.Registry', '/org/a11y/atspi/accessible/root', acc, 'GetChildren'):
                try:
                    if self._ask(name, path, prop, 'Get', V('(ss)', (acc, 'Name'))) == 'gnome-shell':
                        return any(self._ask(wn, wp, acc, 'GetState')[0] >> 1 & 1 for wn, wp in self._ask(name, path, acc, 'GetChildren'))
                except GLib.Error:
                    pass
        except GLib.Error:
            self.a11y = None
        return True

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
class Desktop(desktop.Desktop):
    ALIAS, TERMINALS, SAFE_CLOSE = APP_ALIAS, TERMINALS, SAFE_CLOSE

    def __init__(self, protect=()):
        self.screen = Screen()
        self.windows = Windows(self.screen.bus)
        super().__init__(protect)
        self.dug = []                # 메뉴에는 없지만 찾아낸 앱
        self.terminal = Tmux(self.clean_env(), self.home)
        self.inhibit()

    def inhibit(self):
        """VOX가 켜져 있는 동안 절전과 자동 잠금을 막는다. 종료하면 저절로 풀린다."""
        try:
            self.screen.call('org.gnome.SessionManager', '/org/gnome/SessionManager', 'org.gnome.SessionManager',
                             'Inhibit', V('(susu)', ('vox', 0, L('VOX is waiting for remote requests', 'VOX가 원격 명령을 기다리는 중'), 4 | 8)))
        except GLib.Error:
            pass

    # ------------------------------------------------ 앱
    # ------------------------------------------------ 앱
    def apps(self):
        return [a for a in Gio.AppInfo.get_all() if a.should_show()] + self.dug

    def dig(self, name):
        """메뉴에 없는 스팀 게임, AppImage, 풀어 놓기만 한 프로그램. 받은 파일이 들어가는 폴더는 보지 않는다."""
        wants = find.spellings(name, self.english.get(flat(name), ()))
        homes = [str(self.home / x) for x in STEAM]
        game = find.pick([((n, i, f), [n], '') for n, i, f in find.steam_games([h for h in homes if os.path.isdir(h)], True)], wants)
        if game:
            app = Program(game[0], f'steam://rungameid/{game[1]}', game[2])
        else:
            exe = find.programs([str(self.home / x) for x in ('Applications', 'Apps', 'AppImages', 'Games', '.local/bin', '.local/opt', '.local/share/applications-bin')] + ['/opt', '/usr/games', '/usr/local/bin', '/usr/local/games'], wants, (), seconds=4)
            if not exe:
                return None
            app = Program(find.title(exe.stem), exe)
        self.dug = [a for a in self.dug if a.open != app.open] + [app]
        return app

    def open_app(self, name):
        try:
            return super().open_app(name)
        except ToolError:
            if any(find.bare(w) == 'roblox' for w in find.spellings(name, self.english.get(flat(name), ()))) and not self.match_app(name):
                raise ToolError(L('Roblox isn\'t on this PC. There is no official Roblox app for Linux, but people play it with a free app called Sober, which is on Flathub.', '이 PC에 로블록스가 없어. 리눅스용 공식 로블록스는 없고, 다들 Flathub에 있는 Sober라는 무료 앱으로 해.')) from None
            raise

    def starting(self, app):
        """창이나 본체는 아직 없어도, 켜면서 업데이트부터 하는 앱."""
        first = flat(re.split(r'[\s\-_]', app.get_name() or '')[0])
        for p in Path('/proc').glob('[0-9]*'):
            try:
                if len(first) > 4 and p.stat().st_uid == os.getuid() and flat((p / 'comm').read_text().strip()).startswith(first[:15]):
                    return True
            except OSError:
                pass
        return False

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
                if isinstance(app, Program):
                    if app.folder and any(app.folder + '/' in x.decode(errors='replace') for x in argv[:4]) or not app.folder and app.open in (argv[0].decode(errors='replace'), (argv[1:2] or [b''])[0].decode(errors='replace')):
                        found.append(int(p.name))
                    continue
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

    @staticmethod
    def clean_env():
        return {k: v for k, v in os.environ.items() if not k.startswith(('VOX_', 'PYTHON', 'OLLAMA', 'TMUX', 'CLAUDE')) and k not in ('VIRTUAL_ENV', 'LD_LIBRARY_PATH')}

    @staticmethod
    def launch(app, uris=()):
        """VOX와 분리해서 실행한다. VOX를 꺼도 켜 둔 앱은 그대로 남는다."""
        how = ['gio', 'launch', app.get_filename(), *uris] if not isinstance(app, Program) else ['xdg-open', app.open] if '://' in app.open else [app.open]
        proc = subprocess.Popen(how, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True, env=Desktop.clean_env(), cwd=Path.home())
        try:
            if proc.wait(8):
                raise ToolError(L(f'I couldn\'t start {app.get_display_name()}.', f'{app.get_display_name()} 실행에 실패했어.'))
        except subprocess.TimeoutExpired:
            pass

    def focus(self, app):
        """이미 떠 있는 창을 앞으로. GNOME은 외부 앱의 창 활성화를 막아서, 사람처럼 검색해서 전환한다."""
        if isinstance(app, Program):            # 검색해도 안 나온다
            return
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

    def end(self, app, pids):
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    def browse(self, url):
        app = Gio.AppInfo.get_default_for_uri_scheme('https')
        if not app:
            raise ToolError(L('There\'s no default browser.', '기본 브라우저가 없어.'))
        had = self.running(app)
        self.launch(app, [url])
        time.sleep(1.2 if had else 3.5)
        if had:
            self.focus(app)
        return app.get_display_name()

    # ------------------------------------------------ 파일
    def special(self, role):
        path = GLib.get_user_special_dir(getattr(GLib.UserDirectory, 'DIRECTORY_' + role))
        path = Path(path).resolve() if path else self.home
        if path == self.home:
            path = self.home / {'DOWNLOAD': 'Downloads'}.get(role, role.capitalize())
        return path

    def launcher(self):
        return self.windows.shell() or flat((self.windows.active() or ('',))[0]) in LAUNCHERS

    def unseen(self):
        """접근성 정보를 안 주는 터미널이 켜져 있고, 앞에 있는 창이 무엇인지 모를 때."""
        return not self.windows.active() and any(self.comm(p) in BLIND for p in Path('/proc').glob('[0-9]*'))

    @staticmethod
    def comm(p):
        try:
            return (p / 'comm').read_text().strip() if p.stat().st_uid == os.getuid() else ''
        except OSError:
            return ''

    def runnable(self, p):
        try:
            kind = Gio.content_type_guess(p.name, p.open('rb').read(4096))[0]          # 이름을 바꿔 둔 프로그램은 내용으로 알아본다
        except OSError:
            kind = ''
        return os.access(p, os.X_OK) or p.suffix.lower() in RUNS or kind in RUN_KINDS

    def show_file(self, p):
        app = Gio.File.new_for_path(str(p)).query_default_handler(None) if p.exists() else None
        if not app:
            raise ToolError(L('There\'s no app that can open this file.', '이 파일을 열 앱이 없어.'))
        self.launch(app, [p.as_uri()])
        return app.get_display_name()

    def bin(self, p):
        try:
            Gio.File.new_for_path(str(p)).trash(None)
        except GLib.Error as e:
            raise ToolError(L('I couldn\'t move it to the trash.', '휴지통으로 옮기지 못했어.')) from e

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

    def play_control(self, name, action):
        try:
            self._player(name, {'play': 'Play', 'pause': 'Pause', 'next': 'Next', 'previous': 'Previous'}[action])
        except GLib.Error as e:
            raise ToolError(L('The app that\'s playing didn\'t accept that.', '재생 중인 앱이 그 동작을 받아 주지 않았어.')) from e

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

    def do_power(self, action):
        cmd = {'shutdown': ['systemctl', 'poweroff'], 'restart': ['systemctl', 'reboot'], 'suspend': ['systemctl', 'suspend'],
               'lock': ['loginctl', 'lock-session']}[action]
        subprocess.run(cmd, stdin=subprocess.DEVNULL)
