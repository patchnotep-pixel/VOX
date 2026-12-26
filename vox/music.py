"""PC에서 나오는 노래를 듣고 박자를 찾는다. 스피커로 나가는 소리를 메모리에서 몇 초만 들여다볼 뿐, 어디에도 적거나 보내지 않는다."""
import functools
import json
import os
import select
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
from collections import deque

import numpy as np

RATE, HOP, SIZE = 22050, 256, 1024             # 1초에 86번, 46ms씩 겹쳐서 스펙트럼으로 바꾼다
FPS = RATE / HOP
KEEP, SLOW, FAST = 8.0, 56, 200                # 박자를 찾을 때 돌아보는 시간(초), 가장 느린 빠르기와 가장 빠른 빠르기(BPM)
TURN = .024                                    # 칸의 첫머리에서 소리가 튄 때까지(초). 박자를 아는 소리로 재서 정했다
EASY = 134                                     # 이보다 빠르면 한 박자 걸러 튕긴다(BPM)


def _net():
    """낮은 소리에서 높은 소리까지 막대 서른몇 개로 묶는 그물."""
    mid = [43, 86, 129, 172, 215]
    while mid[-1] < 9000:
        mid.append(mid[-1] * 1.16)
    f, edge = np.fft.rfftfreq(SIZE, 1 / RATE), [0, *mid, mid[-1] * 1.16]
    net = np.array([np.clip(np.minimum((f - a) / (b - a), (c - f) / (c - b)), 0, None) for a, b, c in zip(edge, edge[1:], edge[2:])])
    return net / np.maximum(net.sum(1, keepdims=True), 1e-9), np.array(mid)


