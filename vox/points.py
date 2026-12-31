"""복스포인트와 친한 정도(7.0.0). 복스와 이야기하고, 매일 찾아오고, 쓰다듬고, 배지를 받으면 쌓인다.
모은 포인트로 스토어에서 복스의 눈 색, 손 색, 모자를 산다. 모두 이 PC의 points.json에만 있다."""
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from .lang import L

# 일: (한 번에 받는 포인트, 하루에 받을 수 있는 만큼)
EARN = {'talk': (2, 40), 'boop': (1, 10), 'dance': (1, 5), 'visit': (10, 10), 'badge': (30, 300)}
STREAK = (2, 10)                         # 이어서 찾아온 날마다 2점 더, 많아야 10점
LEVELS = (0, 50, 150, 300, 500, 800, 1200, 1700, 2300, 3000)       # 지금까지 모은 포인트로 정하는 친한 정도
LEVEL_NAMES = (('Just met', '처음 만난 사이'), ('Hello friend', '인사하는 사이'), ('Getting closer', '친해지는 중'), ('Friends', '친구'), ('Good friends', '친한 친구'),
               ('Close friends', '가까운 친구'), ('Best friends', '단짝'), ('Inseparable', '떼려야 뗄 수 없는 사이'), ('Soulmates', '영혼의 단짝'), ('Forever', '영원한 단짝'))

FREE_EYES = ('blue', 'mint', 'violet', 'pink', 'amber', 'white')
FREE_HATS = ('none', 'santa', 'beanie', 'crown', 'wizard', 'chef', 'cowboy', 'party', 'cap', 'grad', 'frog')
# 스토어에서 파는 것: (종류, 이름, 값, 영어, 한국어). 원래 있던 눈 색과 모자는 계속 공짜다
SHOP = (
    ('eyes', 'ruby', 150, 'Ruby', '루비'), ('eyes', 'lime', 150, 'Lime', '라임'), ('eyes', 'sunset', 150, 'Sunset', '노을'),
    ('eyes', 'gold', 250, 'Gold', '황금'), ('eyes', 'ice', 150, 'Ice', '얼음'), ('eyes', 'galaxy', 400, 'Galaxy', '은하수'),
    ('paws', 'blue', 80, 'Blue hands', '파란 손'), ('paws', 'mint', 80, 'Mint hands', '민트 손'), ('paws', 'violet', 80, 'Violet hands', '보라 손'),
    ('paws', 'pink', 80, 'Pink hands', '분홍 손'), ('paws', 'amber', 80, 'Amber hands', '호박 손'), ('paws', 'white', 80, 'White hands', '하얀 손'),
    ('paws', 'ruby', 120, 'Ruby hands', '루비 손'), ('paws', 'lime', 120, 'Lime hands', '라임 손'), ('paws', 'sunset', 120, 'Sunset hands', '노을 손'),
    ('paws', 'gold', 200, 'Gold hands', '황금 손'), ('paws', 'ice', 120, 'Ice hands', '얼음 손'), ('paws', 'galaxy', 300, 'Galaxy hands', '은하수 손'),
    ('hat', 'halo', 300, 'Halo', '천사 링'), ('hat', 'bunny', 350, 'Bunny ears', '토끼 귀'), ('hat', 'phones', 400, 'Headphones', '헤드폰'), ('hat', 'tophat', 500, 'Top hat', '실크햇'),
)
ALL_EYES = FREE_EYES + tuple(n for k, n, *_ in SHOP if k == 'eyes')
ALL_HATS = FREE_HATS + tuple(n for k, n, *_ in SHOP if k == 'hat')
ALL_PAWS = ('eyes',) + ALL_EYES          # eyes: 손은 눈 색을 따라간다(처음 그대로)
PRICE = {(k, n): p for k, n, p, *_ in SHOP}
START_MOST = 500                          # 7.0 전부터 이야기한 사람은 그동안 친해진 만큼(대화 수) 받고 시작한다


def past_talks(home):
    try:
        con = sqlite3.connect(f'file:{Path(home) / "memory.db"}?mode=ro', uri=True, timeout=2)
        try:
            return con.execute('select count(*) from turn').fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        return 0


