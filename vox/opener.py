"""앱 하나를 여는 작은 프로그램: opener.py <.desktop 파일> [주소 …]

VOX와 떨어져서 돌기 때문에 VOX를 꺼도 켜 둔 앱은 남는다.
GNOME은 누가 언제 시켰는지 모르는 창을 뒤에 숨긴다("준비됨" 알림만 뜬다). 그래서 보통 앱 실행기처럼
시작 알림(startup notification)을 붙여서 연다. 못 붙이면 그냥 연다."""
import sys
import gi
from gi.repository import Gio, GLib


def note():
    """지금 이 순간에 시킨 일이라고 적은 실행 쪽지."""
    try:
        gi.require_version('Gdk', '3.0')
        gi.require_version('GdkX11', '3.0')
        from gi.repository import Gdk, GdkX11
        Gdk.set_allowed_backends('x11')         # 환경 변수로 정하면 여는 앱까지 따라 한다
        if not Gdk.init_check([])[0]:
            return None
        how = Gdk.WindowAttr()
        how.window_type, how.wclass, how.width, how.height = Gdk.WindowType.TOPLEVEL, Gdk.WindowWindowClass.INPUT_ONLY, 1, 1
        how.event_mask = Gdk.EventMask.PROPERTY_CHANGE_MASK
        paper = Gdk.Window.new(None, how, Gdk.WindowAttributesType(0))      # 시각을 물어볼 때만 쓴다. 화면에는 안 나온다
        context = Gdk.Display.get_default().get_app_launch_context()
        context.set_timestamp(GdkX11.x11_get_server_time(paper))
        return context
    except (ValueError, ImportError, AttributeError, TypeError, GLib.Error):
        return None


def main(path, *uris):
    try:
        from gi.repository import GioUnix as Kind       # 새 GLib은 이쪽으로 옮겼다
    except ImportError:
        Kind = Gio
    try:
        app = Kind.DesktopAppInfo.new_from_filename(path)
    except TypeError:                           # 그런 파일이 없거나 망가졌다
        return 1
    try:
        if not app.launch_uris(list(uris), note()):
            return 1
        Gio.bus_get_sync(Gio.BusType.SESSION).flush_sync()
    except GLib.Error as e:
        print(e.message, file=sys.stderr)
        return 1
    loop = GLib.MainLoop()                      # 버스로 여는 앱은 대답이 올 때까지 조금 기다린다
    GLib.timeout_add(250, loop.quit)
    loop.run()
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
