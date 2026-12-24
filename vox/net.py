"""인터넷 접속 계층: 주소 판별, 인증서, 포트.

- 1234 : HTTPS. 같은 포트에 http:// 로 들어오면 https:// 로 넘겨 준다.
         (Safari는 주소창에 '1.2.3.4:1234'만 치면 http로 먼저 접속한다.)
- 80   : Let's Encrypt 확인 파일과 https 이동만 처리한다. PIN이나 명령은 받지 않는다.
"""
import asyncio
import datetime as dt
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

from aiohttp import web
from cryptography import x509
from . import acme, upnp
from .lang import L

PORT = int(os.getenv('VOX_PORT', '1234'))
ACME_PORT = 80
RENEW_BEFORE = dt.timedelta(days=3)   # IP 인증서 수명은 약 6일
CGNAT = ipaddress.ip_network('100.64.0.0/10')
SKIP_IF = ('lo', 'docker', 'br-', 'veth', 'virbr', 'lxd', 'tun', 'tap', 'wg', 'tailscale')


# ---------------------------------------------------------------- 주소 판별
def _get(url, timeout=6):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={'User-Agent': 'curl/8'})
    with opener.open(req, timeout=timeout) as r:
        return r.read(2048).decode('utf-8', 'replace').strip()


def is_public(addr):
    try:
        ip = ipaddress.IPv4Address(addr)
        return ip.is_global and not ip.is_multicast
    except ValueError:
        return False


def local_addresses():
    if sys.platform == 'win32':
        import psutil
        up = psutil.net_if_stats()
        return [a.address for name, found in psutil.net_if_addrs().items() if name in up and up[name].isup for a in found if a.family == socket.AF_INET and not a.address.startswith(('127.', '169.254.'))]
    out = subprocess.run(['ip', '-j', '-4', 'addr', 'show', 'up'], capture_output=True, timeout=5).stdout
    return [a['local'] for d in json.loads(out or b'[]') if not d['ifname'].startswith(SKIP_IF)
            for a in d['addr_info'] if not a['local'].startswith('169.254.')]


