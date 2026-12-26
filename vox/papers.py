"""파일 안의 글과 사진을 꺼낸다. 남이 만든 파일을 여는 일이라 VOX와 떨어진 작은 프로그램으로 돌린다.

python -I papers.py <파일>                     글은 표준 출력으로 나오고, 쪽 사이에는 \\f가 들어간다
python -I papers.py <사진> <볼 것> <작은 것>    사진을 바로 세우고 줄여서 JPEG 두 장으로 만든다
못 읽으면 종료 코드로 이유를 알린다. 글을 꺼내는 데는 파이썬 기본 기능만 쓴다. (PDF는 pypdfium2가 있으면 그것으로, 없으면 poppler의 pdftotext로)
"""
import html
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib

LOCKED, EMPTY, UNKNOWN = 2, 3, 4          # 암호가 걸림, 글이 없음, 모르는 형식
MOST, LONG, PAGES = 60_000_000, 600_000, 300      # 조각 하나의 크기, 꺼낼 글자 수, 읽을 쪽 수

TOKEN = re.compile(r'<(/?)(?:[\w.-]+:)?([\w.-]+)[^<>]*?(/?)>|([^<]+)')


class Locked(Exception):
    pass


def pick(xml, words, after):
    """XML에서 words 태그 안의 글만. after는 어떤 태그가 끝날 때 붙일 글자."""
    out, deep = [], 0
    for m in TOKEN.finditer(xml):
        close, tag, alone, text = m.groups()
        if text is not None:
            if deep:
                out.append(html.unescape(text))
            continue
        if tag in words and not alone:
            deep = max(0, deep + (-1 if close else 1))
        if (close or alone) and tag in after:
            out.append(after[tag])
    return ''.join(out)


def parts(z, pattern):
    """zip 안에서 이름이 맞는 조각들을 번호 순서로."""
    found = [i for i in z.infolist() if re.fullmatch(pattern, i.filename)]
    for i in sorted(found, key=lambda i: [int(n) for n in re.findall(r'\d+', i.filename)]):
        if i.flag_bits & 1:
            raise Locked
        if i.file_size < MOST:
            yield z.read(i).decode('utf-8', 'replace')


ROWS = {'tc': ' | ', 'tr': '\n', 'tab': '\t', 'br': '\n', 'cr': '\n'}


def word(z):
    return ''.join(pick(x, {'t'}, {**ROWS, 'p': '\n'}) for x in parts(z, r'word/(document|footnotes|endnotes)\.xml'))


def hangul_zip(z):
    if any('encryption-data' in x for x in parts(z, r'META-INF/manifest\.xml')):
        raise Locked
    return ''.join(pick(x, {'t'}, {**ROWS, 'lineBreak': '\n', 'p': '\n'}) for x in parts(z, r'Contents/section\d+\.xml'))


def slides(z):
    return '\f'.join(pick(x, {'t'}, {**ROWS, 'p': '\n'}) for x in parts(z, r'ppt/slides/slide\d+\.xml'))


def sheets(z):
    shared = [pick(s, {'t'}, {}) for x in parts(z, r'xl/sharedStrings\.xml') for s in re.findall(r'<si>(.*?)</si>', x, re.S)]
    names = [html.unescape(n) for x in parts(z, r'xl/workbook\.xml') for n in re.findall(r'<sheet\b[^>]*?\bname="([^"]*)"', x)]
    out = []
    for n, x in enumerate(parts(z, r'xl/worksheets/sheet\d+\.xml')):
        rows = [f'[{names[n]}]'] if n < len(names) else []
        for row in re.findall(r'<row\b[^>]*>(.*?)</row>', x, re.S):
            cells = []
            for how, body in re.findall(r'<c\b([^>]*?)(?:/>|>(.*?)</c>)', row, re.S):
                v = re.search(r'<v>(.*?)</v>', body, re.S)
                v = html.unescape(v[1]) if v else pick(body, {'t'}, {})
                cells.append(shared[int(v)] if 't="s"' in how and v.isdigit() and int(v) < len(shared) else v)
            if any(cells):
                rows.append(' | '.join(cells))
        out.append('\n'.join(rows))
    return '\f'.join(out)


