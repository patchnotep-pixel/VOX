"""윈도우 터미널. 진짜 파워셸 창을 하나 띄우고, 그 창의 글자를 그대로 읽고 키를 넣는다.

한 프로그램은 콘솔 하나에만 붙을 수 있어서, 창마다 도우미(이 파일을 --console로 실행한 것)가 하나씩 붙어 대신 읽고 쓴다.
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from .desktop import ToolError
from .lang import L
from .terminal import SHELLS, Terminal

# 이름: (가상 키, 글자, Ctrl·Shift 상태)
KEYS = {'Enter': (13, '\r', 0), 'Escape': (27, '\x1b', 0), 'Up': (0x26, '', 0x100), 'Down': (0x28, '', 0x100), 'C-c': (0x43, '\x03', 8), 'C-u': (27, '\x1b', 0), 'BTab': (9, '\t', 0x10)}


def helper(pid):
    """도우미. 한 줄에 하나씩 부탁을 받아 답한다."""
    from ctypes import wintypes as w
    k = ctypes.WinDLL('kernel32', use_last_error=True)

    class Rect(ctypes.Structure):
        _fields_ = [('left', w.SHORT), ('top', w.SHORT), ('right', w.SHORT), ('bottom', w.SHORT)]

    class Coord(ctypes.Structure):
        _fields_ = [('x', w.SHORT), ('y', w.SHORT)]

    class Info(ctypes.Structure):
        _fields_ = [('size', Coord), ('cursor', Coord), ('look', w.WORD), ('window', Rect), ('most', Coord)]

    class Cell(ctypes.Structure):
        _fields_ = [('ch', w.WCHAR), ('look', w.WORD)]

    class Press(ctypes.Structure):
        _fields_ = [('kind', w.WORD), ('down', w.BOOL), ('repeat', w.WORD), ('vk', w.WORD), ('scan', w.WORD), ('ch', w.WCHAR), ('state', w.DWORD)]
    k.CreateFileW.restype, k.CreateFileW.argtypes = w.HANDLE, (w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE)
    k.CloseHandle.argtypes = (w.HANDLE,)
    k.GetConsoleScreenBufferInfo.argtypes = (w.HANDLE, ctypes.POINTER(Info))
    k.ReadConsoleOutputW.argtypes = (w.HANDLE, ctypes.POINTER(Cell), Coord, Coord, ctypes.POINTER(Rect))
    k.GetConsoleMode.argtypes = (w.HANDLE, ctypes.POINTER(w.DWORD))
    k.WriteConsoleInputW.argtypes = (w.HANDLE, ctypes.POINTER(Press), w.DWORD, ctypes.POINTER(w.DWORD))
    out, into = os.fdopen(os.dup(1), 'w', encoding='utf-8'), os.fdopen(os.dup(0), 'r', encoding='utf-8')       # 붙기 전에 부모와 이야기할 길을 따로 챙긴다
    k.FreeConsole()
    for _ in range(50):
        if k.AttachConsole(pid):
            break
        time.sleep(.1)
    else:
        return
    k.SetConsoleCtrlHandler(None, True)             # Ctrl+C는 셸에게 가야지 도우미가 죽으면 안 된다

    def handle(name):
        return k.CreateFileW(name, 0xC0000000, 3, None, 3, 0, None)

    def read(back):
        h, info = handle('CONOUT$'), Info()
        try:
            if not k.GetConsoleScreenBufferInfo(h, ctypes.byref(info)):
                return ''
            wide, top, end, lines = info.size.x, max(0, info.window.top - back), max(info.window.bottom, info.cursor.y), []
            for y in range(top, end + 1, 16):
                rows = min(16, end + 1 - y)
                cells, area = (Cell * (wide * rows))(), Rect(0, y, wide - 1, y + rows - 1)
                k.ReadConsoleOutputW(h, cells, Coord(wide, rows), Coord(0, 0), ctypes.byref(area))
                for r in range(rows):               # 한글은 두 칸을 쓴다. 뒤 칸(0x200)은 건너뛴다
                    lines.append(''.join(c.ch or ' ' for c in cells[r * wide:(r + 1) * wide] if not c.look & 0x200).rstrip())
            return '\n'.join(lines).strip('\n')
        finally:
            k.CloseHandle(h)

    def write(keys):
        h, done = handle('CONIN$'), w.DWORD()
        try:
            for vk, ch, state in keys:
                if ch == '\x03' and k.GetConsoleMode(h, ctypes.byref(done)) and done.value & 1:
                    k.GenerateConsoleCtrlEvent(0, 0)        # 보통 프로그램은 글자가 아니라 멈추라는 신호를 받아야 멈춘다
                    continue
                pair = (Press * 2)(Press(1, True, 1, vk, 0, ch or '\0', state), Press(1, False, 1, vk, 0, ch or '\0', state))
                k.WriteConsoleInputW(h, pair, 2, ctypes.byref(done))
        finally:
            k.CloseHandle(h)

    def procs():
        ids = (w.DWORD * 64)()
        n = k.GetConsoleProcessList(ids, 64)
        return [i for i in ids[:min(n, 64)] if i != os.getpid()]

    def leave():
        while procs():
            time.sleep(.5)
        os._exit(0)             # 셸이 끝났다. 도우미가 남아 있으면 창이 안 닫힌다
    threading.Thread(target=leave, daemon=True).start()

    while line := into.readline():
        ask = json.loads(line)
        if 'text' in ask:
            got = read(ask['text'])
        elif 'keys' in ask:
            got = write(ask['keys'])
        else:
            got = procs()
        out.write(json.dumps(got) + '\n')
        out.flush()


class Tab:
    """파워셸 창 하나."""

    def __init__(self, env, home):
        # 기본 터미널 앱은 지나간 줄을 넘겨주지 않아서, 늘 같은 콘솔 창에서 연다
        import psutil
        self.window, self.proc = psutil.Popen(['conhost.exe', 'powershell.exe', '-NoLogo', '-ExecutionPolicy', 'RemoteSigned'], env=env, cwd=home), None
        end = time.monotonic() + 10
        while not self.proc and time.monotonic() < end:
            try:
                self.proc = next(iter(self.window.children()), None)
            except psutil.Error:
                break
            time.sleep(.05)
        if not self.proc:
            raise ToolError(L('I couldn\'t open a terminal window.', '터미널 창을 못 열었어.'))
        self.helper = subprocess.Popen([sys.executable, '-m', 'vox', '--console', str(self.proc.pid)], cwd=Path(__file__).resolve().parent.parent,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, encoding='utf-8')
        self.lock = threading.Lock()

    def alive(self):
        return self.proc.is_running() and self.helper.poll() is None

    def ask(self, **what):
        with self.lock:
            try:
                self.helper.stdin.write(json.dumps(what) + '\n')
                self.helper.stdin.flush()
                return json.loads(self.helper.stdout.readline() or 'null')
            except (OSError, ValueError):
                return None

    def program(self):
        """앞에서 도는 프로그램. 셸만 남았으면 셸 이름."""
        import psutil
        names = []
        for pid in self.ask(procs=1) or []:             # 새로 붙은 것이 앞에 온다
            try:
                p = psutil.Process(pid)
                name = p.name().rsplit('.', 1)[0].lower()
                if name in ('node', 'cmd', 'bun', 'python') and pid != self.proc.pid:
                    said = ' '.join(p.cmdline()).lower()
                    name = next((x for x in ('claude', 'codex', 'gemini') if x in said), name)
                if name not in ('conhost', 'openconsole'):
                    names.append((pid, name))
            except psutil.Error:
                pass
        return next((n for pid, n in names if n in ('claude', 'codex', 'gemini')), next((n for pid, n in names if n not in SHELLS), names[0][1] if names else 'powershell'))


class Console(Terminal):
    exe = 'powershell'

    def __init__(self, env, home):
        self.env, self.home, self.tabs, self.at = env, str(home), [], None

    def alive(self):
        self.tabs = [t for t in self.tabs if t.alive()]
        if self.at not in self.tabs:
            self.at = self.tabs[-1] if self.tabs else None
        return bool(self.at)

    def new(self):
        self.at = Tab(self.env, self.home)
        self.tabs.append(self.at)
        end = time.monotonic() + 12
        while time.monotonic() < end and not self.text().strip().endswith('>'):
            time.sleep(.25)

    def open(self):
        if not self.alive():
            self.new()

    def programs(self):
        return [(i, t.program(), t is self.at) for i, t in enumerate(self.tabs)] if self.alive() else []

    def show(self, shell):
        """셸(또는 도는 프로그램)이 있는 창을 고른다. 이미 고른 창이 맞으면 그대로."""
        found = [(not on, i) for i, p, on in self.programs() if (p in SHELLS) == shell]
        if found:
            self.at = self.tabs[min(found)[1]]
        elif shell:
            self.new()
        return bool(found) or shell

    def text(self, back=0):
        return (self.at.ask(text=back) if self.at else '') or ''

    def key(self, *names):
        for n in names:
            self.at.ask(keys=[KEYS.get(n) or (ord(n.upper()) if n.isalnum() else 0, n, 0)])
            time.sleep(.06)

    def paste(self, text):
        units = ' '.join(text.split('\n')).encode('utf-16-le')                    # 줄바꿈은 그 자리에서 실행돼 버려서 한 줄로
        self.at.ask(keys=[(0, chr(int.from_bytes(units[i:i + 2], 'little')), 0) for i in range(0, len(units), 2)])
        time.sleep(.25)
