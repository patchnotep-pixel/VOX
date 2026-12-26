"""택배: 폰에서 보낸 사진과 파일, PC에서 끌어다 준 파일을 잠깐 맡아 둔다.

폰에서 온 것은 VOX 폴더 안에 두었다가 하루 뒤나 대화를 지울 때 없앤다. PC에 있던 것은 자리만 기억하고 건드리지 않는다.
파일을 여는 일은 papers.py가 떨어진 프로그램에서 한다. 안에 적힌 글은 자료로만 쓰고, 무엇을 할지는 사용자가 한 말로만 정한다.
"""
import asyncio
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

from .desktop import ToolError
from .lang import L

# 파일을 여는 작은 프로그램. 윈도우의 VOX.exe는 -m으로만 다른 일을 하고, 켠 폴더의 파이썬 파일은 원래 안 본다
PAPERS = [sys.executable, '-m', 'vox.papers'] if sys.platform == 'win32' else [sys.executable, '-I', '-B', Path(__file__).with_name('papers.py')]
PIECE, BIG = 4 << 20, 1 << 30             # 폰이 한 번에 보내는 조각, 파일 하나의 크기
MOST, WAITING = 10, 40                    # 한 번에 줄 수 있는 개수, 맡아 둘 수 있는 개수
KEEP, NEAR = 86400, 1800                  # 맡아 두는 시간, "그 사진"이라고 하면 알아듣는 시간
QUIET = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}
OFFICE = {'.docx', '.docm', '.xlsx', '.xlsm', '.pptx', '.hwpx', '.odt', '.ods', '.odp', '.epub'}
PLAIN = {'image.jpg', 'image.jpeg', 'image.png', 'video.mov', 'trim.mov', 'file'}     # 아이폰이 이름 없는 것에 붙이는 이름


def tidy(name):
    """남이 지은 파일 이름을 그대로 써도 되는 이름으로."""
    name = unicodedata.normalize('NFC', name).replace('\\', '/').rsplit('/', 1)[-1]        # 애플 기기는 한글 이름을 자모로 풀어서 보낸다
    name = re.sub(r'[\x00-\x1f\x7f<>:"|?*\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]', '', name).strip(' .')
    stem, dot, end = name.rpartition('.')
    if not dot or len(end) > 12:
        stem, end = name, ''
    return (stem[:90].strip() or L('file', '파일')) + (f'.{end}' if end else '')


def kind(path, name):
    """이름만 믿지 않고 앞부분을 보고 정한다: photo, paper(읽을 수 있는 글), sound, film, folder, other."""
    if path.is_dir():
        return 'folder'
    with path.open('rb') as f:
        head = f.read(4096)
    end, brand = Path(name).suffix.lower(), head[8:12]
    if head[:3] == b'\xff\xd8\xff' or head[:8] == b'\x89PNG\r\n\x1a\n' or head[:4] in (b'GIF8', b'II*\0', b'MM\0*') or head[:2] == b'BM' and end == '.bmp' or head[:4] == b'RIFF' and brand == b'WEBP' or head[4:8] == b'ftyp' and brand in (b'heic', b'heix', b'hevc', b'mif1', b'msf1', b'avif', b'avis') or end == '.svg' and b'<svg' in head:
        return 'photo'
    if b'%PDF-' in head[:1024] or head[:4] == b'PK\3\4' and end in OFFICE or head[:4] == b'\xd0\xcf\x11\xe0' and end == '.hwp':
        return 'paper'
    if head[:3] == b'ID3' or head[:1] == b'\xff' and head[1:2] in (b'\xfb', b'\xf3', b'\xf2', b'\xf1', b'\xf9') or head[:4] in (b'fLaC', b'OggS') or head[:4] == b'RIFF' and brand == b'WAVE' or head[4:8] == b'ftyp' and (brand[:3] == b'M4A' or end in ('.m4a', '.m4b')):
        return 'sound'
    if head[4:8] == b'ftyp' or head[4:8] in (b'moov', b'mdat', b'wide', b'free') or head[:4] == b'\x1aE\xdf\xa3' or head[:4] == b'RIFF' and brand == b'AVI ':
        return 'film'
    if head[:2] in (b'\xff\xfe', b'\xfe\xff') or head and b'\0' not in head and sum(c < 9 or 13 < c < 32 and c != 27 for c in head) < len(head) * .02:
        return 'paper'
    return 'other'


