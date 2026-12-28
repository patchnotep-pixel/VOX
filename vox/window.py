"""앱 창. 리눅스는 GTK와 WebKit, 윈도우는 WebView2를 쓴다. 안에 보이는 것은 어느 쪽이든 web/desk.html 하나다."""
import os
import subprocess
import sys
import time

from .prepare import HOME, WINDOWS

SIZE, LEAST = (900, 660), (360, 520)


class Gtk3:
    def __init__(self, host, url, hidden):
        import gi
        gi.require_version('Gdk', '3.0')
        gi.require_version('Gtk', '3.0')
        gi.require_version('WebKit2', '4.1')
        if os.path.exists('/proc/driver/nvidia'):
            os.environ.setdefault('WEBKIT_DISABLE_DMABUF_RENDERER', '1')       # 엔비디아 드라이버에서 창이 하얗게 비는 문제
        from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2
        self.g, self.host, self.hidden = (Gio, GLib, Gtk), host, hidden
        GLib.set_prgname('app.vox.VOX')
        GLib.set_application_name('VOX')
        self.app = Gtk.Application(application_id='app.vox.VOX', flags=Gio.ApplicationFlags.NON_UNIQUE)

        def ready(app):
            Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme', True)
            css = Gtk.CssProvider()
            css.load_from_data(b'window,headerbar,headerbar:backdrop{background:#000;border:none;box-shadow:none}headerbar{min-height:38px;padding:0 6px}headerbar .title{color:#6d7683;font-weight:500}decoration{border-radius:12px}')
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 800)
            self.win = win = Gtk.ApplicationWindow(application=app, title='VOX')
            bar = Gtk.HeaderBar(show_close_button=True, title='VOX')
            win.set_titlebar(bar)
            win.set_icon_name('vox')
            win.set_default_size(*SIZE)
            win.set_size_request(*LEAST)
            view = WebKit2.WebView()
            black = Gdk.RGBA()
            black.parse('#000')
            view.set_background_color(black)
            view.get_settings().set_property('enable-developer-extras', False)
            view.connect('context-menu', lambda *a: True)
            view.connect('decide-policy', self.stay, url, WebKit2)
            view.connect('web-process-terminated', lambda v, why: v.reload())
            view.load_uri(url)
            win.add(view)
            view.show()
            bar.show()
            win.connect('delete-event', self.close)
            app.hold()
            if not hidden:
                win.present()
        self.app.connect('activate', ready)

    @staticmethod
    def stay(view, decision, kind, url, webkit):
        """창 안에서 다른 곳으로 나가지 않게."""
        if kind == webkit.PolicyDecisionType.RESPONSE:
            return False
        if not decision.get_navigation_action().get_request().get_uri().startswith((url, '/'.join(url.split('/')[:3]) + '/made/', '/'.join(url.split('/')[:3]) + '/box/')):      # 내 앱과 JS 스킬 칸만
            decision.ignore()
            return True
        return False

    def close(self, *a):
        self.win.hide()
        self.host.closing()
        return True

    def show(self):
        def up():
            self.win.show()
            self.win.present_with_time(self.g[1].get_monotonic_time() // 1000)
        self.g[1].idle_add(up)

    def notice(self, title, text):
        n = self.g[0].Notification.new(title)
        n.set_body(text)
        self.app.send_notification('vox', n)

    def run(self):
        self.app.run(None)


class Web2:
    def __init__(self, host, url, hidden):
        import webview
        self.lib, self.host, self.gone = webview, host, False
        self.win = webview.create_window('VOX', url, width=SIZE[0], height=SIZE[1], min_size=LEAST, background_color='#000000', hidden=hidden, text_select=False)
        self.win.events.closing += self.close
        self.win.events.before_show += self.dark
        self.icon = None

    def dark(self, *a):
        """제목 줄도 까맣게."""
        import ctypes
        hwnd = self.win.native.Handle.ToInt64()
        for what, value in ((20, 1), (35, 0x000000), (36, 0x837668)):       # 어두운 모드, 바탕색, 글자색
            v = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), what, ctypes.byref(v), 4)
        # 작업 표시줄을 뺀 화면의 가운데에
        from ctypes import wintypes
        user, now, room = ctypes.windll.user32, wintypes.RECT(), wintypes.RECT()
        user.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(now))
        user.SystemParametersInfoW(48, 0, ctypes.byref(room), 0)
        wide, tall = min(now.right - now.left, room.right - room.left), min(now.bottom - now.top, room.bottom - room.top)
        user.SetWindowPos(ctypes.c_void_p(hwnd), None, room.left + (room.right - room.left - wide) // 2, room.top + (room.bottom - room.top - tall) // 2, wide, tall, 0x14)

    def close(self, *a):
        if self.host.leaving:
            return True
        self.win.hide()
        self.host.closing()
        return False

    def show(self):
        self.win.restore()
        self.win.show()

    def notice(self, title, text):
        if self.icon:
            self.icon.notify(text, title)

    def tray(self):
        """시계 옆 아이콘. 창을 닫아도 VOX가 켜져 있는 것을 알 수 있게."""
        import pystray
        from PIL import Image
        from .lang import L
        from .prepare import ROOT
        menu = pystray.Menu(pystray.MenuItem(lambda i: L('Open VOX', 'VOX 열기'), lambda *a: self.show(), default=True), pystray.MenuItem(lambda i: L('Turn off VOX', 'VOX 끄기'), lambda *a: self.host.do({'do': 'quit'})))
        self.icon = pystray.Icon('VOX', Image.open(ROOT / 'web/icon.png'), 'VOX', menu)
        self.icon.run_detached()

    def run(self):
        self.tray()
        self.lib.start(private_mode=False, storage_path=str(HOME / 'window'))
        if not self.host.leaving:
            self.host.quit()


class Browser:
    """창을 띄울 수 없을 때는 기본 브라우저에서 연다."""

    def __init__(self, host, url, hidden):
        self.url, self.hidden = url, hidden

    def show(self):
        subprocess.Popen(['xdg-open', self.url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def notice(self, title, text):
        pass

    def run(self):
        if not self.hidden:
            self.show()
        while True:
            time.sleep(3600)


def Window(host, url, hidden):
    try:
        return (Web2 if WINDOWS else Gtk3)(host, url, hidden)
    except (ImportError, ValueError, OSError) as e:
        print(f'· No window: {e}', file=sys.stdout, flush=True)
        if WINDOWS:
            raise
        return Browser(host, url, hidden)
