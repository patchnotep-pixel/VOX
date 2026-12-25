"""업데이트 파일이 정말 VOX 개발자가 만든 것인지 확인한다. 관리자 권한으로 도는 설치 도우미도 이 파일을 쓰므로 파이썬에 들어 있는 것만 쓴다."""
import base64
import hashlib
import json
import re

KEY = 'OEq50cBestxDFitgAN5KEEem0s6te/2B0LN1i0B2cF0='                            # 공개 열쇠. 짝이 되는 비밀 열쇠는 개발자만 가지고 있다
HEAD = b'vox-update-1\n'

# ------------------------------------------------ Ed25519 서명 확인 (RFC 8032)
P, Q = 2 ** 255 - 19, 2 ** 252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P


def _point(b):
    y = int.from_bytes(b, 'little')
    sign, y = y >> 255, y & (1 << 255) - 1
    if y >= P:
        return None
    xx = (y * y - 1) * pow(D * y * y + 1, P - 2, P) % P
    x = pow(xx, (P + 3) // 8, P)
    if (x * x - xx) % P:
        x = x * pow(2, (P - 1) // 4, P) % P
    if (x * x - xx) % P or not x and sign:
        return None
    x = P - x if x & 1 != sign else x
    return x, y, 1, x * y % P


def _add(a, b):
    e, f = (a[1] - a[0]) * (b[1] - b[0]) % P, (a[1] + a[0]) * (b[1] + b[0]) % P
    g, h = 2 * a[3] * b[3] * D % P, 2 * a[2] * b[2] % P
    s, t, u, v = f - e, h - g, h + g, f + e
    return s * t % P, u * v % P, t * u % P, s * v % P


def _times(n, a):
    out = (0, 1, 1, 0)
    while n:
        if n & 1:
            out = _add(out, a)
        a, n = _add(a, a), n >> 1
    return out


BASE = _point(bytes([0x58]) + b'\x66' * 31)


def good(key, sig, data):
    """key(32바이트)로 만든 서명(64바이트)이 data에 맞으면 True."""
    if len(key) != 32 or len(sig) != 64 or not (a := _point(key)):
        return False
    s = int.from_bytes(sig[32:], 'little')
    if s >= Q:
        return False
    k = int.from_bytes(hashlib.sha512(sig[:32] + key + data).digest(), 'little') % Q
    x, y, z, _ = _add(_times(s, BASE), _times(k, (P - a[0], a[1], 1, P - a[3])))
    z = pow(z, P - 2, P)
    x, y = x * z % P, y * z % P
    return (y | (x & 1) << 255).to_bytes(32, 'little') == sig[:32]


# ------------------------------------------------ 업데이트 안내문
def number(v):
    return tuple(int(n) for n in v.split('.')) if isinstance(v, str) and re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}', v) else (0, 0, 0)


def opened(raw):
    """서명이 맞는 안내문이면 {'v', 'files': {종류: {'url', 'size', 'sha256'}}, 'text'}, 아니면 ValueError."""
    try:
        box = json.loads(raw)
        text = box['signed'].encode()
        if not good(base64.b64decode(KEY), base64.b64decode(box['sig'], validate=True), HEAD + text):
            raise ValueError('signature')
        m = json.loads(text)
        for f in m['files'].values():
            if not (f['url'].startswith('https://') and 0 < f['size'] < 2_000_000_000 and re.fullmatch('[0-9a-f]{64}', f['sha256'])):
                raise ValueError('file')
        if number(m['v']) == (0, 0, 0):
            raise ValueError('version')
        return m
    except (KeyError, TypeError, AttributeError, RecursionError) as e:
        raise ValueError(str(e)) from None
