"""알람, 타이머, 알림, 루틴을 적어 두고 때가 되면 알린다. 목록은 VOX 폴더의 alarms.json에만 있고 밖으로 나가지 않는다."""
import asyncio
import difflib
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from . import when
from .lang import L

MOST, STEPS = 60, 12            # 몇 개까지 적어 두는지, 루틴 하나에 할 일이 몇 개까지인지
LATE = 600                      # 이만큼(초) 늦게 알아챈 것까지는 울린다. 더 지났으면 놓쳤다고 알려 준다
KINDS = ('alarm', 'timer', 'note', 'routine')
CUES = ('start', 'phone', 'download')        # 시각이나 말 말고 루틴을 시작하는 때(7.0.0): VOX가 켜질 때, 폰이 붙을 때, 다운로드에 새 파일이 올 때
RATE, LOOP = 48000, 4.          # 종소리 한 바퀴의 길이(초). 시계의 4초마다 맞춰 돌아서 PC와 폰이 같은 박자로 울린다
WEB = Path(__file__).resolve().parent.parent / 'web'
TAIL = re.compile(r'(?:해\s*줘|해줄래|하자|할래|할게|해|시작|가자|루틴|모드|실행|켜\s*줘|켜|틀어\s*줘|부탁해|부탁|좀|복스야?|\bplease\b|\bstart\b|\brun\b|\bdo\b|\broutine\b|\bmode\b|\bmy\b|\bthe\b|\bvox\b)', re.I)


def _text(m, key, most):
    return ' '.join(m[key].split())[:most] if isinstance(m.get(key), str) else ''


def _number(m, key, most):
    v = m.get(key)
    return v if type(v) in (int, float) and 0 <= v <= most else 0


def plain(text):
    return re.sub(r'[^0-9a-z가-힣]', '', text.lower())


