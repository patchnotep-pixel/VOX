"""대화에 쓰는 모델: 목록 보기, 바꾸기, 앱 안에서 새로 받기, 글자 단위로 대답 받기."""
import asyncio
import json
import os
import re
import shutil
import subprocess
import time

import aiohttp

from .brain import EYES, HEAT, MIND, ToolError
from .lang import L, now_line, words

# 받을 수 있는 모델 추천 (이름, GB, 설명). 크기는 ollama.com 등록 정보에서 확인했다.
OFFER = (('qwen3.5:9b', 6.6, ('The smartest one here', '제일 똑똑한 편')), ('gemma4:e4b', 6.6, ('Good all-rounder', '두루 잘해')), ('exaone3.5:7.8b', 4.8, ('Best at Korean', '한국어')),
         ('qwen2.5-coder:7b', 4.7, ('Coding', '코딩')), ('deepseek-r1:8b', 5.2, ('Thinks deeply', '깊게 생각')), ('qwen3.5:2b', 2.7, ('Small and fast', '가볍고 빨라')))
NAME = re.compile(r'[A-Za-z0-9][\w.-]*(/[\w.-]+){0,3}(:[\w.-]+)?')


def _gb(n):
    return round(n / 1e9, 1)


class Library:
    HOME_MODEL = MIND

    def __init__(self, engine, home, settings):
        self.engine, self.file, self.set = engine, home / 'chat_model', settings
        self.current = self.file.read_text().strip() if self.file.exists() else MIND
        self.http = self.task = None
        self.pulling = None                 # {'name', 'percent', 'done', 'total'}
        self.limit = self._limit()

    @staticmethod
    def _limit():
        """이 PC에서 돌릴 만한 크기(GB). 그래픽 메모리에 RAM 일부까지."""
        ram = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 1e9
        try:
            vram = int(subprocess.run(['nvidia-smi', '--query-gpu=memory.total', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5).stdout.split()[0]) / 953.7
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            vram = 0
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

    async def state(self):
        have = await self.installed()
        names = {m['name'] for m in have}
        if self.current not in names:
            self.current = MIND
        return {'current': self.current, 'have': sorted(have, key=lambda m: m['name']), 'pull': self.pulling,
                'offer': [{'name': n, 'gb': g, 'note': L(*d)} for n, g, d in OFFER if n not in names and g < self.limit]}

    async def use(self, name):
        if name not in {m['name'] for m in await self.installed()}:
            raise ToolError(L('That model isn\'t installed yet.', '그 모델은 아직 안 깔려 있어.'))
        self.current = name
        self.file.write_text(name)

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
        kept, room = [], 9000
        for m in reversed(history):                      # 문맥에 들어갈 만큼만 최근 대화부터
            room -= len(m['text'])
            if room < 0 and kept:
                break
            if kept and kept[0]['role'] == m['role']:        # 같은 쪽이 이어서 한 말은 하나로
                kept[0]['content'] = m['text'] + '\n' + kept[0]['content']
            else:
                kept.insert(0, {'role': m['role'], 'content': m['text']})
        body = {'model': self.current, 'messages': [{'role': 'system', 'content': system}, *kept], 'stream': True, 'think': False,
                'keep_alive': -1, 'options': {'num_ctx': 8192 if self.current != MIND else 6144, 'temperature': HEAT[s['mood']], 'num_predict': 2400}}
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
                    return
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            raise ToolError(L('I lost the connection to my AI engine. Send that again.', 'AI 엔진이랑 연결이 끊겼어. 한 번만 다시 보내 줘.')) from e

    async def _keep(self, model, how, **more):
        try:
            async with self._client().post(self.engine.url + '/api/generate', json={'model': model, 'keep_alive': how, **more}, timeout=aiohttp.ClientTimeout(total=120)) as r:
                await r.read()
        except (aiohttp.ClientError, asyncio.TimeoutError):
            pass

    async def prepare(self):
        """고른 모델을 미리 올려 둔다. 화면 보는 모델은 대화에 안 쓰니 자리를 비켜 준다."""
        if self.current != EYES:
            await self._keep(EYES, 0)
        await self._keep(self.current, -1, options={'num_ctx': 8192})

    async def release(self, model):
        """안 쓰는 모델을 그래픽 메모리에서 내린다."""
        await self._keep(model, 0)
