import asyncio, os, secrets, time, signal, threading, sys
from network import Router, get_public, public_v4, local_check
from https_ip import Issuer
import datetime as dt
from pathlib import Path
from aiohttp import web
from brain import Brain
from desktop import Desktop
from voice import Voice
from transport import addresses,private

WEB=Path(__file__).resolve().parent/'web'
COOKIE='__Host-vox'
class Hub:
    def __init__(self,home,ips,pc=None,private_mode=False):
        self.ips=ips
        self.hosts={i+':1234' for i in ips}
        self.hosts.update(ips)
        self.cookie='vox-local' if private_mode else COOKIE
        self.scheme='http' if private_mode else 'https'
        self.pc=pc or Desktop()
        self.brain=Brain(home,self.pc)
        self.voice=Voice()
        self.session=secrets.token_hex(32)
        self.expires=0
        self.pending=None
        self.busy=asyncio.Lock()
        self.private_mode=private_mode
        self.external_seen=False
        self.pin=None
        self.issue_pin()
    def issue_pin(self):
        old=self.pin
        while old==self.pin: self.pin=str(1000+secrets.randbelow(9000))
        self.failures=0
    def print_code(self):
        print('  PIN  '+self.pin+'   ·   주소와 PIN을 공유하지 마.')
        print('  1회용 · 5회 오류 시 잠김 · 새 PIN은 PC에서 N 입력 후 Enter')

    def valid(self,req):
        token=req.cookies.get(self.cookie,'').encode()
        return time.monotonic()<self.expires and secrets.compare_digest(token,self.session.encode())

    def app(self):
        @web.middleware
        async def protect(req,handler):
            if req.host not in self.hosts or (self.private_mode and req.remote!='127.0.0.1') or (not self.private_mode and not req.secure):
                raise web.HTTPForbidden(text='VOX · PC 터미널에 표시된 IP와 포트를 확인해 줘.')
            if req.method=='POST':
                if req.headers.get('Origin')!=self.scheme+'://'+req.host or req.headers.get('X-Vox')!='1':
                    raise web.HTTPForbidden()
                if req.path=='/pair':
                    if req.content_length is not None and req.content_length>128:
                        raise web.HTTPRequestEntityTooLarge(max_size=128,actual_size=req.content_length or 0)
                elif not self.valid(req):
                    return web.json_response({'error':'PIN을 입력해 줘.'},status=401)
            try: response=await handler(req)
            except web.HTTPException: raise
            except (ValueError,RuntimeError) as e:
                response=web.json_response({'error':str(e)[:230]},status=400)
            except Exception as e:
                print('요청 처리 실패',type(e).__name__)
                response=web.json_response({'error':'처리하지 못했어. PC에서 실행 상태를 확인해 줘.'},status=500)
            response.headers.update({'Content-Security-Policy':"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; style-src 'self' 'unsafe-inline'",
             'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','Cache-Control':'no-store',
             'Permissions-Policy':'microphone=(self), camera=(), geolocation=()'})
            return response
        app=web.Application(middlewares=[protect],client_max_size=1024*1024)
        app.router.add_get('/',self.static)
        app.router.add_get('/{name}',self.static)
        for path in ['pair','status','plan','decision','asr','tts','unpair']:
            app.router.add_post('/'+path,self.api)
        return app

    async def static(self,req):
        name=req.match_info.get('name','index.html')
        if name not in ('index.html','main.js','face.js','style.css','hands.webp','mic.js','icon.svg'):
            raise web.HTTPNotFound()
        if name=='index.html' and req.remote not in ('127.0.0.1','::1'):
            if not private(req.remote): self.external_seen=True
            print('✓ HTTPS 시작 페이지 요청 도착 ·', '사설망' if private(req.remote) else '외부망')
        return web.FileResponse(WEB/name)
    async def api(self,req):
        reply=web.json_response
        if req.path=='/asr':
            data=await req.read()
            if not self.valid(req): raise web.HTTPUnauthorized()
            if self.voice.stt_state!='ready': return reply({'error':'음성 인식 준비 중이야.'},status=503)
            if len(data)%2 or not 3200<=len(data)<=960000: raise ValueError('음성 길이를 확인해 줘.')
            return reply({'text':await asyncio.to_thread(self.voice.recognize,data)})
        if req.path=='/pair':
            import json
            buf=bytearray()
            async for part in req.content.iter_chunked(129):
                buf.extend(part)
                if len(buf)>128: raise web.HTTPRequestEntityTooLarge(max_size=128,actual_size=len(buf))
            data=json.loads(buf)
        else: data=await req.json()
        if not isinstance(data,dict): raise ValueError('형식 오류')
        now=time.monotonic()
        if req.path!='/pair' and not self.valid(req): raise web.HTTPUnauthorized()
        if req.path=='/pair':
            if self.pin is None:
                return reply({'error':'이미 사용한 PIN이야. PC에서 N과 Enter를 눌러 새 PIN을 받아 줘.'},status=409)
            if self.failures>=5:
                return reply({'error':'PIN 입력이 잠겼어. PC에서 N과 Enter로 새 PIN을 받아 줘.'},status=429)
            code=data.get('code')
            if not isinstance(code,str) or not secrets.compare_digest(code.encode(),self.pin.encode()):
                self.failures+=1
                if self.failures>=5:
                    print('PIN 오류 5회 · 새 연결이 잠겼어. PC에서 N과 Enter로 새 PIN을 받아 줘.')
                    return reply({'error':'PIN 입력이 잠겼어. PC에서 N과 Enter로 새 PIN을 받아 줘.'},status=429)
                raise ValueError(f'PIN이 달라. {5-self.failures}회 남았어.')
            self.pin=None
            self.session=secrets.token_urlsafe(40)
            self.expires=now+86400
            self.pending=None
            self.failures=0
            print('✓ 새 기기 연결됨 · 기존 세션을 해제했어.')
            r=reply({'ok':True})
            r.set_cookie(self.cookie,self.session,secure=not self.private_mode,httponly=True,samesite='Strict',max_age=86400,path='/')
            return r
        if req.path=='/unpair':
            self.session=secrets.token_hex(32)
            self.pending=None
            self.expires=0
            print('기기 연결을 해제했어. PC에서 N 입력 후 Enter로 새 PIN을 발급할 수 있어.')
            r=reply({'ok':True})
            r.set_cookie(self.cookie,'',max_age=0,secure=not self.private_mode,httponly=True,samesite='Strict',path='/')
            return r
        if req.path=='/status':
            return reply(dict(stt=self.voice.stt_state,tts=self.voice.tts_state,wayland=self.pc.wayland))
        text=data.get('text','')
        if not isinstance(text,str) or len(text)>900: raise ValueError('한 번에 900자까지 말해 줘.')
        if req.path=='/tts':
            if not text or not self.voice.tts: raise ValueError('목소리 준비 중')
            return web.Response(body=await asyncio.to_thread(self.voice.speak,text),content_type='audio/wav')
        if self.busy.locked(): raise ValueError('이전 작업이 끝날 때까지 기다려 줘.')
        async with self.busy:
            current=self.session
            if req.path=='/plan':
                if not text.strip(): raise ValueError('내용을 입력해 줘.')
                self.pending=None
                result=await asyncio.to_thread(self.brain.plan,text.strip())
                if current!=self.session: raise web.HTTPUnauthorized()
                if 'plan' not in result: return reply(result)
                plan=result['plan']
                ident=secrets.token_urlsafe(20)
                self.pending=(ident,time.monotonic()+120,text,plan)
                warn=[]
                ops={s['op'] for s in plan}
                if ops & {'type','key','click','browser','scroll','move'}: warn.append('현재 포커스와 마우스 위치를 확인해 줘.')
                if ops & {'close'}: warn.append('앱의 모든 창이 닫히며 저장 전 내용이 사라질 수 있어.')
                if self.pc.wayland and ops & {'type','key','click','browser','scroll','move','screen'}: warn.append('Ubuntu에 공유 요청이 뜨면 허용해 줘.')
                return reply(dict(state='confirmation',id=ident,steps=[self.pc.describe(a) for a in plan],warning=' '.join(warn)))
            if req.path=='/decision':
                if not self.pending or data.get('id')!=self.pending[0]: raise ValueError('이미 처리됐거나 취소한 요청이야.')
                _,until,question,plan=self.pending
                self.pending=None
                if now>until: raise ValueError('승인 시간이 지났어. 다시 말해 줘.')
                if data.get('approve') is not True: return reply(dict(reply='취소했어.',state='idle'))
                return reply(await asyncio.to_thread(self.brain.execute,question,plan))
        raise web.HTTPNotFound()