class Alarms:
    def __init__(self, home, due, soon, changed):
        self.file, self.due, self.soon, self.changed = home / 'alarms.json', due, soon, changed
        self.poke, self.zone, self.warned = asyncio.Event(), time.localtime().tm_gmtoff, set()
        self.list, self.missed, self.log, self.paused = [], [], [], False
        try:
            d = json.loads(self.file.read_text('utf-8'))
            self.paused = d.get('paused') is True
            self.log = [{'at': _number(x, 'at', 1e11), 'name': _text(x, 'name', 60), 'how': x.get('how') if x.get('how') in ('time', 'phrase', 'button', *CUES) else 'button', 'result': x.get('result') if x.get('result') in ('run', 'missed', 'paused') else 'run'}
                        for x in d.get('log', [])[-40:] if isinstance(x, dict)]
            self.list = [x for x in map(self.clean, d['list'][:MOST]) if x]
            self.missed = [{'id': str(x['id'])[:12], 'name': _text(x, 'name', 60), 'at': _number(x, 'at', 1e11)} for x in d.get('missed', [])[-8:]]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass

    def save(self):
        new = self.file.with_suffix('.new')
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump({'list': self.list, 'missed': self.missed, 'log': self.log, 'paused': self.paused}, f, ensure_ascii=False)
        new.replace(self.file)
        self.poke.set()

    @staticmethod
    def clean(m):
        """화면이나 파일에서 온 것을 다듬는다. 쓸 수 없으면 None."""
        if not isinstance(m, dict) or m.get('kind') not in KINDS:
            return None
        t, days, steps = m.get('time'), m.get('days'), m.get('steps')
        x = {'id': m['id'] if isinstance(m.get('id'), str) and re.fullmatch(r'[0-9a-f]{8}', m['id']) else secrets.token_hex(4), 'kind': m['kind'], 'name': _text(m, 'name', 60), 'line': _text(m, 'line', 160), 'phrase': _text(m, 'phrase', 40),
             'time': [t[0], t[1]] if isinstance(t, (list, tuple)) and len(t) == 2 and all(type(v) is int for v in t) and 0 <= t[0] < 24 and 0 <= t[1] < 60 else None,
             'days': sorted({d for d in days if type(d) is int and 0 <= d < 7}) if isinstance(days, list) else [],
             'steps': [s for s in (' '.join(s.split())[:200] for s in steps[:STEPS] if isinstance(s, str)) if s] if isinstance(steps, list) else [],
             'at': _number(m, 'at', 1e11), 'every': int(_number(m, 'every', 30 * 86400)), 'long': int(_number(m, 'long', 30 * 86400)), 'on': m.get('on') is not False, 'sure': m.get('sure') is True, 'n': int(_number(m, 'n', 9)), 'again': m.get('again') is True, 'when': m.get('when') if m.get('kind') == 'routine' and m.get('when') in CUES else ''}
        if x['every'] and x['every'] < 60:
            x['every'] = 60
        if x['kind'] == 'routine' and not x['steps'] or x['kind'] != 'routine' and not (x['time'] or x['at'] or x['every']):
            return None
        return x

    def renew(self, x, now=None):
        """다음에 울릴 때를 다시 셈한다."""
        now = time.time() if now is None else now
        if not x['on']:
            x['at'] = 0
        elif x['every']:
            x['at'] = x['at'] if x['at'] > now else now + x['every']
        elif x['time'] and (x['days'] or x['at'] <= now):
            x['at'] = when.upcoming(x['time'], x['days'], now)

    def get(self, ident):
        return next((x for x in self.list if x['id'] == ident), None)

    def put(self, m):
        """새로 적거나 고친다. 적은 것을 돌려준다. 자리가 없으면 None."""
        x = self.clean(m)
        old = x and self.get(x['id'])
        if not x or not old and len(self.list) >= MOST:
            return None
        if old and not x['days'] and x['time'] and not x['at'] and old['at'] > time.time() and not old['days']:      # 날을 정해 둔 알람의 시각만 고쳤으면 날은 그대로 둔다
            same = time.localtime(old['at'])
            x['at'] = time.mktime((same.tm_year, same.tm_mon, same.tm_mday, *x['time'], 0, 0, 0, -1))
        self.renew(x)
        if old:
            self.list[self.list.index(old)] = x
        else:
            self.list.append(x)
        self.save()
        return x

    def drop(self, *idents):
        self.list = [x for x in self.list if x['id'] not in idents]
        self.save()

    def switch(self, x, on):
        x['on'] = on
        self.renew(x)
        self.save()

    def later(self, x, seconds):
        """조금 뒤에 다시. 원래 것은 그대로 두고 한 번짜리를 하나 더 적는다."""
        self.list.append({**x, 'id': secrets.token_hex(4), 'time': None, 'days': [], 'every': 0, 'on': True, 'at': time.time() + seconds, 'long': int(seconds), 'again': True, 'n': min(9, x['n'] + 1), 'phrase': ''})
        self.save()

    def lost(self, x, at):
        self.missed = [*self.missed, {'id': secrets.token_hex(4), 'name': x['name'], 'at': at}][-8:]
        self.save()

    def note(self, x, how, result='run'):
        """루틴이 언제 왜 돌았는지 적는다. 마지막 40개만."""
        self.log = [*self.log, {'at': time.time(), 'name': x.get('name') or x.get('phrase') or '', 'how': how, 'result': result}][-40:]
        self.save()

    def cued(self, cue):
        return [x for x in self.list if x['kind'] == 'routine' and x['on'] and x.get('when') == cue and x['steps']]

    def called(self, text):
        """부르는 말이 이 루틴의 것인지. "공부 시작"이라고 정했으면 "공부 시작하자"도 알아듣는다."""
        said = plain(text)
        if not said or len(text) > 60:
            return None
        short = plain(TAIL.sub(' ', text))
        for x in self.list:
            if x['kind'] == 'routine' and x['phrase'] and x['on']:
                mine, base = plain(x['phrase']), plain(TAIL.sub(' ', x['phrase']))
                if said == mine or len(base) > 1 and short == base or len(mine) > 4 and difflib.SequenceMatcher(None, said, mine).ratio() > .86:
                    return x
        return None

    def view(self):
        return {'now': time.time() * 1000, 'paused': self.paused, 'log': [{**x, 'at': x['at'] * 1000} for x in self.log[::-1][:15]], 'missed': [{**x, 'at': x['at'] * 1000} for x in self.missed],
                'items': [{**{k: x[k] for k in ('id', 'kind', 'name', 'time', 'days', 'steps', 'phrase', 'every', 'long', 'on', 'again', 'when')}, 'at': x['at'] * 1000} for x in sorted(self.list, key=lambda x: (x['at'] or 1e12, x['time'] or [24, 0]))]}

    def next(self):
        return min((x['at'] for x in self.list if x['on'] and x['at']), default=0)

    def tick(self, now=None):
        """때가 된 것들. 되풀이하는 것은 다음 때를 적고, 한 번짜리는 끄거나 지운다."""
        now, due, skipped = time.time() if now is None else now, [], False
        if time.localtime(now).tm_gmtoff != self.zone:      # 다른 나라로 갔거나 서머타임이 바뀌었다
            self.zone = time.localtime(now).tm_gmtoff
            for x in self.list:
                if x['days'] and x['on']:
                    x['at'] = when.upcoming(x['time'], x['days'], now)
        for x in list(self.list):
            if not x['on'] or not x['at'] or x['at'] > now:
                continue
            if x['kind'] == 'routine' and self.paused:          # 자동화를 멈춰 둔 동안은 때가 돼도 돌리지 않고 적기만 한다
                self.log, skipped = [*self.log, {'at': now, 'name': x['name'] or x['phrase'], 'how': 'time', 'result': 'paused'}][-40:], True
            else:
                due.append((x['at'], dict(x)))
            if x['every'] or x['days']:
                self.renew(x, now)
            elif x['kind'] in ('timer', 'note') or x['again'] or x['kind'] == 'routine' and not x['phrase'] and not x['when']:
                self.list.remove(x)
            else:
                x['on'], x['at'] = False, 0
        if due or skipped:
            self.save()
        return sorted(due, key=lambda d: d[0])

    async def run(self):
        while True:
            try:
                now, due = time.time(), self.tick()
                for at, x in due:
                    if now - at > LATE:
                        if not x['every']:           # "30분마다"는 곧 또 온다
                            self.lost(x, at)
                    else:
                        await self.due(x)
                for x in self.list:                 # 곧 울릴 것은 목소리를 미리 준비한다
                    if x['on'] and 0 < x['at'] - now < 75 and (key := (x['id'], x['at'])) not in self.warned:
                        self.warned = {key, *list(self.warned)[:20]}
                        await self.soon(x)
                if due:
                    await self.changed()
                self.poke.clear()
                left = self.next() - time.time()
                await asyncio.wait_for(self.poke.wait(), 20 if left < 0 else max(.01, min(20, left if left < 20 else left - 75 if left > 76 else 20)))
            except asyncio.TimeoutError:
                pass
            except Exception as e:                  # noqa: BLE001 — 하나가 잘못돼도 다음 알람은 울려야 한다
                print(f'· alarm: {type(e).__name__} {e}', flush=True)
                await asyncio.sleep(1)


