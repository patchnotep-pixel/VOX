"""스킬 마켓(7.0.0). 다른 사람이 올린 스킬을 찾고, 받고, 별점을 주고, 신고하고, 내 스킬을 올린다.
마켓은 우체국(heyvox.pages.dev)에 있고 로그인은 메일함과 같다. 받은 스킬은 파일로 넣을 때와 똑같이 이 PC에서 다시 검사한다."""
import json

from . import lang
from .lang import L
from .mail import Trouble, clean
from .skills import Bad, check, scan

SORTS = ('top', 'new', 'gets')
WHYS = ('harm', 'broken', 'spam', 'rude', 'other')


def why_text(why):
    """마켓이 거절한 까닭. 화면에는 이 말이 그대로 나온다."""
    return {
        'sign-in': L('Sign in in Mail first. The market uses the same account.', '메일함에서 먼저 로그인해 줘. 마켓도 같은 계정을 써.'),
        'name-first': L('Choose your name in Mail first. It shows next to what you share and review.', '메일함에서 이름부터 정해 줘. 올린 스킬과 리뷰 옆에 그 이름이 보여.'),
        'slow-down': L('That\'s a lot for one day. Try again tomorrow.', '오늘은 너무 많이 했어. 내일 다시 해 줘.'),
        'taken': L('Someone else already shared a skill with that id. Change the id in the file and add it again.', '다른 사람이 이미 그 id로 스킬을 올렸어. 파일에서 id를 바꿔서 다시 넣어 줘.'),
        'unsafe': L('The market doesn\'t take skills that reach the internet, hide what they do, or mention downloads or delete commands.', '마켓은 인터넷에 연결하거나, 하는 일을 숨기거나, 내려받기·지우기 명령이 있는 스킬은 안 받아.'),
        'official': L('That id belongs to an official skill.', '그 id는 공식 스킬 거야.'), 'kind': L('Python skills can\'t go on the market.', '파이썬 스킬은 마켓에 못 올려.'),
        'yours': L('That\'s your own skill.', '그건 네 스킬이야.'), 'gone': L('That skill isn\'t on the market any more.', '그 스킬은 이제 마켓에 없어.'),
        'too-big': L('That skill is too big for the market.', '마켓에 올리기엔 스킬이 너무 커.'), 'too-many': L('You can share up to 50 skills.', '스킬은 50개까지 올릴 수 있어.'),
    }.get(why) or L('The market isn\'t answering. Try again in a little while.', '마켓이 대답을 안 해. 조금 있다가 다시 해 봐.')


def _two(v, n):
    v = v if isinstance(v, dict) else {}
    return clean(v.get(lang.code) or v.get('en') or v.get('ko'), n)


def _num(v, most=10 ** 9):
    return v if type(v) in (int, float) and 0 <= v <= most else 0


