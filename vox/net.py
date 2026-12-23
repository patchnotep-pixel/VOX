"""인터넷 접속 계층: 주소 판별, 인증서, 포트.

- 1234 : HTTPS. 같은 포트에 http:// 로 들어오면 https:// 로 넘겨 준다.
         (Safari는 주소창에 '1.2.3.4:1234'만 치면 http로 먼저 접속한다.)
- 80   : Let's Encrypt 확인 파일과 https 이동만 처리한다. PIN이나 명령은 받지 않는다.
"""
import asyncio
import datetime as dt
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import urllib.request
from pathlib import Path

from aiohttp import web
from cryptography import x509
from .lang import L

PORT = 1234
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
    for url in ('https://api.ipify.org', 'https://checkip.amazonaws.com'):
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
        self.router_wan = None

    def map_ports(self):
        """공유기(UPnP)에 포트 전달을 요청한다. 되면 True."""
        if self.kind != 'nat':
            return False
        try:
            import miniupnpc
            u = miniupnpc.UPnP()
            u.discoverdelay = 1500
            if not u.discover():
                return False
            u.selectigd()
            self.router_wan = u.externalipaddress()
            if self.router_wan != self.public:      # 공유기 위에 NAT가 하나 더 있다
                self.kind = 'cgnat'
                return False
            for port in (ACME_PORT, PORT):
                found = u.getspecificportmapping(port, 'TCP')
                if found and found[0] == self.lan and int(found[1]) == port:
                    continue
                if found:                           # 다른 기기가 쓰는 규칙은 건드리지 않는다
                    return False
                if not u.addportmapping(port, 'TCP', self.lan, port, 'VOX', '', 0):
                    return False
            return True
        except Exception:
            return False

    def advice(self):
        if self.kind == 'offline':
            return [L('I can\'t find an internet connection. Check the cable or Wi-Fi.', '인터넷 연결을 확인하지 못했어. 랜선이나 와이파이를 확인해 줘.')]
        if self.kind == 'cgnat':
            return [L('Your internet provider (or an upstream router) shares one public IP address among several customers. (CGNAT/double NAT)', '통신사(또는 상위 공유기)가 공인 IP 하나를 여럿이 나눠 쓰게 하고 있어. (CGNAT/이중 NAT)'),
                    L(f'  This PC {self.lan}  /  outside of the router {self.router_wan or "unknown"}  /  seen from the internet {self.public}', f'  이 PC {self.lan}  /  공유기 바깥 {self.router_wan or "확인 불가"}  /  인터넷에서 보이는 주소 {self.public}'),
                    L('There is no way into this PC from outside, so no program can be reached by IP address.', '이 상태에선 바깥에서 이 PC로 들어올 길이 없어서, 어떤 프로그램도 IP 주소로는 접속할 수 없어.'),
                    L('The easiest fix: call your provider and ask for a public IP address. (If there is a second router above yours, set the upper one to bridge mode.)', '가장 간단한 해결: 통신사에 전화해서 "공인 IP로 바꿔 줘"라고 요청해. (공유기 위에 공유기가 또 있으면 위쪽을 브리지 모드로)')]
        if self.kind == 'nat':
            return [L('Automatic router setup (UPnP) didn\'t work, so set this up once by hand. Router admin page → port forwarding:', '공유기 자동 설정(UPnP)이 안 돼서 직접 한 번만 설정해 줘. 공유기 관리 화면 → 포트포워딩:'),
                    L(f'  External TCP {PORT}  →  {PORT} on {self.lan}', f'  외부 TCP {PORT}  →  {self.lan} 의 {PORT}'),
                    L(f'  External TCP {ACME_PORT}    →  {ACME_PORT} on {self.lan}   (to get and renew the certificate)', f'  외부 TCP {ACME_PORT}    →  {self.lan} 의 {ACME_PORT}   (인증서 발급과 자동 갱신용)')]
        return []


def reachable(port):
    """외부 서버가 이 주소의 포트에 실제로 접속해 보게 한다. True/False/None(확인 불가)."""
    try:
        return bool(json.loads(_get(f'https://ifconfig.co/port/{port}', 12))['reachable'])
    except (OSError, ValueError, KeyError):
        return None


def firewall_on():
    try:
        return bool(re.search(r'^ENABLED=yes', Path('/etc/ufw/ufw.conf').read_text(), re.M))
    except OSError:
        return False


