"""종탑. PC의 주소가 바뀌어도 폰이 찾아오게 하고, 폰에서 VOX를 닫아 두었을 때 알림을 보낸다.

찾아오기: 열쇠(글자 16개) 하나에서 자리 번호와 자물쇠를 만든다. PC는 지금 주소를 잠가서 heyvox.pages.dev의 그 자리에 올려 두고, 같은 열쇠가 있는 폰만 열어 본다.
사이트는 누구의 것인지도, 무슨 주소인지도 알 수 없다. 주소를 알아도 들어오려면 PIN이 있어야 한다.
알림: 이 PC가 폰의 알림 서버(애플, 구글 등)로 바로 보낸다. 내용은 그 폰만 열 수 있게 잠근다(RFC 8291). 우리 사이트는 지나지 않는다."""
import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import time
from urllib.parse import urlsplit

import aiohttp
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from . import lang
from .gate import _load, _save
from .lang import L
from .mail import SITE, b64, raw

LETTERS, SIZE, ROUNDS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789', 16, 250_000      # 헷갈리는 글자(I L O 0 1)는 뺐다
DAY, MOST, CURVE = 86400, 5, ec.SECP256R1()
SERVERS = re.compile(r'(?:[\w-]+\.)*push\.apple\.com|fcm\.googleapis\.com|(?:[\w-]+\.)*push\.services\.mozilla\.com|(?:[\w-]+\.)*notify\.windows\.com')      # 이 밖의 주소로는 아무것도 보내지 않는다
HERE = SITE.startswith('http://127.0.0.1:')      # 이 PC 안에서 시험하는 중
SPOKEN = re.compile(r'[\w-]{16,64}')


def turn(key):
    """열쇠 하나에서 셋을 만든다: 사이트의 자리 번호, 주소를 잠그는 자물쇠, 이 PC가 맞다는 도장."""
    root = hashlib.pbkdf2_hmac('sha256', key.encode(), b'heyvox nest 1', ROUNDS, 32)
    nest, lock, seal = (hmac.digest(root, x, 'sha256') for x in (b'nest', b'lock', b'seal'))
    return b64(nest[:16]), lock, seal


def _dots(public):
    return public.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def wrap(text, theirs, secret, mine=None, salt=None):
    """그 폰만 열 수 있게 잠근다(RFC 8291). 한 통마다 새 열쇠를 쓴다."""
    mine, salt = mine or ec.generate_private_key(CURVE), salt or os.urandom(16)
    ours = _dots(mine.public_key())

    def grow(size, salt, info, seed):
        return HKDF(hashes.SHA256(), size, salt, info).derive(seed)
    seed = grow(32, secret, b'WebPush: info\0' + theirs + ours, mine.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(CURVE, theirs)))
    box = AESGCM(grow(16, salt, b'Content-Encoding: aes128gcm\0', seed)).encrypt(grow(12, salt, b'Content-Encoding: nonce\0', seed), text + b'\2', None)
    return salt + struct.pack('!IB', 4096, len(ours)) + ours + box


