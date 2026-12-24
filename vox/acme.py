"""Let's Encrypt에서 공인 IP용 인증서를 받는다 (RFC 8555, http-01). 계정에는 이메일을 넣지 않는다."""
import base64
import hashlib
import ipaddress
import json
import os
import time
import urllib.error
import urllib.request

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature


class Refused(RuntimeError):
    """인증기관이 거절한 이유. kind는 rateLimited, connection 같은 짧은 이름."""

    def __init__(self, kind, detail=''):
        super().__init__(f'{kind}: {detail}')
        self.kind = kind


def b64(data):
    return base64.urlsafe_b64encode(data if isinstance(data, bytes) else json.dumps(data, separators=(',', ':')).encode()).rstrip(b'=').decode()


def _key(file):
    try:
        return serialization.load_pem_private_key(file.read_bytes(), None)
    except (OSError, ValueError):
        return ec.generate_private_key(ec.SECP256R1())


def _pem(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def _write(file, data):
    new = file.with_name(file.name + '.new')
    fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
    new.replace(file)


class Client:
    def __init__(self, server, key):
        self.key, self.nonce, self.account = key, None, None
        p = key.public_key().public_numbers()
        self.jwk = {'crv': 'P-256', 'kty': 'EC', 'x': b64(p.x.to_bytes(32, 'big')), 'y': b64(p.y.to_bytes(32, 'big'))}
        self.thumb = b64(hashlib.sha256(json.dumps(self.jwk, separators=(',', ':'), sort_keys=True).encode()).digest())
        self.paths = json.loads(self._http(server)[1])

    def _http(self, url, data=None, method=None):
        req = urllib.request.Request(url, data, {'User-Agent': 'vox', 'Content-Type': 'application/jose+json'}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                head, body = r.headers, r.read(1_000_000)
        except urllib.error.HTTPError as e:
            head, body = e.headers, e.read(100_000)
            self.nonce = head.get('Replay-Nonce') or self.nonce
            try:
                said = json.loads(body)
            except ValueError:
                said = {}
            raise Refused(said.get('type', '').rsplit(':', 1)[-1] or str(e.code), said.get('detail', '')) from None
        except OSError as e:
            raise Refused('offline', str(e)) from None
        self.nonce = head.get('Replay-Nonce') or self.nonce
        return head, body

    def post(self, url, payload=None):
        for again in range(4):
            if not self.nonce:
                self._http(self.paths['newNonce'], method='HEAD')
            head = b64({'alg': 'ES256', 'nonce': self.nonce, 'url': url, **({'kid': self.account} if self.account else {'jwk': self.jwk})})
            self.nonce, body = None, '' if payload is None else b64(payload)
            r, s = decode_dss_signature(self.key.sign(f'{head}.{body}'.encode(), ec.ECDSA(hashes.SHA256())))
            try:
                return self._http(url, json.dumps({'protected': head, 'payload': body, 'signature': b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}).encode())
            except Refused as e:
                if e.kind != 'badNonce' or again == 3:
                    raise

    def until(self, url, good, end):
        """상태가 정해질 때까지 물어본다."""
        while True:
            head, body = self.post(url)
            now = json.loads(body)
            if now['status'] in good:
                return now
            if now['status'] == 'invalid':
                why = next((c['error'] for c in now.get('challenges', []) if c.get('error')), now.get('error') or {})
                raise Refused(why.get('type', '').rsplit(':', 1)[-1] or 'invalid', why.get('detail', ''))
            if time.monotonic() > end:
                raise Refused('slow')
            wait = head.get('Retry-After', '')
            time.sleep(min(10, int(wait)) if wait.isdigit() else 1.5)


def issue(server, addr, webroot, account, chain, key_file, limit=170):
    """인증서를 받아 chain과 key_file에 쓴다."""
    end = time.monotonic() + limit
    me = _key(account)
    if not account.exists():
        _write(account, _pem(me))
    c = Client(server, me)
    c.account = c.post(c.paths['newAccount'], {'termsOfServiceAgreed': True})[0]['Location']
    order = {'identifiers': [{'type': 'ip', 'value': addr}], 'profile': 'shortlived'}          # IP 인증서는 약 6일짜리만 준다
    head, body = c.post(c.paths['newOrder'], order)
    where, order = head['Location'], json.loads(body)
    proof = []
    try:
        for url in order['authorizations']:
            auth = json.loads(c.post(url)[1])
            if auth['status'] == 'valid':
                continue
            step = next(x for x in auth['challenges'] if x['type'] == 'http-01')
            file = webroot / '.well-known/acme-challenge' / step['token']
            proof.append(file)
            file.write_text(f'{step["token"]}.{c.thumb}')
            c.post(step['url'], {})
            c.until(url, ('valid',), end)
        key = ec.generate_private_key(ec.SECP256R1())
        ask = x509.CertificateSigningRequestBuilder().subject_name(x509.Name([])).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(addr))]), False).sign(key, hashes.SHA256())
        c.until(where, ('ready', 'valid'), end)
        c.post(order['finalize'], {'csr': b64(ask.public_bytes(serialization.Encoding.DER))})
        done = c.until(where, ('valid',), end)
        pem = c.post(done['certificate'])[1]
        chain.parent.mkdir(parents=True, exist_ok=True)
        _write(key_file, _pem(key))
        _write(chain, pem)
    finally:
        for file in proof:
            file.unlink(missing_ok=True)