class Direct:
    def __init__(self,home,addr,local,router,hub,runner):
        self.home,self.addr,self.local=home,addr,local
        self.router,self.hub,self.runner=router,hub,runner
        self.direct=addr in local
        self.issuer=Issuer(home,addr,int(os.getenv('VOX_HTTP_PORT','80' if self.direct else '8123')))
        self.site=None
        self.serial=None
        self.expires=None
        self.auto=False
        self.port=1234 if self.direct else 443
        self.retry=asyncio.Event()
        self.config=home/'ip-access'
        self.map_lock=asyncio.Lock()
        self.map_task=None
        self.mode=None

    @property
    def host(self):
        return self.addr if self.port==443 else self.addr+':1234'

    def instructions(self):
        print('\nVOX  /  iPhone Safari · 공인 IPv4 직접 연결')
        print('서버용 인증서는 이 PC에서 자동 발급·갱신돼. 아이폰에는 아무것도 설치하지 않아.')
        destination=self.router.local or next((i for i in self.local if i!='127.0.0.1'),'PC의 내부 IP')
        if self.direct:
            print(f'공인 IP가 이 PC에 직접 할당됨 · 외부 TCP 80 → PC {self.issuer.port}, TCP 1234 → PC 1234')
        else:
            print(f'수동 공유기 설정   외부 TCP 80 → {destination}:{self.issuer.port}   및   외부 TCP 443 → {destination}:1234')
            print('기존 외부 1234 전달을 유지한다면 443 대신 1234를 사용해도 돼.')
        if self.router.wan and (not public_v4(self.router.wan) or self.router.wan!=self.addr):
            print('⚠ 공유기 WAN과 공인 IP가 달라. 상위 NAT, 통신사 CGNAT 또는 VPN을 확인해 줘.')
        if not self.issuer.agreement.is_file():
            print("발급 시 공인 IP가 인증서 투명성 로그에 공개돼. 본인에게 사용 권한이 있는 IP로만 진행해.")
            print("Let's Encrypt 이용약관  https://letsencrypt.org/repository/")
            print("약관에 동의하고 자동 발급·갱신을 시작하려면 아래에서 한 가지를 입력한 뒤 Enter를 눌러 줘.")
        else: print('저장된 설정을 변경하려면 아래에서 선택한 뒤 Enter를 눌러 줘.')
        if not self.direct and self.router.device and self.router.wan==self.addr:
            print('M   공유기에 TCP 443과 검증용 80의 임시 포트 전달을 요청해. 매 실행 시 자동 적용돼.')
        if not self.direct: print('Y   수동 설정 완료 · 외부 443 사용')
        print('T   수동 설정 완료 · 외부 1234 사용')
        print('D   상태 확인   |   R   발급 재시도   |   N   새 PIN   |   Ctrl+C   종료')

    def choose(self,cmd):
        if cmd not in ('m','y','t'): return
        if cmd=='m' and (self.direct or not self.router.device or self.router.wan!=self.addr):
            print('공유기 자동 설정을 쓸 수 없어. 수동으로 설정하고 Y 또는 T를 입력해 줘.')
            return
        if self.mode and cmd!=self.mode:
            print('선택을 저장했어. Ctrl+C로 종료한 뒤 다시 실행하면 새 설정이 적용돼.')
            self.config.write_text(cmd)
            return
        self.issuer.agreement.touch(mode=0o600)
        self.config.write_text(cmd)
        self.mode=cmd
        self.auto=cmd=='m'
        self.port=1234 if cmd=='t' else 443
        self.retry.set()

    async def mapping(self,outside,inside):
        if not self.auto: return True
        async with self.map_lock:
            return await asyncio.to_thread(self.router.open,self.addr,outside,inside)

    async def keep_port(self):
        while True:
            await asyncio.sleep(900)
            if not await self.mapping(self.port,1234):
                print('서비스 포트를 자동으로 열 수 없어. 공유기 규칙을 확인하거나 수동 설정으로 변경해 줘.')

    async def diagnose(self):
        if not self.site:
            print('접속 준비 전이야. PC에서 공유기 설정과 발급 상태를 확인해 줘.')
            return
        ok=await local_check(self.addr,self.host)
        if not ok:
            print('HTTPS 주소나 인증서 확인에 실패했어. PIN을 입력하지 마.')
            return
        print('\n✓ PC에서 공인 인증서와 VOX 첫 화면 확인 완료')
        print('Safari   https://'+self.host+'/')
        if self.hub.pin is not None and self.hub.failures<5: self.hub.print_code()
        elif self.hub.failures>=5: print('PIN 입력 잠김 · N + Enter로 새 PIN을 발급해 줘.')
        print('외부 IP에서 접속 요청이 도착했어.' if self.hub.external_seen else '아이폰에서 LTE/5G로 접속해 봐. 외부 접속은 아직 확인되지 않았어.')

    async def apply(self,verified):
        ctx,expires,serial=verified
        if self.site and self.serial==serial: return
        # Stop accepting new connections on the old TLS context. Existing responses can finish.
        if self.site:
            await self.site.stop()
            self.site=None
        site=web.TCPSite(self.runner,'0.0.0.0',1234,ssl_context=ctx)
        try: await site.start()
        except OSError as e: raise RuntimeError('TCP 1234를 사용할 수 없어. 기존 VOX 또는 사용 중인 앱을 확인해 줘.') from e
        self.site,self.expires,self.serial=site,expires,serial
        if self.auto and not self.map_task:
            if not await self.mapping(self.port,1234):
                print('공유기 포트 설정을 확인하지 못했어. Y 또는 T 수동 설정을 확인해 줘.')
            self.map_task=asyncio.create_task(self.keep_port())
        await self.diagnose()

    async def cycle(self):
        valid=await self.issuer.existing()
        now=dt.datetime.now(dt.timezone.utc)
        if valid:
            await self.apply(valid)
            if (valid[1]-now)>dt.timedelta(hours=76): return
        elif self.site and self.expires<=now:
            await self.site.stop()
            self.site=None
            print('기존 인증서가 만료되어 접속을 중지했어.')
        try:
            if self.auto and not await self.mapping(80,self.issuer.port):
                raise RuntimeError('공유기의 외부 TCP 80을 인증용으로 연결할 수 없어. 수동 설정을 확인해 줘.')
            await self.apply(await self.issuer.obtain())
        finally:
            if self.auto:
                async with self.map_lock: await asyncio.to_thread(self.router.close,80)

    async def run(self):
        self.instructions()
        if self.config.is_file() and self.issuer.agreement.is_file():
            saved=self.config.read_text().strip()
            self.choose(saved)
        while True:
            if self.mode:
                self.retry.clear()
                wait=6*3600
                try: await self.cycle()
                except (OSError,RuntimeError,asyncio.TimeoutError,ValueError) as e:
                    print('⚠',str(e) or '인증기관 응답 시간 초과')
                    print('설정 확인 후 R + Enter로 다시 시도해 줘. 로그 파일',self.issuer.log)
                    if self.site: print('기존 인증서의 만료 시각',self.expires.isoformat())
                    wait=3600 if self.site else 6*3600
                if self.expires and self.site:
                    remaining=(self.expires-dt.datetime.now(dt.timezone.utc)).total_seconds()
                    wait=max(5,min(wait,remaining+1))
                try: await asyncio.wait_for(self.retry.wait(),wait)
                except asyncio.TimeoutError: pass
            else:
                await self.retry.wait()
                self.retry.clear()

    async def close(self):
        if self.map_task:
            self.map_task.cancel()
            await asyncio.gather(self.map_task,return_exceptions=True)
        for port in (80,443,1234):
            await asyncio.to_thread(self.router.close,port)

