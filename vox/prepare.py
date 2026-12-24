"""처음 켤 때 필요한 것을 받는다: 파이썬 패키지, 로컬 AI 엔진, (엔비디아라면) 그래픽카드 라이브러리.

앱 창보다 먼저 돌아야 해서 파이썬 기본 기능만 쓴다. AI 모델은 서버가 켜지면서 알아서 받는다.
"""
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from .lang import L

WINDOWS = sys.platform == 'win32'
ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.getenv('VOX_HOME') or (Path(os.getenv('LOCALAPPDATA', Path.home())) / 'VOX' if WINDOWS else Path.home() / '.local/share/vox'))
OLLAMA = (0, 30, 9)                             # 이보다 옛날 것이면 VOX 폴더에 새로 받는다
CUDA = (('nvidia-cublas-cu12', (12, 9), 'cublas'), ('nvidia-cudnn-cu12', (9, 28), 'cudnn'))
QUIET = {'creationflags': 0x08000000} if WINDOWS else {}


class Stopped(RuntimeError):
    """사용자에게 그대로 보여 줄 이유."""


def ask(args, **kw):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, **QUIET, **kw).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def nvidia():
    return 'GPU' in ask(['nvidia-smi', '-L'])


def fetch(url, tell, sha=None):
    """받은 만큼 알리면서 조각을 돌려준다. 끊기면 그 자리부터 이어서 받는다."""
    digest, done, total, tries = hashlib.sha256(), 0, 0, 0
    while True:
        ask = urllib.request.Request(url, headers={'User-Agent': 'vox', **({'Range': f'bytes={done}-'} if done else {})})
        try:
            with urllib.request.urlopen(ask, timeout=60) as r:
                if done and r.status != 206:
                    raise OSError('no resume')
                total = total or int(r.headers.get('Content-Length') or 0)
                while part := r.read(1 << 20):
                    digest.update(part)
                    done, tries = done + len(part), 0
                    tell(done, total)
                    yield part
            if total and done < total:
                raise OSError(f'{done} of {total} bytes')
            break
        except (OSError, http.client.HTTPException) as e:
            tries += 1
            print(f'· {url.split("/")[2]}: {e}', flush=True)
            if tries > 4 or str(e) == 'no resume' or isinstance(getattr(e, 'reason', None), ssl.SSLError):
                raise Stopped(L(f'The download didn\'t work. Check the internet connection. ({e})', f'받다가 막혔어. 인터넷 연결을 확인해 줘. ({e})')) from e
            time.sleep(2 * tries)
    if sha and digest.hexdigest() != sha:
        raise Stopped(L('The file didn\'t arrive in one piece. Try again.', '파일이 온전히 안 왔어. 다시 해 줘.'))