# ---------------------------------------------------------------- 인증서
class Certificate:
    """공인 IP용 Let's Encrypt 인증서. 아이폰에 설치할 것이 없다."""

    def __init__(self, home, addr):
        self.addr = addr
        self.base = Path(home) / 'tls'
        self.webroot = self.base / 'webroot'
        (self.webroot / '.well-known/acme-challenge').mkdir(parents=True, exist_ok=True)
        live = self.base / 'config/live' / ('vox-' + addr)
        self.chain, self.key = live / 'fullchain.pem', live / 'privkey.pem'
        self.log = self.base / 'certbot.log'
        self.server = os.getenv('VOX_ACME', 'https://acme-v02.api.letsencrypt.org/directory')
        self.context = None
        self.expires = None

    def load(self):
        """디스크의 인증서가 쓸 만하면 불러온다."""
        try:
            leaf = x509.load_pem_x509_certificate(self.chain.read_bytes())
            names = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            if ipaddress.ip_address(self.addr) not in names.get_values_for_type(x509.IPAddress):
                return False
            if leaf.not_valid_after_utc <= dt.datetime.now(dt.timezone.utc):
                return False
            if self.context is None:
                self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                self.context.minimum_version = ssl.TLSVersion.TLSv1_2
            self.context.load_cert_chain(self.chain, self.key)   # 갱신된 인증서도 새 연결부터 바로 적용
            self.expires = leaf.not_valid_after_utc
            return True
        except (OSError, ValueError, x509.ExtensionNotFound):
            return False

    def due(self):
        return not self.expires or self.expires - dt.datetime.now(dt.timezone.utc) < RENEW_BEFORE

    async def issue(self):
        cmd = [str(Path(sys.executable).parent / 'certbot'), 'certonly', '--non-interactive', '--agree-tos',
               '--register-unsafely-without-email', '--server', self.server,
               '--preferred-profile', 'shortlived', '--ip-address', self.addr, '--cert-name', 'vox-' + self.addr,
               '--webroot', '--webroot-path', str(self.webroot), '--force-renewal',
               '--config-dir', str(self.base / 'config'), '--work-dir', str(self.base / 'work'),
               '--logs-dir', str(self.base / 'logs')]
        with self.log.open('wb') as log:
            proc = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL, stdout=log, stderr=log)
            try:
                code = await asyncio.wait_for(proc.wait(), 180)
            except BaseException:
                if proc.returncode is None:
                    proc.kill()
                raise
        if code or not self.load():
            raise RuntimeError(self.reason())

    def reason(self):
        text = self.log.read_text(errors='replace').lower() if self.log.exists() else ''
        if 'too many' in text or 'ratelimited' in text:
            return L('Too many certificates were requested, so there is a short limit. I\'ll try again automatically in a while.', '인증서를 너무 자주 발급받아서 잠시 제한됐어. 조금 뒤에 자동으로 다시 시도할게.')
        if 'unauthorized' in text or 'invalid response' in text:
            return L(f'Another program or the router answered the check on port {ACME_PORT}.', f'{ACME_PORT}번 포트로 온 확인 요청에 다른 프로그램이나 공유기가 대답했어.')
        if 'timeout' in text or 'refused' in text or 'connection' in text:
            return L(f'The certificate authority couldn\'t reach port {ACME_PORT} on this PC from outside.', f'인증기관이 외부에서 이 PC의 {ACME_PORT}번 포트까지 들어오지 못했어.')
        return L(f'Couldn\'t get a certificate. Details: {self.log}', f'인증서 발급에 실패했어. 자세한 내용: {self.log}')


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


class Listener:
    """한 포트에서 첫 바이트를 보고 HTTPS와 HTTP를 구분한다."""

    def __init__(self, secure, plain, context):
        self.secure, self.plain, self.context = secure, plain, context
        self.sock = None
        self.task = None
        self.open = set()

    async def start(self, port, host='0.0.0.0'):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.listen(64)
        self.sock.setblocking(False)
        self.task = asyncio.create_task(self._accept())

    async def _accept(self):
        loop = asyncio.get_running_loop()
        while True:
            try:
                conn, _ = await loop.sock_accept(self.sock)
            except OSError:
                await asyncio.sleep(.2)
                continue
            if len(self.open) > 100:            # 스캐너가 연결을 쌓아 두지 못하게
                conn.close()
                continue
            t = asyncio.create_task(self._route(conn))
            self.open.add(t)
            t.add_done_callback(self.open.discard)

    async def _route(self, conn):
        loop = asyncio.get_running_loop()
        conn.setblocking(False)
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        ready = loop.create_future()
        loop.add_reader(conn, lambda: ready.done() or ready.set_result(None))
        try:
            await asyncio.wait_for(ready, 10)
        except asyncio.TimeoutError:
            loop.remove_reader(conn)
            conn.close()
            return
        loop.remove_reader(conn)
        try:
            first = conn.recv(1, socket.MSG_PEEK)
            if first == b'\x16' and self.context:
                await loop.connect_accepted_socket(self.secure, conn, ssl=self.context, ssl_handshake_timeout=15)
            elif first and first != b'\x16':
                await loop.connect_accepted_socket(self.plain, conn)
            else:                               # 아무 말이 없거나, 80번에 HTTPS로 말을 거는 스캐너
                conn.close()
        except (OSError, asyncio.TimeoutError):
            conn.close()

    async def stop(self):
        if self.task:
            self.task.cancel()
            self.sock.close()
