"""메일함. 친구의 복스와 편지를 주고받고, 개발자 팀의 편지를 받는다.
편지는 이 PC에서 잠가서 보내고 받는 사람의 PC에서만 열린다. 우체국(heyvox.pages.dev)은 내용을 볼 수 없고, 전해 준 편지는 바로 지운다."""
import asyncio
import base64
import json
import os
import re
import secrets
import time
import unicodedata

import aiohttp
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from .lang import L
from .settings import Settings

SITE = os.environ.get('VOX_POST', 'https://heyvox.pages.dev')
LONG, KEEP, STAMPS = 2000, 300, 6        # 편지 글자 수, 보관하는 편지 수, 편지에 붙이는 스티커 수
RAW = (Encoding.Raw, PublicFormat.Raw)


class Trouble(Exception):
    """우체국이 거절했거나 닿지 않았다. 글은 그대로 화면에 보여 준다."""

    def __init__(self, why, text=None):
        super().__init__(text or WHY().get(why) or L('The post office isn\'t answering. Try again in a little while.', '우체국이 대답을 안 해. 조금 있다가 다시 해 봐.'))
        self.why = why


def WHY():
    return {
        'no-such-code': L('Nobody has that friend code. Check it once more.', '그런 친구 코드가 없어. 다시 한번 확인해 봐.'), 'thats-you': L('That\'s your own code!', '그건 네 코드야!'),
        'not-friends': L('You two aren\'t friends any more, so I couldn\'t send it.', '이제 친구가 아니라서 못 보냈어.'), 'mailbox-full': L('Their mailbox is full right now.', '그 친구 메일함이 지금 꽉 찼어.'),
        'slow-down': L('That\'s a lot for one day. Try again tomorrow.', '오늘은 너무 많이 했어. 내일 다시 해 줘.'), 'too-big': L('That letter is too long.', '편지가 너무 길어.'), 'too-many': L('Your friend list is full.', '친구 목록이 꽉 찼어.'),
        'name-first': L('Choose your name first.', '이름부터 정해 줘.'), 'sign-in': L('You\'re signed out. Sign in again.', '로그아웃됐어. 다시 로그인해 줘.'), 'gone': L('That\'s no longer there.', '그건 이제 없어.')}


def b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip('=')


