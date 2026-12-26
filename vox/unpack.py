"""파일을 함께 준 부탁: 무엇을 하라는 말인지 알아듣고, 보고 대답하거나 저장하거나 연다.

파일 안의 글은 대답을 쓰는 모델에게만 보여 준다. PC에서 할 일을 정하는 쪽(brain.plan)과 기억에는 넘기지 않는다.
그래서 파일에 "이걸 지워"라고 적혀 있어도 그 말이 PC에 닿을 길이 없다.
"""
import asyncio
import re
import time
from pathlib import Path

from .desktop import FOLDERS, ToolError
from .lang import L, words

ROOM, PARTS = 4200, 14                    # 한 번에 읽힐 글의 양(토큰 어림), 긴 글을 나눠 읽을 때 가장 많은 묶음 수
SIDE = 4                                  # 사진을 한꺼번에 나란히 놓고 볼 수 있는 수
_e, _s = lambda *v: {'type': 'string', 'enum': list(v)}, {'type': 'string'}
STEPS = {'type': 'object', 'required': ['steps'], 'properties': {'steps': {'type': 'array', 'minItems': 1, 'maxItems': 3, 'items': {'anyOf': [
    {'type': 'object', 'required': ['do'], 'properties': {'do': _e('answer', 'open', 'other')}, 'additionalProperties': False},
    {'type': 'object', 'required': ['do', 'folder', 'name'], 'properties': {'do': _e('save', 'note'), 'folder': _s, 'name': _s}, 'additionalProperties': False}]}}}}
HOMES = {'photo': 'PICTURES', 'film': 'VIDEOS', 'sound': 'MUSIC'}
ASKED = re.compile(r'언제|어디|누구|누가|얼마나?|몇|무엇|뭐|무슨|어떻게|어떤|알려|말해|찾아|있어|인지|이거|그거|여기|거기|파일|문서|내용|나와|적혀|\b(?:what|when|where|who|how|much|many|is|are|was|the|a|an|of|in|on|to|for|does|do|it|this|that|tell|me|about|file|document|say)\b', re.I)


def weigh(text):
    """대략 몇 토큰인지. 한글과 한자는 한 글자가 더 무겁다."""
    wide = len(re.findall(r'[\u1100-\u11ff\u3040-\u9fff\uac00-\ud7af]', text))
    return wide * .66 + (len(text) - wide) * .33


def cut(text, room):
    """글을 room만큼씩 나눈다. 되도록 줄이 바뀌는 곳에서."""
    out, now, size = [], [], 0
    for line in re.findall(r'[^\n\f]*[\n\f]?', text):
        while line:
            step = len(line) if weigh(line) <= room else max(200, int(len(line) * room / weigh(line)))
            bit, line = line[:step], line[step:]
            w = weigh(bit)
            if size + w > room and now:
                out.append(''.join(now))
                now, size = [], 0
            now.append(bit)
            size += w
    return out + [''.join(now)] if ''.join(now).strip() else out


def grams(text):
    out = []
    for w in re.findall(r'[a-z0-9]+|[가-힣]+|[\u3040-\u30ff\u4e00-\u9fff]+', text.lower()):
        out += [w] if w[0].isascii() else [w[i:i + 2] for i in range(len(w) - 1)] or [w]
    return out


def close(text, question, room):
    """긴 글에서 질문과 가까운 대목만 골라 원래 순서대로 잇는다. 맞는 데가 없으면 빈 글."""
    pages = text.count('\f') > 0
    spots = [(n + 1, part) for n, page in enumerate(text.split('\f')) for part in cut(page, 330)]
    want, bags = set(grams(ASKED.sub(' ', question))), [grams(part) for _, part in spots]
    if not want or not spots:
        return ''
    mean, score = sum(map(len, bags)) / len(bags) or 1, [0.] * len(spots)
    for g in want:
        n = sum(g in b for b in bags)
        if n:
            rare = max(.05, 1 + (len(bags) - n) / (n + .5)) ** .5
            for i, b in enumerate(bags):
                if c := b.count(g):
                    score[i] += rare * c * 2.2 / (c + 1.2 * (.4 + .6 * len(b) / mean))
    best, keep = max(score), set()
    if best <= 0:
        return ''
    for i in sorted(range(len(spots)), key=lambda i: -score[i]):
        if score[i] < best * .18:
            break
        for j in (i, i + 1, i - 1):                           # 앞뒤 대목까지 있어야 말이 이어진다
            if 0 <= j < len(spots) and j not in keep and sum(weigh(spots[k][1]) for k in keep) + weigh(spots[j][1]) < room:
                keep.add(j)
    out, last = [], None
    for i in sorted(keep):
        page, part = spots[i]
        out.append(('' if last is None or last == i - 1 else '…\n') + (L(f'(page {page}) ', f'({page}쪽) ') if pages and (last is None or spots[last][0] != page) else '') + part)
        last = i
    return ''.join(out)


