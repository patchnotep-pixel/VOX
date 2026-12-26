"""윈도우의 소리 길(WASAPI). 스피커로 나가는 소리를 듣는 귀와, 딱 소리를 제때 내보내는 입. music.py만 쓴다.

COM을 라이브러리 없이 바로 부른다. 여는 실, 쓰는 실, 닫는 실이 모두 같아야 한다.
"""
import ctypes as C
import time
import uuid
from ctypes import wintypes as w

import numpy as np

ole = C.WinDLL('ole32')
ole.CoCreateInstance.argtypes = [C.c_void_p, C.c_void_p, w.DWORD, C.c_void_p, C.c_void_p]
ole.CoTaskMemFree.argtypes = [C.c_void_p]
CONVERT = 0x80000000 | 0x08000000                # 우리가 달라는 빠르기로 윈도우가 바꿔 준다
LOOPBACK = 0x00020000                            # 마이크가 아니라 스피커로 나가는 소리
LONG = 2_000_000                                 # 소리 길의 길이: 0.2초(100나노초로 센다)


def guid(text):
    return (C.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


FINDER, IFINDER = guid('BCDE0395-E52F-467C-8E3D-C4579291692E'), guid('A95664D2-9614-4F35-A746-DE8DB63617E6')
CLIENT, CATCH, GIVE = guid('1CB9AD4C-DBFA-4C32-B178-C2F568A703B2'), guid('C8ADBD64-E71E-48A0-A4DE-185C395CD317'), guid('F294ACFC-3146-4483-A7BF-ADDCA7C260E2')


class Shape(C.Structure):
    _pack_ = 1
    _fields_ = [('tag', w.WORD), ('channels', w.WORD), ('rate', w.DWORD), ('bytes', w.DWORD), ('block', w.WORD), ('bits', w.WORD), ('more', w.WORD)]


class Com:
    """COM 물건 하나. 몇 번째 함수인지로 부른다."""

    def __init__(self):
        self.p = C.c_void_p()

    def __call__(self, n, *args):
        table = C.cast(self.p, C.POINTER(C.POINTER(C.c_void_p))).contents
        back = C.WINFUNCTYPE(C.c_long, C.c_void_p, *(type(a) if not hasattr(a, '_obj') else C.c_void_p for a in args))(table[n])(self.p, *args)
        if back < 0:
            raise OSError(f'WASAPI {n}: {back & 0xffffffff:08x}')
        return back

    def free(self):
        if self.p:
            table = C.cast(self.p, C.POINTER(C.POINTER(C.c_void_p))).contents
            C.WINFUNCTYPE(C.c_ulong, C.c_void_p)(table[2])(self.p)
            self.p = C.c_void_p()


class Road:
    """지금 쓰는 스피커로 난 소리 길 하나."""

    def __init__(self, rate, flags, service):
        ole.CoInitializeEx(None, 0)
        self.finder, self.device, self.client, self.box = Com(), Com(), Com(), Com()
        try:
            if ole.CoCreateInstance(C.byref(FINDER), None, 23, C.byref(IFINDER), C.byref(self.finder.p)) < 0:
                raise OSError('no sound')
            self.device = self.pick()
            self.name = self.id(self.device)
            self.device(3, C.byref(CLIENT), w.DWORD(23), C.c_void_p(), C.byref(self.client.p))
            shape = Shape(1, 1, rate, rate * 2, 2, 16, 0)
            self.client(3, C.c_int(0), w.DWORD(flags | CONVERT), C.c_longlong(LONG), C.c_longlong(0), C.byref(shape), C.c_void_p())
            self.client(14, C.byref(service), C.byref(self.box.p))
            self.client(10)
        except OSError:
            self.close()
            raise

    def pick(self):
        found = Com()
        self.finder(4, C.c_int(0), C.c_int(1), C.byref(found.p))
        return found

    @staticmethod
    def id(device):
        text = C.c_wchar_p()
        device(5, C.byref(text))
        name = text.value
        ole.CoTaskMemFree(text)
        return name

    def moved(self):
        """쓰는 스피커가 바뀌었는지(이어폰을 꽂았을 때처럼)."""
        now = self.pick()
        try:
            return self.id(now) != self.name
        finally:
            now.free()

    def close(self):
        for one in (self.box, self.client, self.device, self.finder):
            one.free()


class Listen(Road):
    def __init__(self, rate):
        super().__init__(rate, LOOPBACK, CATCH)
        self.checked = 0

    def read(self):
        """새로 나온 소리(16비트). 1초 동안 아무 소리도 안 나가면 None, 스피커가 바뀌었으면 빈 값."""
        end = time.monotonic() + 1
        while True:
            parts = []
            while True:
                n = w.UINT()
                self.box(5, C.byref(n))
                if not n.value:
                    break
                at, count, flags = C.c_void_p(), w.UINT(), w.DWORD()
                self.box(3, C.byref(at), C.byref(count), C.byref(flags), C.c_void_p(), C.c_void_p())
                parts.append(bytes(count.value * 2) if flags.value & 2 else C.string_at(at, count.value * 2))
                self.box(4, w.UINT(count.value))
            now = time.monotonic()
            if now - self.checked > 3:
                self.checked = now
                if self.moved():
                    return b''
            if parts:
                return b''.join(parts)
            if now > end:
                return None
            time.sleep(.008)


class Play(Road):
    def __init__(self, rate):
        super().__init__(rate, 0, GIVE)

    def left(self):
        """적어 두었는데 아직 안 나간 칸 수."""
        n = w.UINT()
        self.client(6, C.byref(n))
        return n.value

    def write(self, x):
        data, at = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes(), C.c_void_p()
        self.box(3, w.UINT(len(x)), C.byref(at))
        C.memmove(at, data, len(data))
        self.box(4, w.UINT(len(x)), w.DWORD(0))
