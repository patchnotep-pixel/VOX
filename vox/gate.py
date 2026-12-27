"""로그인. PIN은 사용자가 정하고, 바꾸기 전까지 그대로 쓴다.

PIN은 원래 숫자가 아니라 scrypt로 갈아 만든 값만 pin.json에 저장한다.
틀린 횟수는 두 갈래로 센다. 전에 로그인한 적이 있는 기기는 따로 세어서, 모르는 사람이 마구 눌러도 내 폰은 잠기지 않는다.
"""
import hashlib
import json
import re
import secrets
import threading
import time

from .lang import L

OFTEN = {'123321', '112233', '121212', '159753', '147258', '258456', '147852', '789456', '456789', '102030', '520520', '100400', '131313', '696969', '12344321', '11223344', '12341234'}      # 사람들이 가장 많이 쓰는 번호


def weak(pin):
    """쓸 수 없는 PIN이면 그 이유."""
    if not re.fullmatch(r'[0-9]{6,8}', pin):
        return L('Use 6 to 8 digits.', '숫자 6~8자리로 정해 줘.')
    steps = {(int(b) - int(a)) % 10 for a, b in zip(pin, pin[1:])}
    if steps in ({0}, {1}, {9}) or pin in OFTEN or re.fullmatch(r'(..?.?)\1+', pin):       # 111111, 123456, 654321, 띠처럼 되풀이되는 것
        return L('That\'s the first thing anyone would try. Pick another one.', '누구나 제일 먼저 눌러 볼 번호야. 다른 걸로 해 줘.')
    return ''


def _save(file, data):
    new = file.with_suffix('.new')
    new.touch(0o600)
    new.write_text(json.dumps(data))
    new.replace(file)


def _load(file):
    try:
        data = json.loads(file.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


class Pin:
    def __init__(self, home, name='pin.json'):
        self.file = home / name
        self.load()

    def load(self):
        data = _load(self.file)
        try:
            self.salt, self.hash, self.size = bytes.fromhex(data['salt']), bytes.fromhex(data['hash']), int(data['size'])
        except (KeyError, ValueError, TypeError):
            self.salt, self.hash, self.size = b'', b'', 0

    @staticmethod
    def grind(pin, salt):
        return hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)

    def set(self, pin):
        why = weak(pin)
        if why:
            raise ValueError(why)
        salt = secrets.token_bytes(16)
        _save(self.file, {'salt': salt.hex(), 'hash': self.grind(pin, salt).hex(), 'size': len(pin)})
        self.load()

    def right(self, pin):
        return bool(self.size) and secrets.compare_digest(self.grind(pin, self.salt), self.hash)


