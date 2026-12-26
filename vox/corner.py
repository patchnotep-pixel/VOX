"""윈도우의 데스크탑 모드: 구석의 작은 복스, 바탕화면의 작은 집, 대화 창. 창은 윈도우 폼이고 안은 WebView2다. 어디에 있고 어떻게 움직이는지는 nook.py가 정한다.

비치는 창은 눌러도 모두 아래로 지나간다. 마우스가 복스 위에 왔을 때만 잠깐 눌리는 창이 된다.
자리는 모두 배율을 뺀 값(웹 페이지의 px)으로 적고, 윈도우에 말할 때만 배율을 곱한다.
"""
import ctypes as C
import json
import os
import sys
import tempfile
import threading
import time
import traceback
from ctypes import wintypes as w
from pathlib import Path

user, dwm, gdi, shell = (C.WinDLL(n, use_last_error=True) for n in ('user32', 'dwmapi', 'gdi32', 'shell32'))
user.SetProcessDpiAwarenessContext.argtypes = [C.c_void_p]
user.SetProcessDpiAwarenessContext(C.c_void_p(-2))              # 창을 하나라도 만들기 전에. 모든 모니터를 한 배율로 센다
for name, back, args in (('SetWindowPos', w.BOOL, [w.HWND, w.HWND, C.c_int, C.c_int, C.c_int, C.c_int, w.UINT]), ('GetWindowLongPtrW', C.c_ssize_t, [w.HWND, C.c_int]),
                         ('SetWindowLongPtrW', C.c_ssize_t, [w.HWND, C.c_int, C.c_ssize_t]), ('ShowWindow', w.BOOL, [w.HWND, C.c_int]), ('GetWindowRect', w.BOOL, [w.HWND, C.c_void_p]),
                         ('SetLayeredWindowAttributes', w.BOOL, [w.HWND, w.DWORD, C.c_ubyte, w.DWORD]), ('GetForegroundWindow', w.HWND, []), ('SetForegroundWindow', w.BOOL, [w.HWND]),
                         ('GetWindow', w.HWND, [w.HWND, w.UINT]), ('FindWindowW', w.HWND, [w.LPCWSTR, w.LPCWSTR]), ('FindWindowExW', w.HWND, [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR]),
                         ('IsWindow', w.BOOL, [w.HWND]), ('IsWindowVisible', w.BOOL, [w.HWND]), ('GetAsyncKeyState', C.c_short, [C.c_int]), ('GetAncestor', w.HWND, [w.HWND, w.UINT]),
                         ('CreateWindowExW', w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, C.c_int, C.c_int, C.c_int, C.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID])):
    f = getattr(user, name)
    f.restype, f.argtypes = back, args
gdi.CreateRectRgn.restype = user.MonitorFromPoint.restype = user.SetThreadDpiAwarenessContext.restype = C.c_void_p
user.MonitorFromPoint.argtypes, user.SetThreadDpiAwarenessContext.argtypes = [w.POINT, w.DWORD], [C.c_void_p]

import clr  # noqa: E402
import webview  # noqa: E402

LIB = Path(webview.__file__).parent / 'lib'
os.environ['PATH'] += f';{LIB / "runtimes/win-x64/native"}'
for part in ('System.Windows.Forms', 'System.Drawing', str(LIB / 'Microsoft.Web.WebView2.Core.dll'), str(LIB / 'Microsoft.Web.WebView2.WinForms.dll')):
    clr.AddReference(part)
import System.Windows.Forms as F  # noqa: E402
from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2  # noqa: E402
from System.Drawing import ColorTranslator, Color, Icon, Size  # noqa: E402
from System.Drawing.Imaging import ImageFormat  # noqa: E402
from System.Threading import ApartmentState, Thread, ThreadStart  # noqa: E402

from .lang import L  # noqa: E402
from .nook import DEN, HOUSE, HUT, LEAST, NOOK, QUIET, ROOM, SIZE, Area, Monitor, Nook  # noqa: E402
from .prepare import HOME as DATA  # noqa: E402

