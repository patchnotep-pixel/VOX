"""VOX 서버. 보통은 앱 창(host.py)이 켠다."""
import sys

if '--console' in sys.argv:           # 윈도우 터미널 도우미. 무거운 것을 불러오기 전에 갈라진다
    from .console import helper
    helper(int(sys.argv[-1]))
    sys.exit()

import asyncio
import datetime as dt
import logging
import os
import signal
import time
from pathlib import Path

from aiohttp import web
from aiohttp.http_exceptions import HttpProcessingError
from aiohttp.web_protocol import RequestPayloadError

from . import acme, net
from .app import App, Talk
from .brain import EYES, MIND, Brain
from .cloud import Tunnel
from .desktop import ToolError, this_pc
from .engine import Engine
from .gate import Gate
from .lang import L
from .link import APP, listen, tell
from .memory import Memory
from .models import Library
from .prepare import HOME
from .settings import Settings
from .shield import Shield
from .speech import Speech

LOCAL = '--local' in sys.argv       # 이 PC에서만 시험할 때. 인터넷에 열지 않는다.


def banner(url, notes=()):
    line = '─' * 46
    print(L(f'\n{line}\n\n   Open in iPhone Safari    {url}\n   PIN                      the one you chose\n', f'\n{line}\n\n   아이폰 Safari 주소창에   {url}\n   PIN                      네가 정한 번호\n'))
    for n in notes:
        print('   ' + n)
    print(line + '\n', flush=True)


def squares(url):
    """폰 카메라로 찍을 QR. 창에서 그릴 수 있게 0과 1로 된 줄들로."""
    import segno
    return [''.join('1' if x else '0' for x in row) for row in segno.make(url, error='m', micro=False).matrix]


class Quiet(logging.Filter):
    """인터넷 스캐너가 보내는 엉터리 요청은 기록에 쌓지 않는다. 진짜 오류도 같은 자리에서 난 것은 10분에 한 번만 적는다."""

    def __init__(self):
        super().__init__()
        self.told = {}

    def filter(self, r):
        e = r.exc_info[1] if r.exc_info else None
        if isinstance(e, (HttpProcessingError, RequestPayloadError, ConnectionError)):
            return False
        at = e.__traceback__ if e else None
        while at and at.tb_next:
            at = at.tb_next
        what, now = (type(e), at and (at.tb_frame.f_code.co_filename, at.tb_lineno)) if e else r.msg, time.monotonic()
        if now - self.told.get(what, -600) < 600:
            return False
        self.told[what] = now
        return True


async def serve(app):
    log = logging.getLogger('vox.web')
    if not log.filters:
        log.addFilter(Quiet())
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=2, keepalive_timeout=30, logger=log)
    await runner.setup()
    return runner


