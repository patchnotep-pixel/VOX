"""구석의 작은 복스와 집이 화면 어디에 있고 어떻게 움직이는지. 리눅스(widget.py)와 윈도우(corner.py)가 함께 쓴다.

창을 만들고 그리는 일은 두 쪽이 따로 한다. 여기서 부르는 창은 move, get_position, get_size, show, hide, destroy, get_visible, is_active를 알고,
두 쪽은 later, cancel, say, screens, drift, front, reveal, cut, showing, look_in, leave_den, type, open, pick을 채워 넣는다.
"""
import json
import os
from collections import namedtuple

from .lang import use

SIZE, EDGE = (400, 620), 8               # 투명한 창의 크기, 화면 끝에서 띄우는 만큼
VOX, HOME = (216, 172), (-100, -8)        # 그 안에서 복스가 차지하는 크기, 처음 앉는 자리(음수는 오른쪽 끝과 아래 끝에서부터)
HUNG, HAND = (384, 384), (192, 192)      # 손을 잡혀 매달린 복스의 창과, 그 안에서 마우스가 있는 자리(hang.js와 같다)
ROOM, LEAST = (460, 660), (340, 420)      # 대화 창
HUT, HOUSE, LOT = (320, 336), (200, 190), (22, -12)       # 작은 집의 창, 그 안에서 집이 차지하는 크기, 처음 놓이는 자리(왼쪽 아래)
DEN, NOOK = (980, 700), (480, 380)        # 집 안이 보이는 창
QUIET = int(os.getenv('VOX_QUIET') or 300)          # 이만큼(초) 부르지 않으면 집에 간다
Area = namedtuple('Area', 'x y width height')
Monitor = namedtuple('Monitor', 'full work main')     # 모니터 하나: 전체, 작업 표시줄을 뺀 자리, 주 모니터인지