def flat(xml):
    """웹 페이지나 오픈도큐먼트처럼 글과 태그가 섞인 것."""
    xml = re.sub(r'<(script|style|head)\b.*?</\1\s*>', ' ', xml, flags=re.S | re.I)
    xml = re.sub(r'<(?:/(?:text:p|text:h|p|div|h[1-6]|li|tr|table:table-row|section|article)|br\s*/?|text:line-break/)\s*>', '\n', xml, flags=re.I)
    xml = re.sub(r'</(?:td|th|table:table-cell)\s*>', ' | ', xml, flags=re.I)
    return html.unescape(re.sub(r'<[^<>]*>', '', xml))


def book(z):
    return '\f'.join(flat(x) for x in parts(z, r'.*\.x?html?'))


def zipped(path):
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        kind = z.read('mimetype')[:80] if 'mimetype' in names and z.getinfo('mimetype').file_size < 200 else b''
        if 'word/document.xml' in names:
            return word(z)
        if 'xl/workbook.xml' in names:
            return sheets(z)
        if 'ppt/presentation.xml' in names:
            return slides(z)
        if b'hwp+zip' in kind or 'Contents/section0.xml' in names:
            return hangul_zip(z)
        if b'opendocument' in kind:
            return ''.join(flat(x) for x in parts(z, r'content\.xml'))
        if b'epub' in kind:
            return book(z)
    return None


