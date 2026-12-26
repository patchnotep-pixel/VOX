"""화면 맨 위에 떠 있는 비치는 작은 창. 눌러도 아래 앱이 눌리고, 키보드를 빼앗지 않는다.

리눅스에서는 X11 창이다. Wayland 데스크톱에서도 XWayland로 뜬다. GTK 없이 라이브러리를 바로 부른다.
윈도우에서는 층 창(layered window)이다. 그림 한 장을 통째로 건네면 윈도우가 화면에 섞는다.
"""
import ctypes as C
import sys
import time

from PIL import Image, ImageChops

if sys.platform.startswith('linux'):
    P, W, I, U = C.c_void_p, C.c_ulong, C.c_int, C.c_uint
    x, ext, rr = (C.CDLL(n) for n in ('libX11.so.6', 'libXext.so.6', 'libXrandr.so.2'))

    class Visual(C.Structure):
        _fields_ = [('visual', P), ('id', W), ('screen', I), ('depth', I), ('cls', I), ('r', W), ('g', W), ('b', W), ('size', I), ('bits', I)]

    class Look(C.Structure):
        _fields_ = [('bgp', W), ('bg', W), ('bdp', W), ('bd', W), ('bit', I), ('win', I), ('store', I), ('planes', W), ('pixel', W), ('under', I),
                    ('events', C.c_long), ('stop', C.c_long), ('free', I), ('colors', W), ('cursor', W)]

    class Monitor(C.Structure):
        _fields_ = [('name', W), ('primary', I), ('auto', I), ('n', I), ('x', I), ('y', I), ('w', I), ('h', I), ('mw', I), ('mh', I), ('out', P)]

    class Box(C.Structure):
        _fields_ = [('x', C.c_short), ('y', C.c_short), ('w', C.c_ushort), ('h', C.c_ushort)]

    for lib, name, back, args in (
            (x, 'XOpenDisplay', P, [C.c_char_p]), (x, 'XDefaultRootWindow', W, [P]), (x, 'XDefaultScreen', I, [P]), (x, 'XMatchVisualInfo', I, [P, I, I, I, P]),
            (x, 'XCreateColormap', W, [P, W, P, I]), (x, 'XCreateWindow', W, [P, W, I, I, U, U, U, I, U, P, W, P]), (x, 'XCreateGC', P, [P, W, W, P]),
            (x, 'XCreateImage', P, [P, P, U, I, I, P, U, U, I, I]), (x, 'XPutImage', I, [P, W, P, P, I, I, I, I, U, U]), (x, 'XMoveWindow', I, [P, W, I, I]),
            (x, 'XMapRaised', I, [P, W]), (x, 'XUnmapWindow', I, [P, W]), (x, 'XFlush', I, [P]), (x, 'XSync', I, [P, I]), (x, 'XStoreName', I, [P, W, C.c_char_p]), (x, 'XSetInputFocus', I, [P, W, I, W]),
            (x, 'XDisplayWidth', I, [P, I]), (x, 'XDisplayHeight', I, [P, I]), (x, 'XFree', I, [P]), (x, 'XInternAtom', W, [P, C.c_char_p, I]),
            (x, 'XGetWindowProperty', I, [P, W, W, C.c_long, C.c_long, I, W, P, P, P, P, P]), (ext, 'XShapeCombineRectangles', None, [P, W, I, I, I, P, I, I, I]),
            (rr, 'XRRGetMonitors', C.POINTER(Monitor), [P, W, I, P]), (rr, 'XRRFreeMonitors', None, [P])):
        f = getattr(lib, name)
        f.restype, f.argtypes = back, args

    class Glass:
        def __init__(self, wait=8.0):
            self.d = x.XOpenDisplay(None)
            if not self.d:
                raise OSError('no X display')
            self.screen, self.root, self.vis = x.XDefaultScreen(self.d), x.XDefaultRootWindow(self.d), Visual()
            if not self._ready(wait):
                raise OSError('the desktop is not ready for X windows')
            if not x.XMatchVisualInfo(self.d, self.screen, 32, 4, C.byref(self.vis)):
                raise OSError('no see-through windows')
            self.x, self.y, self.w, self.h = self._monitor()
            self.on, self.win = False, None

        def _ready(self, most):
            """데스크톱이 X 쪽 준비를 마칠 때까지 기다린다. 그전에 창을 띄우면 Xwayland가 죽고, 그러면 GNOME까지 함께 꺼진다."""
            name, start, good = x.XInternAtom(self.d, b'_NET_SUPPORTING_WM_CHECK', 0), time.monotonic(), None
            while time.monotonic() - start < most:
                kind, form, n, left, data = W(), I(), W(), W(), P()
                ok = x.XGetWindowProperty(self.d, self.root, name, 0, 1, 0, 0, C.byref(kind), C.byref(form), C.byref(n), C.byref(left), C.byref(data)) == 0 and n.value == 1
                if data:
                    x.XFree(data)
                if ok:
                    good = good or time.monotonic()
                    if time.monotonic() - good > .3:
                        return True
                time.sleep(.05)
            return False

        def _monitor(self):
            """VOX가 보는 화면(주 모니터)의 자리."""
            n = I()
            list_ = rr.XRRGetMonitors(self.d, self.root, 1, C.byref(n))
            try:
                all_ = [list_[i] for i in range(n.value)] if list_ else []
                m = next((m for m in all_ if m.primary), all_[0] if all_ else None)
                return (m.x, m.y, m.w, m.h) if m else (0, 0, x.XDisplayWidth(self.d, self.screen), x.XDisplayHeight(self.d, self.screen))
            finally:
                if list_:
                    rr.XRRFreeMonitors(list_)

        def make(self, w, h):
            self.size = w, h
            look = Look(bg=0, bd=0, free=1, colors=x.XCreateColormap(self.d, self.root, self.vis.visual, 0))
            self.win = x.XCreateWindow(self.d, self.root, 0, 0, w, h, 0, 32, 1, self.vis.visual, 2 | 8 | 512 | 8192, C.byref(look))
            x.XStoreName(self.d, self.win, b'VOX')
            ext.XShapeCombineRectangles(self.d, self.win, 2, 0, 0, None, 0, 0, 0)       # 누를 수 있는 자리가 없다: 모두 아래로 지나간다
            self.gc, self.buf = x.XCreateGC(self.d, self.win, 0, None), C.create_string_buffer(w * h * 4)
            self.image = x.XCreateImage(self.d, self.vis.visual, 32, 2, 0, self.buf, w, h, 32, w * 4)

        def paint(self, image):
            r, g, b, a = image.split()
            m = ImageChops.multiply
            C.memmove(self.buf, Image.merge('RGBA', (m(b, a), m(g, a), m(r, a), a)).tobytes(), len(self.buf) - len(self.buf) % 4)
            x.XPutImage(self.d, self.win, self.gc, self.image, 0, 0, 0, 0, *self.size)

        def holes(self, win, spots):
            """그 창에서 누를 수 있는 자리를 정한다. 나머지는 아래로 지나간다."""
            boxes = (Box * max(1, len(spots)))(*(Box(*s) for s in spots))
            ext.XShapeCombineRectangles(self.d, win, 2, 0, 0, boxes, len(spots), 0, 0)
            x.XFlush(self.d)

        def unfocus(self):
            """키보드를 내려놓는다. 데스크톱이 바로 전에 쓰던 창에 돌려준다."""
            x.XSetInputFocus(self.d, 0, 1, 0)
            x.XFlush(self.d)

        def move(self, px, py):
            x.XMoveWindow(self.d, self.win, self.x + int(px), self.y + int(py))

        def show(self):
            x.XMapRaised(self.d, self.win)
            x.XSync(self.d, 0)
            self.on = True

        def hide(self):
            x.XUnmapWindow(self.d, self.win)
            x.XSync(self.d, 0)
            self.on = False

        def flush(self):
            x.XFlush(self.d)