LAYERED, THROUGH, TOP, TOOL, STILL = 0x80000, 0x20, 8, 0x80, 0x08000000          # 창의 성질: 비침, 눌러도 지나감, 맨 앞, 작업 표시줄에 없음, 눌러도 키보드를 안 뺏음
STAY = 1 | 2 | 0x10                      # SetWindowPos: 크기도 자리도 그대로, 키보드도 그대로
# 끌어온 파일은 페이지가 먼저 받는다. 파일이 어디 있는지는 페이지가 알 수 없고, 이 앱만 꺼내 볼 수 있다
DROP = """(() => {
  let off = 0;
  const held = e => [...(e.dataTransfer?.types ?? [])].includes('Files'), show = on => window.offered?.(on);
  for (const name of ['dragenter', 'dragover']) addEventListener(name, e => { e.preventDefault(); e.dataTransfer.dropEffect = held(e) ? 'copy' : 'none'; if (held(e)) { clearTimeout(off); if (name === 'dragenter') show(true); } }, true);
  addEventListener('dragleave', e => { clearTimeout(off); off = setTimeout(() => show(false), 180); }, true);
  addEventListener('drop', e => { e.preventDefault(); show(false); if (e.dataTransfer.files.length) chrome.webview.postMessageWithAdditionalObjects('drop', e.dataTransfer.files); }, true);
})();"""


class Blur(C.Structure):
    _fields_ = [('flags', w.DWORD), ('on', w.BOOL), ('region', C.c_void_p), ('grow', w.BOOL)]


def safe(do):
    """여기서 난 오류가 윈도우의 오류 창으로 뜨지 않게, 앱의 기록에만 남긴다."""
    def run(*a):
        try:
            return do(*a)
        except Exception:
            traceback.print_exc(file=sys.stdout)
            sys.stdout.flush()
    return run