class Nook:
    def settle(self, spot, house):
        """처음 모습."""
        self.room = None
        self.loaded = self.inside = False       # 페이지가 떴는지, 마우스가 복스 위에 있는지
        self.spot = spot if self.fair(spot) else [*HOME, None]      # 복스가 앉은 자리: 가까운 끝에서 얼마나 떨어졌는지, 몇 번째 모니터인지
        self.sling = self.slung = None          # 매달린 복스의 창과 페이지
        self.side, self.last, self.eyes, self.gone, self.aside = 0, (0, 0), (108, 86), 0, False
        self.grab, self.loose = 0, False         # 몇 번째로 잡은 것인지, 마우스를 벌써 놓았는지
        self.lot = house if self.fair(house) else [*LOT, None]        # 집이 놓인 자리. spot과 같은 식으로 적는다
        self.den = self.inner = None              # 집 안이 보이는 창과 페이지
        self.at, self.step, self.route, self.parked, self.ahead, self.ajar = 'out', None, None, None, False, False
        self.cart = self.load = self.hauling = self.hauled = None        # 집을 끌 때 쓰는 창과 페이지, 누른 자리, 끌고 온 자리
        self.junk = 0
        self.hut, self.yard = None, None

    @staticmethod
    def send_up(m):
        """앱(host.py)에 알린다."""
        print('\x1e' + json.dumps(m), flush=True)

    def told(self, text):
        """페이지가 부탁한 창 일."""
        try:
            m = json.loads(text)
        except ValueError:
            return
        if 'holes' in m:
            self.cut(self.win, m['holes'][:8])
        if 'type' in m:
            self.type(m['type'] is True)
        if 'lang' in m:
            use(m['lang'])
        if m.get('open'):
            self.open()
        if m.get('pick') and self.room:
            self.pick()
        if isinstance(m.get('near'), dict):
            self.near(m['near'])
        if 'lift' in m:
            self.lift(*m['lift'])
        if m.get('hung') == 'hand':              # 매달린 복스가 보인다. 벌써 놓았으면 구석의 복스를 숨기지 않는다
            if self.side and not self.loose:
                self.js('lifted()')
        elif m.get('hung') == 'walk' and self.route:
            self.js('gone()')
        if 'dropped' in m:
            self.land(*m['dropped'], m['dizzy'] is True)
        self.at_home(m)

    # ------------------------------------------------ 자리
    @staticmethod
    def fair(spot):
        return isinstance(spot, list) and len(spot) == 3 and all(isinstance(v, int) and abs(v) < 20000 for v in spot[:2]) and (spot[2] is None or isinstance(spot[2], int))

    def lay(self, spot, size):
        """적어 둔 자리(가까운 끝에서 잰 거리, 모니터)가 지금 화면의 어디인지. 저장한 모니터가 없으면 주 모니터."""
        all_, (x, y, n) = self.screens(), spot
        m = all_[n] if n is not None and 0 <= n < len(all_) else next((m for m in all_ if m.main), all_[0] if all_ else None)
        if not m:
            return None, 0, 0
        area = m.work
        x, y = area.x + (x if x >= 0 else area.width - size[0] + x), area.y + (y if y >= 0 else area.height - size[1] + y)
        return m, max(area.x - 10, min(area.x + area.width - size[0] + 10, x)), max(area.y, min(area.y + area.height - size[1] - 4, y))

    def seat(self):
        """복스가 앉을 모니터와, 그 자리의 왼쪽 위."""
        return self.lay(self.spot, VOX)

    def place(self):
        """복스가 앉을 자리에 창을 맞춘다. 창은 화면 밖으로 나가지 않고, 대신 창 안에서 복스의 자리가 바뀐다."""
        m, x, y = self.seat()
        if not m:
            return False
        area, full = m.work, m.full
        left = max(area.x + EDGE, min(area.x + area.width - SIZE[0] - EDGE, x - (SIZE[0] - VOX[0]) // 2))
        flip = y - area.y < 300 and area.height > 560                    # 위에 말풍선이 들어갈 자리가 없으면 아래로 낸다
        top = min(y, area.y + area.height - SIZE[1] - 4) if flip else y + VOX[1] - SIZE[1]
        top = max(area.y + (0 if flip else 4), top)
        self.win.move(left, top)
        self.js(f'placed({left - full.x},{top - full.y},{full.width},{full.height},{x - left},{y - top},{str(flip).lower()})')
        self.dodge()
        return False

    def dodge(self, *a):
        """대화 창이 앞에 와서 겹치면 비켜 준다."""
        room, over = self.room, False
        if room and room.get_visible() and room.is_active():
            (x, y), (w, h) = room.get_position(), room.get_size()
            _, sx, sy = self.seat()
            over = x < sx + VOX[0] - 30 and sx + 30 < x + w and y < sy + VOX[1] - 20 and sy + 30 < y + h
        if over != self.aside:
            self.aside = over
            self.js(f'aside({str(over).lower()})')
        return False

    def edges(self, x, y, size, first):
        """화면의 그 자리를 가까운 끝에서 잰 거리로 적는다. 화면 크기가 바뀌어도 구석은 구석이다. first는 처음 자리."""
        all_, mx, my = self.screens(), int(x) + size[0] // 2, int(y) + size[1] // 2

        def far(m):
            f = m.full
            return max(f.x - mx, 0, mx - f.x - f.width + 1) ** 2 + max(f.y - my, 0, my - f.y - f.height + 1) ** 2
        n = min(range(len(all_)), key=lambda i: far(all_[i]))
        m, area = all_[n], all_[n].work

        def near(v, room, home):
            v = int(max(0, min(room, v)))
            return (v if v < room / 2 else min(-1, v - room)), abs(v - (home if home >= 0 else room + home)) < 46
        (x, u), (y, v) = near(x - area.x, area.width - size[0], first[0]), near(y - area.y, area.height - size[1], first[1])
        return [*(first if u and v else (x, y)), None if m.main or len(all_) == 1 else n]      # 처음 자리 근처에 놓으면 딱 맞춰 준다

    def js(self, what):
        self.say(self.view, f'window.placed && {what}')

    def tell(self, view, what):
        if view:
            self.say(view, f'window.where && {what}')

    # ------------------------------------------------ 옮기기. 손을 잡고 끌면 매달린 복스가 다른 창에서 마우스를 따라온다.
    # 누르고 있는 창이 함께 움직이면 마우스의 자리가 흔들려서, 이 창은 놓을 때까지 그대로 둔다
    def near(self, look):
        """마우스가 손 위에 왔다. 곧 끌지도 모르니 매달린 복스를 준비한다."""
        self.look = json.dumps(look)
        if not self.sling:
            self.sling, self.slung = self.drift('hang', HUNG, self.win.get_position(), self.hang_on)
        else:
            self.hang(f'dress({self.look})')
        self.rest_sling()

    def rest_sling(self):
        """한동안 안 쓰면 치운다."""
        if self.gone:
            self.cancel(self.gone)

        def away():
            if self.side or self.route:
                return True
            self.gone, win = 0, self.sling
            self.sling = self.slung = None
            win.destroy()
            return False
        self.gone = self.later(20000, away)

    def hang(self, what):
        if self.slung:
            self.say(self.slung, f'window.hang && {what}')

    def hang_on(self):
        self.hang(f'dress({self.look})')
        if self.side and self.loose:             # 창이 뜨기도 전에 놓았다
            self.land(0, 0, False)
        elif self.side:
            x, y = self.last
            self.hang(f'hang({self.side},{x},{y},{self.start[0]},{self.start[1]})')
        elif self.route:
            self.hang(self.route)

    def lift(self, side, x, y, ex, ey, u, v):
        """손을 잡고 끌기 시작했다. ex, ey는 두 눈 가운데가 있던 화면의 자리, u, v는 복스의 칸 안에서의 자리."""
        if self.route:
            return
        self.grab, self.loose = self.grab + 1, False
        self.side, self.last, self.start, self.eyes = -1 if side < 0 else 1, (x, y), (ex, ey), (u, v)
        self.near(json.loads(self.look))
        self.sling.move(int(x) - HAND[0], int(y) - HAND[1])
        self.reveal(self.sling, True)
        self.hang_on()

    def pull(self, x, y, held):
        """끄는 동안 마우스가 움직였다."""
        if self.side:
            if not held:
                return self.let_go()
            self.last = (x, y)
            self.sling.move(int(x) - HAND[0], int(y) - HAND[1])
            self.hang(f'pull({x},{y})')
        return False

    def let_go(self, *a):
        if self.side and not self.loose:
            self.loose, n = True, self.grab
            self.hang('drop()')
            self.later(500, lambda: self.side and self.grab == n and self.land(0, 0, False))       # 답이 없어도 복스는 꼭 다시 앉는다
        return False

    def land(self, dx, dy, dizzy):
        """놓은 자리에 앉는다. 몸이 매달려 있던 곳이 새 자리다."""
        if not self.side:
            return
        n, (x, y) = self.grab, self.last
        self.side = 0
        if dx or dy:
            self.spot = self.edges(x + dx - self.eyes[0], y + dy - self.eyes[1] + 12, VOX, HOME)
        self.send_up({'spot': self.spot})
        self.place()
        self.later(70, lambda: n == self.grab and not self.side and self.js(f'landed({str(dizzy).lower()})'))
        self.later(120, lambda: n == self.grab and not self.route and self.put_away())
        self.rest_sling()

    def put_away(self):
        """매달린 복스를 치운다. 창까지 숨겨서, 그림이 조금이라도 화면에 남지 않게 한다."""
        self.hang('hang(0)')
        self.reveal(self.sling, False)

    # ------------------------------------------------ 작은 집. 바탕화면에 놓여 있고, 다른 창들보다 뒤에 있다
    def park(self):
        """집이 놓일 자리에 창을 맞춘다. 창이 화면에 다 들어가야 해서, 끝에 붙으면 창 안에서 집의 자리가 바뀐다."""
        m, x, y = self.lay(self.lot, HOUSE)
        if m and self.hut:
            area = m.work
            flip = y - area.y < HUT[1] - HOUSE[1]                       # 위에 말풍선이 들어갈 자리가 없다
            left = max(area.x, min(area.x + area.width - HUT[0], x - (HUT[0] - HOUSE[0]) // 2))
            top = max(area.y, min(area.y + area.height - HUT[1], y if flip else y + HOUSE[1] - HUT[1] + 4))
            self.parked = left, top, x - left, y - top
            self.hut.move(left, top)
            self.tell(self.yard, f'put({x - left},{y - top},{str(flip).lower()})')
        return False

    def ready_cart(self):
        """마우스가 집 위에 왔다. 곧 끌지도 모르니, 들어 올린 집을 그릴 창을 준비한다. 복스를 옮길 때처럼 끄는 동안에는 다른 창이 마우스를 따라간다."""
        if not self.cart:
            self.cart, self.load = self.drift('home?cart', HUT, self.hut.get_position(), None)
        if self.junk:
            self.cancel(self.junk)

        def away():
            if self.hauling or self.ahead:
                return True
            self.junk, win = 0, self.cart
            self.cart = self.load = None
            win.destroy()
            return False
        self.junk = self.later(12000, away)

    def stage(self, on):
        """복스가 드나드는 동안 똑같은 집을 맨 앞에 잠깐 띄운다. 진짜 집은 다른 창에 가려 있을 때가 많아서, 안 그러면 허공으로 사라진다. 자리가 같아서 집이 보일 때는 티가 안 난다."""
        if self.hauling or not self.parked:
            return
        self.ahead = on
        if on:
            self.ready_cart()
            self.cart.move(*self.hut.get_position())
            if self.sling and self.route:            # 걸어가는 복스는 집보다 앞에
                self.front(self.sling)
            self.tell(self.load, f'put({self.parked[2]},{self.parked[3]},false)')
            self.tell(self.load, f'gate({str(self.ajar).lower()})')
        self.tell(self.load, f'front({str(on).lower()})')

    def door(self, on):
        self.ajar = on
        for view in (self.yard, self.load):
            self.tell(view, f'gate({str(on).lower()})')

    def haul(self, x, y, held, now):
        """집을 끌고 간다."""
        if self.hauling:
            if not held:
                return self.unload()
            self.hauled = int(x) - self.hauling[0], int(y) - self.hauling[1]
            self.cart.move(*self.hauled)
            self.tell(self.load, f'sway({x},{y},{now})')
        return False

    def unload(self, *a):
        """집을 내려놓았다. 그 자리를 적어 둔다."""
        if self.hauling:
            (x, y), (_, _, u, v), self.hauling = self.hauled, self.parked, None
            self.lot = self.edges(x + u, y + v, HOUSE, LOT)
            self.send_up({'house': self.lot})
            self.park()
            self.later(60, lambda: self.tell(self.yard, 'carried(false)'))
            self.later(110, lambda: self.tell(self.load, 'cart(false)'))
        return False

    def at_home(self, m):
        """집에 다녀오는 일. 구석의 복스(widget.js), 집(home.js), 집 안(room.js), 걸어가는 복스(hang.js)가 서로 부탁한 것을 전한다."""
        if isinstance(m.get('shape'), list) and self.hut:
            self.step = m['step']
            self.cut(self.hut, m['shape'][:24])
        if 'cart' in m:
            self.ready_cart()
        if 'carry' in m and self.parked:         # 창 안에서 누른 자리
            self.ready_cart()
            self.hauling, self.hauled, self.ahead = m['carry'], self.hut.get_position(), False
            self.cart.move(*self.hauled)
        if self.hauling and ('carry' in m or 'aboard' in m):     # 들자마자 부르고, 그때 아직 덜 떴으면 다 뜬 다음에 한 번 더 부른다
            for what in (f'put({self.parked[2]},{self.parked[3]},false)', f'where({json.dumps(self.at)})', 'cart(true)'):
                self.tell(self.load, what)
        elif 'aboard' in m and self.ahead:
            self.stage(True)
        if 'loaded' in m and self.hauling:
            self.tell(self.yard, 'carried(true)')
        if 'knock' in m:
            self.js('knocked()')
        if 'peek' in m:
            self.look_in()
        if isinstance(m.get('yard'), str):
            self.tell(self.yard, f'play({json.dumps(m["yard"])})')
        if 'gate' in m:
            self.door(m['gate'] is True)
        if m.get('at') in ('home', 'out'):
            self.at = m['at']
            for view in (self.yard, self.inner, self.load):
                self.tell(view, f'where({json.dumps(self.at)})')
        if 'woke' in m:                          # 집 안에서 깼다. 방에서 뛰어나갈 틈을 준다
            self.later(900, lambda: self.js(f'woken({str(m["woke"] == "mad").lower()})'))
        if 'walk' in m:
            self.walk(m)
        if 'turn' in m:
            self.hang(f'turn({float(m["turn"])})')
        if 'to' in m and self.route:
            self.sling.move(round(m['to'][0]), round(m['to'][1]))
        if 'came' in m or m.get('stop') and self.route:
            self.route = None
            if 'came' in m:
                self.js(f'came({json.dumps(m["came"])})')
            self.door(False)
            self.later(1150 if m.get('came') == 'home' else 420, lambda: self.route or self.stage(False))
            self.later(90, lambda: self.side or self.route or self.put_away())
            self.rest_sling()

    def walk(self, m):
        """구석과 집 사이를 걸어간다."""
        home = m['walk'] == 'home'
        if m.get('quiet') is True or not self.step or self.showing():
            self.door(not home)
            self.later(500, lambda: self.door(False))
            return self.js(f'slip({str(home).lower()})')
        self.near(m['look'])
        (x, y), (_, sx, sy) = self.hut.get_position(), self.seat()
        here, door = [sx + m['eyes'][0], sy + m['eyes'][1]], [x + self.step[0], y + self.step[1] - 20]
        self.route = f'walk({json.dumps(here)},{json.dumps(door)},{str(home).lower()},{float(m["time"])})'
        self.sling.move(*(round(a - b) for a, b in zip(here if home else door, (192, 156))))
        self.reveal(self.sling, True)
        self.door(not home)
        self.stage(True)
        self.later(0 if home else 170, lambda: self.slung.is_loading() or self.hang(self.route))
        self.rest_sling()

    # ------------------------------------------------ 받은 파일
    def pass_on(self, paths, to, mine):
        self.send_up({'paths': paths, 'to': to, 'mine': mine})