# ---------------------------------------------------------------- 종소리
def _pcm(data):
    """소리 파일을 한 줄 48kHz로."""
    import soundfile
    x, rate = soundfile.read(io.BytesIO(data), dtype='float32', always_2d=True)
    x = x.mean(1)
    return x if rate == RATE else np.interp(np.arange(int(len(x) * RATE / rate)) * rate / RATE, np.arange(len(x)), x).astype(np.float32)


class Bell:
    """PC 스피커로 울린다. 처음에는 작게, 점점 크게. 사이사이에 복스가 말한다."""
    SLOW = .07                  # 쓴 소리가 스피커에서 나올 때까지

    def __init__(self):
        self.proc, self.going, self.file = None, None, None

    @staticmethod
    def tool():
        if os.name != 'posix':
            return ['winsound']
        if shutil.which('pw-cat') and b'--raw' in subprocess.run(['pw-cat', '--help'], capture_output=True, timeout=5).stdout:
            return ['pw-cat', '-p', '--raw', '--rate', str(RATE), '--channels', '1', '--format', 's16', '-P', json.dumps({'node.name': 'vox-bell', 'node.description': 'VOX', 'media.name': 'VOX', 'media.role': 'Alarm'}), '-']
        if shutil.which('paplay'):
            return ['paplay', '--raw', f'--rate={RATE}', '--channels=1', '--format=s16le']
        return ['aplay', '-q', '-t', 'raw', '-r', str(RATE), '-c', '1', '-f', 'S16_LE'] if shutil.which('aplay') else None

    def ring(self, voice=b'', gentle=False):
        self.hush()
        self.going = stop = threading.Event()
        threading.Thread(target=self._play, args=(stop, voice, gentle), daemon=True).start()

    def hush(self):
        going, proc, self.going, self.proc = self.going, self.proc, None, None
        if going:
            going.set()
        if proc:
            proc.kill()
        if self.file:
            import winsound
            winsound.PlaySound(None, 0)
            try:
                os.unlink(self.file)
            except OSError:
                pass
            self.file = None

    @staticmethod
    def laps(voice, gentle):
        """한 바퀴씩. 부드럽게 알릴 때는 가락 한 번과 말 한 번으로 끝난다."""
        n = int(RATE * LOOP)
        bell = np.zeros(n, np.float32)
        got = _pcm((WEB / 'bell.mp3').read_bytes())[:n]
        bell[:len(got)] = got
        if len(voice):
            voice = voice * min(3., .8 / max(.05, float(np.abs(voice).max())))
            voice = np.concatenate([np.zeros(int(.12 * RATE), np.float32), voice])
            voice = np.concatenate([voice, np.zeros(-len(voice) % n, np.float32)])
        if gentle:
            soft = bell.copy()
            soft[:n // 2] = 0
            yield np.roll(soft, -n // 2)[:int(2.1 * RATE)] * .7
            if len(voice):
                yield voice[:int(np.flatnonzero(np.abs(voice) > .001)[-1]) + RATE // 3]
            return
        k = 0
        while True:
            yield bell * min(1., .3 + .1 * k)
            if len(voice) and k % 3 == 0:
                quiet = np.tile(bell, len(voice) // n) * .12
                yield np.clip(voice * min(1., .6 + .1 * k) + quiet, -1, 1)
            k += 1

    def _play(self, stop, voice, gentle):
        try:
            tool, spoken = self.tool(), _pcm(voice) if voice else np.zeros(0, np.float32)
            if not tool or stop.is_set():
                return
            laps = self.laps(spoken, gentle)
            if tool[0] == 'winsound':
                self._windows(stop, laps, gentle)
                return
            proc = subprocess.Popen(tool, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if stop.is_set():
                proc.kill()
                return
            self.proc, skip = proc, 0 if gentle else int((time.time() + self.SLOW) % LOOP * RATE)      # 시계에 맞춰 도는 중간부터
            for lap in laps:
                lap, skip = lap[skip:], 0
                for i in range(0, len(lap), 2400):
                    if stop.is_set():
                        return
                    proc.stdin.write((np.clip(lap[i:i + 2400], -1, 1) * 32000).astype('<i2').tobytes())
            proc.stdin.close()
            proc.wait(20)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
            if not stop.is_set():
                print(f'· bell: {type(e).__name__} {e}', flush=True)

    def _windows(self, stop, laps, gentle):
        import wave
        import winsound
        sound = np.concatenate([lap for lap, _ in zip(laps, range(9))])
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f, wave.open(f, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes((np.clip(sound, -1, 1) * 32000).astype('<i2').tobytes())
        self.file = f.name
        if not stop.is_set():
            winsound.PlaySound(f.name, winsound.SND_FILENAME | winsound.SND_ASYNC | (0 if gentle else winsound.SND_LOOP))
