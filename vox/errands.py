"""AI에게 묻지 않고 바로 알아듣는 부탁: 모자 쓰기, 편지 쓰기와 읽기. 남이 쓴 편지는 AI에게 보여 주지 않는다. 그래서 편지가 PC에 무언가를 시킬 수 없다."""
import asyncio
import re

from .lang import L
from .mail import Trouble

HATS = {'santa': r'산타|santa', 'beanie': r'비니|털\s*모자|beanie', 'crown': r'왕관|crown', 'wizard': r'마법사|wizard|witch', 'chef': r'요리사|셰프|chef', 'cowboy': r'카우보이|cowboy', 'party': r'파티|고깔|party', 'cap': r'야구\s*모자|baseball|\bcap\b', 'grad': r'학사모|졸업|graduat', 'frog': r'개구리|frog'}
WEAR = re.compile(r'^(?!.*(?:사진|영상|노래|검색|찾아|사\s*줘|주문|\b(?:picture|photo|video|search|buy|order|find)\b)).{0,24}(?:(?:모자|왕관|비니|학사모)(?:를|을|으로|로)?\s*(?:좀\s*|한번\s*)?(?:써|쓰|바꿔|씌)|\b(?:wear|put on)\b.{0,24}\b(?:hat|crown|beanie|cap)\b).{0,14}$', re.I)
BARE = re.compile(r'^.{0,12}(?:(?:모자|왕관|비니|학사모)[를을]?\s*(?:좀\s*)?벗|\btake\s+(?:off\s+(?:your|the|that)\s+(?:hat|crown|beanie|cap)|(?:your|the|that)\s+(?:hat|crown|beanie|cap)\s+off)\b).{0,14}$', re.I)
SAYING = re.compile(r'^\s*(?P<who>.{1,24}?)(?:한테|에게|께)\s*(?P<text>.+?)(?:이?라고|다고|자고)\s*(?:편지|메일)[를을]?\s*(?:좀\s*)?(?:써|보내|적어)', re.S)
LETTER = re.compile(r'^\s*(?P<who>.{1,24}?)(?:한테|에게|께)\s*(?:편지|메일)[를을]?\s*(?:좀\s*|하나\s*|한\s*통\s*)?(?:써|쓰|보내|적)|^\s*(?:please\s+|can you\s+)?(?:send|write)\s+(?:a\s+letter\s+to\s+(?P<en>[^,:]{1,24}?)|(?P<en2>[^,:]{1,24}?)\s+a\s+letter)(?:\s*(?:saying|that says|and say|:|,)\s*(?P<entext>.+))?[.!?]?\s*$', re.I | re.S)
READ = re.compile(r'^.{0,14}(?:(?:편지|메일함?)[를을은이가]?\s*(?:좀\s*|다\s*)?(?:읽어|왔|온\s*거|확인|있어|있니)|\b(?:read|check|any)\b.{0,16}\b(?:letters?|mail(?:box)?)\b).{0,12}$', re.I)