async def main():
    os.umask(0o077)
    home=Path(os.getenv('VOX_HOME',Path.home()/'.local/share/vox')).resolve()
    home.mkdir(parents=True,exist_ok=True,mode=0o700)
    local_only=os.getenv('VOX_LOCAL_ONLY')=='1'
    local=addresses()
    router=Router()
    if local_only:
        addr='127.0.0.1'
    else:
        print('이 PC의 공인 IPv4를 확인하고 있어…')
        addr=await asyncio.to_thread(get_public)
        if os.getenv('VOX_LITE')!='1' and addr not in local: await asyncio.to_thread(router.inspect,local)
        addr=addr or public_v4(router.wan) or next((a for a in local if public_v4(a)),None)
        if not addr:
            raise SystemExit('공인 IPv4를 찾을 수 없어. 공유기 WAN 주소를 확인하고 VOX_PUBLIC_IP=공인IPv4 ./start.sh 로 다시 실행해 줘.')
    hub=Hub(home,[addr],private_mode=local_only)
    runner=web.AppRunner(hub.app(),access_log=None,shutdown_timeout=8)
    await runner.setup()
    direct=None
    task=None
    if local_only:
        await web.TCPSite(runner,'127.0.0.1',1234).start()
        print('PC 전용 모드  http://127.0.0.1:1234/')
        hub.print_code()
    else:
        direct=Direct(home,addr,local,router,hub,runner)
        task=asyncio.create_task(direct.run())
    done=asyncio.Event()
    loop=asyncio.get_running_loop()
    for sig in (signal.SIGINT,signal.SIGTERM):
        loop.add_signal_handler(sig,done.set)
    if task: task.add_done_callback(lambda _:done.set())
    threading.Thread(target=hub.voice.load,daemon=True).start()
    async def prepare_input():
        if hub.busy.locked():
            print('진행 중인 작업이 끝나면 P와 Enter를 다시 눌러 줘.')
            return
        async with hub.busy:
            try:
                print('Ubuntu의 키보드와 마우스 공유 창을 확인해 줘.')
                await asyncio.to_thread(hub.pc.authorize_input)
                print('✓ Wayland 입력 세션 준비 완료')
            except Exception as e:
                print('입력 권한을 준비하지 못했어.',type(e).__name__)
    def console():
        line=sys.stdin.readline()
        cmd=line.strip().lower()
        if not line: loop.remove_reader(sys.stdin)
        elif cmd=='p' and hub.pc.wayland: asyncio.create_task(prepare_input())
        elif cmd=='n':
            if direct and not direct.site:
                print('HTTPS 연결을 준비 중이야. 발급이 끝나면 PIN을 표시해.')
                return
            hub.issue_pin()
            hub.print_code()
        elif direct:
            if cmd=='d': asyncio.create_task(direct.diagnose())
            elif cmd=='r' and direct.mode: direct.retry.set()
            elif cmd in ('m','y','t'): direct.choose(cmd)
            else: direct.instructions()
    keyboard=sys.stdin.isatty()
    if keyboard:
        if hub.pc.wayland: print('Wayland · 키보드와 마우스 공유를 미리 준비하려면 P 입력 후 Enter')
        loop.add_reader(sys.stdin,console)
    elif direct and not direct.issuer.agreement.exists():
        print('첫 실행은 터미널에서 ./start.sh를 열어 진행해 줘.')
        done.set()
    try:
        await done.wait()
    finally:
        if keyboard: loop.remove_reader(sys.stdin)
        if task:
            task.cancel()
            result=await asyncio.gather(task,return_exceptions=True)
            if isinstance(result[0],Exception): print('실행 오류',result[0])
        await runner.cleanup()
        if direct: await direct.close()
        print('VOX 종료')
if __name__=='__main__':
    try: asyncio.run(main())
    except KeyboardInterrupt: print('VOX 종료')
