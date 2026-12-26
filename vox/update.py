"""원버튼 업데이트. 새 버전이 있는지 보고, 받아서 서명과 지문을 확인하고, 설치하고, 다시 켠다."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

from . import STAGE, VERSION
from .lang import L
from .prepare import HOME, QUIET, ROOT, WINDOWS, Stopped, fetch
from .signed import number, opened

LIST = os.environ.get('VOX_UPDATE', 'https://heyvox.pages.dev/update.json')
KIND = 'windows' if WINDOWS else 'deb'
HELPER = '/usr/lib/vox/update-helper'
DIR = HOME / 'update'


def able():
    """설치 프로그램으로 깐 VOX만 스스로 바꿀 수 있다. 압축을 풀어 쓰는 것은 받는 곳만 알려 준다."""
    return os.path.exists(os.path.join(os.path.dirname(sys.executable), 'Uninstall.exe')) if WINDOWS else str(ROOT) == '/usr/lib/vox' and os.path.exists(HELPER)


class Update:
    def __init__(self, host):
        self.host, self.found, self.lock, self.nudge = host, None, threading.Lock(), threading.Event()

    def show(self, **new):
        self.host.tell(update={**(self.host.state.get('update') or {}), **new})

    def run(self):
        """켜고 1분 뒤, 그다음부터는 반나절마다 본다."""
        shutil.rmtree(DIR, ignore_errors=True)
        self.nudge.wait(60)
        while True:
            if self.nudge.is_set() or self.host.own.get('check', True):
                asked = self.nudge.is_set()
                self.nudge.clear()
                self.look(asked)
            self.nudge.wait(12 * 3600)

    def look(self, asked=False):
        if self.lock.locked():
            return
        try:
            with urllib.request.urlopen(urllib.request.Request(LIST, headers={'User-Agent': 'vox'}), timeout=30) as r:
                raw = r.read(100_000)
            m = opened(raw)
        except (OSError, ValueError) as e:
            if asked:
                print(f'· update: {type(e).__name__} {e}', flush=True)
                self.host.tell(looked='away')
            return
        if number(m['v']) < number(VERSION) or (m['v'] == VERSION and not STAGE) or KIND not in m['files']:
            self.host.tell(looked='newest', update=None)
            return
        self.found = (raw, m)
        self.host.tell(looked='', update={'v': m['v'], 'size': m['files'][KIND]['size'], 'stage': 'new', 'able': able()})

    def go(self):
        """버튼 하나로 끝까지."""
        if not self.found or not self.lock.acquire(blocking=False):
            return
        try:
            raw, m = self.found
            f = m['files'][KIND]
            if not able():
                self.show(stage='new')
                return
            self.show(stage='get', done=0, total=f['size'], why='')
            shutil.rmtree(DIR, ignore_errors=True)
            DIR.mkdir(parents=True)
            if shutil.disk_usage(DIR).free < f['size'] * 4 + 300_000_000:
                raise Stopped(L('There isn\'t enough free disk space for the update.', '업데이트를 받을 저장 공간이 모자라.'))
            file, shown, size = DIR / ('VOX-Setup.exe' if WINDOWS else 'vox.deb'), 0., 0
            with file.open('wb') as out:
                for part in fetch(f['url'], lambda a, b: None, f['sha256']):
                    size += len(part)
                    if size > f['size']:
                        raise Stopped(L('The file is not the one I expected, so I threw it away.', '내가 기다리던 파일이 아니라서 버렸어.'))
                    out.write(part)
                    if time.monotonic() - shown > .2:
                        shown = time.monotonic()
                        self.show(done=size)
            (DIR / 'update.json').write_bytes(raw)
            self.show(stage='ask', done=f['size'])
            self.windows(file, f) if WINDOWS else self.linux(file)
        except Stopped as e:
            self.show(stage='fail', why=str(e))
        except Exception as e:
            print(f'· update: {type(e).__name__} {e}', flush=True)
            self.show(stage='fail', why=L('The update didn\'t work. Your VOX is still the same as before.', '업데이트가 안 됐어. VOX는 전이랑 똑같아.'))
        finally:
            self.lock.release()

    def linux(self, file):
        """비밀번호를 물어보는 창은 시스템이 띄운다. 관리자 쪽 도우미가 서명을 한 번 더 확인한다."""
        r = subprocess.run(['pkexec', HELPER, str(DIR / 'update.json'), str(file)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
        print(r.stdout[-3000:], flush=True)
        if r.returncode == 126:
            raise Stopped(L('Okay, not now. Press it again whenever you like.', '알았어, 다음에 하자. 하고 싶을 때 다시 눌러 줘.'))
        if r.returncode:
            raise Stopped(L('The PC couldn\'t install it. The log says why.', 'PC가 설치를 못 했어. 이유는 기록에 있어.'))
        self.show(stage='restart')
        self.host.quit(then=['/usr/bin/vox'])

    def windows(self, file, f):
        """확인하고 나서 설치가 시작될 때까지 다른 프로그램이 파일을 바꾸지 못하게 붙잡고 있는다."""
        import ctypes
        from ctypes import wintypes
        k, shell = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('shell32')
        k.CreateFileW.restype, k.CreateFileW.argtypes = wintypes.HANDLE, [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        shell.ShellExecuteW.restype, shell.ShellExecuteW.argtypes = ctypes.c_void_p, [wintypes.HWND, *[wintypes.LPCWSTR] * 4, ctypes.c_int]
        handle = k.CreateFileW(str(file), 0x80000000, 1, None, 3, 0, None)       # 읽기만 함께 쓰게 해 준다
        if handle in (None, wintypes.HANDLE(-1).value):
            raise OSError(ctypes.get_last_error())
        try:
            with file.open('rb') as x:
                if hashlib.file_digest(x, 'sha256').hexdigest() != f['sha256']:
                    raise Stopped(L('The file is not the one I expected, so I threw it away.', '내가 기다리던 파일이 아니라서 버렸어.'))
            code = shell.ShellExecuteW(None, 'runas', str(file), '/S /UPDATE', str(DIR), 1) or 0
            if code == 5:
                raise Stopped(L('Okay, not now. Press it again whenever you like.', '알았어, 다음에 하자. 하고 싶을 때 다시 눌러 줘.'))
            if code <= 32:
                raise OSError(f'ShellExecute {code}')
        finally:
            k.CloseHandle(wintypes.HANDLE(handle))
        self.show(stage='restart')
        self.host.quit()                          # 자리를 비켜 준다. 다 되면 설치 프로그램이 다시 켠다


def helper(argv):
    """관리자 권한으로 돈다. 사용자 폴더에 있는 것은 아무것도 믿지 않고, 관리자만 만질 수 있는 곳에 베껴서 확인한 뒤 설치한다."""
    import tempfile
    with open(argv[0], 'rb') as f:
        m = opened(f.read(100_000))
    want = m['files']['deb']
    have = subprocess.run(['/usr/bin/dpkg-query', '-W', '-f=${Version}', 'vox'], stdout=subprocess.PIPE, text=True).stdout
    if number(m['v']) <= number(have):
        sys.exit(f'{m["v"]} is not newer than {have}')
    with tempfile.TemporaryDirectory(prefix='vox-update-', dir='/var/tmp') as d:
        file, digest, size = os.path.join(d, f'vox_{m["v"]}_amd64.deb'), hashlib.sha256(), 0
        with open(argv[1], 'rb') as a, open(file, 'xb') as b:
            while part := a.read(1 << 20):
                size += len(part)
                if size > want['size']:
                    sys.exit('too big')
                digest.update(part)
                b.write(part)
        if digest.hexdigest() != want['sha256']:
            sys.exit('wrong file')
        env = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'DEBIAN_FRONTEND': 'noninteractive', 'LC_ALL': 'C.UTF-8'}
        sys.exit(subprocess.run(['/usr/bin/apt-get', 'install', '-y', '--no-install-recommends', '-o', 'DPkg::Lock::Timeout=180', '-o', 'APT::Sandbox::User=root', file], env=env, cwd='/', stdin=subprocess.DEVNULL).returncode)