class Door:
    """인터넷 쪽 문. 주소가 바뀌거나 인증서가 만료되기 전에 알아서 다시 연다.

    길은 둘이다. 이 PC의 공인 IP로 바로 들어오거나(처음 값), 사용자가 켰으면 Cloudflare를 거쳐 들어온다.
    """

    def __init__(self, gate, talk, cloud=False):
        self.gate, self.talk, self.cloud = gate, talk, cloud
        self.listeners = []
        self.runners = []
        self.route = self.cert = None
        self.mapped = False                     # 공유기에 직접 문을 열어 두었는지
        self.tunnel = Tunnel(HOME)
        self.again = asyncio.Event()            # 창에서 "다시 해 보기"를 눌렀거나 길을 바꿨을 때

    async def close(self):
        for x in self.listeners:
            await x.stop()
        for r in self.runners:
            await r.cleanup()
        self.listeners, self.runners = [], []
        await asyncio.to_thread(self.tunnel.stop)

    async def leave(self):
        """문을 아주 닫는다. 공유기에 열어 둔 것도 되돌린다."""
        await self.close()
        if self.mapped:
            self.mapped = False
            try:
                await asyncio.wait_for(asyncio.to_thread(self.route.unmap), 4)
            except asyncio.TimeoutError:
                pass

    async def use(self, cloud):
        if cloud != self.cloud:
            self.cloud = cloud
            self.again.set()

    async def open(self):
        """열렸으면 None, 아니면 이유 목록."""
        self.again.clear()
        if self.cloud:
            await self.leave()
            tell('door', s='opening')
            return await self.round()
        await self.close()
        tell('door', s='opening')
        return await self.straight()

    # ------------------------------------------------ Cloudflare를 거치는 길
    async def round(self):
        print(L('· Connecting through Cloudflare.', '· Cloudflare를 거쳐 연결하는 중이야.'), flush=True)
        tell('door', s='cloud')
        app = App(self.gate, self.talk, [], cloud=True)
        runner = await serve(app.build())
        self.runners.append(runner)
        await web.TCPSite(runner, '127.0.0.1', 0).start()
        try:
            host = await self.tunnel.open(runner.addresses[0][1])
        except RuntimeError as e:
            return [str(e)]
        app.hosts.add(host)
        self.opened(host, f'https://{host}/', await self.tunnel.well() or None, [L('This address changes each time VOX starts.', '이 주소는 VOX를 켤 때마다 바뀌어.')])
        return None

    # ------------------------------------------------ 공인 IP로 바로 들어오는 길
    async def straight(self):
        route = self.route = await asyncio.to_thread(net.Route)
        if route.kind in ('offline', 'cgnat'):
            return route.advice()
        self.mapped = await asyncio.to_thread(route.map_ports)
        if route.kind == 'cgnat':
            return route.advice()
        clear = route.kind == 'direct' or self.mapped
        cert = self.cert = net.Certificate(HOME, route.public)
        url = f'https://{route.public}:{net.PORT}/'
        redirect = await serve(net.challenge_app(cert, url))
        self.runners.append(redirect)
        front = net.Listener(None, redirect.server, None)
        try:
            await front.start(net.ACME_PORT)
        except PermissionError:
            return [L(f'I\'m not allowed to open port {net.ACME_PORT}. Reinstalling the VOX package allows it, or run this on the PC: sudo sysctl net.ipv4.ip_unprivileged_port_start=80', f'{net.ACME_PORT}번 포트를 열 권한이 없어. VOX 패키지를 다시 설치하거나, PC에서 이걸 실행해 줘: sudo sysctl net.ipv4.ip_unprivileged_port_start=80')]
        except OSError:
            return [L(f'Another program is using port {net.ACME_PORT}.', f'{net.ACME_PORT}번 포트를 다른 프로그램이 쓰고 있어.')]
        self.listeners.append(front)
        if not cert.load() or cert.due():
            print(L('· Getting a security certificate. This usually takes about 10 seconds.', '· 보안 인증서를 받는 중이야. 보통 10초쯤 걸려.'), flush=True)
            tell('door', s='certificate')
            try:
                # 바깥에서 80번으로 못 들어오면 인증기관도 못 들어온다. 뻔히 안 될 부탁으로 하루치 기회를 쓰지 않는다.
                if cert.failed_lately() and await asyncio.to_thread(net.reachable, net.ACME_PORT) is False:
                    raise RuntimeError(net.Certificate.reason(acme.Refused('connection')))
                await cert.issue()
            except (RuntimeError, asyncio.TimeoutError) as e:
                if not cert.context:
                    return [str(e) or L('The certificate authority is taking too long to answer.', '인증기관 응답이 너무 늦어.')] + ([] if clear else route.advice())
                print('·', e)
        doors = App(self.gate, self.talk, [f'{route.public}:{net.PORT}', route.public])
        app = await serve(doors.build())
        self.runners.append(app)
        main = net.Listener(app.server, redirect.server, cert.context)
        doors.trust = main.trust
        try:
            await main.start(net.PORT)
        except OSError:
            return [L(f'Another program is using port {net.PORT}. Check whether VOX is already running.', f'{net.PORT}번 포트를 다른 프로그램이 쓰고 있어. VOX가 이미 켜져 있는지 봐 줘.')]
        self.listeners.append(main)
        seen = await asyncio.to_thread(net.reachable, net.PORT)
        notes = []
        if seen is False:
            notes = [L('✗ An outside server couldn\'t reach this port. Check the firewall or router.', '✗ 외부 확인 서버가 이 포트에 들어오지 못했어. 방화벽이나 공유기를 확인해 줘.'), *route.advice()]
        elif route.kind == 'nat' and not await asyncio.to_thread(net.answers, route.public, net.PORT, 3):
            notes = [L('On this Wi-Fi the router may not let your phone in. If it doesn\'t open, turn off Wi-Fi on the iPhone.', '이 와이파이에서는 공유기가 폰을 안 들여보낼 수도 있어. 안 열리면 아이폰 와이파이를 끄고 해 봐.')]
        self.opened(f'{route.public}:{net.PORT}', url, seen, notes)
        return None

    def opened(self, shown, url, seen, notes):
        first = {True: [L('✓ Confirmed that it can be reached from the internet.', '✓ 인터넷에서 실제로 들어와지는 것까지 확인했어.')], False: [],
                 None: [L('· The outside checking service didn\'t answer, so I don\'t know yet whether it can be reached.', '· 외부 접속 확인 서버가 응답하지 않아서, 바깥에서 되는지는 아직 몰라.')]}[seen]
        banner(shown, first + notes)
        tell('door', s='open', url=shown, qr=squares(url), seen=seen, lines=notes, cloud=self.cloud)
        self.talk.tower.here(url)

    # ------------------------------------------------ 지켜보기
    async def nudged(self, seconds):
        """그동안 창에서 부르면 True."""
        try:
            await asyncio.wait_for(self.again.wait(), seconds)
            return True
        except asyncio.TimeoutError:
            return False

    async def moved(self, slow):
        """바로 들어오는 길이 그대로인지 본다. 다시 열어야 하면 True. slow일 때만 바깥과 공유기에 물어본다."""
        route = self.route
        now = await asyncio.to_thread(net.route_address)
        if now and now != route.lan:
            return True
        if slow and route.kind == 'nat':
            public = await asyncio.to_thread(net.public_address)
            if public and public != route.public and public == await asyncio.to_thread(net.public_address):
                return True
            if self.mapped:                     # 공유기를 껐다 켜면 열어 둔 문이 사라진다
                await asyncio.to_thread(route.map_ports)
                return route.kind != 'nat'
        return False

    async def watch(self):
        """열린 문을 지켜본다. 다시 열어야 할 때 돌아온다."""
        retry, turn, bad = dt.datetime.min, 0, 0
        while not await self.nudged(60):
            turn += 1
            if self.cloud:
                bad = 0 if await self.tunnel.well() else bad + 1
                if not self.tunnel.alive() or bad >= 4 and await asyncio.to_thread(net.public_address):
                    print(L('· The Cloudflare connection broke. Opening a new one.', '· Cloudflare 연결이 끊겼어. 새로 열게.'), flush=True)
                    return
                continue
            if await self.moved(turn % 5 == 0):
                print(L('· The PC\'s internet address changed. Opening again.', '· PC의 인터넷 주소가 바뀌었어. 다시 열게.'), flush=True)
                return
            if self.cert.due() and dt.datetime.now() > retry:
                try:
                    await self.cert.issue()
                    print(L('✓ Renewed the security certificate.', '✓ 보안 인증서를 갱신했어.'))
                except (RuntimeError, asyncio.TimeoutError) as e:
                    print('·', e)
                    retry = dt.datetime.now() + dt.timedelta(hours=2)

    async def run(self):
        while not self.gate.pin.size:           # PIN을 정하기 전에는 인터넷에 열지 않는다
            tell('door', s='pin')
            await asyncio.sleep(.5)
        while True:
            problem = await self.open()
            if not problem:
                await self.watch()
                continue
            await self.close()
            print(L('\n✗ The iPhone can\'t connect yet.', '\n✗ 아직 아이폰에서 접속할 수 없어.'))
            for p in problem:
                print('  ' + p)
            tell('door', s='problem', lines=[p.strip() for p in problem], cloud=self.cloud)
            if not self.cloud:
                print(L('  Another way that needs no router setup: vox --terminal --cloud', '  공유기를 안 건드리는 다른 길: vox --terminal --cloud'))
            print(L('  Fix this and I\'ll try again by myself within a minute.\n', '  고치면 1분 안에 알아서 다시 시도할게.\n'), flush=True)
            await self.nudged(15 if self.route and self.route.kind == 'offline' and not self.cloud else 60)


