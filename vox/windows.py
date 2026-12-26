"""윈도우에서 PC를 다루는 부분. 화면은 GDI로 찍고, 마우스와 키보드는 SendInput으로 넣는다.

관리자 권한으로 켠 창에는 윈도우가 입력을 막는다. 화면이 잠겨 있을 때도 마찬가지다.
"""
import asyncio
import ctypes
import json
import os
import re
import subprocess
import threading
import time
import uuid
import winreg
from ctypes import wintypes as w
from pathlib import Path

import psutil
from PIL import ImageGrab

from . import desktop, find
from .console import Console
from .desktop import KEY_ALIAS, Sight, ToolError, flat
from .lang import L

user, kernel, shell = ctypes.WinDLL('user32', use_last_error=True), ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('shell32', use_last_error=True)
QUIET = subprocess.CREATE_NO_WINDOW

VK = {'ctrl': 0x11, 'alt': 0x12, 'shift': 0x10, 'super': 0x5B, 'tab': 9, 'enter': 13, 'backspace': 8, 'esc': 27, 'space': 32, 'left': 0x25, 'up': 0x26,
      'right': 0x27, 'down': 0x28, 'home': 0x24, 'end': 0x23, 'pageup': 0x21, 'pagedown': 0x22, 'delete': 0x2E, 'insert': 0x2D, 'printscreen': 0x2C,
      '-': 0xBD, '=': 0xBB, '[': 0xDB, ']': 0xDD, ';': 0xBA, "'": 0xDE, '`': 0xC0, '\\': 0xDC, ',': 0xBC, '.': 0xBE, '/': 0xBF}
VK.update({f'f{i}': 0x6F + i for i in range(1, 13)} | {c: ord(c.upper()) for c in 'abcdefghijklmnopqrstuvwxyz0123456789'})
FAR = {'super', 'left', 'up', 'right', 'down', 'home', 'end', 'pageup', 'pagedown', 'delete', 'insert', 'printscreen'}       # 확장 키

# 부르는 이름 → 시작 메뉴 앱 ID에 들어 있는 낱말. 여러 개면 앞에서부터 찾는다
APP_ALIAS = {'파이어폭스': 'firefox', '파폭': 'firefox', '크롬': 'chrome', '구글크롬': 'chrome', '엣지': 'msedge', 'edge': 'msedge', 'microsoftedge': 'msedge', '웨일': 'whale', '네이버웨일': 'whale',
             '계산기': 'windowscalculator', 'calculator': 'windowscalculator', 'calc': 'windowscalculator',
             **dict.fromkeys(('메모장', '텍스트편집기', '편집기', '에디터', 'notepad', 'notes', 'texteditor', 'editor'), 'windowsnotepad|\\notepad.exe|notepad'),
             **dict.fromkeys(('파일', '파일관리자', '파일탐색기', '탐색기', 'files', 'filemanager', 'fileexplorer', 'explorer', 'finder'), 'windows.explorer'),
             **dict.fromkeys(('설정', 'settings', 'systemsettings', 'windowssettings'), 'immersivecontrolpanel'),
             **dict.fromkeys(('터미널', 'terminal', 'windowsterminal'), 'windowsterminal|powershell'), '파워쉘': 'powershell', '명령프롬프트': '\\cmd.exe', 'commandprompt': '\\cmd.exe',
             '스팀': 'steam', '디스코드': 'discord', '스포티파이': 'spotify', '유니티': 'unityhub', '유니티허브': 'unityhub', 'unity': 'unityhub', '카카오톡': 'kakaotalk', '카톡': 'kakaotalk',
             '시계': 'windowsalarms', 'clock': 'windowsalarms', 'clocks': 'windowsalarms', '코드': 'visualstudiocode', '비주얼스튜디오코드': 'visualstudiocode', 'vscode': 'visualstudiocode', 'code': 'visualstudiocode',
             **dict.fromkeys(('사진뷰어', '이미지뷰어', '사진앱', 'photos', 'photoviewer', 'imageviewer'), 'windows.photos'), '그림판': 'paint', 'paint': 'paint',
             **dict.fromkeys(('시스템모니터', '작업관리자', 'taskmanager', 'systemmonitor'), 'taskmgr|taskmanager'), **dict.fromkeys(('앱센터', '스토어', 'store', 'appstore', 'microsoftstore'), 'windowsstore')}
EXES = {'windowscalculator': 'calculatorapp', 'immersivecontrolpanel': 'systemsettings', 'windowsterminal': 'windowsterminal', 'windowsnotepad': 'notepad', 'windows.explorer': 'explorer', 'msedge': 'msedge',
        'windows.photos': 'photos', 'microsoft.paint': 'mspaint', 'visualstudiocode': 'code', 'taskmgr': 'taskmgr'}
