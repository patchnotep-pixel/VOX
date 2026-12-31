"""PC에서 일하는 복스. 작은 두 눈으로 화면 아래에서 뛰어올라 커서로 변신하고, 일이 끝나면 다시 내려간다.

따로 도는 작은 프로그램이다(python -m vox.pointer). 한 줄에 하나씩 JSON으로 할 일을 받는다. 그리기만 하고 마우스와 키보드는 건드리지 않는다.
자리는 화면 크기를 1로 본 값으로 받는다.
"""
import json
import math
import queue
import subprocess
import sys
import threading
import time

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .glass import Glass

DYES = {'blue': ('#00d9ff', '#002bff'), 'mint': ('#5dffd6', '#008f78'), 'violet': ('#cdb0ff', '#4d1cf0'), 'pink': ('#ffaed8', '#d61a74'), 'amber': ('#ffe07a', '#f56a00'), 'white': ('#ffffff', '#8ea6c6'),
        'ruby': ('#ff9aa8', '#b0002a'), 'lime': ('#e6ff8a', '#4f9a00'), 'sunset': ('#ffc38a', '#d6301a'), 'gold': ('#fff1a8', '#c98a00'), 'ice': ('#e8fdff', '#4bb5e6'), 'galaxy': ('#ffb8f2', '#3b1fbf')}
# 커서의 윤곽: 직선(점 하나)과 곡선(점 셋)
SHAPE = [(143.344, 299.954), [(108.903, 122.49)], [(105.02, 102.484), (126.265, 87.0485), (144.092, 96.9235)], [(302.227, 184.518)], [(320.873, 194.846), (317.806, 222.543), (297.352, 228.542)],
         [(235.908, 246.564)], [(230.589, 248.124), (225.974, 251.477), (222.847, 256.053)], [(186.72, 308.922)], [(174.694, 326.521), (147.405, 320.878), (143.344, 299.954)]]
TIP, EYES, EYE = (111.5, 97.5), ((157.5, 183), (208.5, 183)), (37, 66)
COME, GO = 1.4, .92                       # 건너오고 돌아가는 데 걸리는 시간(초)


def outline(n=14):
    points = [SHAPE[0]]
    for part in SHAPE[1:]:
        if len(part) == 1:
            points.append(part[0])
            continue
        a, (b, c, d) = points[-1], part
        for i in range(1, n + 1):
            t = i / n
            u = 1 - t
            points.append(tuple(u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * d[k] for k in (0, 1)))
    return points


OUTLINE = outline()


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def fade(a, b, h, over=1.0):
    """위에서 아래로 a에서 b로 바뀌는 한 줄."""
    line = Image.new('RGB', (1, 256))
    for i in range(256):
        t = min(1, i / 255 / over)
        line.putpixel((0, i), tuple(int(a[j] + (b[j] - a[j]) * t) for j in range(3)))
    return line.resize((1, max(1, int(h))))