class Tower:
    def __init__(self, home, tell=lambda **k: None):
        self.file, self.tell = home / 'tower.json', tell
        data = _load(self.file)
        self.on, self.key, self.word, self.stamp = data.get('on') is True, data.get('key'), data.get('word'), data.get('stamp')
        self.phones = [x for x in data.get('phones', []) if isinstance(x, dict) and {'who', 'to', 'p', 'a'} <= x.keys()][-MOST:]
        self.url, self.news, self.passes, self.made = '', asyncio.Event(), {}, None
        if not (isinstance(self.key, str) and re.fullmatch(f'[{LETTERS}]{{{SIZE}}}', self.key) and self.word and self.stamp):
            self.on, self.key, self.phones = False, None, []

    def save(self):
        _save(self.file, {'on': self.on, 'key': self.key, 'word': self.word, 'stamp': self.stamp, 'phones': self.phones})

    def turned(self):
        if not self.made:
            self.made = turn(self.key)
        return self.made

    @property
    def link(self):
        """홈 화면 앱의 주소. 열쇠는 # 뒤에 있어서 사이트로 전해지지 않는다."""
        return f'{SITE}/app/#{self.key}'

    def show(self):
        self.tell(on=self.on, link=self.link if self.on else '', code=' '.join(re.findall('....', self.key)) if self.on else '')

    async def switch(self, on):
        """켜고 끈다. 껐다가 다시 켜도 열쇠는 그대로라서 폰에 다시 넣지 않아도 된다."""
        if on == self.on:
            return
        if on and not self.key:
            self.key, self.word = ''.join(secrets.choice(LETTERS) for _ in range(SIZE)), secrets.token_urlsafe(32)
            self.stamp = b64(ec.generate_private_key(CURVE).private_numbers().private_value.to_bytes(32, 'big'))
        await asyncio.to_thread(self.turned)
        self.on = on
        self.save()
        self.show()
        if on:
            self.news.set()
        else:
            await self.clear()

    # ------------------------------------------------ 지금 주소를 올려 두기
    def here(self, url):
        """문이 열렸다. 이 주소로 들어오면 된다."""
        self.url = url.rstrip('/')
        self.news.set()

    async def run(self):
        """주소가 바뀌면 바로, 그대로여도 하루에 한 번 올린다. 안 되면 점점 뜸하게 다시 한다."""
        gap = 0
        while True:
            try:
                await asyncio.wait_for(self.news.wait(), gap or DAY)
            except asyncio.TimeoutError:
                pass
            self.news.clear()
            if not (self.on and self.url):
                gap = 0
                continue
            good = await self.put(self.url)
            if good and gap:
                print(L('· The home screen app can find this PC again.', '· 홈 화면 앱이 이 PC를 다시 찾을 수 있어.'), flush=True)
            elif not good and not gap:
                print(L('· I couldn\'t leave the address for the home screen app. I\'ll keep trying.', '· 홈 화면 앱이 볼 주소를 못 올렸어. 계속 다시 해 볼게.'), flush=True)
            gap = 0 if good else min(900, max(20, gap * 2))

    async def put(self, url, limit=12):
        nest, lock, _ = await asyncio.to_thread(self.turned)
        text = json.dumps({'v': 1, 'u': url, 't': int(time.time())}).encode()
        text, nonce = text + b' ' * (-len(text) % 256), os.urandom(12)      # 길이로도 주소를 짐작하지 못하게
        return await self._site(nest, b64(nonce + AESGCM(lock).encrypt(nonce, text, nest.encode())), limit)

    async def clear(self):
        """이제 안 쓴다. 사이트에 올려 둔 것을 지운다."""
        return await self._site((await asyncio.to_thread(self.turned))[0], None, 6)

    async def _site(self, nest, body, limit):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=limit)) as s, s.post(f'{SITE}/api/nest', json={'id': nest, 'word': self.word, 'body': body}, allow_redirects=False) as r:
                return r.status == 200
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            return False

    async def bye(self):
        """VOX를 끈다. 폰이 헤매지 않게 꺼졌다고 적어 둔다."""
        if self.on and self.url:
            await self.put('', 2.5)

    def sealed(self, word):
        """폰이 부른 아무 말에 도장을 찍어 준다. 같은 열쇠가 있는 폰은 이것으로 진짜 그 PC인지 안다. 주소를 다른 사람이 물려받았으면 PIN을 보내지 않는다."""
        return b64(hmac.digest(self.turned()[2], b'hi ' + word.encode(), 'sha256')) if self.on and SPOKEN.fullmatch(word or '') else None

    # ------------------------------------------------ 알림
    def _bell(self):
        return ec.derive_private_key(int.from_bytes(raw(self.stamp), 'big'), CURVE)

    @property
    def public(self):
        """폰이 알림을 켤 때 필요한 것. 이 PC가 보낸 알림만 받게 된다."""
        return b64(_dots(self._bell().public_key())) if self.stamp else ''

    def has(self, who):
        return any(x['who'] == who for x in self.phones)

    def sign(self, who, sub):
        """폰이 알려 준 알림 주소를 적어 둔다. 아는 알림 서버가 아니면 받지 않는다."""
        to, keys = sub.get('endpoint'), sub.get('keys')
        try:
            at = urlsplit(to)
            if len(to) > 1000 or not (at.scheme == 'https' and at.netloc == at.hostname and SERVERS.fullmatch(at.hostname) or HERE and to.startswith('http://127.0.0.1:')):
                return False
            theirs, secret = raw(keys['p256dh']), raw(keys['auth'])
            ec.EllipticCurvePublicKey.from_encoded_point(CURVE, theirs)
            if len(theirs) != 65 or len(secret) != 16:
                return False
        except (ValueError, TypeError, KeyError, AttributeError):
            return False
        self.phones = [*(x for x in self.phones if x['who'] != who and x['to'] != to), {'who': who, 'to': to, 'p': keys['p256dh'], 'a': keys['auth']}][-MOST:]
        self.save()
        return True

    def drop(self, who=None, but=None):
        """who를 뺀다. who 없이 부르면 but만 남기고 모두 뺀다."""
        left = [x for x in self.phones if (x['who'] != who if who else x['who'] == but)]
        if left != self.phones:
            self.phones = left
            self.save()

    def _pass(self, to):
        """알림 서버에 보여 주는 명찰(RFC 8292). 애플은 한 시간에 한 번보다 자주 새로 만들지 말라고 한다."""
        at = urlsplit(to)
        place, now = f'{at.scheme}://{at.netloc}', time.time()
        made, text = self.passes.get(place, (0, ''))
        if not 0 <= now - made < 6 * 3600:
            text = '.'.join(b64(json.dumps(x, separators=(',', ':')).encode()) for x in ({'typ': 'JWT', 'alg': 'ES256'}, {'aud': place, 'exp': int(now) + 12 * 3600, 'sub': SITE}))
            r, s = decode_dss_signature(self._bell().sign(text.encode(), ec.ECDSA(hashes.SHA256())))
            text += '.' + b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))
            self.passes[place] = now, text
        return f'vapid t={text}, k={self.public}'

    async def push(self, title, body, tag='vox', keep=3600, only=None):
        """적어 둔 폰에 알린다. 받아 준 수를 돌려준다. keep: 폰이 꺼져 있으면 알림 서버가 이만큼(초) 맡아 둔다."""
        note = {'web_push': 8030, 'notification': {'title': title[:80], 'body': body[:300], 'tag': tag, 'lang': lang.code, 'navigate': f'{SITE}/app/'}}      # iOS 18.4부터는 이 모양이면 일꾼 없이도 띄운다
        text = json.dumps(note, ensure_ascii=False).encode()
        return sum(await asyncio.gather(*(self._deliver(x, text, tag, keep) for x in list(self.phones) if only in (None, x['who']))))

    async def _deliver(self, x, text, tag, keep):
        for rest in (0, 3, 12):
            await asyncio.sleep(rest)
            try:
                head = {'TTL': str(keep), 'Urgency': 'high', 'Topic': b64(hashlib.sha256(tag.encode()).digest())[:32], 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/notification+json', 'Authorization': self._pass(x['to'])}
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as s, s.post(x['to'], data=wrap(text, raw(x['p']), raw(x['a'])), headers=head, allow_redirects=False) as r:
                    if r.status in (200, 201, 202, 204):
                        return 1
                    if r.status in (404, 410):          # 앱을 지웠거나 알림을 껐다
                        self.drop(x['who'])
                        return 0
                    if r.status not in (429, 500, 502, 503, 504):
                        print(L(f'· The notification server said no ({r.status}).', f'· 알림 서버가 거절했어 ({r.status}).'), re.sub(r'[^\w {}":.,-]', '', (await r.text())[:120]), flush=True)
                        return 0
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                pass
        return 0


class Bells:
    """대화(Talk)에 붙는 부분. 폰 화면에 VOX가 떠 있지 않을 때만 알림을 보낸다."""
    tower, phone, hidden, tested, final, near = None, '', False, 0, '', ''
    BELLS = {'seen', 'bell', 'bell-test', 'tower'}

    def near_phone(self):
        return bool(self.ws and not self.ws.closed and not self.hidden)

    def ding(self, kind, body, tag='', keep=3600, title='VOX'):
        """kind: alarm, done, ask, mail. 설정에서 따로 끌 수 있다."""
        if self.tower and self.tower.on and self.tower.phones and body and not self.near_phone() and self.set[f'bell_{kind}']:
            asyncio.create_task(self.tower.push(title, ' '.join(body.split()), tag or kind, keep))

    def unseen(self):
        """물어보는 중에 폰을 닫았다. 대답을 기다리고 있다고 알린다."""
        if self.asking and not self.near_phone():
            self.ding('ask', self.asking[2], keep=90)

    def report(self):
        """폰에서 시켜 놓고 화면을 닫았으면 끝났다고 알린다. PC에서 시킨 일은 PC에서 안다."""
        line, self.final = self.final, ''
        if not self.near:
            self.ding('done', line)

    def bell_view(self):
        t = self.tower
        return {'on': t.on, 'link': t.link if t.on else '', 'key': t.public if t.on else '', 'mine': t.has(self.phone)} if t else None

    async def bell_message(self, m):
        t, tower = m['t'], self.tower
        if t == 'seen':                         # 폰 화면에서 사라졌거나 다시 나타났다
            self.hidden = m.get('on') is False
            self.unseen()
            return
        if not tower:
            return
        if t == 'tower':                        # 폰에서 홈 화면 앱을 켰다
            await tower.switch(m.get('on') is True)
        elif t == 'bell' and tower.on and self.phone:
            if m.get('on') is True and isinstance(m.get('sub'), dict):
                if not tower.sign(self.phone, m['sub']):
                    await self.send(t='hint', text=L('This browser\'s notifications don\'t work with me.', '이 브라우저의 알림은 쓸 수 없어.'))
            else:
                tower.drop(self.phone)
        elif t == 'bell-test' and tower.has(self.phone) and time.monotonic() - self.tested > 5:
            self.tested = time.monotonic()
            asyncio.create_task(self._sample(self.phone))
            return
        await self.send(t='bell', bell=self.bell_view())

    async def _sample(self, who):
        await asyncio.sleep(4)
        if not await self.tower.push('VOX', L('Ding! This is how I\'ll reach you.', '딩동! 이렇게 알려 줄게.'), 'test', 120, who):
            await self.send(t='hint', text=L('I couldn\'t send it. Turn notifications off and on again.', '못 보냈어. 알림을 껐다가 다시 켜 줘.'))
        await self.send(t='bell', bell=self.bell_view())