TERMINALS = ('windowsterminal', 'powershell', 'pwsh', 'cmd', 'conhost', 'openconsole', 'wezterm', 'alacritty', 'mintty')
SAFE_CLOSE = ('calculator', 'firefox', 'chrome', 'msedge', 'whale', 'explorer', 'immersivecontrolpanel', 'windowsalarms', 'photos', 'spotify', 'windowsstore', 'taskmgr')
RUNS = {'.exe', '.bat', '.cmd', '.com', '.ps1', '.psm1', '.vbs', '.vbe', '.js', '.jse', '.wsf', '.wsh', '.msi', '.msp', '.msix', '.appx', '.scr', '.pif', '.cpl', '.lnk', '.url', '.hta', '.reg', '.jar',
        '.py', '.pyw', '.sh', '.inf', '.gadget', '.application', '.appref-ms', '.chm', '.iso', '.img', '.vhd', '.vhdx', '.settingcontent-ms', '.library-ms', '.search-ms', '.xll', '.docm', '.xlsm', '.pptm',
        '.msc', '.msu', '.mst', '.appinstaller', '.msixbundle', '.appxbundle', '.diagcab', '.ws', '.wsc', '.sct', '.shb', '.shs', '.scf', '.vb', '.psd1', '.ps1xml', '.jnlp', '.rdp', '.iqy', '.slk', '.theme', '.themepack',
        '.deskthemepack', '.dotm', '.xltm', '.potm', '.ppam', '.ppsm', '.xlam', '.pyz', '.pyc', '.vsix', '.crx', '.xpi'}
LAUNCHERS = {'explorer', 'searchhost', 'searchapp', 'searchui', 'startmenuexperiencehost', 'shellexperiencehost', 'taskmgr', 'powertoys.powerlauncher', 'microsoft.cmdpal.ui', 'flow.launcher', 'wox', 'listary', 'keypirinha', 'everything'}
PLACES = {'DOCUMENTS': 'FDD39AD0-238F-46AF-ADB4-6C85480369C7', 'DOWNLOAD': '374DE290-123F-4565-9164-39C4925E467B', 'DESKTOP': 'B4BFCC3A-DB2C-424C-B029-7FE99A87C641',
          'PICTURES': '33E28130-4E1E-4676-835A-98395C3BC3BB', 'MUSIC': '4BD8D571-6D19-48D3-BE97-422220080E43', 'VIDEOS': '18989B1D-99B5-455B-841C-AB7C74E4DDFC'}
WEB_NAMES = (('chrome', 'Chrome', 'chrome'), ('firefox', 'Firefox', 'firefox'), ('msedge', 'Edge', 'msedge'), ('whale', 'Whale', 'whale'), ('brave', 'Brave', 'brave'), ('opera', 'Opera', 'opera'), ('vivaldi', 'Vivaldi', 'vivaldi'))


class _Key(ctypes.Structure):
    _fields_ = [('vk', w.WORD), ('scan', w.WORD), ('flags', w.DWORD), ('time', w.DWORD), ('extra', ctypes.c_size_t)]


class _Mouse(ctypes.Structure):
    _fields_ = [('dx', w.LONG), ('dy', w.LONG), ('data', w.DWORD), ('flags', w.DWORD), ('time', w.DWORD), ('extra', ctypes.c_size_t)]


class _Either(ctypes.Union):
    _fields_ = [('key', _Key), ('mouse', _Mouse)]


class _Input(ctypes.Structure):
    _fields_ = [('type', w.DWORD), ('u', _Either)]


class _Trash(ctypes.Structure):
    _fields_ = [('hwnd', w.HWND), ('func', w.UINT), ('src', w.LPCWSTR), ('to', w.LPCWSTR), ('flags', w.WORD), ('aborted', w.BOOL), ('maps', w.LPVOID), ('title', w.LPCWSTR)]


user.SendInput.argtypes = (w.UINT, ctypes.POINTER(_Input), ctypes.c_int)
user.OpenInputDesktop.restype, user.OpenInputDesktop.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)
user.CloseDesktop.argtypes = (w.HANDLE,)
user.GetUserObjectInformationW.argtypes = (w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD))
user.GetForegroundWindow.restype = w.HWND
for _f in ('IsWindowVisible', 'IsIconic', 'SetForegroundWindow', 'GetWindowTextLengthW'):
    getattr(user, _f).argtypes = (w.HWND,)