elif sys.platform == 'win32':
    from ctypes import wintypes as w
    user, gdi, kernel = (C.WinDLL(n, use_last_error=True) for n in ('user32', 'gdi32', 'kernel32'))
    I, Proc = C.c_int, C.WINFUNCTYPE(C.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class Kind(C.Structure):
        _fields_ = [('style', w.UINT), ('proc', Proc), ('more', C.c_int), ('extra', C.c_int), ('instance', w.HINSTANCE), ('icon', w.HICON), ('cursor', w.HANDLE), ('back', w.HBRUSH), ('menu', w.LPCWSTR), ('name', w.LPCWSTR)]

    class Head(C.Structure):
        _fields_ = [('size', w.DWORD), ('w', w.LONG), ('h', w.LONG), ('planes', w.WORD), ('bits', w.WORD), ('pack', w.DWORD), ('bytes', w.DWORD), ('px', w.LONG), ('py', w.LONG), ('used', w.DWORD), ('key', w.DWORD), ('colors', w.DWORD * 3)]

    class Blend(C.Structure):
        _fields_ = [('op', C.c_ubyte), ('flags', C.c_ubyte), ('alpha', C.c_ubyte), ('format', C.c_ubyte)]

    for lib, name, back, args in (
            (user, 'DefWindowProcW', C.c_ssize_t, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]), (user, 'SetProcessDpiAwarenessContext', w.BOOL, [C.c_void_p]), (kernel, 'GetModuleHandleW', w.HMODULE, [w.LPCWSTR]),
            (user, 'CreateWindowExW', w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, I, I, I, I, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]),
            (user, 'SetWindowPos', w.BOOL, [w.HWND, w.HWND, I, I, I, I, w.UINT]), (user, 'ShowWindow', w.BOOL, [w.HWND, I]), (user, 'PeekMessageW', w.BOOL, [C.c_void_p, w.HWND, w.UINT, w.UINT, w.UINT]),
            (user, 'DispatchMessageW', C.c_ssize_t, [C.c_void_p]), (user, 'UpdateLayeredWindow', w.BOOL, [w.HWND, w.HDC, C.c_void_p, C.c_void_p, w.HDC, C.c_void_p, w.DWORD, C.c_void_p, w.DWORD]),
            (gdi, 'CreateCompatibleDC', w.HDC, [w.HDC]), (gdi, 'CreateDIBSection', w.HBITMAP, [w.HDC, C.c_void_p, w.UINT, C.c_void_p, w.HANDLE, w.DWORD]), (gdi, 'SelectObject', w.HGDIOBJ, [w.HDC, w.HGDIOBJ])):
        f = getattr(lib, name)
        f.restype, f.argtypes = back, args

    class Glass:
        def __init__(self, wait=0):
            user.SetProcessDpiAwarenessContext(C.c_void_p(-4))          # 배율이 걸린 화면에서도 진짜 점으로 센다
            self.x, self.y, self.w, self.h = 0, 0, user.GetSystemMetrics(0), user.GetSystemMetrics(1)        # 주 모니터는 언제나 (0, 0)에서 시작한다
            self.on, self.win, self.fresh, self.at = False, None, False, (0, 0)
            self.scale = (user.GetDpiForSystem() or 96) / 96

        def make(self, w_, h_):
            here = kernel.GetModuleHandleW(None)
            self.size, self.proc = (w_, h_), Proc(user.DefWindowProcW)
            user.RegisterClassW(C.byref(Kind(proc=self.proc, instance=here, name='VoxGlass')))
            # 비침, 눌러도 지나감, 맨 앞, 작업 표시줄에 없음, 키보드를 안 뺏음
            self.win = user.CreateWindowExW(0x80000 | 0x20 | 8 | 0x80 | 0x08000000, 'VoxGlass', 'VOX', 0x80000000, 0, 0, w_, h_, None, None, here, None)
            if not self.win:
                raise OSError('no see-through windows')
            self.dc, self.buf = gdi.CreateCompatibleDC(None), C.c_void_p()
            picture = gdi.CreateDIBSection(self.dc, C.byref(Head(size=40, w=w_, h=-h_, planes=1, bits=32)), 0, C.byref(self.buf), None, 0)
            if not picture:
                raise OSError('no see-through windows')
            gdi.SelectObject(self.dc, picture)

        def paint(self, image):
            r, g, b, a = image.split()
            m = ImageChops.multiply
            data = Image.merge('RGBA', (m(b, a), m(g, a), m(r, a), a)).tobytes()
            C.memmove(self.buf, data, len(data))
            self.fresh = True

        def move(self, px, py):
            self.at = int(px), int(py)

        def flush(self):
            """새 그림과 새 자리를 한 번에 보인다."""
            here, size, zero = w.POINT(*self.at), w.SIZE(*self.size), w.POINT(0, 0)
            if self.fresh:
                user.UpdateLayeredWindow(self.win, None, C.byref(here), C.byref(size), self.dc, C.byref(zero), 0, C.byref(Blend(0, 0, 255, 1)), 2)
            else:
                user.SetWindowPos(self.win, None, *self.at, 0, 0, 1 | 4 | 0x10)
            self.fresh = False
            self.listen()

        @staticmethod
        def listen():
            """윈도우가 이 창에 보낸 쪽지를 치운다. 쌓아 두면 다른 프로그램이 기다린다."""
            m = w.MSG()
            while user.PeekMessageW(C.byref(m), None, 0, 0, 1):
                user.DispatchMessageW(C.byref(m))

        def show(self):
            user.ShowWindow(self.win, 4)
            user.SetWindowPos(self.win, -1, 0, 0, 0, 0, 1 | 2 | 0x10)
            self.on = True

        def hide(self):
            user.ShowWindow(self.win, 0)
            self.listen()
            self.on = False
else:
    class Glass:
        def __init__(self, wait=0):
            raise OSError('not on this system yet')