class Prepare:
    def __init__(self, report):
        self.report = report                    # report(무엇을 하는지, 한 만큼, 전부)

    def room(self, need):
        free = shutil.disk_usage(HOME).free / 1e9
        if free < need:
            raise Stopped(L(f'I need about {need:.0f}GB of free disk space, and this PC has {free:.0f}GB left.', f'저장 공간이 {need:.0f}GB쯤 필요한데 {free:.0f}GB 남았어.'))

    def run(self):
        """다 되면 (서버를 켤 명령, 환경)을 돌려준다."""
        HOME.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, VOX_HOME=str(HOME), PYTHONUNBUFFERED='1', PYTHONDONTWRITEBYTECODE='1', PYTHONWARNINGS='ignore::UserWarning')
        if WINDOWS:
            self.gpu()
            python = [sys.executable]
        else:
            python = [str(self.python())]
        self.ollama()
        return [*python, '-m', 'vox', '--app'], env

    # ------------------------------------------------ 리눅스: 파이썬 환경
    def python(self):
        home, wants = HOME / 'env', (ROOT / 'requirements.txt').read_text()
        extra = [f'{n}>={".".join(map(str, v))}' for n, v, _ in CUDA] if nvidia() else []
        exe, version = home / 'bin/python', '.'.join(map(str, sys.version_info[:3]))
        mark = home / ('.ok-' + hashlib.sha256(f'{wants}{extra}{version}'.encode()).hexdigest()[:12])
        if mark.exists() and exe.exists():
            return exe
        what = L('Installing speech and language tools', '말하고 듣는 도구를 설치하는 중')
        self.report(what, 0, 0)
        same = exe.exists() and ask([str(exe), '-c', 'import sys;print(".".join(map(str,sys.version_info[:2])))']).strip() == '.'.join(map(str, sys.version_info[:2]))
        if not same:                            # 파이썬이 그대로면 이미 받아 둔 것을 살려서 쓴다
            self.room(18)
            made = subprocess.run(['/usr/bin/python3', '-m', 'venv', '--clear', '--system-site-packages', str(home)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            if made.returncode:
                raise Stopped(L('Python\'s venv part is missing. On the PC, run: sudo apt install python3-venv', '파이썬 venv가 없어. PC에서 sudo apt install python3-venv 를 실행해 줘.'))
        raw = tuple(map(int, re.findall(r'\d+', ask([str(exe), '-m', 'pip', '--version']))[:2])) >= (24, 1)
        log = (HOME / 'setup.log').open('w')
        proc = subprocess.Popen([str(exe), '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', '--progress-bar', 'raw' if raw else 'off', '-r', str(ROOT / 'requirements.txt'), *extra],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONUNBUFFERED='1'))
        for line in proc.stdout:
            m = re.match(r'Progress (\d+) of (\d+)', line)
            if m and int(m[2]) > 2e6:
                self.report(what, int(m[1]), int(m[2]))
            elif not m:
                log.write(line)
                self.report(what, 0, 0)
        log.close()
        if proc.wait():
            raise Stopped(L(f'I couldn\'t install the Python packages. Details: {HOME / "setup.log"}', f'파이썬 패키지를 설치하지 못했어. 자세한 내용: {HOME / "setup.log"}'))
        for old in home.glob('.ok-*'):
            old.unlink()
        mark.touch()
        return exe

    # ------------------------------------------------ 윈도우: 엔비디아 라이브러리
    def gpu(self):
        """음성 인식을 그래픽카드에서 돌리는 데 필요한 것. 없어도 CPU로 돌아가니, 못 받으면 다음에 다시 해 본다."""
        base = HOME / 'gpu'
        if not nvidia() or all((base / f'.ok-{n}').exists() for _, _, n in CUDA):
            return
        self.room(18)
        try:
            for name, low, folder in CUDA:
                if (base / f'.ok-{folder}').exists():
                    continue
                with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/json', timeout=30) as r:
                    found = json.load(r)['releases']
                number = lambda v: tuple(int(x) for x in re.findall(r'\d+', v))  # noqa: E731
                files = [(number(v), f) for v, fs in found.items() if low <= number(v)[:2] < (low[0] + 1,) for f in fs if f['filename'].endswith('win_amd64.whl') and not f['yanked']]
                file = max(files, key=lambda x: x[0])[1]
                self.unzip(file['url'], base, L('Getting the graphics card library', '그래픽카드용 라이브러리를 받는 중'), file['digests']['sha256'], lambda n: n.lower().endswith('.dll'))
                (base / f'.ok-{folder}').touch()
        except (Stopped, OSError, ValueError, KeyError) as e:
            print(L(f'· Speech will run on the CPU this time: {e}', f'· 이번엔 음성 인식을 CPU로 할게: {e}'), flush=True)

    def unzip(self, url, into, what, sha=None, keep=lambda n: True):
        into.mkdir(parents=True, exist_ok=True)
        file = into / 'download.zip'
        try:
            with file.open('wb') as f:
                for part in fetch(url, lambda a, b: self.report(what, a, b), sha):
                    f.write(part)
            with zipfile.ZipFile(file) as z:
                names = [n for n in z.namelist() if keep(n)]
                for i, n in enumerate(names):
                    self.report(L('Unpacking', '푸는 중'), i, len(names))
                    z.extract(n, into)
        finally:
            file.unlink(missing_ok=True)

    # ------------------------------------------------ 로컬 AI 엔진
    def ollama(self):
        places = [HOME / 'ollama', HOME / 'ollama/bin', *map(Path, os.environ.get('PATH', '').split(os.pathsep)), Path(os.getenv('LOCALAPPDATA', '/')) / 'Programs/Ollama']
        exe = shutil.which('ollama', path=os.pathsep.join(map(str, places)))
        version = re.findall(r'(\d+)\.(\d+)\.(\d+)', ask([exe, '--version'])) if exe else []
        if version and tuple(map(int, version[-1])) >= OLLAMA:
            return
        self.room(14)
        what, new = L('Getting the AI engine', 'AI 엔진을 받는 중'), HOME / 'ollama.new'
        shutil.rmtree(new, ignore_errors=True)
        new.mkdir(parents=True)
        if WINDOWS:
            self.unzip('https://ollama.com/download/ollama-windows-amd64.zip', new, what)
        else:
            tar = subprocess.Popen(['tar', '--zstd', '-xf', '-', '-C', str(new)], stdin=subprocess.PIPE)
            try:
                for part in fetch('https://ollama.com/download/ollama-linux-amd64.tar.zst', lambda a, b: self.report(what, a, b)):
                    tar.stdin.write(part)
            except BrokenPipeError as e:
                raise Stopped(L('I couldn\'t unpack the AI engine.', 'AI 엔진의 압축을 풀지 못했어.')) from e
            finally:
                tar.stdin.close()
                bad = tar.wait()
            if bad:
                raise Stopped(L('I couldn\'t unpack the AI engine.', 'AI 엔진의 압축을 풀지 못했어.'))
        shutil.rmtree(HOME / 'ollama', ignore_errors=True)
        new.replace(HOME / 'ollama')