class Gate:
    WAITS = (60, 300, 1800, 7200, 43200, 86400)

    def __init__(self, settings, home, tell=lambda *a, **k: None):
        self.set, self.pin, self.tell = settings, Pin(home), tell
        self.wheel = Pin(home, 'helm.json')      # PC를 조종할 때만 쓰는 PIN. 정해 두면 PC 앞에 아무도 없어도 이것으로 조종한다
        self.file = home / 'devices.json'
        data = _load(self.file)
        self.known = [x for x in data.get('known', []) if isinstance(x, str)][-30:]
        self.drivers = [x for x in data.get('drivers', []) if isinstance(x, str)][-10:]      # PC 앞에서 조종해도 된다고 허락받은 기기
        self.fails, self.until = self._counts(data.get('fails'), int), self._counts(data.get('until'), float)
        self.sessions = {}
        self.looks = {}                  # PC 화면을 봐도 되는 로그인 표와 그 기한
        self.proved = '', 0              # 마지막으로 PIN을 다시 누른 로그인 표와 그때
        self.one = threading.Lock()      # 한꺼번에 여러 개를 던져도 하나씩 센다

    @staticmethod
    def _counts(saved, cast):
        """잠금 횟수·기한을 (자물쇠, 아는 기기)별로 읽는다. 로그인('pin')과 조종('wheel') PIN을 따로 센다."""
        out = {(name, mine): 0 for name in ('pin', 'wheel') for mine in (True, False)}
        if isinstance(saved, dict):
            for name in ('pin', 'wheel'):
                part = saved.get(name) if isinstance(saved.get(name), dict) else {}
                for mine, key in ((True, 'known'), (False, 'unknown')):
                    try:
                        out[(name, mine)] = cast(part.get(key) or 0)
                    except (TypeError, ValueError):
                        pass
        elif saved is not None:                  # 예전 형식: 모르는 기기의 로그인 실패 하나만 적어 뒀다
            try:
                out[('pin', False)] = cast(saved)
            except (TypeError, ValueError):
                pass
        return out

    def _keep(self):
        pack = lambda d: {name: {'known': d[(name, True)], 'unknown': d[(name, False)]} for name in ('pin', 'wheel')}  # noqa: E731
        _save(self.file, {'known': self.known[-30:], 'drivers': self.drivers[-10:], 'fails': pack(self.fails), 'until': pack(self.until)})

    @staticmethod
    def mark(device):
        return hashlib.sha256((device or '').encode()).hexdigest()

    def login(self, pin, device=''):
        """맞으면 (로그인 표, 기기 표)."""
        with self.one:
            mine = self._check(pin, device)
            if not mine:
                device = secrets.token_urlsafe(32)
                self.known.append(self.mark(device))
            self._keep()
            token = secrets.token_urlsafe(32)
            self.sessions[token] = time.monotonic() + self.set['stay'] * 3600
            return token, device

    LOOK = 3600                          # 마지막으로 본 뒤 이만큼(초) 지나면 PIN을 다시 묻는다

    def look(self, pin, device, token):
        """이미 로그인한 기기가 PC 화면까지 보려 할 때. 틀린 횟수는 로그인과 같이 센다."""
        with self.one:
            self._check(pin, device)
            self._keep()
            self.looks = {k: v for k, v in self.looks.items() if k in self.sessions}
            self.looks[token] = time.monotonic() + self.LOOK
            self.proved = token, time.monotonic()

    def steer(self, pin, device, token):
        """조종 PIN을 눌렀다. 틀린 횟수는 로그인과 같이 센다."""
        with self.one:
            self._check(pin, device, self.wheel)
            self._keep()
            self.looks[token] = time.monotonic() + self.LOOK

    def prove(self, pin, device):
        """지금 로그인 PIN이 맞는지, 틀린 횟수를 세면서 확인한다. 틀리면 예외를 올린다."""
        with self.one:
            self._check(pin, device)
            self._keep()

    def fresh(self, token):
        """방금 PIN을 누르고 화면을 연 것이면 조종하려고 또 묻지는 않는다. 한 번만 봐준다."""
        (mine, at), self.proved = self.proved, ('', 0)
        return self.valid(token) and token == mine and time.monotonic() - at < 60

    def looking(self, token, renew=False):
        ok = self.valid(token) and self.looks.get(token, 0) > time.monotonic()
        if ok and renew:
            self.looks[token] = time.monotonic() + self.LOOK
        return ok

    # 폰으로 PC를 조종해도 되는 기기. PIN을 아는 것만으로는 안 되고, PC 앞에서 한 번 허락받아야 한다
    def driver(self, device):
        return self.mark(device) in self.drivers

    def let(self, device):
        with self.one:
            self.drivers = [x for x in self.drivers if x != self.mark(device)] + [self.mark(device)]
            self._keep()

    def unlet(self):
        with self.one:
            self.drivers = []
            self._keep()

    def _check(self, pin, device, lock=None):
        """틀리면 이유를 담아 막는다. 실패가 쌓일수록 잠기는 시간이 길어진다. 맞으면 전에 로그인한 적이 있는 기기인지를 돌려준다.
        조종 PIN(lock=wheel)은 로그인 PIN과 따로 센다. 로그인에 성공해도 조종 PIN을 틀린 횟수는 풀리지 않는다."""
        now, mine = time.time(), self.mark(device) in self.known
        key = ('wheel' if lock is not None else 'pin', mine)
        if not self.pin.size:
            raise PermissionError(L('Choose a PIN in the VOX app on the PC first.', '먼저 PC의 VOX 앱에서 PIN을 정해 줘.'))
        if now < self.until[key]:
            left = int(self.until[key] - now)
            raise PermissionError(L(f'Too many wrong tries, so login is locked. Try again in {self.long(left)}, or choose a new PIN in the VOX app on the PC.',
                                    f'너무 많이 틀려서 잠겼어. {self.long(left)} 뒤에 다시 하거나, PC의 VOX 앱에서 PIN을 새로 정해 줘.'))
        if not (lock or self.pin).right(pin):
            self.fails[key] += 1
            n = self.fails[key]
            if n % 5 == 0:
                wait = self.WAITS[min(n // 5, len(self.WAITS)) - 1]
                self.until[key] = now + wait
                self._keep()
                print(L(f'⚠ {n} wrong PINs. Login is locked for {self.long(wait)}.', f'⚠ PIN이 {n}번 틀려서 {self.long(wait)} 동안 로그인을 잠갔어.'), flush=True)
                self.tell('tries', n=n, mine=mine)
                raise PermissionError(L(f'Five wrong tries. Locked for {self.long(wait)}.', f'다섯 번 틀려서 {self.long(wait)} 동안 잠겼어.'))
            self._keep()                         # 틀린 횟수는 아는 기기든 아니든 저장한다(껐다 켜도 잠금이 이어진다)
            raise ValueError(L(f'Wrong PIN. {5 - n % 5} left.', f'PIN이 달라. {5 - n % 5}번 남았어.'))
        self.fails[key], self.until[key] = 0, 0
        return mine

    @staticmethod
    def long(s):
        return L(f'{s // 3600} h' if s >= 5400 else f'{s // 60 + (s % 60 > 0)} min', f'{s // 3600}시간' if s >= 5400 else f'{s // 60 + (s % 60 > 0)}분')

    def valid(self, token):
        if self.sessions.get(token or '', 0) < time.monotonic():
            self.sessions.pop(token, None)
            return False
        return True

    def renewed(self, keep=None):
        """PIN이 바뀌었다. 잠긴 것을 풀고, 바꾼 기기만 빼고 모두 다시 로그인하게 한다."""
        self.pin.load()
        self.fails = {(name, mine): 0 for name in ('pin', 'wheel') for mine in (True, False)}
        self.until = {(name, mine): 0 for name in ('pin', 'wheel') for mine in (True, False)}
        self.forget(keep)                        # forget이 저장까지 한다

    def forget(self, keep=None):
        self.sessions = {k: v for k, v in self.sessions.items() if k == keep}
        self.looks = {}
        self.known, self.drivers = [], []
        self._keep()
