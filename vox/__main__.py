"""VOX 서버. 보통은 앱 창(host.py)이 켠다."""
import sys

if '--console' in sys.argv:           # 윈도우 터미널 도우미. 무거운 것을 불러오기 전에 갈라진다
    from .console import helper
    helper(int(sys.argv[-1]))
    sys.exit()

import asyncio
import datetime as dt
import os
import signal
from pathlib import Path

from aiohttp import web

from . import net
from .app import App, Talk
from .brain import EYES, MIND, Brain
from .desktop import ToolError, this_pc
from .engine import Engine
from .gate import Gate
from .lang import L
from .link import APP, listen, tell
from .memory import Memory
from .models import Library
from .prepare import HOME
from .settings import Settings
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


async def serve(app):
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=2)
    await runner.setup()
    return runner


class Door:
    """인터넷 쪽 문. 주소가 바뀌거나 인증서가 만료되기 전에 알아서 다시 연다."""

    def __init__(self, gate, talk):
        self.gate, self.talk = gate, talk
        self.listeners = []
        self.runners = []
        self.addr = None
        self.again = asyncio.Event()            # 창에서 "다시 해 봐"를 눌렀을 때

    async def close(self):
        for x in self.listeners:
            await x.stop()
        for r in self.runners:
            await r.cleanup()
        self.listeners, self.runners = [], []

    async def open(self):
        """열렸으면 None, 아니면 이유 목록."""
        await self.close()
        tell('door', s='opening')
        route = await asyncio.to_thread(net.Route)
        self.addr = route.public
        if route.kind in ('offline', 'cgnat'):
            return route.advice()
        mapped = route.kind == 'direct' or await asyncio.to_thread(route.map_ports)
        if route.kind == 'cgnat':
            return route.advice()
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
                await cert.issue()
            except (RuntimeError, asyncio.TimeoutError) as e:
                if not cert.context:
                    return [str(e) or L('The certificate authority is taking too long to answer.', '인증기관 응답이 너무 늦어.')] + ([] if mapped else route.advice())
                print('·', e)
        app = await serve(App(self.gate, self.talk, [f'{route.public}:{net.PORT}', route.public]).build())
        self.runners.append(app)
        main = net.Listener(app.server, redirect.server, cert.context)
        try:
            await main.start(net.PORT)
        except OSError:
            return [L(f'Another program is using port {net.PORT}. Check whether VOX is already running.', f'{net.PORT}번 포트를 다른 프로그램이 쓰고 있어. VOX가 이미 켜져 있는지 봐 줘.')]
        self.listeners.append(main)
        seen = await asyncio.to_thread(net.reachable, net.PORT)
        notes = {True: [L('✓ Confirmed that it can be reached from the internet.', '✓ 인터넷에서 실제로 들어와지는 것까지 확인했어.')],
                 False: [L('✗ An outside server couldn\'t reach this port. Check the firewall or router.', '✗ 외부 확인 서버가 이 포트에 들어오지 못했어. 방화벽이나 공유기를 확인해 줘.'), *route.advice()],
                 None: [L('· The outside checking service didn\'t answer, so I don\'t know yet whether it can be reached.', '· 외부 접속 확인 서버가 응답하지 않아서, 바깥에서 되는지는 아직 몰라.')]}[seen]
        banner(f'{route.public}:{net.PORT}', notes)
        tell('door', s='open', url=f'{route.public}:{net.PORT}', qr=squares(url), seen=seen, lines=[] if seen is not False else notes)
        return None

    async def run(self):
        while not self.gate.pin.size:           # PIN을 정하기 전에는 인터넷에 열지 않는다
            tell('door', s='pin')
            await asyncio.sleep(.5)
        while True:
            problem = await self.open()
            if problem:
                await self.close()
                print(L('\n✗ The iPhone can\'t connect yet.', '\n✗ 아직 아이폰에서 접속할 수 없어.'))
                for p in problem:
                    print('  ' + p)
                tell('door', s='problem', lines=[p.strip() for p in problem])
                print(L('  Fix this and I\'ll try again by myself within a minute.\n', '  고치면 1분 안에 알아서 다시 시도할게.\n'), flush=True)
                self.again.clear()
                try:
                    await asyncio.wait_for(self.again.wait(), 60)
                except asyncio.TimeoutError:
                    pass
                continue
            retry = dt.datetime.min
            while True:
                await asyncio.sleep(60)
                now = await asyncio.to_thread(net.route_address)
                if now and net.is_public(now) and now != self.addr:
                    print(L('· The PC\'s internet address changed. Opening again.', '· PC의 인터넷 주소가 바뀌었어. 다시 열게.'))
                    break
                if self.cert.due() and dt.datetime.now() > retry:
                    try:
                        await self.cert.issue()
                        print(L('✓ Renewed the security certificate.', '✓ 보안 인증서를 갱신했어.'))
                    except (RuntimeError, asyncio.TimeoutError) as e:
                        print('·', e)
                        retry = dt.datetime.now() + dt.timedelta(hours=2)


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
    talk = Talk(speech, brain, Library(engine, HOME, settings), settings, gate)
    speech.load(log, HOME)

    async def warm():
        try:
            brain.mind = await talk.library.mind()
        except ToolError:
            pass
        await brain.warm()
        log(L('✓ Brain ready', '✓ 머리 준비됨'))
        if not talk.elsewhere():
            await brain.open_eyes()
        log(L('✓ Eyes ready', '✓ 눈 준비됨'))

    async def report():
        """귀, 목소리, 머리가 준비되는 대로 창에 알린다."""
        last = None
        while True:
            now = {**talk.ready(), 'lang': settings['lang'], 'eyes': settings['eyes']}
            if now != last:
                last = now
                tell('ready', **now)
            await asyncio.sleep(.5)

    done = asyncio.Event()
    tasks = [asyncio.create_task(engine.run(log, warm)), asyncio.create_task(report())]
    door = None
    if LOCAL:
        runner = await serve(App(gate, talk, [f'127.0.0.1:{net.PORT}', f'localhost:{net.PORT}'], 'http').build())
        await web.TCPSite(runner, '127.0.0.1', net.PORT).start()
        banner(L(f'http://localhost:{net.PORT} (this PC only)', f'http://localhost:{net.PORT} (이 PC에서만)'))
        tell('door', s='open', url=f'localhost:{net.PORT}', qr=squares(f'http://localhost:{net.PORT}'), seen=None, lines=[])
    else:
        door = Door(gate, talk)
        tasks.append(asyncio.create_task(door.run()))
    watched = tasks[2:]
    loop = asyncio.get_running_loop()

    async def told(m):
        """앱 창이 시킨 것."""
        if m.get('do') == 'stop':
            done.set()
        elif m.get('do') == 'pin':              # 창에서 PIN을 정했다. 다른 기기는 새 PIN으로 다시 들어온다
            gate.renewed()
            await talk.shut()
        elif m.get('do') == 'again' and door:
            door.again.set()
        elif m.get('do') == 'set':
            await talk.set_(m)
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
    await asyncio.sleep(.3)
    for t in tasks:
        t.cancel()
    if door:
        await door.close()
    desktop.screen.close()
    engine.stop()
    if not APP and sys.stdin and sys.stdin.isatty() and sys.platform != 'win32':
        # 원격으로 입력한 글자가 이 터미널에 쌓여 있다가 종료 후 셸로 들어가는 일을 막는다
        import termios
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
    os._exit(1 if failed else 0)


if __name__ == '__main__':
    asyncio.run(main(), **({'loop_factory': asyncio.SelectorEventLoop} if sys.platform == 'win32' else {}))
