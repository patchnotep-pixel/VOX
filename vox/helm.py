"""폰으로 PC를 조종하는 자리.

PC 화면을 보고 있는 바로 그 폰만, PIN을 새로 누르고, PC 앞에서 한 번 허락받은 기기만 앉을 수 있다.
한동안 손을 안 대거나, 폰이 잠기거나, PC에서 끊으면 끝난다. 손은 복스와 하나를 나눠 쓴다: 사람이 잡으면 복스가 놓고 기다린다.
"""
import asyncio
import math
import queue
import secrets
import threading
import time

from .desktop import ToolError
from .lang import L

IDLE = 180                               # 이만큼(초) 아무것도 안 만지면 끝난다
GRACE = 12                               # 인터넷이 잠깐 끊긴 것은 이만큼 봐준다
ANSWER = 90                              # PC 앞에서 허락해 주기를 기다리는 시간
MOST = 2000                              # 한 번에 적을 수 있는 글자
BUTTONS = {'left', 'right', 'middle'}


def squeeze(batch):
    """밀린 것을 줄인다. 지나간 자리는 건너뛰고, 굴린 것은 더하고, 이어서 친 글자는 한 번에 넣는다."""
    out = []
    for e in batch:
        last = out[-1] if out else ('', )
        if e[0] == last[0] == 'move':
            out[-1] = e
        elif e[0] == last[0] == 'roll':
            out[-1] = ('roll', last[1] + e[1], last[2] + e[2])
        elif e[0] == last[0] == 'text' and not e[2] and '\n' not in last[1] and len(last[1]) + len(e[1]) < MOST:
            out[-1] = ('text', last[1] + e[1], last[2])
        else:
            out.append(e)
    return out