user.ShowWindow.argtypes = (w.HWND, ctypes.c_int)
user.PostMessageW.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
user.GetWindowTextW.argtypes = user.GetClassNameW.argtypes = (w.HWND, w.LPWSTR, ctypes.c_int)
user.GetWindowThreadProcessId.argtypes = (w.HWND, ctypes.POINTER(w.DWORD))
_EACH = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user.EnumWindows.argtypes = (_EACH, w.LPARAM)
user.GetWindowLongW.argtypes, user.GetWindow.argtypes, user.GetWindow.restype = (w.HWND, ctypes.c_int), (w.HWND, w.UINT), w.HWND
dwm, rights = ctypes.WinDLL('dwmapi'), ctypes.WinDLL('advapi32')
dwm.DwmGetWindowAttribute.argtypes = (w.HWND, w.DWORD, w.LPVOID, w.DWORD)
kernel.OpenProcess.restype, kernel.OpenProcess.argtypes, kernel.CloseHandle.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.DWORD), (w.HANDLE,)
rights.OpenProcessToken.argtypes = (w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE))
rights.GetTokenInformation.argtypes = (w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD))
shell.SHFileOperationW.argtypes = (ctypes.POINTER(_Trash),)
shell.SHGetKnownFolderPath.argtypes = (ctypes.c_char_p, w.DWORD, w.HANDLE, ctypes.POINTER(ctypes.c_void_p))


def sharp():
    """화면 배율이 125%여도 좌표가 진짜 픽셀과 맞게."""
    try:
        user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        user.SetProcessDPIAware()


def admin(pid):
    """관리자 권한으로 켜진 프로그램인지. 윈도우는 보통 프로그램이 거기에 보낸 입력을 말없이 버린다."""
    proc, token, high, n = kernel.OpenProcess(0x1000, False, pid), w.HANDLE(), w.DWORD(), w.DWORD()
    if not proc:
        return False
    try:
        if not rights.OpenProcessToken(proc, 8, ctypes.byref(token)):
            return True
        rights.GetTokenInformation(token, 20, ctypes.byref(high), 4, ctypes.byref(n))
        kernel.CloseHandle(token)
        return bool(high.value)
    finally:
        kernel.CloseHandle(proc)


