"""대화에 쓰는 모델: 목록 보기, 바꾸기, 앱 안에서 새로 받기, 글자 단위로 대답 받기."""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time

import aiohttp

from .brain import EYES, HEAT, LOAD, MIND, ToolError
from .lang import L, now_line, words

# 받을 수 있는 모델 추천 (이름, GB, 설명). 크기는 ollama.com 등록 정보에서 확인했다.
OFFER = (('qwen3.5:9b', 6.6, ('The smartest one here', '제일 똑똑한 편')), ('gemma4:e4b', 6.6, ('Good all-rounder', '두루 잘해')), ('exaone3.5:7.8b', 4.8, ('Best at Korean', '한국어')),
         ('qwen2.5-coder:7b', 4.7, ('Coding', '코딩')), ('deepseek-r1:8b', 5.2, ('Thinks deeply', '깊게 생각')), ('qwen3.5:2b', 2.7, ('Small and fast', '가볍고 빨라')))
# Code Mode에서 보여 줄 모델. 같은 앱을 만들게 하고 직접 눌러 보며 비교한 순서다
CODERS = (('qwen3.5:9b', 6.6, ('Builds the best apps on this PC', '이 PC에서 앱을 제일 잘 만들어')), ('qwen3.5:4b', 3.3, ('Quick, for simple apps', '빨라. 간단한 앱에 좋아')), ('qwen2.5-coder:7b', 4.7, ('Coding only, short and plain', '코딩 전용, 짧고 단순하게')))
# 이름만 보고 코딩을 잘하는 모델인지 가린다. sqlcoder는 데이터베이스 전용이라 앱을 못 만든다
CODES = re.compile(r'(^|/)(?!sqlcoder)[\w.-]*(cod(er|e|ing|ium)|codestral|devstral|codegemma|codellama|mimo-v2|kimi-k2)|(^|/)qwen3\.[5-9](-[\w.-]+)?:(?!0\.8b|2b)|(^|/)gpt-oss|(^|/)glm-4\.[7-9]', re.I)
NAME = re.compile(r'[A-Za-z0-9][\w.-]*(/[\w.-]+){0,3}(:[\w.-]+)?')


def _gb(n):
    return round(n / 1e9, 1)