class Helm:
    def __init__(self, gate, screen, hand, terminal, known):
        self.gate, self.screen, self.hand = gate, screen, hand      # 진짜 손, 그리고 복스와 번갈아 쥐는 자물쇠
        self.terminal, self.known = terminal, known                  # 앞에 있는 창이 터미널인지, 아는 키인지
        self.token = self.asked = self.line = None
        self.at = self.lost = 0
        self.name, self.no, self.tasks = '', {}, set()
        self.changed = lambda **what: None                           # 폰과 PC에 알리는 법. app.py가 정한다
        self.touched = lambda: None                                  # 사람이 손을 댔다
        self.here = lambda token: False                              # 그 폰이 지금 복스와 이어져 있는지

    # ------------------------------------------------ 앉기
    def on(self, token):
        return token is not None and token == self.token

    def sit(self, token, device, name, sure=False):
        """PIN까지 맞은 다음. 조종 PIN을 알거나(sure) 허락받은 기기면 바로 앉고('on'), 처음이면 PC 앞에 물어본다('wait')."""
        mark = self.gate.mark(device)
        if sure or self.gate.driver(device):
            self.take(token, name)
            return 'on'
        if self.no.get(mark, 0) > time.monotonic():
            raise ToolError(L('Someone at the PC said no. Try again in a minute.', 'PC에서 안 된다고 했어. 1분 뒤에 다시 해 줘.'))
        if self.asked and not self.asked[1].done():      # 새로 물어보면 먼저 묻던 것은 거둔다
            self.asked[1].set_result(None)
        self._go(self._permit(token, device, name))
        return 'wait'

    def _go(self, work):
        task = asyncio.get_running_loop().create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _permit(self, token, device, name):
        """PC 화면에서만 대답할 수 있다. 폰이 보낸 대답은 여기까지 오지 않는다."""
        ident, answer = 'permit-' + secrets.token_hex(8), asyncio.get_running_loop().create_future()
        self.asked = ident, answer, L(f'This {name} wants to control the PC. Let it?', f'{name}에서 이 PC를 조종하고 싶대. 허락할까?')
        self.changed(ask=ident, text=self.asked[2])
        try:
            end = seen = time.monotonic()
            while not answer.done() and time.monotonic() - end < ANSWER and time.monotonic() - seen < GRACE:
                await asyncio.wait({answer}, timeout=1)
                if self.here(token):
                    seen = time.monotonic()
            ok = answer.result() if answer.done() else 0
        finally:
            if self.asked and self.asked[0] == ident:
                self.asked = None
                self.changed(ask=None)
        if not self.here(token):                 # 그사이 폰이 가 버렸다
            return
        if ok:
            self.gate.let(device)
            self.take(token, name)
        elif ok is not None:                     # 폰이 먼저 그만뒀으면 할 말이 없다
            if ok is False:
                self.no[self.gate.mark(device)] = time.monotonic() + 60
            self.changed(why='no' if ok is False else 'late')

    def question(self):
        """지금 PC에서 물어보고 있는 것. 나중에 온 작은 복스도 알아야 한다."""
        return {'id': self.asked[0], 'text': self.asked[2], 'both': True} if self.asked else None

    def answer(self, ident, ok):
        """PC에서 고른 대답. 이 물음에 대한 것이면 True."""
        if not self.asked or ident != self.asked[0]:
            return False
        if not self.asked[1].done():
            self.asked[1].set_result(ok is True)
        return True

    def take(self, token, name):
        self.leave('new')
        self.token, self.name, self.at, self.lost, self.line = token, name, time.monotonic(), 0, queue.Queue()
        threading.Thread(target=self._work, args=(self.line,), daemon=True).start()
        self.line.put(('wake',))
        self.changed(on=True)
        self._go(self._watch(self.line))

    def leave(self, why='off'):
        """손을 뗀다. 누르고 있던 것이 있으면 놓고 간다. 허락을 기다리는 중이었으면 물어보는 것도 거둔다."""
        if self.asked and not self.asked[1].done():
            self.asked[1].set_result(None)
        line, self.token, self.line = self.line, None, None
        if line:
            line.put(None)
            self.changed(on=False, why=why)

    def gone(self, token):
        """보고 있던 화면이 닫혔다. 곧 돌아오면 이어서 한다."""
        if self.on(token) and not self.lost:
            self.lost = time.monotonic()
            self.line.put(('drop',))

    def back(self, token):
        if self.on(token):
            self.lost = 0

    async def _watch(self, line):
        while self.line is line:
            await asyncio.sleep(1)
            now = time.monotonic()
            if self.line is not line:
                break
            if self.lost and now - self.lost > GRACE:
                self.leave('gone')
            elif now - self.at > IDLE:
                self.leave('idle')

    # ------------------------------------------------ 폰이 보낸 손짓
    def feed(self, token, acts):
        """[이름, 값…]의 목록. 모르는 것은 버린다. 화면을 만진 것이면 복스가 먼저 손을 놓는다."""
        if not self.on(token) or not isinstance(acts, list):
            return
        good = [e for a in acts[:64] if (e := self.read(a))]
        if good and self.line.qsize() < 400:
            self.at = time.monotonic()
            self.touched()
            for e in good:
                self.line.put(e)

    def read(self, a):
        if not isinstance(a, list) or not a or not isinstance(a[0], str):
            return None
        do, rest = a[0], a[1:]
        number = lambda v, most: type(v) in (int, float) and math.isfinite(v) and abs(v) <= most      # noqa: E731
        spot = len(rest) >= 2 and number(rest[0], 1) and number(rest[1], 1) and rest[0] >= 0 and rest[1] >= 0
        if do == 'move' and spot:
            return 'move', rest[0], rest[1]
        if do in ('down', 'up', 'click') and spot and len(rest) == 3 and isinstance(rest[2], str) and rest[2] in BUTTONS:
            return do, *rest
        if do == 'roll' and len(rest) == 2 and number(rest[0], 4) and number(rest[1], 4):
            return 'roll', rest[0], rest[1]
        if do == 'still':
            return ('still',)
        if do == 'keys' and len(rest) == 1 and isinstance(rest[0], str) and len(rest[0]) < 40:
            parts = rest[0].split('+')
            return ('keys', rest[0]) if 1 <= len(parts) <= 4 and all(self.known(p) for p in parts) else None
        if do == 'text' and len(rest) == 2 and isinstance(rest[0], str) and type(rest[1]) is int and 0 <= rest[1] <= 200 and (rest[0] or rest[1]):
            clean = ''.join(c for c in rest[0][:MOST].replace('\r', '') if c in '\n\t' or c.isprintable() or c in '\u200d\ufe0f')
            return 'text', clean, rest[1]
        return None

    # ------------------------------------------------ 진짜로 움직이기
    def _work(self, line):
        held, typed, shut = set(), 0, False
        try:
            while not shut:
                try:
                    batch = [line.get(timeout=.4 if typed else None)]
                except queue.Empty:
                    if time.monotonic() - typed > 1.5:              # 다 친 것 같으면 원래 복사해 둔 것을 돌려놓는다
                        typed = 0
                        self._try(self.screen.give_back)
                    continue
                while not line.empty():
                    batch.append(line.get())
                if None in batch:
                    batch, shut = batch[:batch.index(None)], True
                for e in squeeze(batch):
                    if e[0] == 'text':
                        typed = time.monotonic()
                    elif e[0] == 'keys' and typed:                   # 복사나 붙여넣기는 원래 것을 돌려놓고 나서
                        typed = 0
                        self._try(self.screen.give_back)
                    if e[0] in ('down', 'up'):
                        (held.add if e[0] == 'down' else held.discard)(e[3])
                    if e[0] == 'drop':
                        self._free(held)
                    else:
                        self._try(self._do, e)
        finally:
            self._free(held)
            if typed:
                self._try(self.screen.give_back)

    def _free(self, held):
        for which in list(held):
            self._try(self.screen.press, which, False)
        held.clear()

    def _try(self, do, *a):
        try:
            with self.hand:
                do(*a)
        except ToolError as e:
            self.changed(note=str(e))
        except Exception as e:
            print(f'· helm: {type(e).__name__} {str(e)[:120]}', flush=True)

    def _do(self, e):
        do, s = e[0], self.screen
        if do in ('move', 'down', 'up', 'click'):
            w, h = s.size
            s.at(min(w - 1, e[1] * w), min(h - 1, e[2] * h))
            if do == 'click':
                time.sleep(.012)
                s.press(e[3], True)
                time.sleep(.024)
                s.press(e[3], False)
            elif do != 'move':
                time.sleep(.008)
                s.press(e[3], do == 'down')
        elif do == 'roll':
            s.roll(e[1] * s.size[0], e[2] * s.size[1])
        elif do == 'still':
            s.roll(0, 0, True)
        elif do == 'keys':
            s.keys(e[1])
        elif do == 'text':
            if e[2]:
                s.tap('backspace', e[2])
            for n, part in enumerate(e[1].split('\n')):
                if n:
                    s.tap('enter')
                if part:
                    s.write(part, self.terminal())
        elif do == 'wake':
            s.wake()
