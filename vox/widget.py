"""데스크탑 모드: 화면 구석에 사는 작은 복스와, 누르면 열리는 대화 창. 그리고 바탕화면에 놓인 복스의 작은 집.

앱(host.py)이 따로 켜는 작은 프로그램이다(python -m vox.widget). 첫 줄로 앱 페이지의 주소를 받고, 입력이 끊기면 꺼진다.
창을 화면 구석에 붙이는 일은 X11에서만 된다. Wayland 데스크톱에서는 XWayland로 뜬다. 복스가 보이는 곳만 눌리고 나머지는 아래 앱으로 지나간다.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading

from .glass import Glass
from .lang import L
from .nook import DEN, HOUSE, HUT, LEAST, NOOK, QUIET, ROOM, SIZE, Area, Monitor, Nook


class Desk(Nook):
    def __init__(self, glass, url, hello, spot=None, house=None, guest=False):
        import gi
        for name, v in (('Gdk', '3.0'), ('GdkX11', '3.0'), ('Gtk', '3.0'), ('WebKit2', '4.1')):
            gi.require_version(name, v)
        from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk, WebKit2
        self.gdk, self.x11, self.gio, self.glib, self.gtk, self.web = Gdk, GdkX11, Gio, GLib, Gtk, WebKit2
        self.glass, self.url = glass, url
        self.settle(spot, house)
        self.asking, self.shelf, self.v = None, None, 0
        GLib.set_prgname('app.vox.VOX')
        GLib.set_application_name('VOX')
        Gtk.init(None)
        found, keys = Gdk.Keymap.get_default().get_entries_for_keyval(Gdk.KEY_v)
        self.v = keys[0].keycode if found and keys else 55         # 한글 자판에서도 같은 자리
        Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme', True)
        css = Gtk.CssProvider()
        css.load_from_data(b'window.room,.room headerbar,.room headerbar:backdrop{background:#000;border:none;box-shadow:none}.room headerbar{min-height:38px;padding:0 6px}.room headerbar .title{color:#6d7683;font-weight:500}.room decoration{border-radius:12px}window.small{background:none}')
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 800)
        self.win = win = Gtk.Window(title='VOX')
        win.get_style_context().add_class('small')
        win.set_visual(win.get_screen().get_rgba_visual())
        win.set_app_paintable(True)
        win.set_decorated(False)
        win.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        for hint in (win.set_keep_above, win.set_skip_taskbar_hint, win.set_skip_pager_hint):
            hint(True)
        win.stick()
        win.set_focus_on_map(False)               # 나타나면서 쓰던 앱의 키보드를 빼앗지 않는다
        win.set_accept_focus(False)
        win.set_resizable(False)
        win.set_size_request(*SIZE)
        self.view = self.page(f'widget?quiet={QUIET}' + ('&hello' if hello else '') + ('&guest' if guest else ''), None)
        win.add(self.view)
        self.view.show()
        self.see_through(win)
        self.place()
        for change in ('monitors-changed', 'size-changed'):
            win.get_screen().connect(change, lambda *a: GLib.timeout_add(800, lambda: self.place() or self.park()))
        win.connect('delete-event', lambda *a: True)
        if not guest:                             # 알람만 울리고 갈 때는 집을 짓지 않는다
            self.build()
        for what, on in (('enter-notify-event', True), ('motion-notify-event', True), ('leave-notify-event', False)):
            self.view.connect(what, self.over, on)
        self.view.connect('motion-notify-event', self.dragged, self.pull)
        self.view.connect('button-release-event', self.let_go)
        self.catch(win, self.view, 'widget')
        win.show()

    # ------------------------------------------------ 페이지
    def page(self, name, beside, clear=False, shade=None):
        """이 프로그램 안의 페이지 하나. beside가 있으면 그 페이지와 메모리를 나눠 쓴다."""
        web = self.web
        ears = web.UserContentManager()
        ears.connect('script-message-received::vox', lambda ears, m: self.told(m.get_js_value().to_string()))
        ears.register_script_message_handler('vox')
        view = web.WebView(user_content_manager=ears, **({'related_view': beside} if beside else {}))
        back = self.gdk.RGBA()
        back.parse(shade or ('#000' if beside and not clear else 'rgba(0,0,0,0)'))
        view.set_background_color(back)
        view.get_settings().set_property('enable-developer-extras', False)
        view.connect('context-menu', lambda *a: True)
        view.connect('decide-policy', self.stay)
        view.connect('web-process-terminated', lambda v, why: self.leave_den() if v is self.inner else self.end(1))      # 앱이 새로 켜 준다
        view.connect('load-changed', lambda v, now: self.begin() if now == web.LoadEvent.FINISHED and v is self.view else None)
        view.load_uri(self.url + name)
        return view

    def stay(self, view, decision, kind):
        """다른 곳으로 나가지 않는다. 눌러서 여는 링크는 브라우저로 보낸다."""
        web = self.web
        if kind == web.PolicyDecisionType.RESPONSE:
            return False
        action = decision.get_navigation_action()
        to = action.get_request().get_uri()
        if kind == web.PolicyDecisionType.NAVIGATION_ACTION and to.startswith((self.url, '/'.join(self.url.split('/')[:3]) + '/made/')):
            return False
        decision.ignore()
        if action.is_user_gesture() and to.startswith(('https://', 'http://')) and not to.startswith(self.url):
            subprocess.Popen(['xdg-open', to], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True

    # ------------------------------------------------ nook.py가 부르는 것들
    def later(self, ms, do):
        """ms 뒤에 한 번. do가 참을 돌려주면 그만큼 뒤에 또 한다."""
        return self.glib.timeout_add(ms, do)

    def cancel(self, what):
        self.glib.source_remove(what)

    def say(self, view, code):
        view.evaluate_javascript(code, -1, None, None, None, None, None)

    def screens(self):
        """모니터들. 왼쪽부터 차례로."""
        d = self.gdk.Display.get_default()
        first, all_ = d.get_primary_monitor(), [d.get_monitor(n) for n in range(d.get_n_monitors())]

        def area(r):
            return Area(r.x, r.y, r.width, r.height)
        return sorted((Monitor(area(m.get_geometry()), area(m.get_workarea()), m == first) for m in all_), key=lambda m: m.full[:2])

    def cut(self, win, spots):
        """그 창에서 눌리는 자리만 남긴다."""
        k = win.get_scale_factor()
        self.glass.holes(win.get_window().get_xid(), [[max(0, min(32000, round(v * k))) for v in s] for s in spots])

    def drift(self, name, size, at, ready):
        """마우스를 따라다니는 비치는 창과 그 페이지. 데스크톱이 자리를 고쳐 주지 않아서 화면 끝까지 갈 수 있고, 눌러도 아래로 지나간다."""
        gtk = self.gtk
        win = gtk.Window(type=gtk.WindowType.POPUP)
        win.get_style_context().add_class('small')
        win.set_visual(win.get_screen().get_rgba_visual())
        win.set_app_paintable(True)
        win.set_size_request(*size)
        view = self.page(name, self.view, clear=True)
        win.add(view)
        view.show()
        self.see_through(win)
        win.move(*at)
        win.show()
        if ready:
            view.connect('load-changed', lambda v, now: ready() if now == self.web.LoadEvent.FINISHED else None)
        return win, view

    def front(self, win):
        """나중에 뜬 창이 앞에 온다. 순서만 바꿔 달라고 하면 데스크톱이 듣지 않는다."""
        win.hide()
        win.show()

    def reveal(self, win, on):
        """여기서는 안 보일 때 그림이 완전히 비쳐서, 창을 숨길 필요가 없다."""

    def dragged(self, view, e, do):
        self.now = e.time
        do(e.x_root, e.y_root, bool(e.state & self.gdk.ModifierType.BUTTON1_MASK))
        return False

    # ------------------------------------------------ 작은 복스의 창
    def begin(self):
        self.loaded, self.inside = True, False
        self.place()

    def see_through(self, win):
        """눌러도 모두 아래로 지나가는 창으로 만든다. 구멍은 다른 연결로 뚫어서, 창이 정말 만들어질 때까지 기다린 다음에 한다."""
        win.realize()
        self.gdk.Display.get_default().sync()
        self.glass.holes(win.get_window().get_xid(), [])

    def over(self, view, e, on):
        """마우스가 들어왔거나 떠났다. 페이지는 창 안의 빈자리로 나간 것을 모르니 여기서 알려 준다. 처음 뜰 때는 들어왔다는 신호가 페이지보다 먼저 오기도 해서, 움직임도 본다."""
        if self.loaded and on != self.inside and (e.type == self.gdk.EventType.MOTION_NOTIFY or e.detail != self.gdk.NotifyType.INFERIOR):
            self.inside = on
            self.js(f'over({str(on).lower()})')
        return False

    # ------------------------------------------------ 작은 집. 바탕화면에 놓여 있고, 다른 창들보다 뒤에 있다
    def build(self):
        gtk = self.gtk
        self.hut = win = gtk.Window(title=L("Vox's house", '복스네 집'))
        win.get_style_context().add_class('small')
        win.set_visual(win.get_screen().get_rgba_visual())
        win.set_app_paintable(True)
        win.set_decorated(False)
        win.set_type_hint(self.gdk.WindowTypeHint.DOCK)              # 바탕화면에 붙은 창. 모든 창을 치워 바탕화면을 볼 때도 남아 있고, 구석의 복스를 따라 맨 앞으로 나오지 않는다
        for hint in (win.set_keep_below, win.set_skip_taskbar_hint, win.set_skip_pager_hint):
            hint(True)
        win.stick()
        win.set_focus_on_map(False)
        win.set_accept_focus(False)
        win.set_resizable(False)
        win.set_size_request(*HUT)
        self.yard = view = self.page('home', self.view, clear=True)
        win.add(view)
        view.show()
        self.see_through(win)
        view.connect('load-changed', lambda v, now: (self.park(), self.tell(v, f'where({json.dumps(self.at)})')) if now == self.web.LoadEvent.FINISHED else None)
        view.connect('motion-notify-event', self.dragged, lambda x, y, held, e=None: self.haul(x, y, held, self.now))
        view.connect('button-release-event', self.unload)
        win.connect('delete-event', lambda *a: True)
        self.park()
        win.show()

    def showing(self):
        """영화나 게임이 화면을 쓰고 있는지. 그런 프로그램은 화면이 꺼지지 않게 해 달라고 데스크톱에 부탁해 둔다."""
        try:
            bus, me = self.gio.bus_get_sync(self.gio.BusType.SESSION), 'org.gnome.SessionManager'

            def ask(path, face, what):
                return bus.call_sync(me, path, face, what, None, None, 0, 200, None).unpack()[0]
            for path in ask('/org/gnome/SessionManager', me, 'GetInhibitors')[:12]:
                if ask(path, me + '.Inhibitor', 'GetFlags') & 8 and re.search(r'play|video|movie|media|game|present|full.?screen|재생|영화|게임|발표|전체', ask(path, me + '.Inhibitor', 'GetReason'), re.I):
                    return True
        except self.glib.Error:
            pass
        return False

    # ------------------------------------------------ 집 안이 보이는 창
    def look_in(self):
        """집의 창문을 들여다본다. 3D로 그리는 페이지라 메모리를 따로 쓰고, 닫으면 모두 돌려준다."""
        if self.den:
            self.den.present_with_time(self.x11.x11_get_server_time(self.den.get_window()))
            return
        gtk, area = self.gtk, self.lay(self.lot, HOUSE)[0].work
        self.den = win = gtk.Window(title=L("Vox's house", '복스네 집'))
        win.get_style_context().add_class('room')
        bar = gtk.HeaderBar(show_close_button=True, title=win.get_title())
        win.set_titlebar(bar)
        win.set_icon_name('vox')
        win.set_default_size(min(DEN[0], round(area.width * .82)), min(DEN[1], round(area.height * .82)))
        win.set_size_request(*NOOK)
        win.set_position(gtk.WindowPosition.CENTER)
        self.inner = view = self.page('room', None, shade='#05070e')
        win.add(view)
        view.show()
        bar.show()
        win.connect('delete-event', self.leave_den)
        view.connect('load-changed', lambda v, now: self.tell(v, f'where({json.dumps(self.at)},true)') if now == self.web.LoadEvent.FINISHED else None)
        win.realize()
        win.show()
        win.present_with_time(self.x11.x11_get_server_time(win.get_window()))
        view.grab_focus()

    def leave_den(self, *a):
        den, self.den, self.inner = self.den, None, None
        if den:
            den.destroy()
        return True

    def type(self, on):
        """입력칸을 누르면 키보드를 받고, 보내고 나면 쓰던 앱에 바로 돌려준다. 그래야 복스가 치는 글이 여기로 들어오지 않는다."""
        w = self.win.get_window()
        if on:
            self.win.set_accept_focus(True)
            self.win.present_with_time(self.x11.x11_get_server_time(w))
            self.view.grab_focus()
        elif self.win.get_accept_focus():
            self.win.set_accept_focus(False)
            self.hand_back()

    def hand_back(self):
        """키보드를 바로 전에 쓰던 창에 돌려준다. 다른 앱의 창을 X11에서 직접 부를 수는 없지만, 키보드를 가진 창이 사라지면 데스크톱이 알아서 그 전 창에 준다."""
        gtk = self.gtk
        last = gtk.Window(title='VOX')
        last.get_style_context().add_class('small')
        last.set_visual(last.get_screen().get_rgba_visual())
        last.set_app_paintable(True)
        last.set_decorated(False)
        last.set_type_hint(self.gdk.WindowTypeHint.UTILITY)
        last.set_skip_taskbar_hint(True)
        last.set_skip_pager_hint(True)
        last.set_default_size(1, 1)
        self.see_through(last)
        last.move(*self.win.get_position())
        gone = []

        def go(*a):
            if not gone:
                gone.append(1)
                last.destroy()
            return False
        last.connect('focus-in-event', lambda *a: self.glib.idle_add(go) and False)
        self.glib.timeout_add(300, go)
        last.show()
        last.present_with_time(self.x11.x11_get_server_time(last.get_window()))

    # ------------------------------------------------ 대화 창
    def open(self):
        if not self.room:
            gtk = self.gtk
            self.room = win = gtk.Window(title='VOX')
            win.get_style_context().add_class('room')
            bar = gtk.HeaderBar(show_close_button=True, title='VOX')
            win.set_titlebar(bar)
            win.set_icon_name('vox')
            win.set_default_size(*ROOM)
            win.set_size_request(*LEAST)
            view = self.page('talk', self.view)
            win.add(view)
            view.show()
            bar.show()
            win.connect('delete-event', self.shut)
            win.connect('configure-event', lambda *a: self.glib.idle_add(self.dodge) and False)
            win.connect('notify::is-active', self.dodge)
            win.realize()
            view.grab_focus()
            self.catch(win, view, 'chat')
            view.connect('load-changed', lambda v, now: self.glib.timeout_add(60, self.show, win) if now == self.web.LoadEvent.FINISHED else None)
            self.glib.timeout_add(1500, self.show, win)      # 페이지가 다 그려진 다음에 보인다. 늦어지면 그냥 연다
            return
        self.show(self.room)

    def show(self, room):
        if room is self.room:
            if not room.get_visible() or not room.is_active():
                room.show()
                room.present_with_time(self.x11.x11_get_server_time(room.get_window()))
        return False

    def shut(self, *a):
        room, self.room = self.room, None
        room.destroy()
        self.dodge()
        return True

    # ------------------------------------------------ 파일 받기: 끌어다 놓기, 붙여넣기, 고르기
    def catch(self, win, view, to):
        """페이지에 맡기면 파일이 어디에 있는지 모른다. 창에서 직접 받아서, 자리는 앱(host.py)에만 알리고 페이지에는 알리지 않는다."""
        gdk, gtk, away = self.gdk, self.gtk, [0]
        view.drag_dest_unset()
        win.drag_dest_set(0, [gtk.TargetEntry.new(t, 0, n) for n, t in enumerate(('text/uri-list', 'image/png'))], gdk.DragAction.COPY)

        def tell(on):
            view.evaluate_javascript(f'window.offered && offered({str(on).lower()})', -1, None, None, None, None, None)

        def motion(w, ctx, x, y, now):
            wants = {t.name() for t in ctx.list_targets()} & {'text/uri-list', 'image/png'}
            gdk.drag_status(ctx, gdk.DragAction.COPY if wants else 0, now)
            if wants:
                if away[0]:
                    self.glib.source_remove(away[0])
                    away[0] = 0
                tell(True)
            return True

        def leave(w, ctx, now):                    # 놓을 때도 먼저 떠났다고 온다. 조금 기다려 본다
            def gone():
                away[0] = 0
                tell(False)
                return False
            if not away[0]:
                away[0] = self.glib.timeout_add(180, gone)

        def drop(w, ctx, x, y, now):
            names = [t.name() for t in ctx.list_targets()]
            kind = 'text/uri-list' if 'text/uri-list' in names else 'image/png'
            w.drag_get_data(ctx, gdk.Atom.intern(kind, False), now)
            return True

        def came(w, ctx, x, y, data, info, now):
            uris = data.get_uris() or []
            if uris and not any(u.startswith('file:') for u in uris) and 'image/png' in [t.name() for t in ctx.list_targets()]:
                w.drag_get_data(ctx, gdk.Atom.intern('image/png', False), now)      # 웹에서 끌어온 그림
                return
            if uris:
                self.give(uris, to)
            elif pic := data.get_pixbuf():
                self.give_picture(pic, to)
            gtk.drag_finish(ctx, True, False, now)
        for name, do in (('drag-motion', motion), ('drag-leave', leave), ('drag-drop', drop), ('drag-data-received', came)):
            win.connect(name, do)
        win.connect('key-press-event', self.paste, to)

    def give(self, uris, to, mine=False):
        """파일의 자리를 앱에 알린다. 이 PC에 있는 것만. 없는 것도 세어서, 못 받았다고 말할 수 있게 한다."""
        paths = []
        for u in uris[:200]:
            try:
                paths.append(self.glib.filename_from_uri(u)[0] if u.startswith('file:') else '')
            except self.glib.Error:
                paths.append('')
        self.pass_on(paths, to, mine)

    def give_picture(self, pic, to):
        """파일이 아닌 그림(화면을 찍어 복사한 것)은 잠깐 파일로 만들어서 준다."""
        path = os.path.join(tempfile.mkdtemp(prefix='vox-'), 'image.png')
        if pic.savev(path, 'png', ['compression'], ['2']):
            self.pass_on([path], to, True)

    def paste(self, win, e, to):
        """Ctrl+V로 파일이나 그림을 붙여넣었다. 글이면 페이지에 맡긴다."""
        gdk = self.gdk
        if e.state & gdk.ModifierType.MODIFIER_MASK & (gdk.ModifierType.CONTROL_MASK | gdk.ModifierType.MOD1_MASK | gdk.ModifierType.SHIFT_MASK) != gdk.ModifierType.CONTROL_MASK or e.get_keycode()[1] != self.v:
            return False
        board = self.gtk.Clipboard.get(gdk.SELECTION_CLIPBOARD)
        ok, targets = board.wait_for_targets()
        names = {t.name() for t in targets} if ok else set()
        if 'text/uri-list' in names and any(u.startswith('file:') for u in board.wait_for_uris() or []):
            self.give(board.wait_for_uris(), to)
            return True
        if any(n.startswith('image/') for n in names) and not names & {'UTF8_STRING', 'text/plain;charset=utf-8', 'text/plain'}:
            if pic := board.wait_for_image():
                self.give_picture(pic, to)
                return True
        return False

    def pick(self):
        """대화 창의 클립 단추. 데스크톱의 파일 고르는 창을 띄운다."""
        gtk = self.gtk
        ask = gtk.FileChooserNative.new(L('Give Vox a file', '복스한테 줄 파일'), self.room, gtk.FileChooserAction.OPEN, L('Give', '주기'), L('Cancel', '취소'))
        ask.set_select_multiple(True)
        ask.set_local_only(True)
        ask.set_current_folder(self.shelf or self.glib.get_user_special_dir(self.glib.UserDirectory.DIRECTORY_DOWNLOAD) or self.glib.get_home_dir())

        def picked(ask, answer):
            if answer == gtk.ResponseType.ACCEPT and ask.get_uris():
                self.shelf = ask.get_current_folder()        # 다음에는 이 폴더부터
                self.give(ask.get_uris(), 'chat')
            self.asking = None
            ask.destroy()
        ask.connect('response', picked)
        self.asking = ask                            # 창이 떠 있는 동안 붙들어 둔다
        ask.show()

    # ------------------------------------------------
    def end(self, code=0):
        os._exit(code)

    def run(self, lines):
        def read():
            for line in lines:
                if line.strip() == b'open':
                    self.glib.idle_add(self.open)
            self.glib.idle_add(self.end)
        threading.Thread(target=read, daemon=True).start()
        self.gtk.main()


def main():
    first = json.loads(sys.stdin.buffer.readline())
    if sys.platform == 'win32':
        from . import corner
        return corner.main(first, sys.stdin.buffer)
    os.environ['GDK_BACKEND'] = 'x11'
    if os.path.exists('/proc/driver/nvidia'):
        os.environ.setdefault('WEBKIT_DISABLE_DMABUF_RENDERER', '1')
    try:
        glass = Glass(60)                         # 로그인하자마자 켜지면 데스크톱이 준비될 때까지 기다린다
        desk = Desk(glass, first['url'], first.get('hello') is True, first.get('spot'), first.get('house'), first.get('guest') is True)
    except (ImportError, ValueError, OSError) as e:
        print(e, flush=True)
        sys.exit(3)
    desk.run(sys.stdin.buffer)


if __name__ == '__main__':
    main()