# ---------------------------------------------------------------- 한글(HWP 5): 옛 오피스와 같은 그릇(OLE) 안에 눌러 담은 글
class Ole:
    def __init__(self, b):
        self.b = b
        big, small = struct.unpack_from('<HH', b, 30)
        fats, top, _, self.cut, mini, _, more, _ = struct.unpack_from('<8I', b, 44)
        if big not in (9, 12) or small != 6:
            raise ValueError
        self.size = 1 << big
        table, seen = list(struct.unpack_from('<109I', b, 76)), 0
        while more < 0xfffffffa and seen < 4096:            # 큰 파일은 자리표가 이어진다
            s = struct.unpack(f'<{self.size // 4}I', self.sector(more))
            table, more, seen = table + list(s[:-1]), s[-1], seen + 1
        self.fat = [n for i in table[:fats] if i < 0xfffffffa for n in struct.unpack(f'<{self.size // 4}I', self.sector(i))]
        folder = self.chain(top)
        self.items = [folder[i:i + 128] for i in range(0, len(folder) - 127, 128)]
        self.small = self.chain(struct.unpack_from('<I', self.items[0], 116)[0])
        raw = self.chain(mini) if mini < 0xfffffffa else b''
        self.mini = struct.unpack(f'<{len(raw) // 4}I', raw[:len(raw) // 4 * 4])
        self.files = {}
        self.walk(struct.unpack_from('<I', self.items[0], 76)[0], '')

    def sector(self, i):
        s = self.b[(i + 1) * self.size:(i + 2) * self.size]
        return s + b'\0' * (self.size - len(s))

    def chain(self, i, fat=None):
        out, left = [], len(self.fat) + 1
        while i < 0xfffffffa and i < len(self.fat) and left:
            out.append(self.sector(i))
            i, left = self.fat[i], left - 1
        return b''.join(out)

    def walk(self, top, path):
        todo, seen = [(top, path)], set()
        while todo:
            i, path = todo.pop()
            if i >= len(self.items) or i in seen:
                continue
            seen.add(i)
            e = self.items[i]
            n, kind = struct.unpack_from('<HB', e, 64)
            left, right, child = struct.unpack_from('<3I', e, 68)
            name = path + e[:max(0, min(64, n) - 2)].decode('utf-16-le', 'replace')
            todo += [(left, path), (right, path)]
            if kind == 1:
                todo.append((child, name + '/'))
            elif kind == 2:
                self.files[name] = struct.unpack_from('<II', e, 116)

    def read(self, name):
        start, size = self.files[name]
        if size >= self.cut:
            return self.chain(start)[:size]
        out, left = [], len(self.mini) + 1
        while start < len(self.mini) and left:
            out.append(self.small[start * 64:start * 64 + 64])
            start, left = self.mini[start], left - 1
        return b''.join(out)[:size]


def paragraphs(b):
    """한글의 본문 조각에서 글만. 글자 사이에 표나 그림 같은 것의 자리가 8글자짜리 표시로 끼어 있다."""
    out, at = [], 0
    while at + 4 <= len(b):
        head, = struct.unpack_from('<I', b, at)
        at += 4
        tag, size = head & 0x3ff, head >> 20
        if size == 0xfff:
            size, = struct.unpack_from('<I', b, at)
            at += 4
        if tag == 67:
            line, i = b[at:at + size], 0
            while i + 1 < len(line):
                c = line[i] | line[i + 1] << 8
                if c > 31:
                    j = i
                    while j + 1 < len(line) and (line[j] | line[j + 1] << 8) > 31:
                        j += 2
                    out.append(line[i:j].decode('utf-16-le', 'replace'))
                    i = j
                    continue
                out.append('\t' if c == 9 else '\n' if c == 10 else ' ' if c in (24, 30, 31) else '')
                i += 2 if c in (0, 10, 13) or c > 23 else 16
            out.append('\n')
        at += size
    return ''.join(out)


def hangul(b):
    o = Ole(b)
    if 'FileHeader' not in o.files:
        return None
    head = o.read('FileHeader')
    if not head.startswith(b'HWP Document File'):
        return None
    flags, = struct.unpack_from('<I', head, 36)
    if flags & 2:
        raise Locked
    names = sorted((n for n in o.files if re.fullmatch(r'BodyText/Section\d+', n)), key=lambda n: int(n[16:]))
    out = []
    for n in names if not flags & 4 else ():               # 배포용 문서는 본문이 잠겨 있어서 미리보기 글만 읽는다
        b = o.read(n)
        out.append(paragraphs(zlib.decompressobj(-15).decompress(b, MOST) if flags & 1 else b))
    text = '\f'.join(out)
    return text if text.strip() or 'PrvText' not in o.files else o.read('PrvText').decode('utf-16-le', 'replace')


# ---------------------------------------------------------------- PDF
def pdf(path):
    try:
        import pypdfium2
    except ImportError:
        pypdfium2 = None
    if pypdfium2:
        try:
            doc = pypdfium2.PdfDocument(path)
        except pypdfium2.PdfiumError as e:
            if 'password' in str(e).lower():
                raise Locked from e
            raise
        return '\f'.join(doc[i].get_textpage().get_text_bounded() for i in range(min(len(doc), PAGES)))
    exe = shutil.which('pdftotext')
    if not exe:
        return None
    r = subprocess.run([exe, '-enc', 'UTF-8', '-l', str(PAGES), path, '-'], capture_output=True, stdin=subprocess.DEVNULL)
    if r.returncode and b'assword' in r.stderr:
        raise Locked
    if r.returncode and not r.stdout:
        raise ValueError
    return r.stdout.decode('utf-8', 'replace')


# ---------------------------------------------------------------- 그냥 글
def plain(b):
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return b.decode('utf-16', 'replace')
    if b'\0' in b[:8192]:
        return None
    for enc in ('utf-8-sig', 'cp949'):
        for cut in range(4):                                # 끝이 글자 중간에서 잘렸을 수 있다
            try:
                return b[:len(b) - cut].decode(enc)
            except UnicodeDecodeError:
                pass
    return b.decode('utf-8', 'replace') if sum(c > 127 for c in b[:4000]) < 400 else None


def read(path):
    """글. 읽을 수 없는 형식이면 None."""
    with open(path, 'rb') as f:
        head = f.read(8)
        if head.startswith(b'%PDF'):
            return pdf(path)
        if head.startswith(b'PK\3\4'):
            return zipped(path)
        f.seek(0)
        b = f.read(MOST)
    if head == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        return hangul(b)
    text = plain(b[:4_000_000])
    if text and re.match(r'\s*(<!doctype html|<html)', text[:400], re.I):
        return flat(text)
    if text and text.startswith('{\\rtf'):
        text = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes.fromhex(m[1]).decode('cp1252', 'replace'), re.sub(r'\\u(-?\d+) ?\??', lambda m: chr(int(m[1]) % 65536), text))
        return re.sub(r'\{\\\*[^{}]*\}|\\[a-z]+-?\d* ?|[{}]', '', re.sub(r'\\(par|line)\b ?', '\n', text))
    return text


def tidy(text):
    """빈칸과 빈 줄이 길게 이어지면 줄인다."""
    text = re.sub(r'[\x00-\x08\x0b\x0e-\x1f\x7f\u200b\ufeff]', '', text.replace('\r\n', '\n').replace('\r', '\n'))
    text = re.sub(r'\n[ \t]*\| ', ' | ', re.sub(r'[ \t\u00a0]{3,}', '  ', text))      # 표의 칸마다 줄이 바뀌지 않게
    return re.sub(r'(?:[ \t]*\n){3,}', '\n\n', text).strip(' \n\t')


# ---------------------------------------------------------------- 사진
def photo(path, eye, pic):
    """눈(화면 보는 모델)이 볼 크기와 대화 창에 보일 크기로. 폰 사진에 들어 있는 찍은 자리 같은 것은 따라가지 않는다."""
    from PIL import Image, ImageOps
    try:
        im = Image.open(path)
        im.draft('RGB', (1600, 1600))                      # 아주 큰 사진도 메모리를 조금만 쓰게
        im = ImageOps.exif_transpose(im)
    except (OSError, ValueError):                           # Pillow가 모르는 형식(HEIC 등)은 데스크톱의 그림 읽는 기능에 맡긴다
        import gi
        gi.require_version('GdkPixbuf', '2.0')
        from gi.repository import GdkPixbuf
        b = GdkPixbuf.Pixbuf.new_from_file(path).apply_embedded_orientation()
        im = Image.frombytes('RGBA' if b.get_has_alpha() else 'RGB', (b.get_width(), b.get_height()), b.get_pixels(), 'raw', 'RGBA' if b.get_has_alpha() else 'RGB', b.get_rowstride())
    if im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info:
        im = im.convert('RGBA')
        im = Image.alpha_composite(Image.new('RGBA', im.size, '#fff'), im)
    im = im.convert('RGB')
    for size, quality, to in ((1600, 88, eye), (400, 78, pic)):
        im.thumbnail((size, size), Image.LANCZOS)
        im.save(to, 'JPEG', quality=quality)


def main(path, *pictures):
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (1 << 31, 1 << 31))
        resource.setrlimit(resource.RLIMIT_CPU, (40, 40))
    if pictures:
        photo(path, *pictures)
        return 0
    try:
        text = read(path)
    except Locked:
        return LOCKED
    if text is None:
        return UNKNOWN
    text = tidy(text)
    if not text.strip('\f \n'):
        return EMPTY
    sys.stdout.buffer.write(text[:LONG].encode('utf-8', 'replace'))
    sys.stdout.buffer.flush()
    return 0


if __name__ == '__main__':
    code = 1
    try:
        code = main(*sys.argv[1:4])
    except Exception as e:                                  # noqa: BLE001 — 망가진 파일이다. 이유는 부른 쪽이 종료 코드로 안다
        print(type(e).__name__, file=sys.stderr)
    finally:
        sys.stdout.flush()
        os._exit(code)
