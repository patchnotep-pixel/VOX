"""복스가 폰에서 PC로 건너가 커서로 일하는 모습. 보여 주기만 한다. 안 되는 PC에서도 일은 똑같이 한다."""
import contextlib
import contextvars
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from .desktop import ToolError
from .lang import L

COME, GO = 1.4, .92                      # 건너오고 돌아가는 데 걸리는 시간(초). pointer.py와 같다
LEASH = contextvars.ContextVar('leash', default=None)      # 지금 하는 일의 줄. 끊기면 그 일은 더 누르지도 치지도 못한다

# 화면에서 손으로 하는 일. 이걸 할 때만 건너간다
HANDS = {'open_app', 'close_app', 'open_url', 'web_search', 'play_video', 'browser', 'type_text', 'press_keys', 'click', 'scroll', 'open_file', 'terminal_run', 'terminal_type', 'terminal_choose', 'terminal_key'}


class Leash:
    """cut이면 끝난 일이다. go가 내려가 있으면 사람이 PC를 잡고 있는 것이라, 놓을 때까지 손도 눈도 쉰다."""

    def __init__(self):
        self.cut, self.go = False, threading.Event()
        self.turn = self.seen = self.did = 0       # 사람이 잡은 횟수, 지금 걸음을 시작할 때의 횟수, 이 걸음에서 손을 쓴 횟수
        self.since, self.slept = 0, 0.             # 쉰 시간은 일한 시간으로 치지 않는다
        self.go.set()

    def hold(self):
        if self.cut or not self.go.is_set():
            return False
        self.turn, self.since = self.turn + 1, time.monotonic()
        self.go.clear()
        return True

    def loose(self):
        if not self.go.is_set():
            self.slept += time.monotonic() - self.since
            self.go.set()

    def snap(self):
        self.cut = True
        self.go.set()


class Moved(ToolError):
    """사람이 만지는 동안 화면이 달라졌다. 하던 걸음을 처음부터 다시 본다."""


def begin():
    """새 걸음. 여기서부터 본 화면은 믿어도 된다."""
    if leash := LEASH.get():
        leash.seen, leash.did = leash.turn, 0


def held(spot=False):
    """멈추라고 했으면 그만두고, 사람이 잡고 있으면 기다린다. spot: 화면의 자리를 보고 하는 일이라, 그사이 사람이 만졌으면 꼭 다시 봐야 한다."""
    leash = LEASH.get()
    if not leash:
        return
    leash.go.wait()
    if leash.cut:
        raise ToolError(L('Stopped.', '멈췄어.'))
    if leash.turn != leash.seen and (spot or not leash.did):
        raise Moved(L('The screen changed.', '화면이 달라졌어.'))
    leash.seen = leash.turn


@contextlib.contextmanager
def grip(hand, spot=False):
    """손을 한 번 쓰는 동안. 사람의 손짓과 섞이지 않는다."""
    leash = LEASH.get()
    while True:
        held(spot)
        hand.acquire()
        if not leash or leash.go.is_set() and not leash.cut:
            break
        hand.release()
    try:
        yield
        if leash:
            leash.did += 1
    finally:
        hand.release()


def hush(text):
    """비밀번호처럼 생긴 글자는 말풍선에 그대로 띄우지 않는다."""
    return '•' * min(12, len(text)) if re.fullmatch(r'(?=\S*\d)(?=\S*[A-Za-z])(?=\S*[^\w.,:/@-])\S{6,64}', text) else text


