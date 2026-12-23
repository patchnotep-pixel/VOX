"""VOX 전용으로 띄우는 Ollama.

평소 쓰는 Ollama 서비스의 설정은 건드리지 않고, 같은 프로그램을 VOX에 맞는 설정으로 따로 켠다.
기본 설정은 화면 한 장을 볼 때마다 RAM에 100MB 넘게 쌓아서 8GB까지 커지므로 그 캐시를 끈다. VOX를 끄면 함께 꺼지고 메모리도 돌려준다.
"""
import asyncio
import ctypes
import json
import os
import shutil
import signal
import socket
import subprocess
from pathlib import Path

import aiohttp

from .lang import L
from .brain import ToolError


def _follow_parent():
    ctypes.CDLL(None).prctl(1, signal.SIGTERM)      # VOX가 갑자기 죽어도 혼자 남지 않게


class Engine:
    def __init__(self, home, models):
        self.home, self.need = home, models
        self.proc = None
        with socket.create_server(('127.0.0.1', 0)) as s:
            self.url = f'http://127.0.0.1:{s.getsockname()[1]}'

    def store(self):
        """이미 받아 둔 모델이 있으면 그 폴더를 읽기만 하고, 없으면 VOX 폴더에 받는다."""
        for d in (Path('/usr/share/ollama/.ollama/models'), Path.home() / '.ollama/models'):
            files = [d / 'manifests/registry.ollama.ai/library' / m.replace(':', '/') for m in self.need]
            try:
                blobs = [b['digest'] for f in files for b in (lambda j: [j['config'], *j['layers']])(json.loads(f.read_text()))]
                if all(os.access(d / 'blobs' / b.replace(':', '-'), os.R_OK) for b in blobs):
                    return d
            except (OSError, ValueError, KeyError):
                pass
        return self.home / 'models'

    async def installer(self):
        """새 모델을 받아 줄 Ollama 주소. 공용 폴더에는 원래 깔려 있던 Ollama 서비스만 쓸 수 있어서 그쪽에 부탁한다."""
        if self.store() == self.home / 'models' or os.access(self.store() / 'blobs', os.W_OK):
            return self.url
        base = 'http://127.0.0.1:11434'
        try:
            async with aiohttp.ClientSession(trust_env=False) as http, http.get(base + '/api/version', timeout=aiohttp.ClientTimeout(total=4)):
                return base
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise ToolError(L('The Ollama service has to be running to save models. On the PC, run: sudo systemctl start ollama', '모델 폴더에 쓰려면 Ollama 서비스가 켜져 있어야 해. PC에서 sudo systemctl start ollama 를 실행해 줘.')) from e

    def start(self):
        exe = shutil.which('ollama', path=f'{self.home}/ollama/bin:' + os.environ.get('PATH', ''))
        if not exe:
            raise RuntimeError(L('Ollama isn\'t installed. Run ./start.sh and it will be installed automatically.', 'Ollama가 안 깔려 있어. ./start.sh로 실행하면 자동으로 설치해.'))
        env = {**os.environ, 'OLLAMA_HOST': self.url[7:], 'OLLAMA_MODELS': str(self.store()), 'OLLAMA_NOPRUNE': '1', 'OLLAMA_NO_CLOUD': '1',
               'OLLAMA_MAX_LOADED_MODELS': '2', 'OLLAMA_NUM_PARALLEL': '1', 'LLAMA_ARG_CACHE_RAM': '0', 'LLAMA_ARG_CTX_CHECKPOINTS': '4'}
        with open(self.home / 'ollama.log', 'wb') as log:
            self.proc = subprocess.Popen([exe, 'serve'], env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                         start_new_session=True, preexec_fn=_follow_parent)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(8)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    async def ready(self, log):
        """켜질 때까지 기다리고, 없는 모델은 받는다."""
        async with aiohttp.ClientSession(trust_env=False) as http:
            for _ in range(120):
                try:
                    async with http.get(self.url + '/api/tags', timeout=aiohttp.ClientTimeout(total=3)) as r:
                        have = {m['name'] for m in (await r.json())['models']}
                        break
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    await asyncio.sleep(.5)
            else:
                raise RuntimeError(L(f'Ollama won\'t start. Log: {self.home}/ollama.log', f'Ollama가 켜지지 않아. 기록: {self.home}/ollama.log'))
            for model in self.need:
                if model not in have:
                    await self.pull(http, model, log)

    async def pull(self, http, model, log):
        shown = -10
        async with http.post(self.url + '/api/pull', json={'model': model}, timeout=aiohttp.ClientTimeout(total=None, sock_read=120)) as r:
            async for line in r.content:
                state = json.loads(line)
                if state.get('error'):
                    raise RuntimeError(L(f'Couldn\'t download the {model} model: {state["error"]}', f'{model} 모델을 못 받았어: {state["error"]}'))
                if state.get('total', 0) > 1e8:
                    now = int(state.get('completed', 0) / state['total'] * 100)
                    if now >= shown + 10 or now < shown:
                        shown = now
                        log(L(f'· Downloading AI model {model}: {now}% / {state["total"] / 1e9:.1f}GB', f'· AI 모델 {model} 받는 중 {now}% / {state["total"] / 1e9:.1f}GB'))

    async def run(self, log, on_ready):
        """꺼지면 다시 켠다."""
        while True:
            self.start()
            try:
                await self.ready(log)
                await on_ready()
                while self.proc.poll() is None:
                    await asyncio.sleep(2)
                log(L('· The AI engine stopped. Starting it again.', '· AI 엔진이 멈춰서 다시 켤게.'))
            except (RuntimeError, aiohttp.ClientError, asyncio.TimeoutError) as e:
                log(L(f'✗ {e or "The AI models are taking too long to get ready."} I\'ll try again soon.', f'✗ {e or "AI 모델 준비가 너무 오래 걸려."} 잠시 뒤 다시 해 볼게.'))
                await asyncio.sleep(20)
            await asyncio.to_thread(self.stop)
