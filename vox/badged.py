"""배지를 세고 폰에 알린다(7.0.0). 무엇을 받는지는 vox/badges.py."""
import asyncio

from .badges import Badges
from .lang import L


class Badged:
    BADGE = {'badges', 'badge-seen', 'badge-quiet', 'badge-reset'}

    def badges_ready(self, home):
        self.badges, self.badge_loop, self.gifts_told = Badges(home), None, False

    def badge(self, ev, n=1, value=None):
        """어느 실에서 불러도 된다. 새로 받은 배지가 있으면 폰에 알린다."""
        if ev in ('talk', 'boop', 'dance') and hasattr(self, 'points'):
            self.earn(ev, n)                    # 복스와 친해지는 일은 복스포인트도 쌓는다
        try:
            loop = asyncio.get_running_loop()
            self.badge_loop = loop
        except RuntimeError:
            loop = None
        try:
            new = self.badges.hit(ev, n, value)
        except Exception as e:                  # 배지 때문에 하던 일이 멈추면 안 된다
            print(L('Badge error:', '배지 오류:'), type(e).__name__, str(e)[:120])
            return
        if not new:
            return
        if loop:
            loop.create_task(self.badge_tell(new))
        elif self.badge_loop and not self.badge_loop.is_closed():
            self.badge_loop.call_soon_threadsafe(lambda: self.badge_loop.create_task(self.badge_tell(new)))

    def badge_row(self, row):
        """활동 기록에 한 줄이 붙을 때마다 부른다. PC에서 한 일과 스킬을 센다."""
        if row.get('result') == 'done' and row.get('do'):
            self.badge('pc')
        elif row.get('result') == 'run' and str(row.get('who', '')).startswith('skill:'):
            self.badge('skill')

    async def badge_tell(self, new):
        count = self.badges.count()
        for k in new:
            if hasattr(self, 'points'):
                self.earn('badge')
            c = self.badges.card(k)
            print(L(f'· New badge: {c["name"]}', f'· 새 배지: {c["name"]}'), flush=True)
            await self.send(t='badge', **c, count=count)

    async def badge_gifts(self):
        """선물 배지는 일을 해서 받는 것이 아니라 폰이 붙을 때 한 번 띄운다. 본 뒤에는 다시 띄우지 않는다."""
        if self.gifts_told or self.badges.count()['quiet']:
            return
        new = self.badges.unseen_gifts()
        if new:
            self.gifts_told = True
            await self.badge_tell(new)

    async def badge_message(self, m):
        t = m.get('t')
        if t == 'badge-seen':
            self.badges.seen()
            await self.send(t='badge-count', **self.badges.count())
            return
        if t == 'badge-quiet':
            self.badges.hush(m.get('on') is True)
        elif t == 'badge-reset':
            if self.shield.limited(getattr(self, 'phone', '')):      # "대화만" 기기는 남의 기록을 지우지 못한다
                await self.send(t='badge-error', why=L('This device is set to chat only, so it can\'t reset badges.', '이 기기는 "대화만"으로 정해 둬서 배지를 처음으로 못 돌려.'))
                return
            self.badges.reset()
            self.shield.ledger.add('phone', {'what': L('Reset all badges', '배지 모두 처음으로')}, 'setting')
        await self.send(t='badges', items=self.badges.view(), cats=self.badges.cats(), count=self.badges.count())