class Trip:
    def __init__(self, screen):
        self.screen, self.child, self.lock = screen, None, threading.RLock()
        self.out, self.free, self.dead = False, 0, 0          # PC에 나와 있는지, 다음 일을 해도 되는 때, 안 되는 걸 알게 된 때
        self.x, self.y = .5, .75
        self.hit = self.hid = 0                                # 마지막으로 누른 때, 마지막으로 숨어 있던 때
        self.hand = threading.RLock()                          # 마우스와 키보드는 하나뿐이다. 복스와 폰의 사람이 번갈아 쥔다
        self.veil = None                                       # 화면 구석의 작은 복스를 잠깐 가리는 법. 데스크탑 모드일 때만 있다

    def _tell(self, **order):
        with self.lock:
            if self.dead and time.monotonic() - self.dead < 600:
                return False
            try:
                if not self.child or self.child.poll() is not None:
                    if self.child and self.child.returncode == 3 or order['do'] != 'come':
                        self.dead, self.child = time.monotonic() if self.child and self.child.returncode == 3 else 0, None
                        return False
                    self.child = subprocess.Popen([sys.executable, '-m', 'vox.pointer', self.eyes], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                  cwd=Path(__file__).resolve().parent.parent, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
                    self.free = time.monotonic() + .6
                self.child.stdin.write(json.dumps(order).encode() + b'\n')
                self.child.stdin.flush()
                return True
            except (OSError, ValueError):
                self.dead, self.child = time.monotonic(), None
                return False

    eyes = 'blue'

    def able(self):
        return (sys.platform == 'win32' or bool(os.environ.get('DISPLAY'))) and not (self.dead and time.monotonic() - self.dead < 600)

    def come(self, eyes='blue', after=0., spot=None):
        """폰에서 튀어나온 복스가 after초 뒤에 화면 아래에서 올라온다. spot이 있으면 그 자리의 작은 복스가 뛰어나온다. 기다리지 않는다."""
        self.eyes = eyes
        if self.able() and self._tell(do='come', x=self.x, y=self.y, after=after, spot=spot):
            self._tell(do='eyes', v=eyes)
            self.out, self.free = True, max(self.free, time.monotonic()) + after + COME
        return self.out

    def settle(self):
        """건너오는 중이면 다 올 때까지."""
        time.sleep(max(0, min(4, self.free - time.monotonic())))

    def move(self, x, y):
        """화면의 (x, y) 점으로 가서 멈출 때까지 기다린다."""
        w, h = self.screen.size
        if not self.out or not w or not h:
            return
        self.settle()
        far = math.hypot((x / w - self.x) * w / h, y / h - self.y) * 1000
        self.x, self.y, long = x / w, y / h, min(.7, .2 + far / 1900)
        if self._tell(do='move', x=self.x, y=self.y, **{'for': long}):
            time.sleep(long + .04)

    def show(self, do, text=''):
        if self.out:
            self.settle()
            self._tell(do=do, text=text)
            self.hit = time.monotonic() if do == 'click' else self.hit

    def duck(self):
        """화면을 찍기 전에 숨는다. 커서가 AI의 눈을 가리거나, 화면이 바뀐 것처럼 보이지 않게."""
        if self.veil:
            self.veil(True)
            time.sleep(.15)
        if self.out:
            self.settle()
            time.sleep(max(0, min(.4, self.hit + .4 - time.monotonic())))      # 방금 누른 자리의 물결은 보이고 나서
            if self._tell(do='duck') and time.monotonic() - self.hid > .25:
                time.sleep(.2)

    def back(self, roam=False):
        if self.veil:
            self.veil(False)
        if self.out:
            self._tell(do='back')
            self.hid = time.monotonic()
            if roam:
                self._tell(do='free')

    def rest(self, leash):
        """사람이 PC를 잡았다. 말 한마디 하고 커서에서 비켜 있는다."""
        if self.out and self._tell(do='type', text=L('You take it, I\'ll wait', '기다릴게')):
            time.sleep(1.3)
            if not leash.go.is_set():
                self._tell(do='duck')

    def leave(self):
        """폰으로 돌아간다. 화면에서 사라질 때까지 걸리는 시간을 돌려준다."""
        out, self.out = self.out, False
        if out and self._tell(do='leave'):
            return GO
        return 0.

    def close(self):
        with self.lock:
            if self.child:
                try:
                    self.child.stdin.close()
                except OSError:
                    pass
                self.child = None


class Shown:
    """진짜 화면과 손(Screen) 앞에 서서, 하는 일마다 커서로 보여 주고 멈추라는 말을 확인한다."""

    def __init__(self, real, trip):
        self.real, self.trip = real, trip

    def __getattr__(self, name):
        return getattr(self.real, name)

    def shot(self):
        held()
        self.trip.duck()
        try:
            return self.real.shot()
        finally:
            self.trip.back()

    def settle(self, limit=6.0):
        held()
        self.trip.duck()
        try:
            return self.real.settle(limit)
        finally:
            self.trip.back(roam=True)

    def point(self, x, y):
        held(True)
        self.trip.move(x, y)
        with grip(self.trip.hand, True):
            self.real.point(x, y)

    def button(self, which='left'):
        held(True)
        self.trip.show('click')
        with grip(self.trip.hand, True):
            self.real.button(which)

    def keys(self, combo):
        held()
        self.trip.show('keys', combo)
        with grip(self.trip.hand):
            self.real.keys(combo)

    def paste(self, text, terminal=False):
        held()
        self.trip.show('type', hush(text))
        with grip(self.trip.hand):
            self.real.paste(text, terminal)

    def scroll(self, steps):
        held()
        self.trip.show('keys', '↓' if steps > 0 else '↑')
        with grip(self.trip.hand):
            self.real.scroll(steps)

    def move(self, dx, dy):
        with grip(self.trip.hand):
            self.real.move(dx, dy)