# ================================================================ 화면과 입력
class Screen(Sight):
    def __init__(self):
        sharp()
        self.lock, self.rest = threading.RLock(), [0., 0.]
        self.size = (user.GetSystemMetrics(0), user.GetSystemMetrics(1))

    def locked(self):
        desk = user.OpenInputDesktop(0, False, 1)
        if not desk:
            return True
        name, need = ctypes.create_unicode_buffer(64), w.DWORD()
        user.GetUserObjectInformationW(desk, 2, name, ctypes.sizeof(name), ctypes.byref(need))
        user.CloseDesktop(desk)
        return name.value not in ('Default', '')

    def open(self):
        if self.locked():
            raise ToolError(L('The PC screen is locked, so I can\'t use the screen or mouse right now. Unlock it on the PC.', 'PC 화면이 잠겨 있어서 지금은 화면이나 마우스를 쓸 수 없어. PC에서 잠금을 풀어 줘.'))

    def typing(self):
        pid = w.DWORD()
        user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(pid))
        if pid.value and admin(pid.value) and not admin(os.getpid()):
            raise ToolError(L('The window in front runs as administrator, so Windows won\'t let me type or click there.', '앞에 있는 창이 관리자 권한으로 켜져 있어서, 윈도우가 내 손을 막아.'))

    def send(self, *events):
        self.open()
        pack = (_Input * len(events))(*events)
        if user.SendInput(len(events), pack, ctypes.sizeof(_Input)) != len(events):
            raise ToolError(L('Windows didn\'t accept the input. The window in front may be running as administrator.', '윈도우가 입력을 받아 주지 않았어. 앞에 있는 창이 관리자 권한으로 켜져 있을 수 있어.'))

    @staticmethod
    def _key(vk, up=False, far=False):
        return _Input(1, _Either(key=_Key(vk, user.MapVirtualKeyW(vk, 0), (2 if up else 0) | (1 if far else 0), 0, 0)))

    @staticmethod
    def _mouse(flags, dx=0, dy=0, data=0):
        return _Input(0, _Either(mouse=_Mouse(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)))

    def keys(self, combo):
        names = []
        for part in re.split(r'\s*\+\s*', combo.strip().lower()):
            part = KEY_ALIAS.get(part, part)
            if part not in VK:
                raise ToolError(L(f'I don\'t know the "{part}" key.', f'"{part}" 키는 몰라.'))
            names.append(part)
        self.typing()
        with self.lock:
            down = []
            try:
                for n in names:
                    self.send(self._key(VK[n], far=n in FAR))
                    down.append(n)
                    time.sleep(.012)
            finally:                        # 중간에 막혀도 Ctrl 같은 키가 눌린 채로 남지 않게
                for n in reversed(down):
                    self.send(self._key(VK[n], True, n in FAR))
        time.sleep(.06)

    def paste(self, text, terminal=False):
        """글자를 그대로 넣는다. 한/영 상태와 상관없고, 클립보드도 건드리지 않는다."""
        self.typing()
        with self.lock:
            for part in re.split(r'(\n)', text.replace('\r\n', '\n')):
                if part == '\n':
                    self.keys('enter')
                    continue
                units = part.encode('utf-16-le')
                codes = [int.from_bytes(units[i:i + 2], 'little') for i in range(0, len(units), 2)]
                for i in range(0, len(codes), 40):
                    self.send(*(_Input(1, _Either(key=_Key(0, c, 4 | up, 0, 0))) for c in codes[i:i + 40] for up in (0, 2)))
                    time.sleep(.01)
            time.sleep(.15)

    # ---------------------------------------------------- 마우스
    def point(self, x, y):
        self.open()
        self.typing()
        for dx, wait in ((6, .06), (2, .06), (0, .14)):
            user.SetCursorPos(int(x) - dx, int(y))
            self.send(self._mouse(1))
            time.sleep(wait)

    def move(self, dx, dy):
        self.open()
        at = w.POINT()
        user.GetCursorPos(ctypes.byref(at))         # SendInput으로 옮기면 마우스 가속 때문에 거리가 달라진다
        user.SetCursorPos(at.x + int(dx), at.y + int(dy))
        self.send(self._mouse(1))

    def button(self, which='left'):
        down, up = (8, 16) if which == 'right' else (2, 4)
        for _ in range(2 if which == 'double' else 1):
            for flag in (down, up):
                self.send(self._mouse(flag))
                time.sleep(.03)
            time.sleep(.05)

    # ---------------------------------------------------- 폰으로 조종할 때. 바로바로 움직인다
    @staticmethod
    def known(key):
        return key in VK

    def wake(self):
        self.open()

    def at(self, x, y):
        self.open()
        user.SetCursorPos(int(x), int(y))
        self.send(self._mouse(1))

    def press(self, which, down):
        self.send(self._mouse({'left': (2, 4), 'right': (8, 16), 'middle': (32, 64)}[which][not down]))

    def roll(self, dx, dy, end=False):
        """화면의 점만큼 굴린다. 휠 한 칸(120)이 100점쯤이다. 모자란 만큼은 모아 둔다."""
        for n, (d, flag, sign) in enumerate(((dx, 0x1000, 1), (dy, 0x800, -1))):
            self.rest[n] += d * 1.2
            if step := int(self.rest[n] / 30) * 30:
                self.rest[n] -= step
                self.send(self._mouse(flag, data=sign * step))
        if end:
            self.rest = [0., 0.]

    def tap(self, name, times=1, *also):
        self.typing()
        with self.lock:
            for _ in range(times):
                self.send(*(self._key(VK[n], up, n in FAR) for up in (False, True) for n in ((*also, name) if not up else (name, *also[::-1]))))
                time.sleep(.004)

    def write(self, text, terminal=False):
        self.paste(text)

    def give_back(self):
        pass

    def scroll(self, steps):
        for _ in range(abs(steps)):
            self.send(self._mouse(0x800, data=-120 if steps > 0 else 120))
            time.sleep(.025)

    # ---------------------------------------------------- 캡처
    def shot(self):
        with self.lock:
            self.open()
            try:
                image = ImageGrab.grab().convert('RGB')
            except OSError as e:
                raise ToolError(L('I couldn\'t capture the screen.', '화면을 가져오지 못했어.')) from e
            self.size = image.size
            return image


# ================================================================ 창 정보
class Windows:
    @staticmethod
    def exe(pid):
        try:
            return psutil.Process(pid).name().rsplit('.', 1)[0].lower()
        except psutil.Error:
            return ''

    def all(self):
        """[(창, 프로세스, 실행 파일 이름, 창 종류, 제목)] 보이는 창만."""
        found = []

        def each(hwnd, _):
            size = user.GetWindowTextLengthW(hwnd)
            if size and user.IsWindowVisible(hwnd):
                title, kind, pid = ctypes.create_unicode_buffer(size + 1), ctypes.create_unicode_buffer(128), w.DWORD()
                user.GetWindowTextW(hwnd, title, size + 1)
                user.GetClassNameW(hwnd, kind, 128)
                user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                hidden = w.DWORD()                  # 잠든 스토어 앱의 창은 보인다고 하면서 가려져 있다
                dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(hidden), 4)
                if kind.value not in ('Progman', 'WorkerW', 'Shell_TrayWnd') and not hidden.value:
                    found.append((hwnd, pid.value, kind.value, title.value))
            return True
        user.EnumWindows(_EACH(each), 0)
        return [(h, p, self.exe(p), k, t) for h, p, k, t in found]

    @staticmethod
    def main(hwnd):
        """작업 표시줄에 나오는 진짜 창인지. 안내 풍선이나 도구 창이면 아니다."""
        style = user.GetWindowLongW(hwnd, -20)
        return bool(style & 0x40000) or not style & 0x80 and not user.GetWindow(hwnd, 4)

    def list(self):
        """[(앱, 창 제목, 활성 여부)]"""
        front = user.GetForegroundWindow()
        return [(e, t, h == front) for h, _, e, _, t in self.all()]

    def active(self):
        return next(((a, t) for a, t, on in self.list() if on), None)


