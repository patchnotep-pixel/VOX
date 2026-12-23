"""A public IP certificate for the VOX HTTPS listener. No custom trust on the phone."""
import asyncio
import datetime as dt
import ipaddress
from pathlib import Path
import re
import ssl
import sys
from aiohttp import web
from cryptography import x509

def context(chain,key):
    cfg=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    cfg.minimum_version=ssl.TLSVersion.TLSv1_2
    cfg.load_cert_chain(chain,key)
    return cfg

async def verify_chain(chain,key,addr):
    """Verify IP SAN, key and chain against the host OS before opening the app."""
    cfg=context(chain,key)
    def accept(reader,writer):
        writer.close()
    server=await asyncio.start_server(accept,'127.0.0.1',0,ssl=cfg)
    async with server:
        port=server.sockets[0].getsockname()[1]
        _,writer=await asyncio.wait_for(asyncio.open_connection(
            '127.0.0.1',port,server_hostname=addr,ssl=ssl.create_default_context()),5)
        try:
            der=writer.get_extra_info('ssl_object').getpeercert(binary_form=True)
            leaf=x509.load_der_x509_certificate(der)
            sans=leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            if ipaddress.ip_address(addr) not in sans.get_values_for_type(x509.IPAddress):
                raise ValueError('IP 주소와 인증서가 일치하지 않아.')
            return cfg,leaf.not_valid_after_utc,leaf.serial_number
        finally:
            writer.close()
            await writer.wait_closed()

class Issuer:
    def __init__(self,home,addr,port=8123):
        self.addr=str(ipaddress.IPv4Address(addr))
        self.port=port
        self.base=Path(home)/'acme'
        self.webroot=self.base/'validation'
        self.challenges=self.webroot/'.well-known'/'acme-challenge'
        self.challenges.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.name='vox-'+self.addr.replace('.','-')
        folder=self.base/'config'/'live'/self.name
        self.chain=folder/'fullchain.pem'
        self.key=folder/'privkey.pem'
        self.log=self.base/'last-run.log'
        self.agreement=self.base/'terms-accepted'
        self.attempts=0
        self.next_try=0

    def challenge_app(self):
        async def serve(req):
            token=req.match_info['token']
            if not re.fullmatch('[a-zA-Z0-9_-]{10,180}',token):
                raise web.HTTPNotFound()
            path=self.challenges/token
            if path.is_symlink() or not path.is_file() or path.stat().st_size>4096:
                raise web.HTTPNotFound()
            try: result=path.read_bytes()
            except OSError: raise web.HTTPNotFound()
            return web.Response(body=result,content_type='application/octet-stream',
                                headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
        app=web.Application(client_max_size=512)
        app.router.add_get('/.well-known/acme-challenge/{token}',serve)
        return app

    def command(self):
        exe=Path(sys.executable).parent/'certbot'
        return [str(exe),'certonly','--non-interactive','--agree-tos',
                '--server','https://acme-v02.api.letsencrypt.org/directory',
                '--preferred-profile','shortlived','--ip-address',self.addr,
                '--cert-name',self.name,'--keep-until-expiring',
                '--webroot','--webroot-path',str(self.webroot),
                '--config-dir',str(self.base/'config'),'--work-dir',str(self.base/'work'),
                '--logs-dir',str(self.base/'logs')]

    async def request(self):
        if not self.agreement.is_file(): raise RuntimeError('PC에서 이용약관 동의가 필요해.')
        loop=asyncio.get_running_loop()
        if loop.time()<self.next_try: raise RuntimeError('발급 요청이 너무 빨라. 잠시 뒤에 다시 시도해 줘.')
        runner=web.AppRunner(self.challenge_app(),access_log=None,shutdown_timeout=2)
        await runner.setup()
        try:
            try: await web.TCPSite(runner,'0.0.0.0',self.port).start()
            except OSError as exc:
                raise RuntimeError(f'인증용 TCP {self.port}를 열 수 없어. 포트 사용 여부와 권한을 확인해 줘.') from exc
            print('공인 IP 확인 및 HTTPS 발급·갱신 중…')
            with self.log.open('wb') as log:
                try:
                    proc=await asyncio.create_subprocess_exec(*self.command(),stdin=asyncio.subprocess.DEVNULL,
                                  stdout=log,stderr=asyncio.subprocess.STDOUT)
                except FileNotFoundError as exc:
                    raise RuntimeError('Certbot 설치를 확인해 줘. start.sh로 다시 실행해 줘.') from exc
                try:
                    code=await asyncio.wait_for(proc.wait(),timeout=210)
                except (asyncio.CancelledError,asyncio.TimeoutError):
                    if proc.returncode is None:
                        try: proc.terminate()
                        except ProcessLookupError: pass
                        try: await asyncio.wait_for(proc.wait(),timeout=5)
                        except asyncio.TimeoutError:
                            proc.kill()
                            await proc.wait()
                    raise
            if code:
                self.attempts+=1
                self.next_try=loop.time()+min(3600,60*2**min(6,self.attempts-1))
                raw=self.log.read_text(errors='replace').lower()
                if 'rate limit' in raw or 'too many' in raw:
                    self.next_try=loop.time()+3600
                    raise RuntimeError('발급 제한에 도달했어. 로그의 재시도 가능 시간을 확인해 줘.')
                if 'unauthorized' in raw or 'invalid response' in raw:
                    raise RuntimeError('인증 주소에서 다른 응답이 왔어. 공유기의 WAN 80 규칙과 기존 웹 서버를 확인해 줘.')
                if 'timeout' in raw or 'connection refused' in raw or 'connection reset' in raw:
                    raise RuntimeError(f'외부 TCP 80에서 이 PC의 TCP {self.port}까지 도달하지 못했어.')
                raise RuntimeError('IP 인증서 발급에 실패했어. 포트와 Certbot 로그를 확인해 줘.')
            self.attempts=0
            self.next_try=loop.time()+60
        finally:
            await runner.cleanup()

    async def existing(self):
        if self.chain.is_file() and self.key.is_file():
            try: return await verify_chain(self.chain,self.key,self.addr)
            except (ValueError,OSError,asyncio.TimeoutError,x509.ExtensionNotFound): pass
        return None

    async def obtain(self):
        await self.request()
        result=await self.existing()
        if not result: raise RuntimeError('새 인증서의 주소나 신뢰 체인을 검증하지 못했어.')
        return result
