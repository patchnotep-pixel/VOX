"""공유기에게 포트를 열어 달라고 부탁한다 (UPnP IGD).

집 안 네트워크의 기기가 보내는 답은 믿을 수 없으니, 답을 보낸 바로 그 기기의 주소로만 이야기한다.
"""
import html
import http.client
import re
import socket
import time
from urllib.parse import urljoin, urlsplit

SEARCH = ('urn:schemas-upnp-org:device:InternetGatewayDevice:1', 'urn:schemas-upnp-org:device:InternetGatewayDevice:2',
          'urn:schemas-upnp-org:service:WANIPConnection:1', 'urn:schemas-upnp-org:service:WANPPPConnection:1')
GROUP = ('239.255.255.250', 1900)


class Refused(Exception):
    def __init__(self, code):
        super().__init__(f'UPnP {code}')
        self.code = code


def _fetch(url, body=None, headers=None):
    at = urlsplit(url)
    link = http.client.HTTPConnection(at.hostname, at.port or 80, timeout=4)
    try:
        link.request('POST' if body else 'GET', (at.path or '/') + (f'?{at.query}' if at.query else ''), body, headers or {})
        r = link.getresponse()
        return r.status, r.read(400_000).decode('utf-8', 'replace')
    finally:
        link.close()


def _tag(text, name):
    m = re.search(rf'<(?:\w+:)?{name}(?:\s[^>]*)?>([^<]*)</', text)
    return html.unescape(m[1]).strip() if m else ''


def _find(lan, group, wait):
    """공유기 설명서의 주소들."""
    seen = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(lan))
        s.bind((lan, 0))
        for _ in range(2):
            for st in SEARCH:
                s.sendto(f'M-SEARCH * HTTP/1.1\r\nHOST: {GROUP[0]}:{GROUP[1]}\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: {st}\r\n\r\n'.encode(), group)
        end = time.monotonic() + wait
        while (left := end - time.monotonic()) > 0:
            s.settimeout(left)
            try:
                data, who = s.recvfrom(4096)
            except OSError:
                break
            m = re.search(rb'(?im)^location:\s*(http://\S+)', data)
            where = m[1].decode('ascii', 'replace') if m else ''
            if where and where not in seen and urlsplit(where).hostname == who[0]:
                seen.append(where)
    return seen


class Router:
    def __init__(self, url, kind):
        self.url, self.kind = url, kind

    def ask(self, action, **args):
        inner = ''.join(f'<{k}>{html.escape(str(v))}</{k}>' for k, v in args.items())
        body = ('<?xml version="1.0"?>\r\n<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
                f'<s:Body><u:{action} xmlns:u="{self.kind}">{inner}</u:{action}></s:Body></s:Envelope>').encode()
        status, text = _fetch(self.url, body, {'Content-Type': 'text/xml; charset="utf-8"', 'SOAPAction': f'"{self.kind}#{action}"'})
        if status != 200:
            raise Refused(_tag(text, 'errorCode') or status)
        return text

    def outside(self):
        """공유기가 인터넷에서 쓰는 주소."""
        return _tag(self.ask('GetExternalIPAddress'), 'NewExternalIPAddress')

    def rule(self, port):
        """이 포트를 지금 누구에게 보내고 있나. 없으면 None."""
        try:
            t = self.ask('GetSpecificPortMappingEntry', NewRemoteHost='', NewExternalPort=port, NewProtocol='TCP')
        except Refused:
            return None
        inner = _tag(t, 'NewInternalPort')
        return _tag(t, 'NewInternalClient'), int(inner) if inner.isdigit() else 0, _tag(t, 'NewPortMappingDescription')

    def open(self, port, lan):
        self.ask('AddPortMapping', NewRemoteHost='', NewExternalPort=port, NewProtocol='TCP', NewInternalPort=port, NewInternalClient=lan,
                 NewEnabled=1, NewPortMappingDescription='VOX', NewLeaseDuration=0)

    def close(self, port):
        self.ask('DeletePortMapping', NewRemoteHost='', NewExternalPort=port, NewProtocol='TCP')


def find(lan, group=GROUP, wait=2.5):
    """인터넷에 연결된 공유기. 없으면 None."""
    for where in _find(lan, group, wait):
        try:
            text = _fetch(where)[1]
        except (OSError, http.client.HTTPException, ValueError):
            continue
        base = _tag(text, 'URLBase') or where
        for part in re.findall(r'<service>.*?</service>', text, re.S):
            kind, url = _tag(part, 'serviceType'), urljoin(base, _tag(part, 'controlURL'))
            if not re.fullmatch(r'urn:schemas-upnp-org:service:WAN(IP|PPP)Connection:\d', kind) or urlsplit(url).hostname != urlsplit(where).hostname:
                continue
            router = Router(url, kind)
            try:
                if re.fullmatch(r'\d+(\.\d+){3}', at := router.outside()) and at != '0.0.0.0':
                    return router
            except (Refused, OSError, http.client.HTTPException, ValueError):
                pass
    return None
