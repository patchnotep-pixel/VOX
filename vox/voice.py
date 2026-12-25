"""자연스러운 목소리. Qwen3-TTS(Apache 2.0)를 이 PC의 그래픽카드로 돌린다.
말은 voice/voxvoice라는 작은 프로그램이 만들고, 표준 입출력으로만 주고받는다. 그래픽카드가 없거나 자리가 모자라면 speech.py의 가벼운 목소리가 대신한다.
"""
import hashlib
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np

from .lang import L

ROOT = Path(__file__).resolve().parent.parent
LOUD = .075
RATE, FRAMES = 24000, 12.5                      # 1초에 12.5칸
WHERE = 'https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/resolve/b7ee2e8c7459c3bea99da23e3d178125a7d1713c/'
TALKER = ('qwen-talker-1.7b-base-Q4_K_M.gguf', 1219245248, 'ea393ebaf2167ea23ce9fc18b093822851358a950d7075cd47ab4f6ce23e887d')
CODEC = ('qwen-tokenizer-12hz-Q4_K_M.gguf', 254974752, 'cf3788b4d50aaa665fb6e57c170396aae03a3555fea52d2b5d0cda902d658039')
ROOM = 2500                                     # 비어 있어야 하는 그래픽 메모리(MB)


class Unable(Exception):
    """이 PC에서는 못 쓴다. args[0]은 이유: card, memory, start, slow, program"""


def stretch(wave, speed):
    """음 높이는 그대로 두고 빠르기만 바꾼다 (WSOLA)."""
    if abs(speed - 1) < .02 or len(wave) < 4000:
        return wave
    size, look = 960, 240                       # 40ms 조각을 10ms 안에서 가장 잘 이어지는 자리에 붙인다
    hop, fade = size // 2, np.hanning(size + 1)[:size].astype(np.float32)
    pad = np.concatenate([np.zeros(look, np.float32), wave, np.zeros(size + 2 * look, np.float32)])
    count = int(len(wave) / speed / hop)
    out, at = np.zeros((count + 2) * hop, np.float32), look
    for i in range(count):
        goal = look + int(i * hop * speed)
        if i:
            follow = pad[at + hop:at + hop + size]              # 바로 앞 조각에 자연스럽게 이어질 소리
            area = pad[goal - look:goal + look + size]
            if len(follow) < size or len(area) < size + 2 * look:
                break
            at = goal - look + int(np.argmax(np.correlate(area, follow, 'valid')))
        out[i * hop:i * hop + size] += pad[at:at + size] * fade
    return out


def tidy(wave):
    """앞뒤의 빈 소리를 잘라 내고, 어느 목소리든 같은 크기로 맞추고, 끝을 부드럽게."""
    loud = np.where(np.abs(wave) > .012)[0]
    if not len(loud):
        return wave[:0]
    wave = wave[max(0, loud[0] - 720):loud[-1] + 2400].copy()
    level = np.sqrt((wave[np.abs(wave) > .012] ** 2).mean())
    wave *= min(LOUD / level, .95 / np.abs(wave).max())
    n = min(480, len(wave))
    wave[-n:] *= np.linspace(1, 0, n, dtype=np.float32)
    return wave


def length(text):
    """이 글을 읽는 데 걸릴 시간(초)을 넉넉하게 어림한다. 이보다 길어지면 헛소리로 본다."""
    han, rest = len(re.findall('[가-힣]', text)), len(re.findall('[A-Za-z]', text))
    return 1.6 + han * .27 + rest * .11 + len(re.findall(r'\d', text)) * .55 + len(re.findall('[,.!?…]', text)) * .55