async def main():
    os.umask(0o077)
    HOME.mkdir(parents=True, exist_ok=True)
    settings = Settings(HOME)
    log = lambda s: print(s, flush=True)  # noqa: E731
    desktop = await asyncio.to_thread(this_pc, [Path(__file__).resolve().parent.parent, HOME])
    engine = Engine(HOME, (MIND, EYES))
    memory = Memory(HOME / 'memory.db')
    speech, brain = Speech(settings), Brain(desktop, memory, engine.url, settings)
    gate = Gate(settings, HOME, tell)
    brain.card, speech.clear = speech, brain.close_eyes
    brain.shield = Shield(settings, HOME, desktop)
    talk = Talk(speech, brain, Library(engine, HOME, settings), settings, gate, HOME)
    speech.load(log, HOME)

    async def warm():
        if talk.resting:                        # 쉬는 사이에 엔진만 다시 켜졌다. 부르면 그때 올린다
            return
        try:
            brain.mind = await talk.library.mind()
        except ToolError:
            pass
        await brain.warm()
        log(L('✓ Brain ready', '✓ 머리 준비됨'))
        speech.wake()                           # 생각하는 모델 다음에 목소리, 그다음에 눈. 자리가 모자라면 눈은 볼 때 올린다
        await speech.settled()
        if not talk.elsewhere():
            await brain.open_eyes()
        log(L('✓ Eyes ready', '✓ 눈 준비됨'))
        try:                                    # 이 PC에 있는 앱 이름을 귀에 알려 준다
            apps = await asyncio.to_thread(desktop.apps)
            speech.apps = [a.get_name() or '' for a in apps]
        except Exception as e:                  # noqa: BLE001 — 없어도 듣는 데는 지장이 없다
            log(f'· {type(e).__name__}: {e}')

    async def report():
        """귀, 목소리, 머리가 준비되는 대로 창에 알린다."""
        last = None
        while True:
            now = {**talk.ready(), 'nap': talk.resting, 'lang': settings['lang'], 'eyes': settings['eyes'], 'hat': settings['hat'], 'paws': settings['paws'], 'stickers': settings['stickers'], 'handsoff': settings['handsoff'] is True}
            if now != last:
                last = now
                tell('ready', **now)
            await asyncio.sleep(.5)

    done = asyncio.Event()
    tasks = [asyncio.create_task(engine.run(log, warm)), asyncio.create_task(report()), asyncio.create_task(talk.idle()), asyncio.create_task(talk.mail.run()), asyncio.create_task(talk.alarms.run()), asyncio.create_task(talk.cues()), asyncio.create_task(talk.tower.run())]
    door = None
    if LOCAL:
        runner = await serve(App(gate, talk, [f'127.0.0.1:{net.PORT}', f'localhost:{net.PORT}'], 'http').build())
        await web.TCPSite(runner, '127.0.0.1', net.PORT).start()
        banner(L(f'http://localhost:{net.PORT} (this PC only)', f'http://localhost:{net.PORT} (이 PC에서만)'))
        tell('door', s='open', url=f'localhost:{net.PORT}', qr=squares(f'http://localhost:{net.PORT}'), seen=None, lines=[])
        talk.tower.here(f'http://localhost:{net.PORT}')
    else:
        door = Door(gate, talk, '--cloud' in sys.argv)
        tasks.append(asyncio.create_task(door.run()))
    watched = tasks[3:]
    loop = asyncio.get_running_loop()

    async def told(m):
        """앱 창이 시킨 것."""
        if m.get('do') == 'stop':
            done.set()
        elif m.get('do') == 'pin':              # 창에서 PIN을 정했다. 다른 기기는 새 PIN으로 다시 들어온다
            gate.renewed()
            talk.tower.drop()
            talk.helm.leave('pc')
            tell('drivers', n=0)
            await talk.shut()
        elif m.get('do') == 'wheel':            # 조종 PIN을 정했거나 지웠다
            gate.wheel.load()
            talk.helm.leave('pc')
            await talk.send(t='wheel', size=gate.wheel.size)
        elif m.get('do') == 'undrive':          # 폰으로 조종해도 된다고 했던 것을 모두 거둔다
            gate.unlet()
            talk.helm.leave('pc')
            tell('drivers', n=0)
        elif m.get('do') == 'tower':            # 홈 화면 앱
            await talk.tower.switch(m.get('on') is True)
            await talk.send(t='bell', bell=talk.bell_view())
        elif m.get('do') == 'again' and door:
            door.again.set()
        elif m.get('do') == 'cloud' and door:
            await door.use(m.get('on') is True)
        elif m.get('do') == 'set':
            await talk.set_(m)
        elif m.get('do') == 'desk' and isinstance(m.get('m'), dict):
            await App.careful(talk.at_desk(m['m']))
        elif m.get('do') == 'drop':             # PC에서 복스한테 끌어다 준 파일
            await App.careful(talk.dropped(m.get('paths'), m.get('to'), m.get('mine') is True))
    tell('drivers', n=len(gate.drivers))
    talk.tower.tell = lambda **k: tell('tower', qr=squares(k['link']) if k['link'] else [], **k)
    talk.tower.show()
    listen(lambda m: asyncio.run_coroutine_threadsafe(told(m), loop), lambda: loop.call_soon_threadsafe(done.set))
    if sys.platform != 'win32':
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            loop.add_signal_handler(s, done.set)
    stop = asyncio.create_task(done.wait())
    await asyncio.wait([stop, *watched], return_when=asyncio.FIRST_COMPLETED)
    failed = False
    for t in watched:
        if t.done() and t.exception():
            failed = True
            print(L('✗ Server error:', '✗ 서버 오류:'), repr(t.exception()))
    print(L('\nStopping VOX…', '\nVOX를 끄는 중…'), flush=True)
    await talk.send(t='bye')
    await asyncio.gather(asyncio.sleep(.3), talk.tower.bye())
    for t in tasks:
        t.cancel()
    if door:
        await door.leave()
    desktop.screen.close()
    if speech.natural:
        speech.natural.stop()
    engine.stop()
    if not APP and sys.stdin and sys.stdin.isatty() and sys.platform != 'win32':
        # 원격으로 입력한 글자가 이 터미널에 쌓여 있다가 종료 후 셸로 들어가는 일을 막는다
        import termios
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
    os._exit(1 if failed else 0)


if __name__ == '__main__':
    asyncio.run(main(), **({'loop_factory': asyncio.SelectorEventLoop} if sys.platform == 'win32' else {}))
