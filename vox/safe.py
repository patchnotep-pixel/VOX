"""설정 › 안전. 복스가 할 수 있는 일, 손 떼기, 잠근 폴더, 한 일 기록. 7.0.0.

더 엄격하게 바꾸는 건 바로 된다. 더 느슨하게 바꾸는 건(손 다시 쓰기, 꺼 둔 것 켜기, 잠근 폴더 풀기, 기록 지우기) 폰에서는 PIN을 한 번 더 넣어야 한다.
로그인한 채로 둔 폰을 남이 집어도 안전 설정을 풀지 못하게. PC의 VOX 창에서는 PIN 없이 된다(그 PC 앞에 있는 사람이니까).
복스에게는 설정을 바꾸는 도구가 없어서, 읽은 글이 시켜도 스스로 풀 수 없다.
"""
import asyncio
import re

from . import lang
from .lang import L
from .link import tell
from .shield import SET, WHO, kind_name

HANDSOFF = re.compile(r'^\W*(?:(?:복스\s*)?손\s*(?:떼|놔|놓아|치워)\S*|긴급\s*정지|비상\s*정지|hands\s*off|emergency\s*stop|stop\s+everything\s+now)\W*$', re.I)
KEYS = {f'p_{k}' for k in SET} | {'handsoff', 'pyskills'}
STRICT = {'on': 0, 'ask': 1, 'off': 2}