class Pane:
    """창 하나와 그 안의 페이지."""

    def __init__(self, desk, name, size, clear=True, low=False, shade='#000000', title='VOX', least=None, ready=None, to=''):
        self.to = to                              # 여기에 놓은 파일을 받을 곳. 비어 있으면 받지 않는다
        self.desk, self.clear, self.low, self.ready = desk, clear, low, ready
        self.x = self.y = 0
        self.spots, self.core, self.typing, self.over = [], None, False, False
        k, form, view = desk.k, F.Form(), WebView2()
        self.form, self.view = form, view
        form.Text, form.StartPosition, form.ShowInTaskbar = title, F.FormStartPosition.Manual, not clear
        form.BackColor = ColorTranslator.FromHtml(shade)
        if clear:
            form.FormBorderStyle = getattr(F.FormBorderStyle, 'None')
        elif desk.icon:
            form.Icon = desk.icon
        form.ClientSize = Size(round(size[0] * k), round(size[1] * k))
        if least:
            form.MinimumSize = Size(round(least[0] * k), round(least[1] * k))
        how = CoreWebView2CreationProperties()
        # 비치는 작은 창은 그래픽카드 없이 그린다. 그래픽카드로 그리면 창을 옮길 때 그림이 잘린 채 화면에 남는 PC가 있다. 3D 방만 따로 그래픽카드를 쓴다
        solid = name.startswith('room')
        how.UserDataFolder = str(DATA / ('corner3d' if solid else 'corner'))
        how.AdditionalBrowserArguments = '--autoplay-policy=no-user-gesture-required --disable-features=ElasticOverscroll,CalculateNativeWinOcclusion' + ('' if solid else ' --disable-gpu')      # 알람은 누르지 않아도 울려야 한다
        view.CreationProperties, view.Dock, view.AllowExternalDrop = how, F.DockStyle.Fill, bool(to)
        view.DefaultBackgroundColor = Color.Transparent if clear else form.BackColor
        form.Controls.Add(view)
        self.h = form.Handle.ToInt64()
        if clear:
            self.look(LAYERED | THROUGH | TOOL | STILL | (0 if low else TOP), 0x40000)
            user.SetLayeredWindowAttributes(self.h, 0, 255, 2)
            dwm.DwmEnableBlurBehindWindow(w.HWND(self.h), C.byref(Blur(3, True, gdi.CreateRectRgn(0, 0, -1, -1), False)))       # 검은 바탕이 완전히 비친다
            form.Activated += safe(lambda s, e: self.refuse())
            desk.small.add(self.h)
        else:
            for what, value in ((20, 1), (35, 0x000000), (36, 0x837668)):       # 어두운 제목 줄, 바탕색, 글자색
                dwm.DwmSetWindowAttribute(w.HWND(self.h), what, C.byref(C.c_int(value)), 4)
        view.CoreWebView2InitializationCompleted += safe(lambda s, e: self.begin(desk.url + name, e))
        view.EnsureCoreWebView2Async(None)

    # ------------------------------------------------ 페이지
    def begin(self, url, e):
        if not e.IsSuccess:
            print('· WebView2:', str(e.InitializationException)[:200], flush=True)
            self.desk.end(3)
        self.core, base = self.view.CoreWebView2, self.desk.url
        s = self.core.Settings
        s.AreDevToolsEnabled = s.AreDefaultContextMenusEnabled = s.IsStatusBarEnabled = s.IsZoomControlEnabled = s.AreBrowserAcceleratorKeysEnabled = s.IsSwipeNavigationEnabled = s.IsPinchZoomEnabled = False
        s.IsGeneralAutofillEnabled = s.IsPasswordAutosaveEnabled = False

        def away(e, byhand):
            """다른 곳으로 나가지 않는다. 눌러서 여는 링크는 브라우저로 보낸다."""
            if not e.Uri.startswith(base):
                if byhand and e.Uri.startswith(('https://', 'http://')):
                    os.startfile(e.Uri)
                return True
            return False

        def go(s, e):
            e.Cancel = away(e, e.IsUserInitiated)

        def pop(s, e):
            e.Handled = True
            away(e, e.IsUserInitiated)

        def done(s, e):
            if self.ready and e.IsSuccess:
                self.ready()
        self.core.NavigationStarting += safe(go)
        self.core.NewWindowRequested += safe(pop)
        self.core.NavigationCompleted += safe(done)
        self.core.WebMessageReceived += safe(self.heard)
        if self.to:
            self.core.AddScriptToExecuteOnDocumentCreatedAsync(DROP)
        self.core.ProcessFailed += safe(lambda s, e: self.desk.leave_den() if self is self.desk.den else self.desk.end(1))       # 앱이 새로 켜 준다
        self.core.Navigate(url)

    def heard(self, s, e):
        text = e.TryGetWebMessageAsString()
        if text != 'drop':
            self.desk.told(text)
        elif self.to and (paths := [str(f.Path) for f in e.AdditionalObjects if f and f.Path]):
            self.desk.pass_on(paths[:200], self.to, False)

    def run(self, code):
        if self.core:
            self.core.ExecuteScriptAsync(code)

    def is_loading(self):
        return not self.core or self.core.Source == 'about:blank'

    # ------------------------------------------------ 창
    def look(self, on=0, off=0):
        user.SetWindowLongPtrW(self.h, -20, user.GetWindowLongPtrW(self.h, -20) & ~off | on)

    def touch(self, on):
        """마우스가 눌리는 자리 위에 있는 동안만 이 창이 마우스를 받는다."""
        if on != self.over:
            self.over = on
            self.look(0, THROUGH) if on else self.look(THROUGH)

    def under(self, x, y):
        return self.get_visible() and any(sx <= x - self.x < sx + sw and sy <= y - self.y < sy + sh for sx, sy, sw, sh in self.spots)

    def move(self, x, y):
        self.x, self.y, k = x, y, self.desk.k
        user.SetWindowPos(self.h, None, round(x * k), round(y * k), 0, 0, 1 | 4 | 0x10)

    def rect(self):
        r, k = w.RECT(), self.desk.k
        user.GetWindowRect(self.h, C.byref(r))
        return r.left / k, r.top / k, (r.right - r.left) / k, (r.bottom - r.top) / k

    def get_position(self):
        return (self.x, self.y) if self.clear else self.rect()[:2]

    def get_size(self):
        return self.rect()[2:]

    def get_visible(self):
        return bool(user.IsWindowVisible(self.h))

    def is_active(self):
        return user.GetForegroundWindow() == self.h

    def level(self):
        """비치는 창은 맨 앞에, 집은 맨 뒤에. 바탕화면 보기 중에는 집도 앞에 둔다."""
        user.SetWindowPos(self.h, 1 if self.low and not self.desk.bare else -1, 0, 0, 0, 0, STAY)

    def refuse(self):
        """대화 창을 쓰다가 복스나 집을 누르면, 같은 프로그램이라 윈도우가 이 창에 키보드를 준다. 쓰던 창에 돌려준다."""
        if not self.typing:
            self.level()
            self.desk.orders.append(self.desk.hand_back)

    def show(self):
        if not self.form.Visible:
            self.form.Show()
        user.ShowWindow(self.h, 8 if self.clear else 5)
        if self.clear:
            self.level()

    def hide(self):
        user.ShowWindow(self.h, 0)

    def destroy(self):
        self.hide()
        self.desk.small.discard(self.h)
        self.desk.later(1, self.form.Dispose)      # 이 페이지가 보낸 부탁을 처리하는 중일 수도 있다

    def present(self):
        if user.IsIconic(w.HWND(self.h)):
            user.ShowWindow(self.h, 9)
        if user.GetForegroundWindow() != self.h and not user.SetForegroundWindow(self.h) or user.GetForegroundWindow() != self.h:
            user.keybd_event(0x12, 0, 0, 0)        # 방금 키를 누른 프로그램만 창을 앞으로 가져올 수 있다
            user.keybd_event(0x12, 0, 2, 0)
            user.SetForegroundWindow(self.h)
        self.view.Focus()