def arrow(size, eyes, look=(0, 0), blink=0., press=0., tilt=0., ss=3):
    """커서 그림과 그 안에서 끝이 있는 자리. look은 눈이 보는 쪽(-1~1), blink와 press는 0~1."""
    k, pad = size / 225 * ss, int(size * .3) * ss
    w, c, s, q = int(size * 1.05) * ss + 2 * pad, math.cos(math.radians(tilt)), math.sin(math.radians(tilt)), 1 - .14 * press

    def at(x, y):
        x, y = (x - TIP[0]) * k * q, (y - TIP[1]) * k * q
        return pad + x * c - y * s, pad + x * s + y * c
    mask, points = Image.new('L', (w, w)), [at(*p) for p in OUTLINE]
    ImageDraw.Draw(mask).polygon(points, fill=255)
    a, b = map(rgb, DYES[eyes])
    top, low = min(p[1] for p in points), max(p[1] for p in points)
    body = Image.new('RGB', (w, w), b)
    body.paste(fade(a, b, low - top + 1, 1.2).resize((w, int(low - top) + 1)), (0, int(top)))
    out, shade, edge = Image.new('RGBA', (w, w)), Image.new('RGBA', (w, w), (0, 12, 40, 0)), Image.new('RGBA', (w, w), (255, 255, 255, 0))
    shade.putalpha(mask.filter(ImageFilter.GaussianBlur(1.6 * ss)).point(lambda v: int(v * .42)))
    out.alpha_composite(shade, (0, int(1.4 * ss)))
    edge.putalpha(mask.filter(ImageFilter.MaxFilter(ss * 2 - 1 | 1)).point(lambda v: int(v * .92)))
    out.alpha_composite(edge)
    body.putalpha(mask)
    out.alpha_composite(body)
    d, ink = ImageDraw.Draw(out), (24, 32, 48, 255) if eyes == 'white' else (255, 255, 255, 255)
    for x, y in EYES:
        x, y, h, w_ = x + look[0] * 9, y + look[1] * 11, max(EYE[0] * .32, EYE[1] * (1 - blink)), EYE[0] * (1 + .12 * blink)
        r, f = w_ / 2, min(1, h / w_)
        s2 = max(0, h / 2 - r)
        turn = [(math.cos(math.pi * i / 12) * r, math.sin(math.pi * i / 12) * r * f) for i in range(13)]
        d.polygon([at(x + u, y - s2 - v) for u, v in turn] + [at(x - u, y + s2 + v) for u, v in turn], fill=ink)
    return out.resize((w // ss, w // ss), Image.LANCZOS), (pad / ss, pad / ss)


class Pointer:
    def __init__(self, eyes='blue'):
        self.glass = Glass()
        self.k = max(1., self.glass.h / 1000, getattr(self.glass, 'scale', 1))       # 큰 화면이나 배율이 걸린 화면에서는 크게
        self.w, self.h, self.tx, self.ty, self.size = (round(v * self.k) for v in (470, 190, 70, 70, 54))
        self.glass.make(self.w, self.h)
        self.eyes = eyes if eyes in DYES else 'blue'
        self.x, self.y = self.glass.w / 2, self.glass.h / 2
        self.go = self.trip = self.chip = self.last = self.home = None      # home은 튀어나온 자리. 없으면 화면 아래
        self.press = self.pressed = self.blink = self.tilt = self.wag = 0.
        self.small, self.want, self.out = 0., 0., 1e18           # 화면을 찍는 동안 숨은 정도, 다시 나올 때
        self.look, self.rings, self.cache, self.fonts = [0., 0.], [], {}, {}
        self.changed, self.flip, self.next, self.roam = False, False, time.monotonic() + 2, 0

    def font(self, n):
        if n not in self.fonts:
            try:
                if sys.platform == 'win32':
                    self.fonts[n] = ImageFont.truetype('malgunbd.ttf', n)
                    return self.fonts[n]
                file, index = subprocess.run(['fc-match', '-f', '%{file}|%{index}', 'Noto Sans CJK KR:bold'], capture_output=True, text=True, timeout=3).stdout.split('|')
                self.fonts[n] = ImageFont.truetype(file, n, index=int(index) & 0xffff)
            except (OSError, ValueError, subprocess.SubprocessError):
                self.fonts[n] = ImageFont.load_default(n)
        return self.fonts[n]

    # ------------------------------------------------ 시키는 일
    def order(self, m, now):
        do, g = m.get('do'), self.glass
        x, y = float(m.get('x', .5)) * g.w, float(m.get('y', .5)) * g.h
        if do == 'move':
            far = math.hypot(x - self.x, y - self.y)
            self.go = (now, max(.05, float(m.get('for', .5))), self.x, self.y, x, y, min(60 * self.k, far * .13))
            self.flip, self.chip, self.roam = x > g.w - self.w + self.tx, None, now + 1e9
        elif do == 'click':
            self.rings.append(now)
            self.pressed, self.blink = 1., .7
        elif do in ('keys', 'type'):
            self.chip = (now, self.pill(str(m.get('text', ''))[:60], do == 'keys'), 1.5)
        elif do == 'free':                                        # 생각하는 동안 어슬렁거려도 된다
            self.roam = now + .5
        elif do == 'duck':
            self.want, self.out = 1., 1e18
        elif do == 'back':                                        # 곧 또 찍을지도 모르니 조금 있다가 나온다
            self.out = now + .35
        elif do == 'eyes' and m.get('v') in DYES:
            self.eyes = m['v']
        elif do == 'come':
            self.trip, spot = ['in', now + float(m.get('after', 0)), x, y, False], m.get('spot')
            self.home = (float(spot[0]) * g.w, float(spot[1]) * g.h) if spot else None
            (self.x, self.y), self.go, self.chip, self.small, self.want = self.home or (x, g.h + 90 * self.k), None, None, 0., 0.
        elif do == 'leave':
            self.trip = ['out', now, self.x, self.y, False]
            self.go, self.chip, self.want, self.small = None, None, 0., 0.

    def pill(self, text, keys):
        """치는 글자나 단축키를 보여 주는 말풍선."""
        k = 2 * self.k
        font, pad, gap, h = self.font(round(17 * k)), 11 * k, 6 * k, 42 * k
        parts = [p.strip() for p in text.split('+')] if keys and text.strip() != '+' else [text if len(text) < 27 else text[:26] + '…']
        wide = [int(font.getlength(p)) + (18 * k if keys else 0) for p in parts]
        w, r = min(sum(wide) + gap * (len(wide) - 1) + 2 * pad, 360 * k), h // 2 if not keys else 14 * k
        i = Image.new('RGBA', (int(w + 12 * k), int(h + 12 * k)))
        shade = Image.new('L', i.size)
        ImageDraw.Draw(shade).rounded_rectangle((6 * k, 8 * k, 6 * k + w, 8 * k + h - 2), r, fill=110)
        i.putalpha(shade.filter(ImageFilter.GaussianBlur(3 * k)))
        d, x, a = ImageDraw.Draw(i), 6 * k + pad, rgb(DYES[self.eyes][0])
        d.rounded_rectangle((6 * k, 5 * k, 6 * k + w, 5 * k + h), r, fill=(16, 21, 32, 244), outline=(255, 255, 255, 70), width=round(k))
        for p, pw in zip(parts, wide):
            if keys:
                d.rounded_rectangle((x, 12 * k, x + pw, h - 2 * k), 8 * k, fill=(44, 54, 76, 255))
                d.line((x + 7 * k, h - 2 * k, x + pw - 7 * k, h - 2 * k), fill=a + (255,), width=round(2 * k))
            d.text((x + pw / 2, 4 * k + h / 2), p, font=font, fill=(255, 255, 255, 255), anchor='mm')
            x += pw + gap
        return i.resize((i.width // 2, i.height // 2), Image.LANCZOS)

    # ------------------------------------------------ 그리기
    def pair(self, stretch, look):
        """건너다닐 때의 작은 두 눈. stretch가 +면 길쭉하고 -면 납작하다."""
        key = ('pair', self.eyes, round(stretch * 10), round(look * 3))
        if key not in self.cache:
            k, n = 3 * self.k, round(140 * self.k)
            i, m = Image.new('RGBA', (n * 3, n * 3)), Image.new('L', (n * 3, n * 3))
            w, h, base = 17 * (1 - (.28 if stretch > 0 else .45) * stretch), 44 * (1 + (.55 if stretch > 0 else .5) * stretch), 92
            for q in (-1, 1):
                c = 70 + q * 15 + look * 5
                ImageDraw.Draw(m).rounded_rectangle([(c - w / 2) * k, (base - h) * k, (c + w / 2) * k, base * k], w / 2 * k, fill=255)
            a, b = map(rgb, DYES[self.eyes])
            body = Image.new('RGB', i.size, a)
            body.paste(fade(a, b, h * k + 1).resize((n * 3, int(h * k) + 1)), (0, int((base - h) * k)))
            body.putalpha(m)
            i.alpha_composite(body)
            self.cache[key] = i.resize((n, n), Image.LANCZOS)
        return self.cache[key]

    def body(self):
        def q(v, n):
            return round(v * n) / n
        key = (self.eyes, q(self.look[0], 3), q(self.look[1], 3), q(self.blink, 4), q(self.press, 5), round(self.tilt / 3) * 3, q(self.small, 6))
        if key not in self.cache:
            if len(self.cache) > 600:
                self.cache.clear()
            self.cache[key] = arrow(max(6, self.size * (1 - key[6])), key[0], key[1:3], key[3], key[4], key[5])
        return self.cache[key], key

    def ripples(self, c, tx, now):
        for at in self.rings:
            t = (now - at) / .55
            if not 0 <= t < 1:
                continue
            k, r, al, a = 3 * self.k, 8 + 44 * (1 - (1 - t) ** 3), int(235 * (1 - t) ** 1.5), rgb(DYES[self.eyes][0])
            n = round(120 * self.k)
            g, m = Image.new('RGBA', (n * 3, n * 3)), n * 1.5
            ImageDraw.Draw(g).ellipse([m - r * k, m - r * k, m + r * k, m + r * k], outline=a + (al,), width=max(1, int(5 * (1 - t) * k)), fill=a + (int(al * .22),))
            c.alpha_composite(g.resize((n, n), Image.LANCZOS), (tx - n // 2, self.ty - n // 2))

    def travel(self, now):
        """오가는 길의 어디쯤인지. (늘어난 정도, 보는 쪽, 커서의 크기 0~1)"""
        way, start, x, y, turned = self.trip
        t, k, low, home = now - start, self.k, self.glass.h, self.home
        if way == 'in':
            if t < .5 and home:                                   # 구석의 작은 복스가 포물선을 그리며 뛰어나온다
                u = max(0, t) / .5
                e = 1 - (1 - u) ** 1.7
                self.x, self.y = home[0] + (x - home[0]) * e, home[1] + (y - 34 * k - home[1]) * e - math.sin(math.pi * e) * low * .13
                return min(1, math.sin(math.pi * u) * .8), (1 if x > home[0] else -1) * math.sin(math.pi * u), 0
            if t < .5:
                e = 1 - (1 - max(0, t) / .5) ** 2.6
                self.x, self.y = x, low + 90 * k + (y - 34 * k - low - 90 * k) * e
                return min(1, (1 - max(0, t) / .5) * 1.5), 0, 0
            if t < .95:
                u = (t - .5) / .45
                self.y = y - 34 * k + 34 * k * min(1, u * 2.2) ** 2
                return -.5 * math.sin(math.pi * min(1, (u - .4) / .3)) if u > .4 else .1 * (1 - u), math.sin(u * math.pi * 2.4) * 1.2, 0
            if not turned:
                self.trip[4] = True
                self.rings.append(now)
                self.next = now + 2
            u = (t - .95) / .45
            if u >= 1:
                self.trip, self.wag, self.roam = None, 0., now + .3
                return 0, 0, 1
            self.wag = math.sin(u * math.pi * 3) * 16 * (1 - u)
            return 0, 0, 1 - (1 - u) ** 3 * math.cos(u * 7)
        if t < .16:
            return 0, 0, 1 - t / .16
        if not turned:
            self.trip[4] = True
            self.rings.append(now)
        if t < .5:
            return -.75 * math.sin(math.pi * (t - .16) / .34), 0, 0
        u = (t - .5) / .42
        if home:
            e = min(1, u) ** 1.5
            self.x, self.y = x + (home[0] - x) * e, y + (home[1] - y) * e - math.sin(math.pi * e) * low * .13
        else:
            self.x, self.y = x, y - 25 * k * math.sin(math.pi * min(1, u)) + (low + 110 * k - y) * u ** 2.2
        if u >= 1:
            self.trip = None
            self.glass.hide()
        return min(1, u * 1.4), 0, 0

    def tick(self, now, dt):
        """한 장면을 그린다. 아직 움직이는 중이면 True."""
        c = None
        self.rings = [r for r in self.rings if now - r < .55]
        if self.trip:
            stretch, look, big = self.travel(now)
            if not self.glass.on:
                return False
            c = Image.new('RGBA', (self.w, self.h))
            self.ripples(c, self.tx, now)
            if big > .03:
                p, tip = arrow(max(6, self.size * big), self.eyes, tilt=self.wag)
                c.alpha_composite(p, (max(0, int(self.tx - tip[0])), max(0, int(self.ty - tip[1]))))
            else:
                p = self.pair(stretch, look)
                c.alpha_composite(p, (self.tx - p.width // 2, self.ty - p.height // 2))
            self.last = None
            self._put(c, self.tx)
            return True
        want, lean, busy = (0., 0.), 0., False
        if now >= self.out:
            self.want, self.out = 0., 1e18
        if not self.go and now > self.roam and not self.want:      # 생각하는 동안 근처를 둘러본다
            g, a = self.glass, now * 1.7
            x, y = min(g.w * .86, max(g.w * .08, self.x + math.cos(a) * g.w * .13)), min(g.h * .82, max(g.h * .12, self.y + math.sin(a * 1.3) * g.h * .16))
            self.go, self.roam = (now, .75, self.x, self.y, x, y, 14 * self.k), now + 1.5
            self.flip = x > g.w - self.w + self.tx
        if self.go:
            t0, long, ax, ay, bx, by, arc = self.go
            t = min(1, (now - t0) / long)
            e, nx, ny = t * t * t * (t * (6 * t - 15) + 10), bx - ax, by - ay
            n = math.hypot(nx, ny) or 1
            bow = math.sin(math.pi * e) * arc
            self.x, self.y = ax + nx * e + ny / n * bow, ay + ny * e - nx / n * bow
            want, lean, busy = (nx / n, ny / n), nx / n * 15 * math.sin(math.pi * t), True
            if t >= 1:
                self.go = None
        self.look = [a + (b - a) * min(1, dt * 12) for a, b in zip(self.look, want)]
        self.tilt += (lean - self.tilt) * min(1, dt * 14)
        self.press += (self.pressed - self.press) * min(1, dt * 26)
        self.pressed = max(0, self.pressed - dt * 7)
        self.small = min(self.want, self.small + dt * 9) if self.want > self.small else max(self.want, self.small - dt * 6)
        if now > self.next:
            self.blink, self.next = 1., now + 3.4
        self.blink = max(0, self.blink - dt * 6)
        if self.chip and now - self.chip[0] > self.chip[2]:
            self.chip = None
        (p, tip), key = self.body()
        tx, hidden = self.w - self.tx if self.flip else self.tx, self.small >= .99
        state = (key, self.flip, hidden, bool(self.rings) and now, self.chip and (self.chip[0], min(1, (now - self.chip[0]) / .14), min(1, (self.chip[0] + self.chip[2] - now) / .2)))
        if state != self.last:
            self.last, c = state, Image.new('RGBA', (self.w, self.h))
            if not hidden:
                self.ripples(c, tx, now)
                c.alpha_composite(p, (int(tx - tip[0]), int(self.ty - tip[1])))
                if self.chip:
                    t0, bubble, long = self.chip
                    a, bubble = min(1, (now - t0) / .14) * max(0, min(1, (t0 + long - now) / .2)), self.chip[1].copy()
                    bubble.putalpha(bubble.getchannel('A').point(lambda v: int(v * a)))
                    left = tx - bubble.width - round(8 * self.k) if self.flip else tx + self.size - 2
                    c.alpha_composite(bubble, (max(0, left), self.ty + round((16 + 6 * (1 - a)) * self.k)))
        self._put(c, tx)
        return bool(busy or self.rings or self.chip or self.blink > .01 or self.press > .01 or abs(self.tilt) > .3 or self.small != self.want or abs(self.look[0]) + abs(self.look[1]) > .05)

    def _put(self, picture, tx):
        if picture:
            self.glass.paint(picture)
        self.glass.move(round(self.x) - tx, round(self.y) - self.ty)
        self.glass.flush()

    # ------------------------------------------------
    def run(self, lines=sys.stdin, rest=20):
        """시킬 때까지 거의 쉬고, 숨은 채로 rest초가 지나면 끝난다."""
        q = queue.Queue()

        def read():
            for line in lines:
                q.put(line)
            q.put(None)
        threading.Thread(target=read, daemon=True).start()
        last, moving, used = time.monotonic(), False, time.monotonic()
        while True:
            now = time.monotonic()
            wait = max(0, last + 1 / 60 - now) if moving else max(.01, min(1., self.next - now, self.roam - now, self.out - now) if self.glass.on else 1.)
            try:
                line = q.get(timeout=wait) if wait > 0 else q.get_nowait()
            except queue.Empty:
                line = ''
            now = time.monotonic()
            if line is None:
                return
            if line:
                try:
                    m = json.loads(line)
                    if m.get('do') == 'come' and not self.glass.on:
                        self.x, self.y = 0, self.glass.h + 200 * self.k
                        self.glass.show()
                        self.last = None
                        time.sleep(.02)
                        now = time.monotonic()
                    self.order(m, now)
                except (ValueError, TypeError, AttributeError):
                    continue
                moving, used = True, now
                if now - last < 1 / 60:
                    continue
            if self.glass.on:
                moving, used = self.tick(now, min(.05, now - last)), now
            elif now - used > rest:
                return
            else:
                moving = False
            last = now


if __name__ == '__main__':
    try:
        Pointer(*sys.argv[1:2]).run()
    except OSError as e:
        print('pointer:', e, file=sys.stderr)
        sys.exit(3)