class Library:
    HOME_MODEL = MIND

    def __init__(self, engine, home, settings):
        self.engine, self.file, self.set = engine, home / 'chat_model', settings
        self.current = self.file.read_text().strip() if self.file.exists() else MIND
        self.code_file = home / 'code_model'
        self.coder = self.code_file.read_text().strip() if self.code_file.exists() else ''
        self.cut = False                    # 방금 쓴 답이 길이 제한에 걸려 잘렸는지
        self.http = self.task = None
        self.pulling = None                 # {'name', 'percent', 'done', 'total'}
        self.vram = 0
        self.fits = self.began = False      # 코딩 모델이 그래픽 메모리에 통째로 들어가는지 / 이번 답을 쓰기 시작했는지
        self.limit = self._limit()

    def _limit(self):
        """이 PC에서 돌릴 만한 크기(GB). 그래픽 메모리에 RAM 일부까지."""
        if sys.platform == 'win32':
            import psutil
            ram, quiet = psutil.virtual_memory().total / 1e9, {'creationflags': subprocess.CREATE_NO_WINDOW}
        else:
            ram, quiet = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 1e9, {}
        try:
            vram = int(subprocess.run(['nvidia-smi', '--query-gpu=memory.total', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5, **quiet).stdout.split()[0]) / 953.7
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            vram = 0
        self.vram = vram
        return vram * .9 + ram * .35

    def _client(self):
        if not self.http:
            self.http = aiohttp.ClientSession(trust_env=False)
        return self.http

    async def installed(self):
        try:
            async with self._client().get(self.engine.url + '/api/tags', timeout=aiohttp.ClientTimeout(total=8)) as r:
                found = (await r.json())['models']
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError) as e:
            raise ToolError(L('My AI engine isn\'t ready yet.', 'AI 엔진이 아직 준비되지 않았어.')) from e
        return [{'name': m['name'], 'gb': _gb(m['size'])} for m in found if 'completion' in (m.get('capabilities') or ['completion'])]

    async def state(self, code=False):
        """code: Code Mode에서는 코딩을 잘하는 모델만 보여 준다."""
        have = await self.installed()
        names = {m['name'] for m in have}
        if self.current not in names:
            self.current = MIND
        if code:
            await self.coding(have)
            have = [m for m in have if CODES.search(m['name'])]
        return {'current': self.coder if code else self.current, 'have': sorted(have, key=lambda m: m['name']), 'pull': self.pulling, 'code': code,
                'offer': [{'name': n, 'gb': g, 'note': L(*d)} for n, g, d in (CODERS if code else OFFER) if n not in names and g < self.limit]}

    async def coding(self, have=None):
        """앱을 만들 모델. 고른 적이 없으면 깔려 있는 것 중 추천 순서로 고르고, 하나도 없으면 빈 이름."""
        names = [m['name'] for m in have or await self.installed()]
        if self.coder not in names:
            self.coder = next((n for n, _, _ in CODERS if n in names), next((n for n in sorted(names) if CODES.search(n)), ''))
        return self.coder

    async def use(self, name, code=False):
        if name not in {m['name'] for m in await self.installed()}:
            raise ToolError(L('That model isn\'t installed yet.', '그 모델은 아직 안 깔려 있어.'))
        if code:
            if not CODES.search(name):
                raise ToolError(L('That model isn\'t made for coding. Pick one from the list.', '그건 코딩용 모델이 아니야. 목록에서 골라 줘.'))
            self.coder = name
        else:
            self.current = name
        (self.code_file if code else self.file).write_text(name)

    async def mind(self):
        """PC 일을 정하는 것도 맡길 모델. 너무 작은 모델은 엉뚱한 일을 하기 쉬워서, 대화만 하고 일은 기본 모델이 정한다."""
        if self.current == MIND:
            return MIND
        gb = next((m['gb'] for m in await self.installed() if m['name'] == self.current), 0)
        return self.current if gb >= 2.5 else MIND

    # -------------------------------------------- 설치
    async def size(self, name):
        """받기 전에 진짜 있는 모델인지, 얼마나 큰지 등록소에 물어본다."""
        if name.count('/') > 1:                          # hf.co/… 처럼 다른 곳에 있는 모델
            return 0
        path, _, tag = name.partition(':')
        url = f'https://registry.ollama.ai/v2/{path if "/" in path else "library/" + path}/manifests/{tag or "latest"}'
        try:
            async with self._client().get(url, timeout=aiohttp.ClientTimeout(total=15)) as r:
                if r.status == 404:
                    raise ToolError(L(f'There\'s no model called "{name}". Use the exact name from ollama.com.', f'"{name}"라는 모델은 없어. ollama.com에 있는 이름 그대로 써 줘.'))
                return sum(x['size'] for x in json.loads(await r.text())['layers'])
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError) as e:
            raise ToolError(L('I can\'t reach the model library. Check the PC\'s internet connection.', '모델을 받는 곳에 연결이 안 돼. PC 인터넷을 확인해 줘.')) from e

    async def pull(self, name, report):
        """받는 동안 report()를 계속 부른다. 끝나면 정식 이름을 돌려준다."""
        name = re.sub(r'^(ollama\s+(run|pull)\s+|https?://(www\.)?ollama\.com/(library/)?)', '', name.strip()).strip('/ ')
        if not NAME.fullmatch(name) or len(name) > 150:
            raise ToolError(L('Check the model name. Example: qwen3.5:9b', '모델 이름을 다시 확인해 줘. 예: qwen3.5:9b'))
        if ':' not in name.rsplit('/', 1)[-1]:
            name += ':latest'
        if name.endswith('cloud'):
            raise ToolError(L('That model sends your chats to an outside server, so I won\'t install it.', '그건 대화가 바깥 서버로 나가는 모델이라 안 받을게.'))
        if name in {m['name'] for m in await self.installed()}:
            return name
        self.pulling = {'name': name, 'percent': 0, 'done': 0, 'total': 0}
        await report()
        try:
            total = await self.size(name)
            if _gb(total) > self.limit:
                raise ToolError(L(f'It\'s {_gb(total)}GB, too big for this PC. Pick one smaller than {self.limit:.0f}GB.', f'{_gb(total)}GB라서 이 PC에서 돌리기엔 너무 커. {self.limit:.0f}GB보다 작은 걸로 골라 줘.'))
            base = await self.engine.installer()
            free = shutil.disk_usage(self.engine.store()).free
            if free < total + 3e9:
                raise ToolError(L(f'Not enough disk space. It needs {_gb(total)}GB and you have {_gb(free)}GB.', f'저장 공간이 모자라. {_gb(total)}GB가 필요한데 {_gb(free)}GB 남았어.'))
            layers, shown = {}, 0
            async with self._client().post(base + '/api/pull', json={'model': name}, timeout=aiohttp.ClientTimeout(total=None, sock_read=180)) as r:
                async for line in r.content:
                    s = json.loads(line)
                    if s.get('error'):
                        raise ToolError(L('I couldn\'t download the model: ', '모델을 못 받았어: ') + s['error'][:160])
                    if s.get('total'):
                        layers[s['digest']] = (s.get('completed', 0), s['total'])
                    if time.monotonic() - shown > .3 and layers:
                        shown = time.monotonic()
                        done, whole = sum(a for a, _ in layers.values()), max(total, sum(b for _, b in layers.values()))
                        self.pulling.update(percent=min(99, int(done / whole * 100)), done=_gb(done), total=_gb(whole))
                        await report()
            if name not in {m['name'] for m in await self.installed()}:
                raise ToolError(L('It downloaded, but it isn\'t a chat model. Pick another one.', '받긴 했는데 대화용 모델이 아니야. 다른 걸 골라 줘.'))
            return name
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            raise ToolError(L('The download was cut off. Tap it again to pick up where it stopped.', '받다가 연결이 끊겼어. 다시 누르면 이어서 받을게.')) from e
        finally:
            self.pulling = None

    # -------------------------------------------- 대화
    async def stream(self, history, facts=(), found=''):
        say, s = words(), self.set
        system = say.CHAT + (say.CALLED.format(s['name']) if s['name'] else '') + (say.STYLE + s['style'] if s['style'] else '') + now_line()
        if facts:
            system += L('\n[What you remember about your friend]\n', '\n[친구에 대해 기억하는 것]\n') + '\n'.join('- ' + f for f in facts)
        if found:
            system += L('\n[Older conversations that may help. Use them only if they fit]\n', '\n[도움이 될 수도 있는 예전 대화. 맞을 때만 써]\n') + found[:2000]
        kept, room, gave = [], 9000, L('(I gave you a file.)', '(파일을 줬어.)')
        for m in reversed(history):                      # 문맥에 들어갈 만큼만 최근 대화부터
            room -= len(m['text']) + 20
            if room < 0 and kept:
                break
            if kept and kept[0]['role'] == m['role']:        # 같은 쪽이 이어서 한 말은 하나로
                kept[0]['content'] = (m['text'] or gave) + '\n' + kept[0]['content']
            else:
                kept.insert(0, {'role': m['role'], 'content': m['text'] or gave})
        body = {'model': self.current, 'messages': [{'role': 'system', 'content': system}, *kept], 'stream': True, 'think': False,
                'keep_alive': -1, 'options': {'num_ctx': 8192 if self.current != MIND else 6144, 'temperature': HEAT[s['mood']], 'num_predict': 2400, **LOAD}}
        async for bit in self._talk(body):
            yield bit

    async def read(self, messages, eyes=False, most=900):
        """파일을 보고 대답하기. 사진은 눈으로 쓰는 모델이, 글은 대화하는 모델이 본다."""
        body = {'model': EYES if eyes else self.current, 'messages': messages, 'stream': True, 'think': False, 'keep_alive': '30m' if eyes and self.current != EYES else -1,
                'options': {'num_ctx': 8192 if self.current == EYES or not eyes and self.current != MIND else 4096 if eyes else 6144, 'temperature': .2, 'num_predict': most, **LOAD}}
        async for bit in self._talk(body):
            yield bit

    CODE_ROOM = 12288                       # 앱 코드를 읽고 다시 쓰는 데 필요한 문맥 길이

    def _code_options(self):
        """Ollama는 조심스러워서 9B 모델을 8GB 그래픽카드에 다 안 올린다. 전부 올리면 두 배 빠르다. 안 들어가면 알아서 나누게 한다."""
        return {'num_ctx': self.CODE_ROOM, **LOAD, **({'num_gpu': 99} if self.fits else {})}

    async def write(self, messages, most=7000):
        """Code Mode: 고른 코딩 모델이 앱을 쓴다."""
        self.began = False
        await self.alone()
        for again in range(3):
            try:
                async for bit in self._talk({'model': self.coder, 'messages': messages, 'stream': True, 'think': False, 'keep_alive': -1,
                                             'options': {**self._code_options(), 'temperature': .3, 'num_predict': most}}):
                    self.began = True
                    yield bit
                return
            except ToolError:
                if self.began or not self.fits:
                    raise
                if again:
                    self.fits = False       # 그래픽 메모리가 모자랐다. 나눠서 올린다
                await self.alone()

    async def _talk(self, body):
        self.cut = False
        try:
            for _ in range(2):
                async with self._client().post(self.engine.url + '/api/chat', json=body, timeout=aiohttp.ClientTimeout(total=None, sock_read=240)) as r:
                    if r.status == 400 and 'think' in body:
                        del body['think']                # 생각을 끌 수 없는 모델
                        continue
                    if r.status != 200:
                        why = (await r.json(content_type=None) or {}).get('error', '')
                        raise ToolError(L('There isn\'t enough memory for this model. Switch to a smaller one.', '메모리가 모자라서 이 모델을 못 켰어. 더 작은 걸로 바꿔 줘.') if 'memory' in why else L(f'This model couldn\'t answer. {why[:120]}', f'이 모델이 대답을 못 했어. {why[:120]}'))
                    async for line in r.content:
                        s = json.loads(line)
                        if s.get('error'):
                            raise ToolError(L(f'This model stopped halfway. {s["error"][:120]}', f'이 모델이 대답하다 멈췄어. {s["error"][:120]}'))
                        if s.get('message', {}).get('content'):
                            yield s['message']['content']
                        self.cut = s.get('done_reason') == 'length'
                    return
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            raise ToolError(L('I lost the connection to my AI engine. Send that again.', 'AI 엔진이랑 연결이 끊겼어. 한 번만 다시 보내 줘.')) from e

    async def _keep(self, model, how, **more):
        try:
            async with self._client().post(self.engine.url + '/api/generate', json={'model': model, 'keep_alive': how, **more}, timeout=aiohttp.ClientTimeout(total=120)) as r:
                await r.read()
                return r.status == 200
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return False

    async def prepare(self, code=False):
        """고른 모델을 미리 올려 둔다. 화면 보는 모델은 대화에 안 쓰니 자리를 비켜 준다."""
        if code:
            gb = next((m['gb'] for m in await self.installed() if m['name'] == self.coder), 0)
            self.fits = gb < self.vram - 1.2
            for _ in range(3):
                await self.alone()
                if await self._keep(self.coder, -1, options=self._code_options()):
                    if not await self._crowd():
                        return
                elif not self.fits:
                    return
                else:
                    self.fits = False
            self.fits = False                    # 자리를 비워도 다 안 올라간다
            return
        if self.current != EYES:
            await self._keep(EYES, 0)
        await self._keep(self.current, -1, options={'num_ctx': 8192 if self.current != MIND else 6144, **LOAD})

    async def _crowd(self):
        """코딩 모델과 자리를 다투는 VOX의 다른 모델들. 코딩 모델이 이미 밀려나 반쪽만 올라갔으면 그것도 다시 올려야 해서 함께 준다."""
        try:
            async with self._client().get(self.engine.url + '/api/ps', timeout=aiohttp.ClientTimeout(total=10)) as r:
                now = {m['name']: (m.get('size') or 0, m.get('size_vram') or 0) for m in (await r.json(content_type=None)).get('models') or []}
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, AttributeError):
            return set()
        size, vram = now.get(self.coder, (0, 0))
        return ({MIND, EYES, self.current} - {self.coder}) & set(now) | ({self.coder} if self.fits and vram < size * .8 else set())

    async def alone(self):
        """코딩 모델은 커서 그래픽카드를 혼자 써야 한다. 방금 올리던 다른 모델이 늦게 올라오기도 해서, 비었는지 보고 나서 쓴다."""
        for _ in range(30):
            names = await self._crowd()
            if not names:
                return
            for name in names:
                await self.release(name)
            await asyncio.sleep(.3)

    async def release(self, model):
        """안 쓰는 모델을 그래픽 메모리에서 내린다."""
        await self._keep(model, 0)
