"""다른 길. 공유기가 문을 열어 주지 않는 곳에서는 Cloudflare Tunnel로 폰과 잇는다.

이 PC가 먼저 밖으로 전화를 거는 셈이라 공유기, 통신사, 방화벽을 건드리지 않아도 된다. 대신 주고받는 것이 Cloudflare 서버를
지나가므로, 사용자가 창에서 직접 켰을 때만 쓴다. 받는 프로그램은 정해 둔 판 하나뿐이고, 켤 때마다 지문(SHA-256)을 확인한다.
"""
import asyncio
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request

from .engine import _follow_parent, _tie
from .lang import L
from .prepare import Stopped, fetch

VERSION = '2026.12.2'
NAME, SHA = {'win32': ('cloudflared-windows-amd64.exe', '6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264')}.get(
    sys.platform, ('cloudflared-linux-amd64', '758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2'))
ADDRESS = re.compile(r'https://([a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com)\b')


def _ask(url, timeout=8, **headers):
    req = urllib.request.Request(url, headers={'User-Agent': 'vox', **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(200_000)


def _knows(server, name):
    """이름 서버가 이 주소를 아는지. 답이 없으면 None."""
    sign = os.urandom(2)
    ask = sign + b'\0\0\0\1\0\0\0\0\0\0' + b''.join(bytes([len(x)]) + x.encode() for x in name.split('.')) + b'\0\0\1\0\1'
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(2)
        for _ in range(2):
            try:
                s.sendto(ask, (server, 53))
                said = s.recv(2000)
                if said[:2] == sign:
                    return int.from_bytes(said[6:8]) > 0
            except OSError:
                pass
    return None


class Tunnel:
    def __init__(self, home):
        self.home = home / 'cloud'
        self.exe = self.home / f'{VERSION}-{NAME}'
        self.proc = self.host = self.job = None
        self.up, self.said = threading.Event(), []

    # ------------------------------------------------ 프로그램 받기
    def _whole(self):
        try:
            with self.exe.open('rb') as f:
                return hashlib.file_digest(f, 'sha256').hexdigest() == SHA
        except OSError:
            return False

    def get(self):
        """없거나 바뀌었으면 새로 받는다. 지문이 다르면 쓰지 않는다."""
        if self._whole():
            return
        self.home.mkdir(parents=True, exist_ok=True)
        for old in self.home.iterdir():
            if old.name.endswith((NAME, '.part')):
                old.unlink(missing_ok=True)
        part = self.home / f'{NAME}.part'
        try:
            with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o700), 'wb') as f:
                for piece in fetch(f'https://github.com/cloudflare/cloudflared/releases/download/{VERSION}/{NAME}', lambda a, b: None, SHA):
                    f.write(piece)
            part.replace(self.exe)
        finally:
            part.unlink(missing_ok=True)

    # ------------------------------------------------ 켜고 끄기
    def start(self, port):
        """이벤트 루프가 도는 스레드에서 부른다. (리눅스에서는 부모 스레드가 끝나면 자식도 끝나게 해 두었다)"""
        self.stop()
        self.host, self.said = None, []
        self.up.clear()
        empty = self.home / 'none.yml'          # 사용자가 따로 쓰는 cloudflared 설정을 읽지 않게
        empty.write_text('{}\n')
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('TUNNEL_')}
        how = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {'start_new_session': True, 'preexec_fn': _follow_parent}
        self.proc = subprocess.Popen([str(self.exe), 'tunnel', '--no-autoupdate', '--config', str(empty), '--metrics', '127.0.0.1:0', '--url', f'http://127.0.0.1:{port}'],
                                     env=env, cwd=self.home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', **how)
        self.job = _tie(self.proc) if sys.platform == 'win32' else None
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, proc):
        for line in proc.stderr:
            if proc is not self.proc:
                return
            if not self.host and (m := ADDRESS.search(line)):
                self.host = m[1]
            if 'Registered tunnel connection' in line:
                self.up.set()
            if ' ERR ' in line:
                self.said = [*self.said, line.split(' ERR ', 1)[1].strip()[:200]][-5:]

    def stop(self):
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(4)
            except subprocess.TimeoutExpired:
                proc.kill()

    def alive(self):
        return bool(self.proc) and self.proc.poll() is None

    async def open(self, port):
        """열리면 주소. 안 되면 이유를 담아 RuntimeError."""
        try:
            await asyncio.to_thread(self.get)
        except (Stopped, OSError) as e:
            raise RuntimeError(L(f'I couldn\'t get the Cloudflare program. {e}', f'Cloudflare 프로그램을 받지 못했어. {e}')) from e
        self.start(port)
        end = time.monotonic() + 45
        while not (self.host and self.up.is_set()):
            if not self.alive() or time.monotonic() > end:
                why = self.said[-1] if self.said else ''
                self.stop()
                print('· cloudflared:', why or 'no answer', flush=True)
                raise RuntimeError(L('Cloudflare isn\'t answering right now. I\'ll keep trying. If it stays like this, this network may be blocking it.', '지금 Cloudflare가 대답을 안 해. 계속 다시 해 볼게. 계속 이러면 이 네트워크가 막고 있는 걸 수도 있어.'))
            await asyncio.sleep(.2)
        await self._named()
        return self.host

    async def _named(self):
        """새 주소가 퍼지는 데 10초쯤 걸린다. 그 전에 폰이나 이 PC가 물어보면 "그런 주소 없음"이 1분쯤 남아서 안 열린다.
        그래서 답을 외워 두지 않는 원본 이름 서버에만 물어보고, 확실히 퍼진 다음에 주소를 알려 준다."""
        try:
            _, body = await asyncio.to_thread(_ask, 'https://cloudflare-dns.com/dns-query?name=trycloudflare.com&type=NS', accept='application/dns-json')
            sources = [x['data'].rstrip('.') for x in json.loads(body)['Answer'] if x['type'] == 2][:2]
            sources = [await asyncio.to_thread(socket.gethostbyname, x) for x in sources]
        except (OSError, ValueError, KeyError):
            sources = []
        end, sure = time.monotonic() + 30, 0
        while sources and time.monotonic() < end and sure < 3:
            answers = await asyncio.gather(*(asyncio.to_thread(_knows, x, self.host) for x in sources))
            if None in answers:                 # 바깥 이름 서버에 직접 묻지 못하는 네트워크
                break
            sure = sure + 1 if all(answers) else 0
            await asyncio.sleep(1)
        await asyncio.sleep(2 if sure >= 3 else 15)

    async def well(self):
        """바깥에서 이 주소로 들어와 내 파일을 받아 갈 수 있나."""
        try:
            return self.alive() and (await asyncio.to_thread(_ask, f'https://{self.host}/icon.png', 12))[0] == 200
        except (OSError, ValueError):
            return False