class Marketed:
    MARKET = {'market', 'market-get', 'market-take', 'market-share', 'market-unshare', 'market-rate', 'market-unrate', 'market-report'}

    def _card(self, x):
        """우체국에서 온 카드. 남이 쓴 글이라 하나하나 다듬는다."""
        sid = str(x.get('id', ''))[:40]
        return {'id': sid, 'name': _two(x.get('name'), 40), 'about': _two(x.get('about'), 240), 'kind': 'js' if x.get('kind') == 'js' else 'steps', 'version': clean(x.get('version'), 16),
                'by': clean(x.get('by'), 20), 'gets': int(_num(x.get('gets'))), 'stars': round(float(_num(x.get('stars'), 5)), 1), 'votes': int(_num(x.get('votes'))),
                'at': int(_num(x.get('at'), 10 ** 14) // 1000), 'have': sid in self.book.state}

    async def market_message(self, m):
        t, sid, mail = m.get('t'), str(m.get('id', ''))[:40], self.mail
        try:
            if t in ('market-share', 'market-unshare', 'market-report') and self.shield.limited(getattr(self, 'phone', '')):
                raise Bad(L('This phone is set to chat only.', '이 폰은 대화만 하도록 정해져 있어.'))       # "대화만" 기기는 이 PC 이름으로 올리거나 신고하지 못한다
            if t == 'market':
                q, sort, page = clean(m.get('q'), 40), m.get('sort') if m.get('sort') in SORTS else 'top', m.get('page') if type(m.get('page')) is int and 0 <= m['page'] <= 50 else 0
                got = await mail._post('market/list', q=q, sort=sort, page=page)
                items = [self._card(x) for x in (got.get('items') or [])[:20] if isinstance(x, dict)]
                await self.send(t='market', items=items, more=bool(got.get('more')), signed=bool(mail.d['token']), q=q, sort=sort, page=page,
                                mine=[str(x)[:40] for x in got.get('mine') or []][:60], hidden=[str(x)[:40] for x in got.get('hidden') or []][:60])
            elif t == 'market-get':
                await self.market_show(sid)
            elif t == 'market-take':                      # 받은 스킬은 파일로 받았을 때와 같은 확인 화면을 거친다
                got = await mail._post('market/get', id=sid, take=True)
                text = str(got.get('body') or '')[:200000]
                try:                                      # 만든 사람을 적지 않은 스킬이면 마켓에 보이는 이름을 적어 둔다
                    data = json.loads(text)
                    if isinstance(data, dict) and not str(data.get('author') or '').strip() and clean(got.get('by'), 40):
                        text = json.dumps(data | {'author': clean(got.get('by'), 40)}, ensure_ascii=False, indent=1)
                except ValueError:
                    pass
                s = check(text)
                if s['id'] in self.book.official:
                    raise Bad(L('An official skill already uses that id.', '공식 스킬이 이미 그 id를 쓰고 있어.'))
                await self.send(t='skill-check', ok=True, skill=self.book.view(s | {'official': False}), replace=s['id'] in self.book.mine, steps=self.spell_steps(s), scan=scan(s), text=text, market=s['id'])
            elif t == 'market-share':
                s = self.book.mine.get(sid)
                if not s:
                    raise Bad(L('Only skills you added yourself can go on the market.', '직접 넣은 스킬만 마켓에 올릴 수 있어.'))
                if s['kind'] == 'python':
                    raise Bad(why_text('kind'))
                await mail._post('market/share', skill=self.book.export(sid)[1])
                self.shield.ledger.add('phone', {'what': L(f'Shared the skill {s["name"]["en"]} on the market', f'{s["name"]["ko"]} 스킬을 마켓에 올림')}, 'setting')
                await self.send(t='market-done', what='shared', id=sid, text=L(f'{s["name"]["en"]} is on the market now.', f'{s["name"]["ko"]} 스킬을 마켓에 올렸어.'))
            elif t == 'market-unshare':
                await mail._post('market/unshare', id=sid)
                self.shield.ledger.add('phone', {'what': L(f'Took the skill {sid} off the market', f'{sid} 스킬을 마켓에서 내림')}, 'setting')
                await self.send(t='market-done', what='unshared', id=sid, text=L('Taken off the market.', '마켓에서 내렸어.'))
            elif t == 'market-rate':
                stars = m.get('stars') if type(m.get('stars')) is int and 1 <= m['stars'] <= 5 else 0
                if not stars:
                    raise Bad(L('Pick 1 to 5 stars.', '별을 1개에서 5개까지 골라 줘.'))
                await mail._post('market/rate', id=sid, stars=stars, text=clean(m.get('text'), 300))
                await self.market_show(sid)
            elif t == 'market-unrate':
                await mail._post('market/unrate', id=sid)
                await self.market_show(sid)
            elif t == 'market-report':
                if m.get('why') not in WHYS:
                    raise Bad(L('Pick a reason.', '까닭을 골라 줘.'))
                await mail._post('market/report', id=sid, why=m['why'])
                await self.send(t='market-done', what='reported', id=sid, text=L('Thanks. When three people report a skill, it is hidden from the market.', '고마워. 세 사람이 신고하면 그 스킬은 마켓에서 숨겨져.'))
                await self.market_show(sid)
        except Trouble as e:
            if e.why == 'sign-in':
                await self.mail_show()
            await self.send(t='market-done', what='no', id=sid, text=why_text(e.why))
        except Bad as e:
            await self.send(t='market-done', what='no', id=sid, text=str(e))

    async def market_show(self, sid):
        got = await self.mail._post('market/get', id=sid)
        try:                                              # 이 PC의 규칙으로 다시 읽는다. 무엇을 쓰는지도 여기서 나온다
            s, broken = check(str(got.get('body') or '')[:200000]), ''
        except Bad as e:
            s, broken = {'say': {'en': [], 'ko': []}, 'needs': [], 'kind': 'steps'}, str(e)
        said = (s['say'][lang.code] or s['say']['en' if lang.code == 'ko' else 'ko'])[:4]
        reviews = [{'name': clean(r.get('name'), 20), 'stars': int(_num(r.get('stars'), 5)), 'text': clean(r.get('text'), 300), 'at': int(_num(r.get('at'), 10 ** 14) // 1000), 'mine': r.get('mine') is True}
                   for r in (got.get('reviews') or [])[:30] if isinstance(r, dict)]
        await self.send(t='market-skill', item=self._card(got) | {'say': said, 'needs': s['needs'], 'steps': self.spell_steps(s) if 'steps' in s else [], 'broken': broken, 'scan': scan(s) if not broken else [],
                                                              'mine': got.get('mine') is True, 'hidden': got.get('hidden') is True, 'flagged': got.get('flagged') is True,
                                                              'signed': bool(self.mail.d['token'])}, reviews=reviews)