def shape(jpeg):
    """작은 그림의 가로와 세로. 화면이 그림을 받기 전에 자리를 비워 두게 한다."""
    i = 2
    while i + 9 < len(jpeg) and jpeg[i] == 0xff:
        if jpeg[i + 1] in (0xc0, 0xc1, 0xc2):
            return [int.from_bytes(jpeg[i + 7:i + 9], 'big'), int.from_bytes(jpeg[i + 5:i + 7], 'big')]
        i += 2 + int.from_bytes(jpeg[i + 2:i + 4], 'big')
    return [4, 3]


class Parcel:
    def __init__(self, name, size, path, mine):
        self.id, self.name, self.size, self.path, self.mine = secrets.token_urlsafe(12), tidy(name), size, path, mine      # mine: VOX가 맡아 둔 복사본인지
        self.kind, self.pic, self.eyes = 'other', None, []       # 대화 창에 보일 작은 그림, 눈으로 볼 그림 파일들
        self.text, self.why, self.notes = None, None, None       # 꺼낸 글, 못 읽은 이유, 긴 글을 읽고 적어 둔 것
        self.at, self.got, self.busy, self.sent, self.phone, self.saved = time.monotonic(), 0, False, False, mine, None

    def card(self):
        """화면에 보일 만큼만. PC의 어디에 있는지는 알리지 않는다."""
        return {'id': self.id, 'name': self.name, 'size': self.size, 'kind': self.kind, 'pic': shape(self.pic) if self.pic else None}

    def called(self):
        """PC에 저장할 때의 이름. 폰에서 막 찍은 사진은 이름이 없어서 찍은 때로 부른다."""
        if self.name.lower() not in PLAIN:
            return self.name
        what = {'photo': L('Photo', '사진'), 'film': L('Video', '동영상')}.get(self.kind, L('File', '파일'))
        return f'{what} {time.strftime("%Y-%m-%d %H.%M.%S")}{Path(self.name).suffix.lower()}'