class Voice:
    def __init__(self, home, program=None, voices=None, env=None):
        self.home, self.env = Path(home).resolve() / 'voice', env
        self.left = 0                               # 켜고 나서 그래픽카드에 남은 자리(MB)
        self.program = Path(program or ROOT / 'voice' / ('voxvoice.exe' if os.name == 'nt' else 'voxvoice'))
        self.voices = Path(voices or ROOT / 'voice')
        self.proc = self.back = None
        self.lock = threading.Lock()

    # ------------------------------------------------ 받기
    def missing(self):
        return [f for f in (CODEC, TALKER) if not (self.home / f[0]).exists()]

    def fetch(self, report=lambda done, total: None):
        """한 번만 받는다. 끊기면 이어 받고, 약속한 것과 똑같은 파일일 때만 제자리에 놓는다."""
        self.home.mkdir(parents=True, exist_ok=True)
        need = self.missing()
        total, before = sum(f[1] for f in need), 0
        if shutil.disk_usage(self.home).free < total + (2 << 30):
            raise OSError(L('not enough free space on the drive', '디스크에 자리가 모자라'))
        for name, size, sha in need:
            part, tries = self.home / (name + '.part'), 0
            while (have := part.stat().st_size if part.exists() else 0) < size:
                try:
                    r = urllib.request.Request(WHERE + name, headers={'User-Agent': 'VOX', **({'Range': f'bytes={have}-'} if have else {})})
                    with urllib.request.urlopen(r, timeout=60) as src, part.open('ab' if have and src.status == 206 else 'wb') as f:
                        while block := src.read(1 << 20):
                            f.write(block)
                            report(before + f.tell(), total)
                    tries += 1
                except OSError:
                    tries += 1
                    if tries > 6:
                        raise
                    time.sleep(3 * tries)
                if tries > 12:
                    raise OSError('the download keeps stopping')
            digest = hashlib.sha256()
            with part.open('rb') as f:
                while block := f.read(1 << 22):
                    digest.update(block)
            if digest.hexdigest() != sha:
                part.unlink()
                raise OSError('the voice file is damaged')
            part.replace(self.home / name)
            before += size

    # ------------------------------------------------ 켜고 끄기
    def start(self):
        if self.alive():
            return
        if not self.program.exists():
            raise Unable('program')
        if os.name == 'nt' and not (Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/vulkan-1.dll').exists():
            raise Unable('card')                # 그래픽 드라이버가 없으면 오류 창이 뜨니 켜 보지도 않는다
        try:
            self.proc = subprocess.Popen([str(self.program)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.env, cwd=str(self.program.parent), creationflags=0x08000000 if os.name == 'nt' else 0)
        except OSError as e:
            raise Unable('program') from e
        self.back = queue.Queue()
        threading.Thread(target=self._listen, args=(self.proc, self.back), daemon=True).start()
        try:
            self._send('\t'.join(map(str, (self.home / TALKER[0], self.home / CODEC[0], self.voices, ROOM))).encode() + b'\n')
            said = self.back.get(timeout=90)
        except (OSError, queue.Empty):
            said = None
        if not isinstance(said, str) or not said.startswith('ready'):
            self.stop()
            raise Unable(said.split()[-1] if isinstance(said, str) and said.startswith('no ') else 'start')
        self.left = int(said.split()[-1]) if said.split()[-1].isdigit() else 0

    def settle(self, tries=8):
        """다른 모델이 막 비켜 준 자리에 들어간다. 자리가 실제로 비기까지 조금 걸린다."""
        for n in range(tries):
            try:
                with self.lock:
                    return self.start()
            except Unable as e:
                if e.args[0] != 'memory' or n == tries - 1:
                    raise
            time.sleep(.3)

    def check(self):
        """받기 전에, 쓸 수 있는 그래픽카드와 자리가 있는지만 본다."""
        try:
            with self.lock:
                self.start()
        except Unable as e:
            if e.args[0] != 'start':            # 아직 파일이 없어서 못 켜는 건 괜찮다
                raise
        finally:
            self.stop()

    def warm(self, voice, korean):
        """몇 마디 미리 해 본다. 처음 한 번은 그래픽카드 준비로 십몇 초 걸린다. 그러고도 말하는 속도를 못 따라가면 안 쓴다."""
        lines = ('안녕, 반가워.', '오늘은 뭐 하고 놀까? 필요한 게 있으면 말해 줘.', '내일은 오전에 비가 오고 오후에는 맑게 개니까, 나갈 때 우산을 챙기는 게 좋겠어.') if korean else \
            ('Hi there.', 'What should we do today? Tell me what you need.', 'It will rain in the morning and clear up in the afternoon, so take an umbrella when you go out.')
        for _ in range(2):
            began, sound = time.monotonic(), 0
            for line in lines:
                wave = self.speak(line, voice, korean)
                if wave is None:
                    self.stop()
                    raise Unable('start')
                sound += len(wave) / RATE
            pace = (time.monotonic() - began) / sound
            if pace < .6:
                return
        if pace > .9:
            self.stop()
            raise Unable('slow')

    def _send(self, data):
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    @staticmethod
    def _listen(proc, back):
        """대답을 읽어서 줄에 세운다. 프로그램이 꺼지면 None을 넣는다."""
        out = proc.stdout
        try:
            back.put(out.readline().decode('utf-8', 'replace').strip())
            while len(head := out.read(4)) == 4:
                n = int.from_bytes(head, 'little', signed=True)
                back.put(np.frombuffer(out.read(2 * n), '<i2').astype(np.float32) / 32768 if n > 0 else np.zeros(0, np.float32))
        except (OSError, ValueError):
            pass
        back.put(None)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        """그래픽 메모리를 돌려준다."""
        proc, self.proc = self.proc, None
        if proc:
            try:
                proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(5)
            proc.stdout.close()

    # ------------------------------------------------ 말하기
    def speak(self, text, voice, korean, speed=1.0, seed=11, heat=.6):
        """소리(24kHz). 못 만들면 None."""
        text = re.sub(r'\s+', ' ', text).strip()
        if not re.search(r'[.!?…~]$', text):
            text += '.'
        with self.lock:
            self.start()
            most = int(length(text) * FRAMES)
            for n in range(3):                  # 끝맺지 못하고 계속 떠들면 다르게 다시 해 본다
                raw = text.encode()
                self._send(f'{voice}-{"ko Korean" if korean else "en English"} {seed + n} {most} {heat} {len(raw)}\n'.encode() + raw)
                try:
                    wave = self.back.get(timeout=60)
                except queue.Empty:
                    wave = None
                if wave is None:
                    self.stop()
                    return None
                if 0 < len(wave) < (most - 1) * RATE / FRAMES:
                    wave = tidy(wave)
                    if len(wave) > RATE * .12:
                        return stretch(wave, speed)
        return None


if __name__ == '__main__':
    sys.exit('This is a part of VOX.')