class Beat:
    """소리를 넣으면 박자를 찾는다: 스펙트럼의 막대가 갑자기 튀는 순간들을 모으고, 그 간격과 자리를 재서 다음 박자를 미리 안다."""

    def __init__(self):
        self.net, mid = _net()
        self.window = np.hanning(SIZE + 1)[:-1].astype(np.float32) / (SIZE / 4)
        self.weigh = np.where(mid < 160, 1.7, np.where(mid < 2500, 1.0, .55))      # 북과 베이스가 박자를 끌고 간다. 엇박에 자주 나오는 높은 소리는 덜 믿는다
        self.weigh /= self.weigh.sum()
        self.heavy = np.where(mid < 170, 1.0, np.where(mid < 1200, .25, 0))           # 쿵 하는 힘만 따로 잰다. 정박과 엇박을 가를 때 쓴다
        self.grid = np.geomspace(60 / FAST, 60 / SLOW, 240) * FPS
        self.like = np.exp(-.5 * (np.log2(60 * FPS / self.grid / 112) / .78) ** 2)       # 손가락을 튕기기 좋은 빠르기 쪽으로 조금 기운다
        self.reset()

    def reset(self):
        self.tail, self.past, self.raw, self.peak, self.count = np.zeros(0, np.float32), [], [], 1e-4, 0
        self.jump, self.thud, self.loud = (np.zeros(int(KEEP * FPS), np.float32) for _ in range(3))
        self.vote, self.every, self.next, self.sure, self.lean, self.beat, self.step = np.zeros(len(self.grid)), 0, 0, 0, 0, 0, 0

    def feed(self, x, mute=None):
        """x: 실수 소리. mute(칸 번호)가 참인 칸은 복스가 낸 소리와 겹치므로 높은 막대를 빼고 본다."""
        self.tail = np.concatenate([self.tail, x])
        n = (len(self.tail) - SIZE) // HOP + 1
        if n < 1:
            return
        part, self.tail = np.lib.stride_tricks.sliding_window_view(self.tail, SIZE)[::HOP][:n], self.tail[n * HOP:]
        bars = np.abs(np.fft.rfft(part * self.window, axis=1)) @ self.net.T
        for i, b in enumerate(bars):
            self.peak = max(self.peak * .9993, float(b.max()), 1e-4)                  # 소리를 줄여 놓아도 똑같이 들리게
            now = np.log1p(b / self.peak * 600)
            up, hit, mine, loud = 0., 0., bool(mute and mute(self.count)), float(np.sqrt(np.mean(part[i, -HOP:] ** 2)))
            if len(self.past) > 1:
                was = self.past[-2]
                was = np.maximum(was, np.maximum(np.r_[was[1:], 0], np.r_[0, was[:-1]]))
                rise = np.maximum(now - was, 0) * self.weigh
                up = float(rise[:14].sum() * 1.6 if mine else rise.sum())
                hit = float((np.maximum(b - self.raw[-2], 0) * self.heavy).sum() / self.peak)
            self.past, self.raw = [*self.past[-1:], now], [*self.raw[-1:], b]
            for row, v in ((self.jump, up), (self.thud, hit), (self.loud, min(loud, self.loud[-1]) if mine else loud)):      # 노래가 끝났는데 제 소리를 듣고 계속 튕기지 않게
                row[:-1] = row[1:]
                row[-1] = v
            self.count += 1

    @staticmethod
    def _clean(row):
        k = int(FPS * .5) | 1
        o = np.maximum(row - np.convolve(np.pad(row, k // 2, mode='edge'), np.ones(k) / k, 'valid'), 0)
        o = np.convolve(o, [.25, .5, .25], 'same')
        return np.minimum(o / (o.std() + 1e-6), 5)

    def think(self):
        """지금까지 들은 것으로 (박자 간격, 다음 박자까지의 칸, 확신)을 다시 정한다. 0.25초마다 부른다."""
        o, n = self._clean(self.jump) + self._clean(self.thud) * .8, len(self.jump)
        if self.count < FPS * 2.5 or self.loud[-int(FPS):].max() < 3e-4:
            self.sure = 0
            return
        far = np.exp((np.arange(n) - n) / (FPS * 6))
        spec = np.fft.rfft(o - o.mean(), 2 * n)
        ac = np.fft.irfft(np.abs(spec) ** 2)[:n] / (n - np.arange(n) * .8)
        ac /= max(ac[0], 1e-9)
        lag, at = np.arange(n), lambda p: np.interp(p, lag, ac)
        score = sum(w * at(self.grid * k) for k, w in ((1, .9), (2, 1), (3, .3), (4, .9), (8, .5)))
        self.vote = self.vote * .82 + .18 * np.maximum(score, 0) * self.like
        best = int(self.vote.argmax())
        if self.every:                           # 빠르기는 웬만하면 바꾸지 않는다
            mine = int(np.abs(self.grid - self.every).argmin())
            near = self.vote[max(0, mine - 3):mine + 4].max()
            if self.vote[best] < near * 1.18:
                best = max(0, mine - 3) + int(self.vote[max(0, mine - 3):mine + 4].argmax())
        # 간격을 조금씩, 자리를 반 칸씩 옮겨 보며 튄 순간들과 가장 잘 겹치는 빗을 찾는다
        tries = self.grid[best] * np.linspace(.975, 1.025, 51)
        slots = np.arange(0, self.grid[best] * 1.03, .5)
        comb = np.arange(int(n / self.grid[best]) + 1)
        where = n - 1 - slots[None, :, None] - tries[:, None, None] * comb
        hits = np.interp(where, lag, o * far, left=0) .sum(2) / np.interp(where, lag, far, left=0).sum(2)
        hits[slots[None, :].repeat(len(tries), 0) >= tries[:, None]] = 0
        if self.next and self.every:             # 지금 치던 자리를 조금 더 믿는다. 엇박으로 넘어가지 않게
            due = (self.next - (self.count - 1)) % self.every
            off = np.abs((-slots - due + self.every / 2) % self.every - self.every / 2) / self.every
            hits = hits * (1 + .22 * np.exp(-(off / .07) ** 2))[None, :]
        a, b = np.unravel_index(int(hits.argmax()), hits.shape)
        every, slot = float(tries[a]), float(slots[b])
        self.sure = float(hits[a, b] / (hits.mean() + .35) * np.clip(max(at(every), at(every * 2), at(every * 4)) * 2.2, 0, 1))
        if self.next and self.every:             # 짝수 박자와 홀수 박자 가운데 어느 쪽이 센지. 빠른 노래는 센 쪽에서만 튕긴다
            self.lean *= -1 if round((self.count - 1 - slot + every - self.next) / every) % 2 else 1
        self.every, self.next = every, self.count - 1 - slot + every
        pull = [np.interp(self.next - (2 - j) * every - 2 * every * np.arange(int(n / every / 2)) - (self.count - n), lag, o * far, left=0).sum() for j in (0, 1)]
        self.lean = self.lean * .85 + .15 * (pull[0] - pull[1]) / (sum(pull) + 1e-6)
        fast = 60 * FPS / every > EASY
        self.step = every * 2 if fast else every
        self.beat = self.next + (every if fast and self.lean < 0 else 0)

    def when(self):
        """튕길 때(소리를 듣기 시작한 뒤로 몇 초째인지)와 그 간격(초)."""
        return self.beat / FPS + TURN, self.step / FPS


# ------------------------------------------------ 듣기. 스피커로 나가는 소리만 듣고, 마이크는 쓰지 않는다
LEAD = .020                                    # 화면에 그려지기까지 걸리는 만큼 미리 알린다(초)
# Internal: 마이크가 아니라 스피커 쪽을 듣는 길이라서, GNOME이 마이크를 쓴다고 알리지 않게 한다. passive: 아무 소리도 안 나가면 소리 카드가 쉴 수 있게 한다
ASK = {'stream.capture.sink': True, 'node.passive': True, 'stream.monitor': True, 'media.class': 'Stream/Input/Audio/Internal', 'node.name': 'vox-beat', 'node.description': 'VOX', 'media.name': 'beat'}
HEAR = ['pw-record', '--raw', '--rate', str(RATE), '--channels', '1', '--format', 's16', '--latency', '512/48000', '--media-role', 'DSP', '-P', json.dumps(ASK), '-']


@functools.cache
def able():
    """이 PC에서 나오는 소리를 들을 수 있는지."""
    if sys.platform == 'win32':
        return True
    try:
        return os.name == 'posix' and bool(shutil.which('pw-record')) and b'--raw' in subprocess.run(['pw-record', '--help'], capture_output=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False


class Ear:
    """스피커로 나가는 소리를 듣는 귀(리눅스). 윈도우의 귀는 speaker.py에 있다."""

    def __init__(self):
        self.made = subprocess.Popen(HEAR, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)

    def read(self):
        """새로 나온 소리(16비트). 1초 동안 아무 소리도 안 나가면 None, 소리 길이 끊겼으면 빈 값."""
        return os.read(self.made.stdout.fileno(), 8192) if select.select([self.made.stdout], [], [], 1)[0] else None

    def close(self):
        self.made.kill()
        self.made.wait()


class Mouth:
    """딱 소리를 내보내는 입(리눅스)."""

    def __init__(self, rate):
        self.out = subprocess.Popen(['pw-cat', '-p', '--raw', '--rate', str(rate), '--channels', '1', '--format', 's16', '--latency', '1024/48000', '-P', json.dumps({'node.name': 'vox-snap', 'node.description': 'VOX', 'media.name': 'VOX'}), '-'],
                                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, bufsize=0)

    def left(self):
        import fcntl
        import termios
        if self.out.poll() is not None:
            raise OSError('closed')
        return struct.unpack('i', fcntl.ioctl(self.out.stdin.fileno(), termios.FIONREAD, b'\0' * 4))[0] // 2

    def write(self, x):
        os.write(self.out.stdin.fileno(), (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())

    def close(self):
        self.out.kill()
        self.out.wait()


if sys.platform == 'win32':
    from .speaker import Listen, Play


class Groove:
    """PC에서 노래가 나오는 동안 다음 박자가 언제인지 알려 준다. 아무 소리도 안 나가면 소리 길이 쉬고, 이 실도 같이 쉰다."""
    SURE, LOST = 2.0, .9                       # 이만큼 뚜렷하면 튕기기 시작하고, 이보다 흐려지면 그만둔다

    def __init__(self, tell, music=None):
        self.tell, self.music = tell, music      # tell(딕셔너리): 다른 실에서 불러도 되는 함수. music(16kHz 소리): 노래일 가능성 0~1
        self.off, self.snap, self.level, self.clicked = threading.Event(), None, .1, 0
        self.off.set()

    def hear(self, on):
        if on == (not self.off.is_set()):
            return
        if on:
            self.off = threading.Event()
            threading.Thread(target=self._stay, args=(self.off,), daemon=True).start()
        else:
            self.off.set()

    def click(self, at):
        """화면에서 at(1970년부터의 초)에 튕긴다. 그때 들리게 딱 소리를 낸다."""
        at += LEAD
        if abs(at - self.clicked) < .16:          # 자리를 조금 고친 같은 박자다
            return
        self.clicked = at
        if not self.off.is_set() and time.time() < at < time.time() + 1.5:
            if not (self.snap and self.snap.live()):
                self.snap = Snap()
            self.snap.play(at, self.level)

    def _stay(self, off):
        while not off.is_set():
            ear = None
            try:
                ear = Listen(RATE) if sys.platform == 'win32' else Ear()
                self._follow(ear, off)
            except OSError:
                pass
            except Exception:                    # 노래를 못 듣게 되더라도 복스는 멀쩡해야 한다
                traceback.print_exc()
            finally:
                if ear:
                    ear.close()
                if self.snap:
                    self.snap.close()
            off.wait(5)                          # 소리 프로그램이 다시 켜지는 중일 수 있다

    def _follow(self, ear, off):
        beat, heard, zero, seen, dance, good, bad, song, next_song, next_think, ref, every, last, odd, told, turn = Beat(), 0, None, 0, False, 0, 0, 0., 0, 0, 0, 0, 0, 0, (0, 0, 0), 0       # turn: 지금 ref가 몇 번째 박자인지. 자리를 고쳐도 번호는 이어진다
        near = np.zeros(int(RATE * .976), np.float32)

        def stop():
            nonlocal dance, good, bad, told
            if dance:
                self.tell({'t': 'beat', 'on': False})
            dance, good, bad, told = False, 0, 0, (0, 0, 0)

        while not off.is_set():
            data, now = ear.read(), time.time()
            if data is None:
                stop()
                continue
            if not data:
                stop()
                break
            x = np.frombuffer(data[:len(data) // 2 * 2], '<i2').astype(np.float32) / 32768
            heard += len(x)
            begun = now - heard / RATE
            if zero is None or begun - zero > .25:         # 처음이거나, 쉬었다가 다시 나온다
                beat.reset()
                stop()
                heard, zero, next_think, next_song, song, near[:] = len(x), now - len(x) / RATE, 0, 0, 0., 0
            else:
                zero = min(zero + 3e-5 * max(0, now - seen), begun)
            seen, start = now, zero
            mine = list(self.snap.gone) if self.snap else []
            beat.feed(x, (lambda i: any(-.06 < start + i / FPS + TURN - s < .11 for s in mine)) if mine else None)
            near = np.concatenate([near, x])[-len(near):]
            quiet = beat.loud[-int(FPS * .6):].max() < 3e-4
            if quiet:
                stop()
                song *= .9
                continue
            if heard > next_song:
                next_song = heard + RATE
                self.level = float(np.sqrt(np.mean(near ** 2)))
                if self.music:
                    wave = np.interp(np.arange(15600) * RATE / 16000, np.arange(len(near)), near).astype(np.float32)
                    song = song * .5 + .5 * self.music(wave / max(.05, float(np.abs(wave).max())) * .6)
                else:
                    song = 1
            if heard < next_think:
                continue
            next_think = heard + RATE // 4
            beat.think()
            due, gap = beat.when()
            if not gap:
                continue
            due += zero - LEAD
            same = abs((due - last + gap / 2) % gap - gap / 2) < gap * .1       # 방금 찾은 자리와 같은 자리인지. 처음 몇 초는 엇박과 헷갈리기도 한다
            last = due
            good, bad = (good + 1 if same else 1) if beat.sure > self.SURE and song > .4 else 0, bad + 1 if beat.sure < self.LOST or song < .15 else 0
            if not dance and good >= 4:
                dance, ref, every, turn = True, due, gap, 0
            elif dance and bad >= 10:
                stop()
            if not dance or not beat.sure:
                continue
            off_by = (due - ref + gap / 2) % gap - gap / 2          # 지금까지 치던 자리와의 차이. 작으면 조금씩 따라가고, 크면 옮겨 간다
            if abs(gap / every - 1) > .06 or abs(off_by) > gap * .2:
                odd += 1
                if odd < 4:
                    continue
                turn += max(1, round((due - ref) / every))
                ref, every = due, gap
            else:
                step = round((due - ref) / gap)
                turn += step
                ref, every = ref + step * gap + off_by * .4, every + (gap - every) * .3
            odd = 0
            old, long, when = told
            drift = abs((ref - old + every / 2) % every - every / 2) if old else 1
            if drift > .008 or abs(long / every - 1) > .004 or now - when > 3:
                told = (ref, every, now)
                self.tell({'t': 'beat', 'on': True, 'at': round(ref * 1000, 1), 'every': round(every * 1000, 2), 'n': turn, 'now': round(now * 1000)})
        stop()


class Snap:
    """손가락 튕기는 소리. 녹음한 것이 아니라 그 자리에서 만든다. 소리 길을 열어 두고, 나갈 때가 된 만큼만 적어 준다."""
    RATE, AHEAD, SLOW = 48000, 5280 if sys.platform == 'win32' else 2880, 0 if sys.platform == 'win32' else .072        # AHEAD: 미리 적어 두는 칸 수. SLOW: 적은 소리가 스피커 쪽에 닿기까지(초)

    def __init__(self):
        n = int(self.RATE * .07)
        t, rng = np.arange(n) / self.RATE, np.random.default_rng(7)
        hiss = rng.normal(size=n)
        hiss = np.convolve(hiss, [.25, -.5, .25], 'same')
        self.sound = (np.sin(2 * np.pi * 2250 * t) * np.exp(-t / .0042) + .5 * np.sin(2 * np.pi * 3400 * t + 1) * np.exp(-t / .0028) + .4 * np.sin(2 * np.pi * 1150 * t) * np.exp(-t / .0065)
                      + hiss * (1.5 * np.exp(-t / .0022) + .10 * np.exp(-t / .016))) * np.minimum(1, t / .0004)
        self.sound = (self.sound / np.abs(self.sound).max()).astype(np.float32)
        self.due, self.gone, self.end, self.last = deque(), deque(maxlen=6), threading.Event(), time.time()
        threading.Thread(target=self._run, daemon=True).start()

    def live(self):
        return not self.end.is_set()

    def close(self):
        self.end.set()

    def play(self, at, level):
        self.last = time.time()
        self.due.append((at, min(.7, max(.04, level * 4.5))))

    def _run(self):
        out, tail = None, np.zeros(0, np.float32)
        try:
            out = Play(self.RATE) if sys.platform == 'win32' else Mouth(self.RATE)
            while self.live() and time.time() - self.last < 6:
                left = out.left()
                while left < self.AHEAD:
                    x, plays = np.zeros(480, np.float32), time.time() + left / self.RATE + self.SLOW       # 지금 적는 칸이 스피커로 나갈 때
                    x[:len(tail[:480])] += tail[:480]
                    tail = tail[480:]
                    while self.due and self.due[0][0] < plays + .010:
                        at, loud = self.due.popleft()
                        i = max(0, int((at - plays) * self.RATE))
                        whole = np.zeros(max(480 + len(tail), i + len(self.sound)), np.float32)
                        whole[i:i + len(self.sound)] = self.sound * loud
                        x += whole[:480]
                        rest = whole[480:]
                        rest[:len(tail)] += tail
                        tail = rest
                        self.gone.append(max(at, plays))
                    out.write(x)
                    left += 480
                self.end.wait(.012)
        except OSError:
            pass
        finally:
            self.end.set()
            if out:
                out.close()