class Parcels:
    def __init__(self, home):
        self.home, self.all, self.lock = home / 'parcels', {}, threading.Lock()
        shutil.rmtree(self.home, ignore_errors=True)             # 지난번에 켰을 때 맡아 둔 것

    # ------------------------------------------------ 폰에서 조각으로 받기
    def begin(self, name, size):
        self.clean()
        if not isinstance(name, str) or type(size) is not int or size < 0:
            raise ValueError
        if size > BIG:
            raise ToolError(L('That file is over 1 GB, so I can\'t take it.', '1GB가 넘는 파일은 못 받아.'))
        if not size:
            raise ToolError(L('That file is empty.', '빈 파일이야.'))
        if len(self.all) >= WAITING:
            raise ToolError(L('I\'m holding too many files. Start a new chat and I\'ll let go of them.', '맡아 둔 파일이 너무 많아. 새 대화를 시작하면 비울게.'))
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if shutil.disk_usage(self.home).free < size + sum(p.size - p.got for p in self.all.values() if p.mine) + (1 << 30):
            raise ToolError(L('This PC doesn\'t have enough free disk space for that file.', 'PC에 그 파일을 받을 자리가 모자라.'))
        p = Parcel(name, size, None, True)
        p.path = self.folder(p) / 'it'
        p.path.touch(0o600)
        self.all[p.id] = p
        return p

    def folder(self, p):
        d = self.home / p.id
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        return d

    def write(self, p, data):
        with p.path.open('r+b') as f:
            f.seek(p.got)
            f.write(data)
        p.got += len(data)

    # ------------------------------------------------ PC에 있던 파일
    def adopt(self, paths, mine=False):
        """끌어다 준 파일들. 폴더째로 줘도 된다."""
        self.clean()
        out = []
        for path in map(Path, paths[:MOST]):
            try:
                path = path.resolve(strict=True)
                if not (path.is_file() or path.is_dir()):
                    continue
                p = Parcel(path.name, path.stat().st_size if path.is_file() else 0, path, False)
                if mine:                                         # 붙여넣은 그림처럼 VOX가 잠깐 만든 파일은 가져온다
                    p.mine, p.path = True, self.folder(p) / 'it'            # phone은 False로 남는다
                    shutil.move(path, p.path)
                    if path.parent.name.startswith('vox-'):
                        path.parent.rmdir()
                p.got = p.size
                self.look(p)
            except OSError:
                continue
            self.all[p.id] = p
            out.append(p)
        while len(self.all) > WAITING:
            self.drop(next(iter(self.all)))
        return out

    # ------------------------------------------------ 열어 보기
    def run(self, *args, timeout=45):
        """떨어진 프로그램 하나. (종료 코드, 나온 것)"""
        try:
            r = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout, cwd=self.home, **QUIET)
            return r.returncode, r.stdout
        except (OSError, subprocess.SubprocessError):
            return -1, b''

    def look(self, p):
        """다 받았다. 무엇인지 보고 작은 그림을 만들어 둔다."""
        p.kind, d = kind(p.path, p.name), self.folder(p)
        if p.kind == 'photo':
            if self.run(*PAPERS, p.path, d / 'eye.jpg', d / 'pic.jpg')[0]:
                p.kind = 'other'
                return
            p.eyes = [d / 'eye.jpg']
        elif p.kind == 'paper' and (exe := shutil.which('pdftoppm')) and self.pdf(p):
            self.run(exe, '-singlefile', '-jpeg', '-scale-to', 400, '-l', 1, p.path, d / 'pic', timeout=12)
        if (d / 'pic.jpg').exists():
            p.pic = (d / 'pic.jpg').read_bytes()

    @staticmethod
    def pdf(p):
        with p.path.open('rb') as f:
            return b'%PDF-' in f.read(1024)

    def read(self, p):
        """글을 꺼낸다. 글자가 없는 PDF(스캔한 것)는 쪽을 그림으로 만들어 눈으로 본다. 못 읽으면 ToolError."""
        with self.lock:
            if p.why:
                raise ToolError(p.why)
            if p.text is not None or p.eyes:
                return p.text or ''
            if p.kind == 'folder':
                items = sorted((x for x in p.path.iterdir() if not x.name.startswith('.')), key=lambda x: x.name.lower())
                p.text = L(f'This is a folder with {len(items)} items:\n', f'항목 {len(items)}개가 든 폴더:\n') + '\n'.join(x.name + ('/' if x.is_dir() else '') for x in items[:300])
                return p.text
            code, out = self.run(*PAPERS, p.path) if p.kind == 'paper' else (4, b'')
            if not code:
                p.text = out.decode('utf-8', 'replace')
                return p.text
            if code == 3 and self.pdf(p) and (exe := shutil.which('pdftoppm')):
                self.run(exe, '-jpeg', '-scale-to', 1400, '-l', 4, p.path, self.folder(p) / 'page', timeout=30)
                p.eyes = sorted(self.folder(p).glob('page*.jpg'))[:4]
                if p.eyes:
                    return ''
            p.why = {2: L(f'"{p.name}" is locked with a password, so I can\'t read it.', f'"{p.name}"에 암호가 걸려 있어서 못 읽어.'),
                     3: L(f'"{p.name}" has no text in it.', f'"{p.name}"에는 글이 없어.'),
                     4: L(f'I can\'t look inside "{p.name}" yet. I can still save it or open it.', f'"{p.name}" 같은 파일은 아직 안을 못 봐. 저장하거나 여는 건 할 수 있어.')}.get(
                         code, L(f'"{p.name}" didn\'t open. It may be damaged.', f'"{p.name}"이(가) 안 열려. 망가진 파일 같아.'))
            raise ToolError(p.why)

    # ------------------------------------------------ 꺼내고 버리기
    def pick(self, ids):
        """폰이나 PC 화면이 말한 번호의 것들. 다 받은 것만."""
        out = []
        for i in ids[:MOST] if isinstance(ids, list) else ():
            p = self.all.get(i) if isinstance(i, str) else None
            if p and p.got == p.size and not p.busy and p not in out:
                out.append(p)
        return out

    def unsent(self):
        """폰에서 올려 두고 아직 보내지 않은 것."""
        return [p for p in self.all.values() if p.phone and not p.sent and p.got == p.size and not p.busy][-MOST:]

    def loose(self):
        """그중 방금 올린 것. 보내지 않은 채 말로 물으면 이것 이야기다."""
        return [p for p in self.unsent() if time.monotonic() - p.at < 600]

    def recent(self):
        """조금 전에 이야기한 것들. 마지막에 함께 준 묶음."""
        used = [p for p in self.all.values() if p.sent and time.monotonic() - p.at < NEAR]
        last = max((p.at for p in used), default=0)
        return [p for p in used if last - p.at < 2]

    def use(self, files):
        now = time.monotonic()
        for p in files:
            p.at, p.sent = now, True

    def drop(self, ident):
        p = self.all.pop(ident, None)
        if p:
            shutil.rmtree(self.home / p.id, ignore_errors=True)

    def clean(self):
        for p in list(self.all.values()):
            if time.monotonic() - p.at > (KEEP if p.sent else 7200):
                self.drop(p.id)

    def clear(self):
        """대화를 지웠다."""
        for i in list(self.all):
            self.drop(i)


async def finish(parcels, p):
    """마지막 조각까지 왔다."""
    p.busy = True
    try:
        await asyncio.to_thread(parcels.look, p)
    finally:
        p.busy, p.at = False, time.monotonic()
    os.utime(p.path)
    return p.card()
