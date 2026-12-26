"""PC 화면을 폰으로 보여 준다. 조종석(helm.py)에 앉은 폰이 아니면 이 길로 마우스도 키보드도 움직일 수 없다.

폰이 보고 있는 동안에만 화면을 찍고, 아무 데도 남기지 않는다. 바뀐 장면만 보내고, 폰이 다 그렸다고 답한 만큼만 보내서 느린 인터넷에서도 밀리지 않는다.
"""
import asyncio
import io
import json
import time

from aiohttp import WSMsgType

from .desktop import ToolError
from .lang import L

WIDE = (640, 2560)                       # 폰이 고를 수 있는 그림의 폭
RATE, FAST = 15, 30                      # 1초에 많아야 이만큼. 폰 데이터를 아낀다. 직접 조종할 때는 손을 따라가야 해서 더 자주
AHEAD = 2                                # 폰이 아직 못 그린 그림이 이만큼이면 기다린다
MOVING, STILL = dict(quality=58), dict(quality=86, subsampling=0)      # 움직일 때는 가볍게, 멈추면 또렷하게 한 번 더


class Eye:
    """화면에서 보낼 만한 그림을 하나씩 꺼낸다."""

    def __init__(self, screen):
        self.screen, self.wide = screen, 960
        self.last = self.raw = None
        self.sharp, self.at, self.rate = True, 0, RATE

    def next(self):
        time.sleep(max(0, self.at + 1 / self.rate - time.monotonic()))       # 그동안 쌓인 장면은 버리고 가장 새것을 가져온다
        image = self.screen.grab(self.wide, .4)
        raw = image and image.tobytes()
        if raw is None or raw == self.raw:
            if self.sharp or not self.last:
                return None
            self.sharp = True
            return self.pack(self.last, STILL)
        self.last, self.raw, self.sharp, self.at = image, raw, False, time.monotonic()
        return self.pack(image, MOVING)

    @staticmethod
    def pack(image, how):
        out = io.BytesIO()
        image.save(out, 'JPEG', **how)
        return out.getvalue()


class View:
    def __init__(self, screen):
        self.screen, self.now, self.helm = screen, None, None
        self.shut = ''                   # 화면을 못 보여 주는 까닭. 그동안은 조종도 못 한다

    async def serve(self, ws, allowed, token=None):
        """allowed()가 참인 동안 보여 준다. 새로 보는 화면이 생기면 먼저 것은 끝난다."""
        self.now, eye, flying, room = ws, Eye(self.screen), 0, asyncio.Event()
        room.set()

        async def listen():
            nonlocal flying
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    m = json.loads(msg.data)
                except ValueError:
                    continue
                if not isinstance(m, dict):
                    continue
                if m.get('t') == 'got':
                    flying = max(0, flying - 1)
                    room.set()
                elif m.get('t') == 'wide' and type(m.get('w')) is int:
                    eye.wide = max(WIDE[0], min(WIDE[1], m['w'])) // 2 * 2
                elif m.get('t') == 'hand' and self.now is ws and not self.shut and allowed():
                    self.helm.feed(token, m.get('a'))
                elif m.get('t') == 'off' and self.helm.on(token):
                    self.helm.leave()
        ear, self.shut = asyncio.create_task(listen()), ''
        self.helm.back(token)
        try:
            while not ws.closed and not ear.done() and self.now is ws and allowed():
                eye.rate = FAST if self.helm.on(token) else RATE
                if flying >= AHEAD:
                    room.clear()
                    try:
                        await asyncio.wait_for(room.wait(), 1)
                    except asyncio.TimeoutError:
                        pass
                    continue
                try:
                    data = await asyncio.to_thread(eye.next)
                except ToolError as e:
                    if self.shut != str(e):
                        self.shut = str(e)
                        await ws.send_json({'off': self.shut})
                    eye = self._again(eye)
                    await asyncio.sleep(1.5)
                    continue
                if data and allowed():
                    self.shut, flying = '', flying + 1
                    await ws.send_bytes(data)
        except (ConnectionError, RuntimeError):
            pass
        finally:
            ear.cancel()
            if self.now is ws:
                self.now = None
                self.helm.gone(token)
                await asyncio.to_thread(self.screen.ungrab)

    def _again(self, old):
        new = Eye(self.screen)
        new.wide = old.wide
        return new