class Safe:
    SAFE = {'safe-set', 'safe-log', 'safe-log-clear', 'safe-lock', 'safe-unlock', 'safe-device', 'panic'}

    @property
    def shield(self):
        return self.brain.shield

    def looser(self, key, value):
        old = self.set[key]
        if key == 'handsoff':
            return bool(old) and value is False
        if key == 'pyskills':
            return value is True and not old
        return value in STRICT and STRICT[value] < STRICT.get(old, 0)

    async def need_pin(self, m, key, **more):
        """PIN이 필요하다. 아직 안 넣었으면 폰에 물어보라고 하고(틀린 횟수에 안 들어간다), 넣었으면 확인한다."""
        if not self.lock.pin.size:
            return True
        if not m.get('pin'):
            await self.send(t='safe', ok=False, key=key, pin=True, **more)
            return False
        return await self.proved(m, key)

    async def proved(self, m, key=''):
        """폰에서 넣은 PIN이 맞으면 True. 틀린 횟수는 로그인과 같이 센다."""
        if not self.lock.pin.size:
            return True
        try:
            await asyncio.to_thread(self.lock.prove, str(m.get('pin', ''))[:16], getattr(self, 'device', ''))
            return True
        except PermissionError as e:
            why = str(e)
        except ValueError as e:
            why = str(e) if 'PIN' in str(e) else L('Wrong PIN.', 'PIN이 달라.')
        await self.send(t='safe', ok=False, key=key, why=why, pin=True)
        return False

    async def chatty(self, key=''):
        """이 폰이 "대화만" 기기면 안전 설정을 못 바꾼다고 알리고 True."""
        if not self.shield.limited(getattr(self, 'phone', '')):
            return False
        await self.share()
        await self.send(t='safe', ok=False, key=key, why=L('This device is set to chat only, so it can\'t change safety settings.', '이 기기는 "대화만"으로 정해 둬서 안전 설정을 못 바꿔.'))
        return True

    async def safe_device(self, m):
        """기기 하나를 "대화만"으로 묶거나 푼다. 푸는 건 느슨해지는 쪽이라 PIN. 지금 쓰는 기기는 묶지 못한다(풀 방법이 없어진다)."""
        did, chat = str(m.get('id', ''))[:80], m.get('chat') is True
        if await self.chatty('device'):
            return
        if did not in self.shield.devices:
            await self.safe_log({})
            return
        if chat and did == getattr(self, 'phone', ''):
            await self.send(t='safe', ok=False, key='device', why=L('You can\'t set the device you\'re using to chat only. Do it from another device.', '지금 쓰는 기기는 "대화만"으로 못 바꿔. 다른 기기에서 해 줘.'))
            return
        if not chat and self.shield.limited(did) and not await self.need_pin(m, 'device', id=did, value=False):
            return
        self.shield.set_chat(did, chat)
        label = self.shield.devices[did].get('label', '')
        self.shield.ledger.add('phone', {'what': L(f'{label}: {"chat only" if chat else "full access"}', f'{label}: {"대화만" if chat else "모두"}')}, 'setting')
        if chat:
            self.badge('gate')
        await self.send(t='safe', ok=True, key='device')
        await self.safe_log({})

    async def safe_set(self, m, pc=False):
        key, value = m.get('key'), m.get('value')
        if not pc and await self.chatty(key):
            return
        if key not in KEYS or value == self.set[key]:
            await self.share()
            return
        if self.looser(key, value) and not pc:
            if not m.get('pin'):
                await self.share()                  # 화면은 원래 값으로 돌려 두고 PIN을 물어본다
            if not await self.need_pin(m, key, value=value):
                return
        before = self.set.all()
        if not self.set.set(key, value):
            await self.share()
            return
        what = {'handsoff': L('Hands off', '손 떼기'), 'pyskills': L('Python skills', '파이썬 스킬')}.get(key) or kind_name(key[2:])
        self.shield.ledger.add('pc' if pc else 'phone', {'what': f'{what}: {self.spell(key, value)}'}, 'setting')
        if key == 'handsoff':
            await self.hands(value)
        await self.send(t='safe', ok=True, key=key)
        await self.changed(before)

    @staticmethod
    def spell(key, value):
        if isinstance(value, bool):
            return L('on', '켬') if value else L('off', '끔')
        return {'on': L('allowed', '허용'), 'ask': L('ask every time', '매번 묻기'), 'off': L('not allowed', '못 하게')}.get(value, str(value))

    async def hands(self, off):
        """손 떼기를 켜면 하던 일을 바로 멈춘다."""
        tell('desk', m={'t': 'handsoff', 'on': bool(off)})
        if off:
            await self.stop(quiet=True)
            print(L('· Hands off: Vox won\'t touch the PC until it is turned back on.', '· 손 떼기: 다시 켤 때까지 복스는 PC를 건드리지 않아.'), flush=True)

    async def panic(self, _=None):
        """긴급 정지(7.0.0). 하던 일과 스킬, 루틴, 폰으로 하던 조종을 멈추고 손 떼기를 켠다. 더 엄격하게 바꾸는 것이라 PIN은 묻지 않는다."""
        before = self.set.all()
        for box in list(getattr(self, 'boxes', {}).values()):
            if not box['end'].done():
                box['end'].set_result((False, L('stopped by the emergency stop', '긴급 정지로 멈춤')))
        if getattr(self, 'alarms', None):
            self.alarms.paused = True
            self.alarms.save()
        helm = getattr(getattr(self, 'app', None), 'helm', None) or getattr(self, 'helm', None)
        if helm:
            try:
                helm.leave()
            except Exception:                   # noqa: BLE001 — 조종 중이 아니면 그만이다
                pass
        self.set.set('handsoff', True)
        self.shield.ledger.add(WHO.get() if WHO.get() != '?' else 'phone', {'what': L('Emergency stop: everything stopped, hands off, routines paused', '긴급 정지: 모두 멈춤, 손 떼기, 루틴 멈춤')}, 'setting')
        await self.hands(True)
        await self.changed(before)
        if getattr(self, 'alarms', None):
            await self.alarms_show()
        await self.send(t='panic')
        await self.say(L('Stopped. I\'ve stopped everything, paused the routines, and I won\'t touch the PC until you turn Hands off back off in Settings › Safety.',
                         '멈췄어. 하던 일 다 멈추고 루틴도 멈춰 뒀어. 설정 › 안전에서 손 떼기를 다시 끌 때까지 PC는 안 건드릴게.'), 'surprised')

    async def hands_off_now(self):
        """"손 떼" 라고 말했다. 다시 켜는 건 말로는 안 된다."""
        if not self.set['handsoff']:
            before = self.set.all()
            self.set.set('handsoff', True)
            self.shield.ledger.add(WHO.get(), {'what': L('Hands off (said aloud)', '손 떼기 (말로)')}, 'setting')
            await self.hands(True)
            await self.changed(before)
        await self.say(L('Okay, hands off. I won\'t touch the PC until you turn me back on in Settings › Safety.', '알았어, 손 뗄게. 설정 › 안전에서 다시 켜 줄 때까지 PC는 안 건드릴게.'), 'surprised')

    async def safe_log(self, m):
        rows = self.shield.ledger.recent(150, m.get('who') if isinstance(m.get('who'), str) else None)
        ln = lang.code
        names = {w[6:]: s['name'][ln] for w in {r.get('who', '') for r in rows} if w.startswith('skill:') and (s := self.book.get(w[6:]))}      # 기록에는 id만 있으니 지금 이름을 붙여 보낸다
        await self.send(t='safe-log', rows=rows, locked=self.shield.listed(), names=names, devices=self.shield.device_list(getattr(self, 'phone', '')))

    async def safe_log_clear(self, m):
        if await self.chatty('log') or not await self.need_pin(m, 'log'):
            return
        self.shield.ledger.clear()
        await self.safe_log({})

    async def safe_lock(self, m):
        if await self.chatty('lock'):
            return
        ok, said = await asyncio.to_thread(self.shield.guard, str(m.get('path', ''))[:300])
        if ok:
            self.shield.ledger.add('phone', {'what': L(f'Locked {said}', f'{said} 잠금')}, 'setting')
            self.badge('vault')
        await self.send(t='safe', ok=ok, key='lock', why='' if ok else said)
        await self.safe_log({})

    async def safe_unlock(self, m):
        path = str(m.get('path', ''))[:400]
        if await self.chatty('unlock') or not await self.need_pin(m, 'unlock', path=path):
            return
        if self.shield.unguard(path):
            self.shield.ledger.add('phone', {'what': L(f'Unlocked {self.shield.show(path)}', f'{self.shield.show(path)} 잠금 풀기')}, 'setting')
        await self.send(t='safe', ok=True, key='unlock')
        await self.safe_log({})