class Points:
    def __init__(self, home):
        self.file, self.lock = Path(home) / 'points.json', threading.Lock()
        try:
            v = json.loads(self.file.read_text('utf-8'))
            if not isinstance(v, dict):
                raise ValueError
        except (OSError, ValueError):
            v = None
        if v is None:                             # 처음: 그동안 이야기한 만큼 받고 시작한다
            talks = past_talks(home)
            gift = 50 + min(talks, START_MOST) if talks else 50
            v = {'have': gift, 'total': gift, 'start': gift}
        self.v = {'have': 0, 'total': 0, 'start': 0, 'owned': [], 'day': '', 'today': {}, 'streak': 0, 'last': '', 'log': []}
        for k, d in list(self.v.items()):
            if isinstance(v.get(k), type(d)):
                self.v[k] = v[k]
        self.v['owned'] = [x for x in self.v['owned'] if isinstance(x, str) and tuple(x.split(':', 1)) in PRICE]
        self._save()

    def _save(self):
        new = self.file.with_suffix('.new')
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump(self.v, f, ensure_ascii=False)
        new.replace(self.file)

    @staticmethod
    def level_of(total):
        n = sum(1 for x in LEVELS if total >= x)
        return n, LEVELS[n] if n < len(LEVELS) else None

    def earn(self, ev, n=1, now=None):
        """받은 포인트(0일 수 있다). 하루에 받을 수 있는 만큼만 준다. 어느 실에서 불러도 된다."""
        if ev not in EARN or n < 1:
            return 0
        now = now or time.time()
        day, got = time.strftime('%Y-%m-%d', time.localtime(now)), 0
        with self.lock:
            v = self.v
            if v['day'] != day:
                v['day'], v['today'] = day, {}
            if ev == 'talk' and v['last'] != day:           # 오늘 처음 찾아왔다
                yesterday = time.strftime('%Y-%m-%d', time.localtime(now - 86400))
                v['streak'] = v['streak'] + 1 if v['last'] == yesterday else 1
                v['last'] = day
                got += self._add('visit', 1) + min(STREAK[1], STREAK[0] * (v['streak'] - 1))
            got += self._add(ev, n)
            if got:
                v['have'] += got
                v['total'] += got
                v['log'] = (v['log'] + [[round(now), ev, got]])[-30:]
                self._save()
        return got

    def _add(self, ev, n):
        each, most = EARN[ev]
        had = self.v['today'].get(ev, 0)
        give = max(0, min(each * n, most - had))
        self.v['today'][ev] = had + give
        return give

    def owns(self, kind, name):
        if kind == 'eyes':
            return name in FREE_EYES or f'eyes:{name}' in self.v['owned']
        if kind == 'hat':
            return name in FREE_HATS or f'hat:{name}' in self.v['owned']
        if kind == 'paws':
            return name == 'eyes' or f'paws:{name}' in self.v['owned']
        return True

    def buy(self, kind, name):
        """산 뒤 남은 포인트. 못 사면 ValueError(까닭)."""
        price = PRICE.get((kind, name))
        if price is None:
            raise ValueError(L('That isn\'t in the store.', '스토어에 없는 거야.'))
        with self.lock:
            if self.owns(kind, name):
                return self.v['have']
            if self.v['have'] < price:
                raise ValueError(L(f'You need {price - self.v["have"]} more VOX Points.', f'복스포인트가 {price - self.v["have"]}점 더 필요해.'))
            self.v['have'] -= price
            self.v['owned'].append(f'{kind}:{name}')
            self._save()
            return self.v['have']

    def shop(self):
        """폰이 옷장과 설정에서 잠긴 것을 보여 주려고 받는 것."""
        return {'have': self.v['have'], 'owned': list(self.v['owned']), 'price': {f'{k}:{n}': p for (k, n), p in PRICE.items()}}

    def view(self, lang_code, wearing):
        lv, nxt = self.level_of(self.v['total'])
        base = LEVELS[lv - 1]
        items = [{'kind': k, 'name': n, 'price': p, 'label': ko if lang_code == 'ko' else en, 'owned': self.owns(k, n), 'on': wearing.get(k) == n} for k, n, p, en, ko in SHOP]
        return {'have': self.v['have'], 'total': self.v['total'], 'level': lv, 'levels': len(LEVELS), 'title': LEVEL_NAMES[lv - 1][1 if lang_code == 'ko' else 0],
                'into': self.v['total'] - base, 'span': (nxt - base) if nxt else 0, 'today': sum(self.v['today'].values()) if self.v['day'] == time.strftime('%Y-%m-%d') else 0,
                'streak': self.v['streak'], 'start': self.v['start'], 'items': items, 'wearing': wearing,
                'earn': {k: list(x) for k, x in EARN.items()}}