class AppEntry:
    """켤 수 있는 앱 하나. 시작 메뉴에 있으면 ident가 앱 ID이고, 다른 데서 찾았으면 open이 탐색기에게 줄 파일이나 주소다."""

    def __init__(self, name, ident, exe='', open=''):
        self.name, self.ident, self.exe, self.open = name, ident, exe, open

    def get_id(self):
        return self.ident

    def get_name(self):
        return self.name

    get_display_name = get_name


# 시작 메뉴의 앱과, 시작 메뉴·바탕화면 바로가기가 진짜로 가리키는 파일. 파일이 없어진 바로가기를 켜면 윈도우가 찾는 창을 띄우기 때문에 미리 거른다
MENU = r"""[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'; $s=New-Object -ComObject WScript.Shell
$f=foreach($n in 'Programs','CommonPrograms','Desktop','CommonDesktopDirectory'){[Environment]::GetFolderPath($n)}
$l=foreach($d in $f){if($d){Get-ChildItem -LiteralPath $d -Recurse -Depth 4 -File | Where-Object {$_.Extension -in '.lnk','.url'} | Select-Object -First 600 | ForEach-Object{$t=[string]$s.CreateShortcut($_.FullName).TargetPath; [pscustomobject]@{n=$_.BaseName;p=$_.FullName;t=$t;ok=(-not $t) -or ($t -match '^[a-z][a-z0-9+.-]+://') -or (Test-Path -LiteralPath $t)}}}}
@{apps=@(Get-StartApps | Select-Object Name,AppID);links=@($l)} | ConvertTo-Json -Compress -Depth 4"""


