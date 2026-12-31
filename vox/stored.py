"""스토어의 VOX 칸(7.0.0). 복스포인트로 눈 색, 손 색, 모자를 사고 바로 입힌다. 포인트를 모으는 일은 vox/points.py."""
from . import lang
from .lang import L
from .points import Points

KEY = {'eyes': 'eyes', 'paws': 'paws', 'hat': 'hat'}


class Stored:
    STORE = {'store', 'store-buy', 'store-wear'}

    def points_ready(self, home):
        self.points = Points(home)

    def wearing(self):
        return {k: self.set[v] for k, v in KEY.items()}

    async def store_show(self, note=''):
        await self.send(t='store', note=note, **self.points.view(lang.code, self.wearing()))

    async def store_message(self, m):
        t, kind, name = m.get('t'), m.get('kind'), str(m.get('name', ''))[:20]
        note = ''
        if t in ('store-buy', 'store-wear') and kind in KEY:
            if t == 'store-buy':
                try:
                    self.points.buy(kind, name)
                    label = next((x['label'] for x in self.points.view(lang.code, {})['items'] if x['kind'] == kind and x['name'] == name), name)
                    note = L(f'Got {label}! Vox is wearing it now.', f'{label} 샀어! 바로 입혀 줬어.')
                except ValueError as e:
                    await self.store_show(str(e))
                    return
            if self.points.owns(kind, name):
                before = self.set.all()
                if self.set.set(KEY[kind], name):
                    await self.changed(before)
        await self.store_show(note)

    def wear_allowed(self, key, value):
        """설정으로 바로 바꾸려는 눈 색·손 색·모자가 산 것인지."""
        kind = next((k for k, v in KEY.items() if v == key), None)
        return kind is None or self.points.owns(kind, value)

    def earn(self, ev, n=1):
        """포인트를 쌓는다. 하던 일이 멈추면 안 되니 무슨 일이 있어도 넘어간다."""
        try:
            return self.points.earn(ev, n)
        except Exception as e:                  # noqa: BLE001
            print(L('Points error:', '포인트 오류:'), type(e).__name__, str(e)[:120])
            return 0