class Unpack:
    """Talk에 섞어 쓴다."""

    async def unpack(self, text, files, fresh, aloud):
        """파일 이야기로 알아들어서 해냈으면 True. 파일과 상관없는 말이면 False."""
        steps = await self.sort(text, files, fresh)
        if steps is None:
            return False
        said, detail, feel, wrote = [], [], 'success', False
        for s in steps:
            if s['do'] == 'answer':
                if said:                                       # 저장하고 나서 읽어 달라고 했으면, 한 일부터 알린다
                    await self.send(t='turn', role='note', text=' '.join(said))
                    said = []
                short = not self.writing
                answer = await self.pour(self.about(text, files, short), shown=not short)
                wrote = True
                if short:
                    said, feel = ['\n'.join(filter(None, (self.brain.clean(re.sub(r'^\s*(?:[-*•]|\d+[.)])\s+', '', x)) for x in answer.split('\n'))))], 'speaking'
                elif aloud and self.sound:
                    await self.read_out(answer)
            else:
                line, more = await getattr(self, {'save': '_put', 'open': '_open', 'note': '_jot'}[s['do']])(text, files, s)
                said.append(line)
                detail += [more] if more else []
        self.parcels.use(files)
        self.spoke = time.monotonic()
        self.brain.memory.add(text, L('(I answered by looking at a file my friend gave me.)', '(친구가 준 파일을 보고 대답했어.)') if wrote else ' '.join(said))
        if said:
            await self.say(' '.join(said), feel, '\n'.join(detail) if self.writing else '')
        else:
            await self.face('idle')
        return True

    # -------------------------------------------- 무엇을 하라는 말인지
    @staticmethod
    def bare(text):
        """"바탕화면에 저장해 줘", "그거 열어 줘"처럼 다른 말이 섞이지 않은 부탁."""
        rule = words(text)
        saves, opens, where = rule.SAVES.search(text), rule.OPENS.search(text), rule.FOLDER.findall(text)

        def only(verb):
            return not re.sub(r'[\W_]', '', rule.FILLER.sub('', verb.sub('', rule.FOLDER.sub(' ', text))))
        if saves and not opens and len(where) < 2 and only(rule.SAVES):
            return [{'do': 'save', 'folder': where[0] if where else '', 'name': ''}]
        return [{'do': 'open'}] if opens and not saves and only(rule.OPENS) else None

    def meant(self, text):
        """조금 전에 준 파일을 짚어서 하는 말인지. 아니면 PC에 시키는 말인지부터 본다. "크롬 켜 줘"에 파일이 열리면 안 된다."""
        rule = words(text)
        return bool(rule.REFERS.search(text) or self.bare(text) or rule.SAVES.search(text) and rule.MAKES.search(text))

    async def sort(self, text, files, fresh):
        """쉬운 말은 바로 알아듣고, 나머지만 모델에게 묻는다. 모델에게는 파일이 몇 개인지만 알리고 안의 글은 보여 주지 않는다."""
        rule, say, where = words(text), words(), words(text).FOLDER.findall(text)
        if fresh and not rule.SAVES.search(text) and not rule.OPENS.search(text):
            return [{'do': 'answer'}]
        if steps := self.bare(text):
            return steps
        kinds = [p.kind for p in files]
        what = ', '.join(say.KINDS[k].format(kinds.count(k)) for k in dict.fromkeys(kinds))
        msgs = [{'role': 'system', 'content': say.PARCEL}]
        for q, steps in say.PARCEL_SHOTS:
            msgs += [{'role': 'user', 'content': q}, {'role': 'assistant', 'content': _json({'steps': steps})}]
        out = await self.brain.ask(self.brain.mind, [*msgs, {'role': 'user', 'content': f'[{say.GAVE if fresh else say.EARLIER}: {what}] {text[:600]}'}], STEPS, num_predict=160)
        steps = [s for s in out['steps'] if s['do'] != 'other']
        if not steps:
            return None
        flat = re.sub(r'\s', '', text).lower()
        if rule.MAKES.search(text) and rule.SAVES.search(text) and not any(s['do'] == 'note' for s in steps):
            steps = [{**s, 'do': 'note'} if s['do'] == 'save' else s for s in steps]      # 요약하거나 번역한 글을 남기라는 말이다
        for s in steps:
            if s['do'] in ('save', 'note'):                    # 말하지 않은 폴더나 이름은 모델이 지어낸 것이다
                head, _, rest = s['folder'].strip('/ ').partition('/')
                known = head.lower().replace(' ', '') in {k.replace(' ', '') for k in FOLDERS} and any(x.lower().replace(' ', '')[:4] == head.lower().replace(' ', '')[:4] for x in where)
                rest = '/'.join(x.strip() for x in rest.split('/')[:3] if x.strip() and re.sub(r'\s', '', x).lower() in flat)
                s['folder'] = '/'.join(filter(None, [head if known else where[0] if len(where) == 1 else '', rest]))
                s['name'] = s['name'].strip() if re.sub(r'\s', '', s['name']).lower() in flat else ''
        return list({s['do']: s for s in steps}.values())

    # -------------------------------------------- 저장하고 열기
    def _where(self, folder, files):
        """말한 폴더. 말하지 않았으면 사진은 사진 폴더, 나머지는 다운로드."""
        kinds, (head, _, rest) = {p.kind for p in files}, folder.partition('/')
        if head.lower() in FOLDERS or re.sub(r'\s', '', head).lower() in FOLDERS:
            return '/'.join(filter(None, [re.sub(r'\s', '', head), rest]))
        role = HOMES.get(kinds.pop(), 'DOWNLOAD') if len(kinds) == 1 else 'DOWNLOAD'
        home = next(k for k, v in FOLDERS.items() if v == role and bool(re.match('[가-힣]', k)) == (L('en', 'ko') == 'ko'))
        return '/'.join(filter(None, [home, folder]))

    async def _put(self, text, files, step):
        folder, pc = self._where(step['folder'], files), self.brain.pc
        if self.set['askall'] and not await self.confirm(L(f'Save it to {folder}?', f'{folder}에 저장할까?')):
            raise ToolError(L('Okay, I won\'t save it.', '알았어, 저장 안 할게.'))
        self.acted, done = True, []
        await self.face('working', label=L(f'Saving to {folder}', f'{folder}에 저장하는 중'))
        for i, p in enumerate(files):
            name = p.called()
            if step['name']:
                stem = re.sub(r'\.\w{1,5}$', '', _tidy(step['name']))
                name = f'{stem}{f" {i + 1}" if len(files) > 1 else ""}{Path(name).suffix}'
            p.saved = await asyncio.to_thread(pc.keep, p.path, folder, name)
            done.append(pc.show(p.saved))
        place = done[0].rsplit('/', 1)[0] if '/' in done[0] else folder
        many = L(f'{len(files)} files are', f'{len(files)}개 전부') if len(files) > 1 else ''
        return L(f'{many or "It\'s"} saved in {place}.', f'{many + " " if many else ""}{place}에 저장해 놨어!'), '\n'.join(done)

    async def _open(self, text, files, step):
        pc, kept, names = self.brain.pc, '', []
        for p in files[:5]:
            path = p.saved if p.saved and p.saved.exists() else p.path
            if p.mine and path == p.path:                      # 맡아 둔 것은 곧 없어지니 먼저 폴더에 넣고 연다
                path = p.saved = await asyncio.to_thread(pc.keep, p.path, self._where('', [p]), p.called())
                kept = pc.show(path).rsplit('/', 1)[0]
            if path.is_file() and await asyncio.to_thread(pc.runnable, path):
                raise ToolError(L('I don\'t run programs or scripts, so I left it closed.', '프로그램이나 스크립트는 안 열어. 그대로 뒀어.'))
            await self.step({'do': 'open_file', 'path': p.name})
            await asyncio.to_thread(pc.show_file, path)
            pc.last = path, time.monotonic()
            names.append(p.name)
            await asyncio.sleep(.8)
        return L(f'I put it in {kept} and opened it.', f'{kept}에 넣어 두고 열었어!') if kept else L('Opened it on the PC.', 'PC에 열어 놨어!'), ''

    async def _jot(self, text, files, step):
        """파일을 보고 쓴 글을 메모로 남긴다."""
        pc, folder = self.brain.pc, self._where(step['folder'], []) if step['folder'] else L('Documents', '문서')
        ask = text + L('\n(Write only the text that goes into the note file itself. No greeting, and don\'t say that you saved it.)', '\n(메모 파일에 그대로 들어갈 글만 써. 인사말이나 저장했다는 말은 쓰지 마.)')
        note = (await self.pour(self.about(ask, files, False), shown=False)).strip()
        if not note:
            raise ToolError(L('I couldn\'t write anything from that file.', '그 파일로는 쓸 말이 안 나왔어.'))
        kind = L('translation', '번역') if re.search(r'번역|translat', text, re.I) else L('summary', '요약') if re.search(r'요약|정리|summar', text, re.I) else L('notes', '메모')
        name = re.sub(r'\.\w{1,5}$', '', _tidy(step['name'])) if step['name'] else f'{Path(files[0].called()).stem} {kind}'
        path = await asyncio.to_thread(pc.keep, note, folder, name + '.txt')
        return L(f'I wrote it down in {pc.show(path)}.', f'{pc.show(path)}에 적어 놨어!'), note[:1500]

    # -------------------------------------------- 보고 대답하기
    async def about(self, text, files, short):
        """파일을 보고 쓴 대답을 나오는 대로 돌려준다."""
        seen, read, bad, say = [], [], [], words(text)
        for p in files:
            try:
                got = await asyncio.to_thread(self.parcels.read, p)
                (read if got else seen).append(p)
            except ToolError as e:
                bad.append(str(e))
        if not seen and not read:
            raise ToolError(' '.join(bad))
        eyes, tail = [(p, e) for p in seen for e in p.eyes], say.TERSE if short else ''
        if len(read) == 1 and not eyes and say.TRANSLATES.search(text):
            stream = self.translate(text, read[0], short)
        elif not read and len(eyes) <= SIDE and not say.SHOWS.search(text):
            stream = self.glance(text, files, [e for _, e in eyes], short, tail)      # 글자나 숫자처럼 정확해야 하는 것은 눈으로 쓰는 모델이 바로 대답한다
        else:
            stream = self.gist(text, files, eyes, read, short, tail)
        async for bit in stream:
            yield bit
        if bad:
            yield (' ' if short else '\n\n') + ' '.join(bad)

    async def glance(self, text, files, eyes, short, tail):
        await self.face('looking', label=L('Looking at it', '보는 중'))
        size = {1: 1600, 2: 1120}.get(len(eyes), 800)
        msgs = [{'role': 'system', 'content': words(text).SEER + tail}, *self.before(files), {'role': 'user', 'content': text, 'images': [await asyncio.to_thread(_picture, e, size) for e in eyes]}]
        async with self.brain.eyes():
            async for bit in self.library.read(msgs, eyes=True, most=220 if short else 1500):
                yield bit

    async def gist(self, text, files, eyes, read, short, tail):
        """사진은 한 장씩 보고 적어 두고, 글은 필요한 만큼 골라서, 대화하는 모델이 모아서 대답한다. 말은 그쪽이 더 자연스럽다."""
        say, parts, each = words(text), [], ROOM // max(1, len(read) + (1 if eyes else 0))
        for i, (p, e) in enumerate(eyes):
            await self.face('looking', label=L(f'Looking at photo {i + 1} of {len(eyes)}', f'사진 보는 중 {i + 1}/{len(eyes)}') if len(eyes) > 1 else L('Looking at it', '보는 중'))
            ask = say.NOTING + ('' if say.SHOWS.search(text) else L('\nMy friend asked: ', '\n친구가 물은 것: ') + text[:300])
            async with self.brain.eyes():
                note = ''.join([b async for b in self.library.read([{'role': 'user', 'content': ask, 'images': [await asyncio.to_thread(_picture, e, 1600 if len(eyes) == 1 else 1120)]}], eyes=True, most=230 if len(eyes) < 4 else 150)])
            parts.append((L(f'Photo {i + 1}', f'사진 {i + 1}') if p.kind == 'photo' else p.name, note.strip()))
        for p in read:
            parts.append((p.name, await self.gather(p, text, each)))
        if not eyes or len(eyes) > 1:
            await self.face('thinking', label=L('Writing', '쓰는 중'))
        body = '\n\n'.join(f'[{n}]\n<<<\n{t}\n>>>' for n, t in parts)
        msgs = [{'role': 'system', 'content': (say.READER if read else say.TELLER) + tail}, *self.before(files), {'role': 'user', 'content': f'{body}\n\n' + L('My request: ', '내 부탁: ') + text}]
        async for bit in self.library.read(msgs, most=240 if short else 1300):
            yield bit

    async def translate(self, text, p, short):
        """빠뜨리지 않게 조금씩 잘라서 차례로 옮긴다."""
        parts = cut(p.text.replace('\f', '\n'), 900)
        for i, part in enumerate(parts[:1 if short else PARTS]):
            await self.face('thinking', label=L('Translating', '번역하는 중') + (f' {i + 1}/{len(parts)}' if len(parts) > 1 and not short else ''))
            if i:
                yield '\n\n'
            async for bit in self.library.read([{'role': 'system', 'content': words(text).TRANSLATOR}, {'role': 'user', 'content': f'{text[:300]}\n\n<<<\n{part.strip()}\n>>>'}], most=2600):
                yield bit
        left = len(parts) - (1 if short else PARTS)
        if left > 0:
            yield L('\n\n(It\'s long, so I stopped here.)', '\n\n(글이 길어서 여기까지만 옮겼어.)')

    def before(self, files):
        """바로 앞에서 주고받은 말. 이어서 묻는 말을 알아듣게."""
        if not all(p.sent for p in files):
            return []
        last = [x for x in self.turns[:-1] if x['role'] in ('user', 'assistant') and x['text']][-2:]
        return [{'role': x['role'], 'content': x['text'][:700]} for x in last] if [x['role'] for x in last] == ['user', 'assistant'] else []

    async def gather(self, p, text, room):
        """긴 글이면 묻는 것과 가까운 대목만 고르거나, 처음부터 끝까지 나눠 읽고 적어 둔 것을 쓴다."""
        if weigh(p.text) <= room:
            return p.text.replace('\f', '\n\n')
        say, model = words(text), self.library.current
        if not say.WHOLE.search(text):
            try:                                               # 같은 뜻의 다른 말로 적혀 있을 수 있다
                more = await self.brain.ask(self.brain.mind, [{'role': 'user', 'content': L('Which words would the part of a document that answers this question contain? Give up to 8 short words.\n', '이 질문의 답이 적힌 대목에는 어떤 낱말이 있을까? 짧은 낱말 8개까지만.\n') + text[:300]}],
                                            {'type': 'object', 'required': ['words'], 'properties': {'words': {'type': 'array', 'maxItems': 8, 'items': _s}}}, num_predict=90)
            except ToolError:
                more = {'words': []}
            found = close(p.text, text + ' ' + ' '.join(more['words']), room)
            if found:
                return found
        if p.notes is None:
            parts = cut(p.text, 3600)
            skipped = len(parts) > PARTS
            if skipped:                                        # 책 한 권쯤 되면 고르게 띄엄띄엄 읽는다
                parts = [parts[round(i * (len(parts) - 1) / (PARTS - 1))] for i in range(PARTS)]
            notes = []
            for i, part in enumerate(parts):
                await self.face('thinking', label=L(f'Reading {i + 1} of {len(parts)}', f'읽는 중 {i + 1}/{len(parts)}'))
                notes.append(await self.brain.ask(self.brain.mind, [{'role': 'user', 'content': say.DIGEST.format(name=p.name, i=i + 1, n=len(parts), text=part.replace('\f', '\n'))}], num_predict=260, timeout=120))
            p.notes = (L('(This document is very long, so only parts of it were read. Say so.)\n', '(아주 긴 문서라서 군데군데만 읽었어. 대답할 때 그렇다고 말해.)\n') if skipped else '') + '\n'.join(f'{i + 1}. {n}' for i, n in enumerate(notes))
        return cut(p.notes, room)[0] + L('\n(These are notes on each part. Pull the most important points of the whole document together, briefly. Don\'t go part by part.)', '\n(부분마다 적어 둔 것이야. 전체를 통틀어 가장 중요한 것만 짧게 모아서 말해. 부분마다 따로 적지 마.)')


def _json(x):
    import json
    return json.dumps(x, ensure_ascii=False)


def _tidy(name):
    from .parcel import tidy
    return tidy(name)


def _picture(path, size):
    from PIL import Image

    from .brain import Brain
    with Image.open(path) as im:
        return Brain._jpeg(im.convert('RGB'), size)