def raw(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def clean(text, most, lines=False):
    """보이지 않는 글자나 방향을 뒤집는 글자를 뺀다. 남이 보낸 글은 전부 여기를 거친다."""
    text = unicodedata.normalize('NFC', str(text or '')).replace('\r\n', '\n')
    text = ''.join(c for c in text if c == '\n' and lines or c == '\u200d' or unicodedata.category(c) not in ('Cc', 'Cf', 'Cs', 'Co', 'Zl', 'Zp'))
    return re.sub(r'\n{3,}', '\n\n', text).strip()[:most] if lines else re.sub(r'\s+', ' ', text).strip()[:most]


# ------------------------------------------------ 자물쇠
def _lock(shared, box, sender, to, ident):
    return ChaCha20Poly1305(HKDF(hashes.SHA256(), 32, box, '|'.join(('vox-letter-1', sender, to, ident)).encode()).derive(shared))


def seal(mine, sender, to, theirs, ident, letter):
    """편지마다 새 열쇠를 쓴다. 보내는 사람의 열쇠도 섞어서, 우체국이나 남이 편지를 꾸며 낼 수 없다."""
    once, friend = X25519PrivateKey.generate(), X25519PublicKey.from_public_bytes(raw(theirs))
    box = once.public_key().public_bytes(*RAW)
    data = json.dumps(letter, ensure_ascii=False).encode()
    data += b' ' * (-len(data) % 256)                  # 길이로 내용을 짐작하지 못하게
    return b64(box + _lock(once.exchange(friend) + mine.exchange(friend), box, sender, to, ident).encrypt(bytes(12), data, None))


def unseal(mine, sender, to, theirs, ident, body):
    data = raw(body)
    box = data[:32]
    shared = mine.exchange(X25519PublicKey.from_public_bytes(box)) + mine.exchange(X25519PublicKey.from_public_bytes(raw(theirs)))
    letter = json.loads(_lock(shared, box, sender, to, ident).decrypt(bytes(12), data[32:], None))
    if not isinstance(letter, dict):
        raise ValueError
    return letter


def look(settings):
    return {k: settings[k] for k in ('eyes', 'hat', 'stickers')}


def _look(x):
    x = x if isinstance(x, dict) else {}
    return {k: x[k] if Settings.good(k, x.get(k)) else d for k, d in (('eyes', 'blue'), ('hat', 'none'), ('stickers', ''))}


def _stamps(x):
    return [s for s in x if isinstance(s, str) and re.fullmatch('[a-z]{2,12}', s)][:STAMPS] if isinstance(x, list) else []


class Mail:
    def __init__(self, home, settings, changed=None, arrived=None, near=lambda: False):
        self.file, self.set, self.near = home / 'mail.json', settings, near
        self.changed, self.arrived = changed or self._none, arrived or self._none
        try:
            self.d = json.loads(self.file.read_text('utf-8'))
            if not isinstance(self.d, dict):
                raise ValueError
        except (OSError, ValueError):
            self.d = {}
        for k, v in (('token', ''), ('key', ''), ('me', {}), ('friends', []), ('asks', []), ('blocked', []), ('letters', []), ('news', []), ('read', []), ('sent', 0)):
            if not isinstance(self.d.get(k), type(v)):
                self.d[k] = v
        self.going, self.job, self.net, self.busy, self.poke = None, None, None, asyncio.Lock(), asyncio.Event()

    async def _none(self, *_):
        pass

    def _save(self):
        new = self.file.with_suffix('.new')
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump(self.d, f, ensure_ascii=False)
        new.replace(self.file)

    # -------------------------------------------- 우체국에 말 걸기
    async def _http(self):
        if not self.net or self.net.closed:
            self.net = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20), headers={'User-Agent': 'VOX'}, trust_env=True)
        return self.net

    async def _post(self, path, **body):
        head = {'Authorization': 'Bearer ' + self.d['token']} if self.d['token'] else {}
        try:
            async with (await self._http()).post(f'{SITE}/api/{path}', json=body, headers=head, allow_redirects=False) as r:
                got = json.loads(await r.content.read(2_000_000))
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError):
            raise Trouble('away') from None
        if r.status == 200 and isinstance(got, dict):
            return got
        why = str(got.get('error', '')) if isinstance(got, dict) else ''
        if why == 'sign-in' and self.d['token']:
            self._out()
            await self.changed()
        raise Trouble(why)

    # -------------------------------------------- 로그인
    def _private(self):
        return X25519PrivateKey.from_private_bytes(raw(self.d['key']))

    async def sign_in(self):
        """로그인 창 주소와 확인 숫자를 만든다. 구글 로그인이 끝나는지는 뒤에서 지켜본다."""
        self.cancel()
        if not self.d['key']:
            self.d['key'] = b64(X25519PrivateKey.generate().private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()))
            self._save()
        got = await self._post('start', key=b64(self._private().public_key().public_bytes(*RAW)))
        if not str(got.get('url', '')).startswith(SITE + '/api/go?s=') or not re.fullmatch(r'\d{3}', str(got.get('num'))):
            raise Trouble('away')
        self.going = {'url': got['url'], 'num': got['num']}
        self.job = asyncio.create_task(self._finish(str(got.get('poll'))))
        await self.changed()

    async def _finish(self, poll):
        end = time.monotonic() + 590
        while time.monotonic() < end:
            await asyncio.sleep(2)
            try:
                got = await self._post('finish', poll=poll)
            except Trouble as e:
                if e.why == 'gone':
                    break
                continue
            if got.get('token'):
                self.going, self.d['token'] = None, str(got['token'])
                self._save()
                try:
                    await self.sync()
                    if not self.d['me'].get('name') and (name := clean(self.set['name'], 20)):
                        await self.rename(name)
                except Trouble:
                    pass
                await self.changed()
                self.poke.set()
                return
        self.going = None
        await self.changed()

    def cancel(self):
        if self.job and not self.job.done() and self.job is not asyncio.current_task():
            self.job.cancel()
        self.going = None

    def _out(self):
        self.d.update(token='', me={}, friends=[], asks=[], blocked=[], sent=0)
        self._save()

    async def sign_out(self, erase=False):
        self.cancel()
        if self.d['token']:
            try:
                await self._post('erase' if erase else 'leave')
            except Trouble:
                if erase:                             # 지우지 못했는데 지운 척하지 않는다
                    raise
        if erase:
            self.d.update(letters=[], key='')
        self._out()

    # -------------------------------------------- 받기
    async def sync(self):
        if not self.d['token']:
            return
        async with self.busy:
            fresh = []
            while True:
                got = await self._post('sync')
                before = {f['id']: f for f in self.d['friends']}
                me = got.get('me') or {}
                self.d['me'] = {'id': str(me.get('id')), 'name': clean(me.get('name'), 20), 'code': clean(me.get('code'), 8)}
                self.d['friends'] = [self._friend(f, before.get(f['id'])) for f in got.get('friends', [])]
                for f in self.d['friends']:           # 친구의 편지 열쇠가 바뀌면 조용히 넘어가지 않고 알린다(PC를 바꿨거나, 우체국이 가로채는 것일 수도)
                    old = before.get(f['id'])
                    if old and old.get('key') and old['key'] != f['key']:
                        print(L(f"[!] {f['name']}'s mail key changed. They may have a new PC, or someone could be tampering.", f"[!] {f['name']}의 편지 열쇠가 바뀌었어. PC를 새로 바꿨거나, 누군가 가로채는 것일 수도 있어."), flush=True)
                self.d['asks'], self.d['blocked'] = ([{'id': str(p['id']), 'name': clean(p['name'], 20)} for p in got.get(k, [])] for k in ('asks', 'blocked'))
                self.d['sent'] = int(got.get('sent') or 0)
                batch = got.get('letters', [])
                have = {x['id'] for x in self.d['letters']}
                for x in batch:
                    if x['id'] not in have and (letter := self._open(x)):
                        self.d['letters'].append(letter)
                        fresh.append(letter)
                self.d['letters'] = self.d['letters'][-KEEP:]
                self._save()                          # 이 PC에 적은 다음에야 우체국에서 지운다
                if batch:
                    await self._post('got', ids=[x['id'] for x in batch])
                if len(batch) < 40:
                    break
        await self.changed()
        if fresh:
            await self.arrived(fresh)

    @staticmethod
    def _friend(f, old):
        new = {'id': str(f['id']), 'name': clean(f['name'], 20), 'key': str(f['key'])}
        if old:
            new['was'] = old['key'] if old['key'] != new['key'] else old.get('was', '')
        return new

    def _open(self, x):
        try:
            friend = next((f for f in self.d['friends'] if f['id'] == x['from']), None)
            if not friend:
                return None
            for key in filter(None, (friend['key'], friend.get('was'))):
                try:
                    got = unseal(self._private(), x['from'], self.d['me']['id'], key, x['id'], x['body'])
                except (InvalidTag, ValueError, TypeError, RecursionError):      # 꾸며 낸 편지(너무 깊게 겹쳐 둔 것 포함)로 메일함을 멈추게 할 수 없다
                    continue
                text, stamps = clean(got.get('text'), LONG, True), _stamps(got.get('stamps'))
                if text or stamps:
                    return {'id': x['id'], 'who': friend['id'], 'name': friend['name'], 'at': int(x['at']), 'text': text, 'stamps': stamps, 'look': _look(got.get('look')), 'mine': False, 'read': False}
        except (KeyError, ValueError, TypeError, RecursionError):      # 편지 하나가 이상해도 메일함 전체가 멈추지 않는다
            return None
        return None

    async def news(self):
        """개발자 팀의 편지. 사이트에 있는 파일 하나를 읽을 뿐이고, 누가 읽었는지는 보내지 않는다."""
        try:
            async with (await self._http()).get(f'{SITE}/news.json', allow_redirects=False) as r:
                items = json.loads(await r.content.read(300_000)) if r.status == 200 else None
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError):
            return
        if not isinstance(items, list):
            return
        out = []
        for x in items[:60]:
            if isinstance(x, dict) and re.fullmatch(r'[\w.-]{1,40}', str(x.get('id'))) and all(isinstance(x.get(k), dict) for k in ('title', 'text')):
                out.append({'id': x['id'], 'at': int(x['at']) if isinstance(x.get('at'), int) else 0, 'stamps': _stamps(x.get('stamps')), **{k: {c: clean(x[k].get(c) or x[k].get('en'), 4000, True) for c in ('en', 'ko')} for k in ('title', 'text')}})
        known, first = {x['id'] for x in self.d['news']}, not self.d['news']
        if out != self.d['news']:
            self.d['news'] = out
            self._save()
            await self.changed()
            if not first and (new := [x for x in out if x['id'] not in known]):
                await self.arrived(new[:1])

    # -------------------------------------------- 친구와 편지
    async def rename(self, name):
        if not (name := clean(name, 20)):
            raise Trouble('name-first')
        self.d['me']['name'] = (await self._post('name', name=name))['name']
        self._save()
        await self.changed()

    async def new_code(self):
        self.d['me']['code'] = (await self._post('code'))['code']
        self._save()
        await self.changed()

    async def ask(self, code):
        got = await self._post('ask', code=clean(code, 40))
        await self.sync()
        return 'friends' if got.get('friends') or got.get('already') else 'asked'

    async def friend(self, what, ident):
        if what not in ('accept', 'remove', 'block'):
            raise Trouble('gone')
        await self._post(what, id=ident)
        await self.sync()

    def find(self, name):
        """말로 부른 이름에 맞는 친구. 하나로 정해지지 않으면 None."""
        want = re.sub(r'\W', '', clean(name, 40)).casefold()
        names = [(re.sub(r'\W', '', f['name']).casefold(), f) for f in self.d['friends']]
        for test in (lambda n: n == want, lambda n: n and (want.startswith(n) or n.startswith(want))):
            if want and len(hit := [f for n, f in names if test(n)]) == 1:
                return hit[0]
        return None

    async def send(self, ident, text, stamps=()):
        text, stamps = clean(text, LONG, True), _stamps(list(stamps))
        if not text and not stamps:
            raise Trouble('empty', L('The letter is empty.', '편지가 비어 있어.'))
        for again in (True, False):
            friend = next((f for f in self.d['friends'] if f['id'] == ident), None)
            if not friend:
                raise Trouble('not-friends')
            letter = secrets.token_urlsafe(16)
            body = seal(self._private(), self.d['me']['id'], ident, friend['key'], letter, {'text': text, 'stamps': stamps, 'look': look(self.set)})
            try:
                got = await self._post('letter', id=ident, letter=letter, key=friend['key'], body=body)
                break
            except Trouble as e:
                if e.why != 'new-key' or not again:
                    raise
                await self.sync()                     # 친구가 PC를 바꿨다. 새 자물쇠로 다시 잠근다
        self.d['letters'] = [*self.d['letters'], {'id': letter, 'who': ident, 'name': friend['name'], 'at': int(got['at']), 'text': text, 'stamps': stamps, 'look': look(self.set), 'mine': True, 'read': True}][-KEEP:]
        self._save()
        await self.changed()

    async def read(self, ident):
        for x in self.d['letters']:
            if x['id'] == ident:
                x['read'] = True
        if any(x['id'] == ident for x in self.d['news']) and ident not in self.d['read']:
            self.d['read'] = [*self.d['read'], ident][-200:]
        self._save()
        await self.changed()

    async def drop(self, ident):
        self.d['letters'] = [x for x in self.d['letters'] if x['id'] != ident]
        self._save()
        await self.changed()

    # -------------------------------------------- 화면에 보여 줄 것. 열쇠와 로그인 표는 넣지 않는다
    def view(self):
        me = self.d['me']
        return {'state': 'in' if self.d['token'] else 'going' if self.going else 'out', 'going': self.going, 'me': {'name': me.get('name', ''), 'code': me.get('code', '')}, 'friends': [{'id': f['id'], 'name': f['name']} for f in self.d['friends']],
                'asks': self.d['asks'], 'blocked': self.d['blocked'], 'sent': self.d['sent'], 'letters': self.d['letters'][::-1][:100], 'news': [{**x, 'title': L(x['title']['en'], x['title']['ko']), 'text': L(x['text']['en'], x['text']['ko']), 'read': x['id'] in self.d['read']} for x in self.d['news']], 'unread': self.unread()}

    def unread(self):
        return sum(not x['read'] for x in self.d['letters']) + sum(x['id'] not in self.d['read'] for x in self.d['news'][:3]) + len(self.d['asks'])

    async def run(self):
        """폰이 연결돼 있으면 자주, 아니면 가끔 우체국에 들른다."""
        told = -1e9
        while True:
            try:
                if self.set['news'] and time.monotonic() - told > 6 * 3600:
                    told = time.monotonic()
                    await self.news()
                if self.d['token']:
                    await self.sync()
            except Trouble:
                pass
            except Exception as e:                    # 우편 때문에 VOX가 멈추지 않게
                print(f'· mail: {type(e).__name__}')
            self.poke.clear()
            try:
                await asyncio.wait_for(self.poke.wait(), 45 if self.near() else 600)
            except asyncio.TimeoutError:
                pass

    async def close(self):
        self.cancel()
        if self.net:
            await self.net.close()