class Errands:
    """Talk에 섞어 쓴다."""

    async def errand(self, text):
        """바로 알아들었으면 True."""
        if BARE.match(text):
            await self.set_({'key': 'hat', 'value': 'none'})
            await self.say(L('Hat\'s off!', '모자 벗었어!'), 'happy')
        elif WEAR.match(text) and (hat := next((k for k, v in HATS.items() if re.search(v, text, re.I)), None)):
            await self.set_({'key': 'hat', 'value': hat})
            await self.say(L('How do I look?', '짠! 어때, 어울려?'), 'happy')
        elif self.mail.d['token'] and (m := SAYING.match(text)):
            body = m['text'].strip(' ,"“”\'')
            end = text[m.end('text'):].lstrip()
            await self._letter(m['who'], body + ('자!' if end.startswith('자고') else '다.' if end.startswith('다고') else ''))
        elif self.mail.d['token'] and (m := LETTER.match(text)):
            await self._letter(m['who'] or m['en'] or m['en2'], (m['entext'] or '').strip(' "“”'))
        elif self.mail.d['token'] and READ.match(text):
            await self._read()
        else:
            return False
        return True

    async def _letter(self, who, text):
        mail = self.mail
        if not (friend := mail.find(who)):
            await self.send(t='mail-open', tab='friends')
            await self.say(L('I couldn\'t tell which friend you mean. Pick one here.', '어떤 친구인지 모르겠어. 여기서 골라 줘.'), 'confused')
        elif not text:
            await self.send(t='mail-open', to=friend['id'])
            await self.say(L(f'What should I write to {friend["name"]}?', f'{friend["name"]}한테 뭐라고 쓸까? 여기에 적어 줘.'), 'curious')
        elif await self.confirm(L(f'Send “{text}” to {friend["name"]}?', f'{friend["name"]}한테 “{text}” 이렇게 보낼까?')):
            try:
                await mail.send(friend['id'], text)
            except Trouble as e:
                await self.say(str(e), 'sad')
                return
            await self.say(L('Sent! It\'s on its way.', '보냈어! 지금 날아가는 중이야.'), 'success')
        else:
            await self.say(L('Okay, I won\'t send it.', '알았어, 안 보낼게.'), 'idle')

    async def _read(self):
        try:
            await self.mail.sync()
        except Trouble:
            pass
        fresh = [x for x in self.mail.view()['letters'] if not x['read']][::-1][:3]
        if not fresh:
            await self.say(L('No new letters right now.', '새로 온 편지는 없어.'), 'idle')
            return
        self.note('assistant', L('(I read your new letters aloud.)', '(새 편지를 읽어 줬어.)'))
        for x in fresh:
            await self.say(L(f'From {x["name"]}: ', f'{x["name"]}한테서 온 편지야. ') + (x['text'][:600] or L('just stickers!', '스티커만 있어!')), 'happy', aside=True)      # aside: 대화 기록에 남기지 않는다. 기록은 AI가 읽는다
            await self.mail.read(x['id'])

    # -------------------------------------------- 메일함 화면
    MAIL = {'mail', 'mail-in', 'mail-stop', 'mail-out', 'mail-erase', 'mail-name', 'mail-code', 'mail-ask', 'mail-friend', 'mail-send', 'mail-read', 'mail-drop'}

    async def mailbox(self, m=None):
        """화면에서 누른 것. 우체국이 느려도 다른 일을 막지 않게 따로 한다."""
        t, mail, text = (m or {}).get('t', 'mail'), self.mail, lambda k: m[k] if isinstance(m.get(k), str) else ''
        try:
            if t == 'mail':
                mail.poke.set()
                await self.mail_show()
            elif t == 'mail-in':
                await mail.sign_in()
            elif t == 'mail-stop':
                mail.cancel()
                await self.mail_show()
            elif t in ('mail-out', 'mail-erase'):
                await mail.sign_out(erase=t == 'mail-erase')
                await self.mail_show()
            elif t == 'mail-name':
                await mail.rename(text('name'))
            elif t == 'mail-code':
                await mail.new_code()
            elif t == 'mail-ask':
                await self.send(t='mail-done', what=await mail.ask(text('code')))
            elif t == 'mail-friend':
                await mail.friend(text('what'), text('id'))
            elif t == 'mail-send':
                await mail.send(text('id'), text('text'), m.get('stamps') if isinstance(m.get('stamps'), list) else [])
                await self.send(t='mail-done', what='sent')
            elif t == 'mail-read':
                await mail.read(text('id'))
            elif t == 'mail-drop':
                await mail.drop(text('id'))
        except Trouble as e:
            await self.send(t='mail-done', what='no', text=str(e))

    async def mail_show(self):
        await self.send(t='mail', **self.mail.view())

    async def mail_came(self, fresh):
        """새 편지. 한가하면 말로 알려 준다."""
        names = list(dict.fromkeys(x['name'] for x in fresh if x.get('name')))
        line = L(f'A letter from {names[-1]}!', f'{names[-1]}한테서 편지 왔어!') if names else L('A letter from the VOX team!', '개발자 팀이 편지를 보냈어!')
        await self.send(t='mail-new', text=line)
        self.ding('mail', line, keep=86400)
        if self.ws and not (self.job or self.speaking or self.asking or self.asleep or self.paper or self.voicing and not self.voicing.done()) and self.mode != 'code' and self.state == 'idle':
            self.hushed = False
            self.voicing = asyncio.create_task(self.say(line, 'surprised', aside=True))