def route_address():
    """기본 경로로 나갈 때 쓰는 이 PC의 주소. 패킷은 보내지 않는다."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('192.0.2.1', 9))
            return s.getsockname()[0]
        except OSError:
            return None


def public_address():
    for url in ('https://api.ipify.org', 'https://checkip.amazonaws.com', 'https://ipv4.icanhazip.com'):
        try:
            value = _get(url)
            if is_public(value):
                return value
        except (OSError, ValueError):
            pass
    return None


class Route:
    """이 PC까지 인터넷에서 어떻게 들어올 수 있는지."""

    def __init__(self):
        self.lan = route_address()
        self.local = local_addresses()
        self.public = public_address()
        if not self.public and is_public(self.lan):
            self.public = self.lan
        if not self.public:
            self.kind = 'offline'
        elif self.public in self.local:
            self.kind = 'direct'
        elif self.lan and ipaddress.ip_address(self.lan) in CGNAT:
            self.kind = 'cgnat'
        else:
            self.kind = 'nat'
        self.router_wan = self.router = self.taken = None

    def map_ports(self):
        """공유기(UPnP)에 포트 전달을 요청한다. 되면 True. 이미 되어 있으면 그대로 둔다."""
        if self.kind != 'nat':
            return False
        try:
            self.router = self.router or upnp.find(self.lan)
            if not self.router:
                return False
            self.router_wan = self.router.outside()
            if self.router_wan != self.public:      # 공유기 위에 NAT가 하나 더 있다
                self.kind = 'cgnat'
                return False
            self.taken = None
            for port in (ACME_PORT, PORT):
                found = self.router.rule(port)
                if found and found[:2] != (self.lan, port):
                    # 다른 기기가 쓰는 규칙은 건드리지 않는다. 이 PC의 내부 주소가 바뀌기 전에 VOX가 만든 것이면 새 주소로 고친다.
                    if found[2] != 'VOX' or answers(*found[:2]):
                        self.taken = port, found[0]
                        return False
                    self.router.close(port)
                    found = None
                if not found:
                    self.router.open(port, self.lan)
            return True
        except (upnp.Refused, OSError, ValueError, http.client.HTTPException):
            self.router = None                      # 공유기가 다시 켜지면 주소가 달라질 수 있으니 다음에는 새로 찾는다
            return False

    def unmap(self):
        """VOX가 꺼지면 공유기에 열어 둔 문도 닫는다."""
        try:
            for port in (ACME_PORT, PORT):
                if self.router and self.router.rule(port) == (self.lan, port, 'VOX'):
                    self.router.close(port)
        except (upnp.Refused, OSError, ValueError, http.client.HTTPException):
            pass

    def advice(self):
        if self.kind == 'offline':
            return [L('I can\'t find an internet connection. Check the cable or Wi-Fi.', '인터넷 연결을 확인하지 못했어. 랜선이나 와이파이를 확인해 줘.')]
        if self.kind == 'cgnat':
            return [L('Your internet provider (or an upstream router) shares one public IP address among several customers. (CGNAT/double NAT)', '통신사(또는 상위 공유기)가 공인 IP 하나를 여럿이 나눠 쓰게 하고 있어. (CGNAT/이중 NAT)'),
                    L(f'  This PC {self.lan}  /  outside of the router {self.router_wan or "unknown"}  /  seen from the internet {self.public}', f'  이 PC {self.lan}  /  공유기 바깥 {self.router_wan or "확인 불가"}  /  인터넷에서 보이는 주소 {self.public}'),
                    L('There is no way into this PC from outside, so no program can be reached by IP address.', '이 상태에선 바깥에서 이 PC로 들어올 길이 없어서, 어떤 프로그램도 IP 주소로는 접속할 수 없어.'),
                    L('The easiest fix: call your provider and ask for a public IP address. (If there is a second router above yours, set the upper one to bridge mode.)', '가장 간단한 해결: 통신사에 전화해서 "공인 IP로 바꿔 줘"라고 요청해. (공유기 위에 공유기가 또 있으면 위쪽을 브리지 모드로)')]
        if self.kind == 'nat':
            if self.taken:
                return [L(f'The router already sends port {self.taken[0]} to another device ({self.taken[1]}). Remove that rule in the router settings, or turn off VOX there.', f'공유기가 {self.taken[0]}번 포트를 이미 다른 기기({self.taken[1]})로 보내고 있어. 공유기 설정에서 그 규칙을 지우거나, 거기서 켜 둔 VOX를 꺼 줘.')]
            return [L('Automatic router setup (UPnP) didn\'t work, so set this up once by hand. Router admin page → port forwarding:', '공유기 자동 설정(UPnP)이 안 돼서 직접 한 번만 설정해 줘. 공유기 관리 화면 → 포트포워딩:'),
                    L(f'  External TCP {PORT}  →  {PORT} on {self.lan}', f'  외부 TCP {PORT}  →  {self.lan} 의 {PORT}'),
                    L(f'  External TCP {ACME_PORT}    →  {ACME_PORT} on {self.lan}   (to get and renew the certificate)', f'  외부 TCP {ACME_PORT}    →  {self.lan} 의 {ACME_PORT}   (인증서 발급과 자동 갱신용)')]
        return []


def answers(host, port, wait=2):
    """그 주소에 지금 누가 있나."""
    try:
        with socket.create_connection((host, port), wait):
            return True
    except OSError:
        return False


def reachable(port):
    """외부 서버가 이 주소의 포트에 실제로 접속해 보게 한다. True/False/None(확인 불가)."""
    try:
        return bool(json.loads(_get(f'https://ifconfig.co/port/{port}', 12))['reachable'])
    except (OSError, ValueError, KeyError):
        return None


# ---------------------------------------------------------------- 인증서
class Certificate:
    """공인 IP용 Let's Encrypt 인증서. 아이폰에 설치할 것이 없다."""

    def __init__(self, home, addr):
        self.addr = addr
        self.base = Path(home) / 'tls'
        self.webroot = self.base / 'webroot'
        (self.webroot / '.well-known/acme-challenge').mkdir(parents=True, exist_ok=True)
        self.chain, self.key = self.base / addr / 'chain.pem', self.base / addr / 'key.pem'
        live = self.base / 'config/live' / ('vox-' + addr)          # 3.x가 certbot으로 받아 둔 것
        self.old = live / 'fullchain.pem', live / 'privkey.pem'
        self.server = os.getenv('VOX_ACME', 'https://acme-v02.api.letsencrypt.org/directory')
        self.context = None
        self.expires = None
        self.log = self.base / 'tries.json'

    # 인증기관은 한 시간에 다섯 번 실패하면 한동안 받아 주지 않는다. 그 전에 스스로 멈춘다. VOX를 껐다 켜도 이어서 센다.
    def _tries(self):
        try:
            data = json.loads(self.log.read_text())
            return [float(t) for t in data['failed'] if 0 <= time.time() - t < 3600], float(data['until'])
        except (OSError, ValueError, KeyError, TypeError):
            return [], 0.

    def _failed(self, kind):
        failed, until = self._tries()
        if kind == 'rateLimited':
            until = time.time() + 3600
        elif kind != 'offline':
            failed = [*failed, time.time()]
        self.log.write_text(json.dumps({'failed': failed, 'until': until}))

    def hold(self):
        """인증기관에 다시 물어봐도 될 때까지 남은 초."""
        failed, until = self._tries()
        return max(0, min(until - time.time(), 3600), failed[-4] + 3600 - time.time() if len(failed) >= 4 else 0)

    def failed_lately(self, seconds=1200):
        failed, _ = self._tries()
        return bool(failed) and time.time() - failed[-1] < seconds

    def load(self):
        """디스크의 인증서가 쓸 만하면 불러온다."""
        return self._load(self.chain, self.key) or self._load(*self.old)

    def _load(self, chain, key):
        try:
            leaf = x509.load_pem_x509_certificate(chain.read_bytes())
            names = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            if ipaddress.ip_address(self.addr) not in names.get_values_for_type(x509.IPAddress):
                return False
            if leaf.not_valid_after_utc <= dt.datetime.now(dt.timezone.utc):
                return False
            if self.context is None:
                self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                self.context.minimum_version = ssl.TLSVersion.TLSv1_2
            self.context.load_cert_chain(chain, key)   # 갱신된 인증서도 새 연결부터 바로 적용
            self.expires = leaf.not_valid_after_utc
            return True
        except (OSError, ValueError, x509.ExtensionNotFound):
            return False

    def due(self):
        return not self.expires or self.expires - dt.datetime.now(dt.timezone.utc) < RENEW_BEFORE

    async def issue(self):
        if (left := self.hold()) > 0:
            n = int(left // 60) + 1
            raise RuntimeError(L(f'The certificate authority needs a break after too many tries. I\'ll ask again in {n} min.', f'인증서를 너무 자주 부탁해서 잠깐 쉬어야 해. {n}분 뒤에 다시 부탁할게.'))
        try:
            await asyncio.to_thread(acme.issue, self.server, self.addr, self.webroot, self.base / 'account.pem', self.chain, self.key)
        except acme.Refused as e:
            self._failed(e.kind)
            raise RuntimeError(self.reason(e)) from e
        except (OSError, ValueError, KeyError, StopIteration) as e:
            raise RuntimeError(L(f'Couldn\'t get a certificate: {type(e).__name__} {e}', f'인증서 발급에 실패했어: {type(e).__name__} {e}')) from e
        if not self.load():
            raise RuntimeError(L('The certificate that came back can\'t be used.', '받은 인증서를 쓸 수 없어.'))

    @staticmethod
    def reason(e):
        if e.kind == 'rateLimited':
            return L('Too many certificates were requested, so there is a short limit. I\'ll try again automatically in a while.', '인증서를 너무 자주 발급받아서 잠시 제한됐어. 조금 뒤에 자동으로 다시 시도할게.')
        if e.kind in ('unauthorized', 'incorrectResponse'):
            return L(f'Another program or the router answered the check on port {ACME_PORT}.', f'{ACME_PORT}번 포트로 온 확인 요청에 다른 프로그램이나 공유기가 대답했어.')
        if e.kind in ('connection', 'slow'):
            return L(f'The certificate authority couldn\'t reach port {ACME_PORT} on this PC from outside.', f'인증기관이 외부에서 이 PC의 {ACME_PORT}번 포트까지 들어오지 못했어.')
        if e.kind == 'offline':
            return L('I can\'t reach the certificate authority.', '인증기관에 연결이 안 돼.')
        return L(f'Couldn\'t get a certificate. {e}', f'인증서 발급에 실패했어. {e}')


# ---------------------------------------------------------------- 포트
def challenge_app(cert, target):
    """80번 포트. 인증서 확인 파일 외에는 전부 https로 넘긴다."""
    async def handle(req):
        m = re.fullmatch(r'/\.well-known/acme-challenge/([A-Za-z0-9_-]{8,200})', req.path)
        if m:
            path = cert.webroot / '.well-known/acme-challenge' / m[1]
            if path.is_file():
                return web.Response(body=path.read_bytes(), content_type='text/plain')
            raise web.HTTPNotFound()
        raise web.HTTPFound(target)
    app = web.Application(client_max_size=1024)
    app.router.add_route('GET', '/{any:.*}', handle)
    return app


class Seat:
    """들어와 있는 연결 하나."""

    def __init__(self, conn, ip):
        self.conn, self.ip, self.at = conn, ip, time.monotonic()
        self.task = self.wire = self.protocol = None
        self.known = False                      # 로그인한 기기의 연결인지

    def gone(self):
        return self.wire.is_closing() if self.wire else self.task.done()

    def shut(self):
        if self.wire:
            self.wire.abort()
        else:
            self.task.cancel()


class Listener:
    """한 포트에서 첫 바이트를 보고 HTTPS와 HTTP를 구분한다.

    자리는 정해져 있다. 누가 연결만 잔뜩 만들어 두면, 가장 많이 차지한 쪽의 가장 오래된 것부터 내보내서 새로 온 사람이 늘 들어올 수 있게 한다.
    로그인한 기기의 자리는 빼앗지 않는다. (윈도우의 select()는 연결이 512개가 되면 서버를 통째로 멈춘다)
    """
    SEATS, EACH, STAY = 200, 40, 120

    def __init__(self, secure, plain, context):
        self.secure, self.plain, self.context = secure, plain, context
        self.sock = None
        self.task = None
        self.seats = []

    async def start(self, port, host='0.0.0.0'):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, getattr(socket, 'SO_EXCLUSIVEADDRUSE', socket.SO_REUSEADDR), 1)       # 윈도우의 REUSEADDR은 남이 쓰는 포트도 뺏는다
        self.sock.bind((host, port))
        self.sock.listen(128)
        self.sock.setblocking(False)
        self.task = [asyncio.create_task(self._accept()), asyncio.create_task(self._sweep())]

    async def _accept(self):
        loop = asyncio.get_running_loop()
        while True:
            try:
                conn, who = await loop.sock_accept(self.sock)
            except OSError:
                await asyncio.sleep(.2)
                continue
            self._room(who[0])
            seat = Seat(conn, who[0])
            seat.task = asyncio.create_task(self._route(seat))
            self.seats.append(seat)

    def _guests(self, ip=None):
        return [s for s in self.seats if not s.known and ip in (None, s.ip)]

    def _room(self, ip):
        """한 사람이 너무 많이 차지했거나 자리가 다 찼으면 비운다."""
        if len(self.seats) >= self.SEATS or len(self._guests(ip)) >= self.EACH:
            self.seats = [s for s in self.seats if not s.gone()]
        if len(mine := self._guests(ip)) >= self.EACH:
            self._drop(mine[0])
        elif len(self.seats) >= self.SEATS and (guests := self._guests()):
            most = Counter(s.ip for s in guests).most_common(1)[0][0]
            self._drop(self._guests(most)[0])

    def _drop(self, seat):
        self.seats.remove(seat)
        seat.shut()

    async def _sweep(self):
        while True:
            await asyncio.sleep(10)
            self.seats = [s for s in self.seats if not s.gone()]
            for s in self._guests():
                if time.monotonic() - s.at > self.STAY:
                    self._drop(s)

    def trust(self, protocol):
        """이 연결은 로그인한 기기의 것이다."""
        for s in self.seats:
            if s.protocol is protocol:
                s.known = True

    async def _route(self, seat):
        loop, conn = asyncio.get_running_loop(), seat.conn
        try:
            conn.setblocking(False)
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            ready = loop.create_future()
            loop.add_reader(conn, lambda: ready.done() or ready.set_result(None))
            try:
                await asyncio.wait_for(ready, 10)
            finally:
                loop.remove_reader(conn)
            first = conn.recv(1, socket.MSG_PEEK)
            if first == b'\x16' and self.context:
                seat.wire, seat.protocol = await loop.connect_accepted_socket(self.secure, conn, ssl=self.context, ssl_handshake_timeout=15)
            elif first and first != b'\x16':
                seat.wire, seat.protocol = await loop.connect_accepted_socket(self.plain, conn)
            else:                               # 아무 말이 없거나, 80번에 HTTPS로 말을 거는 스캐너
                conn.close()
        except (OSError, asyncio.TimeoutError):
            conn.close()
        except asyncio.CancelledError:
            conn.close()
            raise

    async def stop(self):
        if self.task:
            for t in self.task:
                t.cancel()
            asyncio.get_running_loop().remove_reader(self.sock)     # 지켜보는 채로 닫으면 윈도우의 select()가 서버를 통째로 죽인다
            await asyncio.gather(*self.task, return_exceptions=True)
            self.sock.close()
            for s in self.seats:
                if not s.wire:
                    s.shut()