# ================================================================ 도구
class Desktop(desktop.Desktop):
    ALIAS, TERMINALS, SAFE_CLOSE = APP_ALIAS, TERMINALS, SAFE_CLOSE

    def __init__(self, protect=()):
        super().__init__(protect)
        self.screen, self.windows = Screen(), Windows()
        self.terminal = Console(self.clean_env(), self.home)
        self.menu, self.menu_at, self.menu_lock, self.dug = [], -1e9, threading.Lock(), []
        threading.Thread(target=self.apps, daemon=True).start()
        threading.Thread(target=self.stay_awake, daemon=True).start()

    @staticmethod
    def stay_awake():
        """VOX가 켜져 있는 동안 절전과 자동 잠금을 막는다. 종료하면 저절로 풀린다."""
        while True:
            kernel.SetThreadExecutionState(0x80000003)
            time.sleep(50)

    @staticmethod
    def clean_env():
        return {k: v for k, v in os.environ.items() if not k.upper().startswith(('VOX_', 'PYTHON', 'OLLAMA', 'CLAUDE', 'SSL_CERT'))}

    # ------------------------------------------------ 앱
    def apps(self):
        with self.menu_lock:
            if time.monotonic() - self.menu_at > 90 or not self.menu:
                try:
                    out = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', MENU], capture_output=True, timeout=40, stdin=subprocess.DEVNULL, creationflags=QUIET).stdout
                    found = json.loads(out.decode('utf-8-sig', 'replace') or '{}')
                    self.menu = [AppEntry(*x) for x in find.tidy(found.get('apps') or [], found.get('links') or [], self.games(), self.known)]
                    self.menu_at = time.monotonic()
                except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
                    pass
            return self.menu + self.dug

    @staticmethod
    def known(guid):
        """앱 ID 앞에 붙은 {…}가 가리키는 폴더."""
        out = ctypes.c_void_p()
        try:
            if shell.SHGetKnownFolderPath(uuid.UUID(guid).bytes_le, 0, None, ctypes.byref(out)) == 0:
                path = ctypes.wstring_at(out.value)
                ctypes.WinDLL('ole32').CoTaskMemFree(out)
                return path
        except ValueError:
            pass
        return ''

    @staticmethod
    def value(root, key, name):
        try:
            with winreg.OpenKey(root, key) as k:
                return str(winreg.QueryValueEx(k, name)[0])
        except OSError:
            return ''

    def games(self):
        """스팀과 에픽게임즈에 깔린 게임 [(이름, 켤 주소나 파일)]."""
        steam = self.value(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath')
        data = os.environ.get('ProgramData', r'C:\ProgramData')
        return [(n, f'steam://rungameid/{i}') for n, i in find.steam_games([steam] if steam else [])] + find.epic_games(data + r'\Epic\EpicGamesLauncher\Data\Manifests')

    def installed(self, wants):
        """설정의 "설치된 앱" 목록에서 찾는다."""
        rows = []
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for base in (r'Software\Microsoft\Windows\CurrentVersion\Uninstall', r'Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'):
                try:
                    with winreg.OpenKey(root, base) as k:
                        for i in range(winreg.QueryInfoKey(k)[0]):
                            key = base + '\\' + winreg.EnumKey(k, i)
                            if name := self.value(root, key, 'DisplayName'):
                                rows.append((name, self.value(root, key, 'DisplayIcon').rsplit(',', 1)[0].strip('" '), self.value(root, key, 'InstallLocation').strip('" ')))
                except OSError:
                    continue
        row = find.pick([(r, [r[0]], '') for r in rows], wants, 45)
        if not row:
            return None
        icon = Path(row[1]) if row[1] else None
        if icon and icon.suffix.lower() == '.exe' and icon.is_file() and not find.NEVER.search(icon.name):
            return row[0], icon
        exe = row[2] and find.programs([row[2]], [*wants, row[0]], depth=3, seconds=3, any_name=True)
        return (row[0], exe) if exe else None

    def dig(self, name):
        wants = find.spellings(name, self.english.get(flat(name), ()))
        got = self.installed(wants)
        if not got:
            env, homes = os.environ.get, []
            for v in ('LOCALAPPDATA', 'APPDATA', 'ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432'):
                homes += [env(v)] if env(v) else []
            homes += [str(Path(env('LOCALAPPDATA', '')) / 'Programs')]
            for d in 'CDEFGH':
                homes += [f'{d}:\\{x}' for x in ('Games', 'Riot Games', 'XboxGames', 'SteamLibrary\\steamapps\\common', 'Program Files', 'Program Files (x86)', '게임', 'Nexon', 'Neople')]
            exe = find.programs(dict.fromkeys(homes), wants)
            got = (find.title(exe.stem), exe) if exe else None
        if not got:
            return None
        title, exe = got
        app = AppEntry(title, str(exe), str(exe), str(exe))
        self.dug = [a for a in self.dug if a.ident != app.ident] + [app]
        return app

    def stuck(self, app):
        """"바로 가기에 문제가 있습니다" 같은 탐색기의 창을 닫는다."""
        for win in self.windows.all():
            if win[2] == 'explorer' and win[3] == '#32770' and re.search(r'바로 ?가기|shortcut', win[4], re.I):
                user.PostMessageW(win[0], 0x10, 0, 0)
                self.menu = [a for a in self.menu if a is not app]
                return True
        return False

    def starting(self, app):
        first = flat(re.split(r'[\s\-_]', app.get_name())[0])
        exe = Path(app.exe).stem.lower() if app.exe else ''
        for p in psutil.process_iter(['name']):
            n = flat((p.info['name'] or '').rsplit('.', 1)[0])
            if n and (n == flat(exe) or len(first) > 4 and n.startswith(first)):
                return True
        return False

    def shown(self, app):
        """이 앱의 창들."""
        ident, name = app.get_id().lower(), flat(app.get_name())
        exe = next((v for k, v in EXES.items() if k in ident), Path(app.exe).stem.lower() if app.exe.lower().endswith('.exe') else ident.rsplit('\\', 1)[-1].removesuffix('.exe') if ident.endswith('.exe') else '')
        out = []
        for win in self.windows.all():
            _, _, e, kind, title = win
            if exe == 'explorer' or e == 'explorer':
                hit = exe == e and kind == 'CabinetWClass'
            else:
                hit = bool(e) and (e == exe or flat(e) == name) or e == 'applicationframehost' and flat(title) == name or len(name) > 2 and re.search(r'(^|[-–—|] )' + re.escape(app.get_name()) + r'$', title, re.I)
            if hit:
                out.append(win)
        return [x for x in out if self.windows.main(x[0])] or out

    def running(self, app):
        return sorted({win[1] for win in self.shown(app)})

    def launch(self, app, uris=()):
        """탐색기에게 켜 달라고 한다. 그래서 VOX를 꺼도 켜 둔 앱은 그대로 남는다."""
        subprocess.Popen(['explorer.exe', app.open or 'shell:AppsFolder\\' + app.get_id()], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.clean_env(), cwd=self.home)

    def front(self, hwnd):
        if user.GetForegroundWindow() == hwnd:
            return
        if user.IsIconic(hwnd):
            user.ShowWindow(hwnd, 9)
        self.screen.send(self.screen._key(VK['alt']), self.screen._key(VK['alt'], True))        # 방금 키를 누른 프로그램만 창을 앞으로 가져올 수 있다
        user.SetForegroundWindow(hwnd)
        time.sleep(.4)

    def focus(self, app):
        wins = self.shown(app)
        if wins:
            self.front(wins[0][0])

    def appeared(self, app):
        wins = self.shown(app)                   # 대화 창이 앞에 있으면 새 창이 그 뒤에 뜨기도 한다
        if wins and user.GetForegroundWindow() not in [x[0] for x in wins]:
            self.front(wins[0][0])

    def end(self, app, pids):
        for win in self.shown(app):
            user.PostMessageW(win[0], 0x10, 0, 0)         # 닫기 단추를 누른 것과 같다. 저장할지 물을 기회를 준다

    def browse(self, url):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice') as k:
                kind = winreg.QueryValueEx(k, 'ProgId')[0].lower()
        except OSError:
            kind = ''
        name, exe = next(((n, e) for key, n, e in WEB_NAMES if key in kind), ('Edge', 'msedge') if 'edge' in kind else (L('the browser', '브라우저'), ''))
        had = [x for x in self.windows.all() if exe and x[2] == exe]
        try:
            os.startfile(url)
        except OSError as e:
            raise ToolError(L('There\'s no default browser.', '기본 브라우저가 없어.')) from e
        time.sleep(1.2 if had else 3.5)
        wins = [x for x in self.windows.all() if exe and x[2] == exe and self.windows.main(x[0])]
        if wins:
            self.front(wins[0][0])
        return name

    # ------------------------------------------------ 파일
    @staticmethod
    def secret(part):
        return part.startswith(('.', '$', '~$')) or part.lower() in ('appdata', 'ntuser.dat', 'desktop.ini', 'thumbs.db') or ':' in part or part.lower().startswith('ntuser.')

    def special(self, role):
        out = ctypes.c_void_p()
        if shell.SHGetKnownFolderPath(uuid.UUID(PLACES[role]).bytes_le, 0, None, ctypes.byref(out)) == 0:
            path = Path(ctypes.wstring_at(out.value))
            ctypes.WinDLL('ole32').CoTaskMemFree(out)
            if path.is_relative_to(self.home):
                return path
        return self.home / {'DOWNLOAD': 'Downloads'}.get(role, role.capitalize())

    def launcher(self):
        """실행 창, 시작 메뉴, 작업 표시줄, 탐색기의 주소창. 창이 하나도 안 잡히면 바탕화면이라 역시 실행될 수 있다."""
        now = self.windows.active()
        return not now or not now[0] or flat(now[0]) in LAUNCHERS

    def runnable(self, p):
        return p.suffix.lower() in RUNS or p.suffix.lower() in os.environ.get('PATHEXT', '').lower().split(';')

    def show_file(self, p):
        had, before = {(x[0], x[4]) for x in self.windows.all()}, user.GetForegroundWindow()
        try:
            os.startfile(p)
        except OSError as e:
            raise ToolError(L('There\'s no app that can open this file.', '이 파일을 열 앱이 없어.')) from e
        end = time.monotonic() + 2.5
        while time.monotonic() < end:             # 새로 뜬 창이나 제목이 바뀐 창(새 탭)이 뒤에 있으면 앞으로
            time.sleep(.25)
            if user.GetForegroundWindow() not in (before, 0, None):
                break
            new = [x for x in self.windows.all() if (x[0], x[4]) not in had and x[2] != 'vox' and self.windows.main(x[0])]
            if new:
                self.front(new[0][0])
                break
        return ''

    def bin(self, p):
        names = ctypes.create_unicode_buffer(str(p) + '\0')
        job = _Trash(None, 3, ctypes.cast(names, w.LPCWSTR), None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)      # 휴지통에 못 들어갈 만큼 크면 지우지 않고 PC에서 묻는다
        if shell.SHFileOperationW(ctypes.byref(job)) or job.aborted or p.exists():
            raise ToolError(L('I couldn\'t move it to the trash.', '휴지통으로 옮기지 못했어.'))

    # ------------------------------------------------ 소리, 미디어, 시스템
    def volume(self, action, percent=0):
        p = max(0, min(100, int(percent or 0)))
        try:
            import comtypes
            comtypes.CoInitialize()
            from pycaw.pycaw import AudioUtilities
            sink = AudioUtilities.GetSpeakers().EndpointVolume
            if action in ('mute', 'unmute'):
                sink.SetMute(action == 'mute', None)
            else:
                sink.SetMute(False, None)
                now = sink.GetMasterVolumeLevelScalar()
                sink.SetMasterVolumeLevelScalar(max(0., min(1., p / 100 if action == 'set' else now + (p or 10) / 100 * (1 if action == 'up' else -1))), None)
            level, muted = round(sink.GetMasterVolumeLevelScalar() * 100), sink.GetMute()
        except Exception as e:                      # 소리 장치가 없으면 COM이 갖가지 오류를 낸다
            raise ToolError(L('I couldn\'t change the sound.', '소리 장치를 조절하지 못했어.')) from e
        return L('the sound is off', '소리를 껐음') if muted else L(f'the volume is {level}% now', f'소리 크기 지금 {level}%')

    def level(self):
        """(소리 크기, 꺼 두었는지)"""
        try:
            import comtypes
            comtypes.CoInitialize()
            from pycaw.pycaw import AudioUtilities
            sink = AudioUtilities.GetSpeakers().EndpointVolume
            return round(sink.GetMasterVolumeLevelScalar() * 100), bool(sink.GetMute())
        except Exception as e:                      # 소리 장치가 없으면 COM이 갖가지 오류를 낸다
            raise ToolError(L('I couldn\'t change the sound.', '소리 장치를 조절하지 못했어.')) from e

    @staticmethod
    def _sessions():
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

        async def ask():
            return list((await Manager.request_async()).get_sessions())
        return asyncio.run(ask())

    def players(self, only=None):
        """재생할 수 있는 앱들. 지금 재생 중인 것이 앞에 온다."""
        try:
            found = [({4: 'Playing', 5: 'Paused'}.get(int(s.get_playback_info().playback_status), 'Stopped'), s.source_app_user_model_id) for s in self._sessions()]
        except Exception:
            return []
        return [n for s, n in sorted(found, key=lambda x: x[0] != 'Playing') if only in (None, s)]

    def play_control(self, name, action):
        async def press(s):
            return await getattr(s, {'play': 'try_play_async', 'pause': 'try_pause_async', 'next': 'try_skip_next_async', 'previous': 'try_skip_previous_async'}[action])()
        try:
            done = any(asyncio.run(press(s)) for s in self._sessions() if s.source_app_user_model_id == name)
        except Exception:
            done = False
        if not done:
            raise ToolError(L('The app that\'s playing didn\'t accept that.', '재생 중인 앱이 그 동작을 받아 주지 않았어.'))

    def system_info(self):
        mem, disk, cpu, up = psutil.virtual_memory(), psutil.disk_usage(str(self.home)), psutil.cpu_percent(.3), time.time() - psutil.boot_time()
        out = [time.strftime(L('Current time %Y-%m-%d %H:%M', '현재 시각 %Y-%m-%d %H:%M')),
               L(f'{mem.available / 2**30:.1f}GB of memory free (using {(mem.total - mem.available) / 2**30:.1f}GB of {mem.total / 2**30:.0f}GB)', f'메모리 남은 공간 {mem.available / 2**30:.1f}GB (전체 {mem.total / 2**30:.0f}GB 중 {(mem.total - mem.available) / 2**30:.1f}GB 사용 중)'),
               L(f'{disk.free / 1e9:.0f}GB of disk free / {disk.total / 1e9:.0f}GB total', f'디스크 남은 공간 {disk.free / 1e9:.0f}GB / 전체 {disk.total / 1e9:.0f}GB'),
               L(f'CPU use about {cpu:.0f}%', f'CPU 사용률 약 {cpu:.0f}%'), L(f'On for {int(up // 3600)} h {int(up % 3600 // 60)} min', f'켜진 지 {int(up // 3600)}시간 {int(up % 3600 // 60)}분')]
        try:
            t, used, tot = subprocess.run(['nvidia-smi', '--query-gpu=temperature.gpu,memory.used,memory.total', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=8,
                                          stdin=subprocess.DEVNULL, creationflags=QUIET).stdout.split('\n')[0].split(', ')
            out.append(L(f'Graphics card {float(t):.0f}°C, memory {int(used) / 1024:.1f}GB / {int(tot) / 1024:.0f}GB', f'그래픽카드 온도 {float(t):.0f}도, 메모리 {int(used) / 1024:.1f}GB / {int(tot) / 1024:.0f}GB'))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        return '\n'.join(out)

    def do_power(self, action):
        if action == 'lock':
            user.LockWorkStation()
        elif action == 'suspend':
            ctypes.WinDLL('PowrProf').SetSuspendState(False, False, False)
        else:
            subprocess.run(['shutdown', '/s' if action == 'shutdown' else '/r', '/t', '0'], stdin=subprocess.DEVNULL, creationflags=QUIET)
