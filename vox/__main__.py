"""VOX 시작점. 보통은 start.sh로 실행한다."""
import asyncio
import datetime as dt
import os
import signal
import sys
import termios
from pathlib import Path

from aiohttp import web

from .lang import L
from .settings import Settings
from . import net
from .app import App, Gate, Talk
from .brain import EYES, MIND, Brain
from .desktop import Desktop, ToolError
from .engine import Engine
from .memory import Memory
from .models import Library
from .speech import Speech

HOME = Path(os.getenv('VOX_HOME', Path.home() / '.local/share/vox'))
LOCAL = '--local' in sys.argv       # 이 PC에서만 시험할 때. 인터넷에 열지 않는다.


def banner(url, pin, notes=()):
    line = '─' * 46
    print(L(f'\n{line}\n\n   Open in iPhone Safari    {url}\n   PIN                      {pin}\n', f'\n{line}\n\n   아이폰 Safari 주소창에   {url}\n   PIN                      {pin}\n'))
    for n in notes:
        print('   ' + n)
    print(L(f'{line}\n   Press Ctrl+C to stop\n', f'{line}\n   끄려면 Ctrl+C\n'), flush=True)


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

    async def close(self):
        for x in self.listeners:
            await x.stop()
        for r in self.runners:
            await r.cleanup()
        self.listeners, self.runners = [], []

    async def open(self):
        """열렸으면 None, 아니면 이유 목록."""
        await self.close()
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
            return [L(f'I\'m not allowed to open port {net.ACME_PORT}. Run ./start.sh and it will set this up after asking for your password once.', f'{net.ACME_PORT}번 포트를 열 권한이 없어. ./start.sh로 실행하면 한 번만 암호를 묻고 자동으로 설정해 줘.')]
        except OSError:
            return [L(f'Another program is using port {net.ACME_PORT}. To check: sudo ss -ltnp "sport = :{net.ACME_PORT}"', f'{net.ACME_PORT}번 포트를 다른 프로그램이 쓰고 있어. 확인: sudo ss -ltnp "sport = :{net.ACME_PORT}"')]
        self.listeners.append(front)
        if not cert.load() or cert.due():
            print(L('· Getting a security certificate. This usually takes about 10 seconds.', '· 보안 인증서를 받는 중이야. 보통 10초쯤 걸려.'), flush=True)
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
        banner(f'{route.public}:{net.PORT}', self.gate.pin, notes)
        return None

    async def run(self):
        while True:
            problem = await self.open()
            if problem:
                await self.close()
                print(L('\n✗ The iPhone can\'t connect yet.', '\n✗ 아직 아이폰에서 접속할 수 없어.'))
                for p in problem:
                    print('  ' + p)
                print(L('  Fix this and I\'ll try again by myself within a minute.\n', '  고치면 1분 안에 알아서 다시 시도할게.\n'), flush=True)
                await asyncio.sleep(60)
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
    desktop = await asyncio.to_thread(Desktop, [Path(__file__).resolve().parent.parent, HOME])
    engine = Engine(HOME, (MIND, EYES))
    memory = Memory(HOME / 'memory.db')
    speech, brain = Speech(settings), Brain(desktop, memory, engine.url, settings)
    gate = Gate(settings)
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
    tasks = [asyncio.create_task(engine.run(log, warm))]
    door = None
    if LOCAL:
        runner = await serve(App(gate, talk, [f'127.0.0.1:{net.PORT}', f'localhost:{net.PORT}'], 'http').build())
        await web.TCPSite(runner, '127.0.0.1', net.PORT).start()
        banner(L(f'http://localhost:{net.PORT} (this PC only)', f'http://localhost:{net.PORT} (이 PC에서만)'), gate.pin)
    else:
        door = Door(gate, talk)
        tasks.append(asyncio.create_task(door.run()))
    done = asyncio.Event()
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        asyncio.get_running_loop().add_signal_handler(s, done.set)
    stop = asyncio.create_task(done.wait())
    await asyncio.wait([stop, *tasks[1:]], return_when=asyncio.FIRST_COMPLETED)
    for t in tasks[1:]:
        if t.done() and t.exception():
            print(L('✗ Server error:', '✗ 서버 오류:'), repr(t.exception()))
    print(L('\nStopping VOX…', '\nVOX를 끄는 중…'))
    await talk.send(t='bye')
    await asyncio.sleep(.3)
    for t in tasks:
        t.cancel()
    if door:
        await door.close()
    desktop.screen.close()
    engine.stop()
    if sys.stdin.isatty():
        # 원격으로 입력한 글자가 이 터미널에 쌓여 있다가 종료 후 셸로 들어가는 일을 막는다
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
    os._exit(0)


if __name__ == '__main__':
    asyncio.run(main())