class Desk(Nook):
    def __init__(self, url, hello, spot=None, house=None, guest=False):
        self.url, self.k, self.clocks, self.orders, self.small = url, (user.GetDpiForSystem() or 96) / 96, {}, [], set()
        self.settle(spot, house)
        self.dots = self.scale()
        self.shelf, self.before, self.floor, self.bare, self.shape, self.fine = None, None, None, False, None, False
        try:
            self.icon = Icon.ExtractAssociatedIcon(sys.executable)
        except Exception:
            self.icon = None
        self.win = self.view = Pane(self, f'widget?quiet={QUIET}' + ('&hello' if hello else '') + ('&guest' if guest else ''), SIZE, ready=self.begin, to='widget')
        self.catch(self.win)
        self.shape = self.screens()
        self.place()
        self.win.show()
        if not guest:                             # 알람만 울리고 갈 때는 집을 짓지 않는다
            self.build()
        self.clock = F.Timer()
        self.clock.Interval = 30
        self.clock.Tick += safe(lambda s, e: self.watch())
        self.clock.Start()
        self.later(500, self.mind)

    def begin(self):
        self.loaded, self.inside = True, False
        self.place()

    # ------------------------------------------------ nook.py가 부르는 것들
    def later(self, ms, do):
        """ms 뒤에 한 번. do가 참을 돌려주면 그만큼 뒤에 또 한다."""
        clock = F.Timer()
        key = id(clock)

        def tick(s, e):
            if key in self.clocks and not safe(do)():
                self.cancel(key)
        clock.Interval = max(1, ms)
        clock.Tick += tick
        self.clocks[key] = clock
        clock.Start()
        return key

    def cancel(self, key):
        if clock := self.clocks.pop(key, None):
            clock.Stop()
            clock.Dispose()

    def say(self, view, code):
        view.run(code)

    def screens(self):
        def area(r):
            return Area(*(round(v / self.k) for v in (r.X, r.Y, r.Width, r.Height)))
        return sorted((Monitor(area(s.Bounds), area(s.WorkingArea), bool(s.Primary)) for s in F.Screen.AllScreens), key=lambda m: m.full[:2])

    def cut(self, pane, spots):
        pane.spots = [tuple(float(v) for v in s) for s in spots if len(s) == 4]

    def drift(self, name, size, at, ready):
        pane = Pane(self, name, size, ready=ready)
        pane.move(*at)
        pane.show()
        return pane, pane

    def front(self, pane):
        pane.level()

    def reveal(self, pane, on):
        """쓰지 않는 동안에는 창째로 숨긴다. 그림이 덜 지워진 채로 화면에 남은 적이 있다."""
        if pane and pane.get_visible() != on:
            pane.show() if on else pane.hide()

    def showing(self):
        """영화나 게임이 화면을 가득 쓰고 있는지."""
        n = C.c_int()
        return shell.SHQueryUserNotificationState(C.byref(n)) == 0 and n.value in (2, 3, 4)

    # ------------------------------------------------ 지켜보기
    def mouse(self):
        p = w.POINT()
        user.GetCursorPos(C.byref(p))
        return p.x / self.k, p.y / self.k

    def watch(self):
        """마우스가 어디 있는지 본다. 끄는 동안은 자주 보고, 그때는 창이 마우스를 따라간다."""
        while self.orders:
            self.orders.pop(0)()
        if (h := user.GetForegroundWindow()) and h not in self.small:
            self.before = h                      # 지금 쓰는 앱
        (x, y), busy = self.mouse(), bool(self.side or self.hauling)
        if busy != self.fine:
            self.fine, self.clock.Interval = busy, 10 if busy else 30
        if busy:
            held, now = user.GetAsyncKeyState(2 if user.GetSystemMetrics(23) else 1) < 0, int(time.monotonic() * 1000)
            self.pull(x, y, held) if self.side else self.haul(x, y, held, now)
            return
        for pane in (self.win, self.hut):
            if pane:
                pane.touch(pane.under(x, y))
        if self.loaded and self.win.over != self.inside:
            self.inside = self.win.over
            self.js(f'over({str(self.inside).lower()})')

    def mind(self):
        """모니터가 바뀌었는지, 바탕화면 보기를 눌렀는지 가끔 본다."""
        if self.scale() != self.dots:             # 화면 배율은 켤 때 정해진다. 바뀌었으면 앱이 새로 켜 준다
            self.end(1)
        if (now := self.screens()) != self.shape:
            self.shape = now
            self.place()
            self.park()
        if self.hut:
            shelf = user.FindWindowExW(user.FindWindowW('Progman', None), None, 'SHELLDLL_DefView', None)
            back = user.GetAncestor(shelf, 2) if shelf else self.backdrop()
            bare = bool(back) and self.above(back, self.floor)
            if bare != self.bare:
                self.bare = bare
                self.hut.level()
            elif not bare and self.behind():       # 뒤에서 켜진 창은 맨 아래로 들어오기도 한다. 집은 그보다도 뒤에
                user.SetWindowPos(self.floor, 1, 0, 0, 0, 0, STAY)
                self.hut.level()
        return True

    @staticmethod
    def scale():
        """주 모니터의 지금 배율."""
        n, was = C.c_uint(96), user.SetThreadDpiAwarenessContext(C.c_void_p(-4))
        C.WinDLL('shcore').GetDpiForMonitor(C.c_void_p(user.MonitorFromPoint(w.POINT(0, 0), 1)), 0, C.byref(n), C.byref(C.c_uint()))
        user.SetThreadDpiAwarenessContext(C.c_void_p(was))
        return n.value

    @staticmethod
    def backdrop():
        """아이콘이 놓인 창. 배경 화면을 바꾸는 프로그램이 있으면 다른 창 안으로 옮겨 가 있다."""
        one = None
        while one := user.FindWindowExW(None, one, 'WorkerW', None):
            if user.FindWindowExW(one, None, 'SHELLDLL_DefView', None):
                return one
        return None

    def behind(self):
        """집보다 뒤에 있는 보통 창이 있는지."""
        at, kind, n = self.hut.h, C.create_unicode_buffer(40), 0
        while (at := user.GetWindow(at, 2)) and n < 2000:
            n += 1
            if user.IsWindowVisible(at) and not user.IsIconic(w.HWND(at)):
                user.GetClassNameW(w.HWND(at), kind, 40)
                if kind.value not in ('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'):
                    return True
        return False

    @staticmethod
    def above(one, other):
        """one이 other보다 앞에 있는지."""
        at, n = other, 0
        while (at := user.GetWindow(at, 3)) and n < 2000:
            if at == one:
                return True
            n += 1
        return False

    # ------------------------------------------------ 집
    def build(self):
        self.floor = user.CreateWindowExW(TOOL | STILL, 'STATIC', None, 0x80000000, 0, 0, 1, 1, None, None, None, None)       # 맨 바닥에 둔 안 보이는 창. 바탕화면이 이보다 앞에 오면 모두 치운 것이다
        user.SetWindowPos(self.floor, 1, 0, 0, 0, 0, STAY)

        def ready():
            self.park()
            self.tell(self.yard, f'where({json.dumps(self.at)})')
        self.hut = self.yard = Pane(self, 'home', HUT, low=True, title=L("Vox's house", '복스네 집'), ready=ready)
        self.park()
        self.hut.show()

    def look_in(self):
        """집의 창문을 들여다본다. 3D로 그리는 페이지라, 닫으면 메모리를 모두 돌려준다."""
        if self.den:
            return self.den.present()
        area = self.lay(self.lot, HOUSE)[0].work
        size = min(DEN[0], round(area.width * .82)), min(DEN[1], round(area.height * .82))
        self.den = self.inner = den = Pane(self, 'room', size, clear=False, shade='#05070e', title=L("Vox's house", '복스네 집'), least=NOOK,
                                           ready=lambda: self.tell(self.inner, f'where({json.dumps(self.at)},true)'))
        den.move(*self.middle(den, area))
        den.form.FormClosing += safe(lambda s, e: self.leave_den(e))
        den.show()
        den.present()

    @staticmethod
    def middle(pane, area):
        wide, tall = pane.get_size()
        return area.x + max(0, (area.width - wide) / 2), area.y + max(0, (area.height - tall) / 2)

    def leave_den(self, e=None):
        den, self.den, self.inner = self.den, None, None
        if den:
            if e:
                e.Cancel = True
            den.destroy()

    # ------------------------------------------------ 키보드
    def type(self, on):
        """입력칸을 누르면 키보드를 받고, 보내고 나면 쓰던 앱에 바로 돌려준다."""
        win = self.win
        if on:
            win.typing = True
            win.look(0, STILL)
            win.present()
        elif win.typing:
            win.typing = False
            win.look(STILL)
            if win.is_active():
                self.hand_back()

    def hand_back(self):
        if self.before and user.IsWindow(self.before) and not user.IsIconic(w.HWND(self.before)):       # 내려 둔 창은 다시 띄우지 않는다
            user.SetForegroundWindow(self.before)

    # ------------------------------------------------ 대화 창
    def open(self):
        if not self.room:
            m = self.seat()[0]
            self.room = room = Pane(self, 'talk', ROOM, clear=False, least=LEAST, ready=lambda: self.later(60, self.show), to='chat')
            room.move(*self.middle(room, m.work))
            room.form.FormClosing += safe(lambda s, e: self.shut(e))
            for change in ('Move', 'Resize', 'Activated', 'Deactivate'):
                getattr(room.form, change).__iadd__(safe(lambda s, e: self.dodge()))
            self.catch(room)
            self.later(1500, self.show)               # 페이지가 다 그려진 다음에 보인다. 늦어지면 그냥 연다
            return
        self.show()

    def show(self):
        if self.room and not (self.room.get_visible() and self.room.is_active()):
            self.room.show()
            self.room.present()
        return False

    def shut(self, e):
        room, self.room = self.room, None
        if room:
            e.Cancel = True
            room.destroy()
        self.dodge()

    # ------------------------------------------------ 파일 받기: 끌어다 놓기, 붙여넣기, 고르기. 파일이 어디 있는지는 페이지에 알리지 않는다
    def catch(self, pane):
        pane.view.KeyDown += safe(lambda s, e: self.paste(e, pane.to))

    def take(self, data, to):
        if data.GetDataPresent('FileDrop'):
            self.pass_on([str(p) for p in data.GetData('FileDrop')][:200], to, False)
            return True
        if data.GetDataPresent('Bitmap') and (pic := data.GetData('Bitmap')):       # 파일이 아닌 그림(화면을 찍어 복사한 것)은 잠깐 파일로 만들어서 준다
            path = os.path.join(tempfile.mkdtemp(prefix='vox-'), 'image.png')
            pic.Save(path, ImageFormat.Png)
            self.pass_on([path], to, True)
            return True
        return False

    def paste(self, e, to):
        """Ctrl+V로 파일이나 그림을 붙여넣었다. 글이면 페이지에 맡긴다."""
        if e.Control and not e.Alt and not e.Shift and int(e.KeyValue) == 0x56:
            data = F.Clipboard.GetDataObject()
            if data and not (data.GetDataPresent('UnicodeText') and not data.GetDataPresent('FileDrop')) and self.take(data, to):
                e.Handled = True

    def pick(self):
        """대화 창의 클립 단추."""
        ask = F.OpenFileDialog()
        ask.Title, ask.Multiselect, ask.DereferenceLinks = L('Give Vox a file', '복스한테 줄 파일'), True, True
        ask.InitialDirectory = self.shelf or str(Path.home() / 'Downloads')
        if ask.ShowDialog(self.room.form) == F.DialogResult.OK and (paths := [str(p) for p in ask.FileNames]):
            self.shelf = os.path.dirname(paths[0])          # 다음에는 이 폴더부터
            self.pass_on(paths, 'chat', False)
        ask.Dispose()

    # ------------------------------------------------
    @staticmethod
    def end(code=0):
        sys.stdout.flush()
        os._exit(code)


def main(first, lines):
    def live():
        try:
            F.Application.EnableVisualStyles()
            desk = Desk(first['url'], first.get('hello') is True, first.get('spot'), first.get('house'), first.get('guest') is True)

            def read():
                for line in lines:
                    if line.strip() == b'open':
                        desk.orders.append(desk.open)
                desk.orders.append(desk.end)
            threading.Thread(target=read, daemon=True).start()
            F.Application.Run()
        except Exception:
            traceback.print_exc(file=sys.stdout)
        Desk.end(3)
    thread = Thread(ThreadStart(live))
    thread.SetApartmentState(ApartmentState.STA)
    thread.Start()
    thread.Join()
