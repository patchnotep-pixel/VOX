"""기억 관리(7.0.0). 폰에서 기억과 지난 대화를 찾고, 고치고, 하나씩 지우고, 파일로 받는다. 모두 이 PC의 memory.db에만 있다."""
import re

from .lang import L


class Minded:
    MIND = {'mind', 'mind-add', 'mind-edit', 'mind-drop', 'mind-export'}
    MIND_SHOW = 40

    async def mind_list(self, kind, q='', before=None):
        mem = self.brain.memory
        if kind == 'talks':
            items, more = mem.find_turns(q, before, self.MIND_SHOW)
        else:
            kind, items, more = 'facts', mem.find_facts(q), False
        await self.send(t='mind', kind=kind, q=q, items=items, more=more, add=bool(before))

    async def mind_message(self, m):
        t, kind = m.get('t'), 'talks' if m.get('kind') == 'talks' else 'facts'
        q = re.sub(r'\s+', ' ', m.get('q') or '')[:80].strip() if isinstance(m.get('q'), str) else ''
        mem = self.brain.memory
        if t == 'mind':
            before = m.get('before') if type(m.get('before')) is int else None
            await self.mind_list(kind, q, before)
            return
        if self.shield.limited(getattr(self, 'phone', '')):       # "대화만" 기기는 기억을 바꾸거나 가져가지 못한다
            await self.send(t='mind-error', why=L('This device is set to chat only, so it can\'t change or save memories.', '이 기기는 "대화만"으로 정해 둬서 기억을 바꾸거나 받을 수 없어.'))
            return
        ident = m.get('id') if type(m.get('id')) is int else None
        text = m.get('text') if isinstance(m.get('text'), str) else ''
        if t == 'mind-add' and text.strip():
            mem.remember(re.sub(r'\s+', ' ', text))
            self.shield.ledger.add('phone', {'what': L('Added a memory', '기억 하나 넣음')}, 'setting')
        elif t == 'mind-edit' and ident is not None:
            if mem.edit_fact(ident, text):
                self.shield.ledger.add('phone', {'what': L('Changed a memory', '기억 하나 고침')}, 'setting')
        elif t == 'mind-drop' and ident is not None:
            if (mem.drop_turn if kind == 'talks' else mem.drop_fact)(ident):
                self.shield.ledger.add('phone', {'what': L('Deleted a conversation', '대화 하나 지움') if kind == 'talks' else L('Deleted a memory', '기억 하나 지움')}, 'setting')
        elif t == 'mind-export':
            await self.send(t='mind-file', data=mem.export())
            self.shield.ledger.add('phone', {'what': L('Saved the memories to the phone', '기억을 폰에 파일로 받음')}, 'setting')
            return
        await self.mind_list(kind, q)
