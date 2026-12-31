"""VOX 앱. 창을 띄우고, 필요한 것을 설치하고, 서버를 켜고 지켜본다.

창 안의 화면은 이 프로그램이 127.0.0.1에 여는 작은 페이지(web/desk.html)다. 주소에 비밀 글자가 들어 있어서 다른 프로그램은 열 수 없다.
"""
import ipaddress
import json
import os
import socket
import queue
import secrets
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .builder import GUARD, Studio
from . import NAME, VERSION, lang
from .gate import Pin, weak
from .house import housed
from .lang import L
from .prepare import HOME, QUIET, ROOT, WINDOWS, Prepare, Stopped
from .settings import RULES
from .signed import number
from .update import Update

WEB, SITE = ROOT / 'web', 'https://heyvox.pages.dev/#download'
FILES = {'': 'desk.html', 'widget': 'widget.html', 'talk': 'talk.html', 'hang': 'hang.html', 'home': 'home.html', 'room': 'room.html', **{n: n for n in ('desk.js', 'desk.css', 'widget.js', 'widget.css', 'hang.js', 'hang.css', 'home.js', 'home.css', 'home.webp', 'house.js', 'room.js', 'room.css', 'room3d.js', 'deco.js', 'room.bin', 'talk.js', 'talk.css', 'apps.js', 'apps.css', 'skillbox.js', 'rig.js', 'rig.css', 'chat.js', 'bag.js', 'lang.js', 'style.css', 'face.js', 'wear.js', 'hands.webp', 'snap.webp', 'bells.webp', 'cover.webp', 'stickers.webp', 'inter.woff2', 'inter-ext.woff2', 'icon.png', *(f'hat-{h}.webp' for h in RULES['hat'][1] if h != 'none'))}}
KINDS = {'html': 'text/html; charset=utf-8', 'js': 'text/javascript; charset=utf-8', 'css': 'text/css; charset=utf-8', 'webp': 'image/webp', 'png': 'image/png', 'woff2': 'font/woff2', 'bin': 'application/octet-stream'}


def public(url):
    """웹 주소가 http(s)이고 인터넷에 있는 곳(집 안 기기나 이 PC가 아닌 곳)이면 그 주소를, 아니면 None을 돌려준다."""
    try:
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password:
            return None
        ips = {x[4][0] for x in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == 'https' else 80), type=socket.SOCK_STREAM)}
        return url if ips and all(ipaddress.ip_address(ip.split('%')[0]).is_global for ip in ips) else None
    except (OSError, ValueError, UnicodeError):
        return None


class Hop(urllib.request.HTTPRedirectHandler):
    """옮겨 가는 곳도 인터넷에 있는 곳이어야 따라간다."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, newurl) if public(newurl) else None


def peek(url):
    """VOXbrowser 안에 띄워도 되는 사이트인지 본다. 사이트가 다른 화면 안에 넣는 걸 막아 뒀으면(X-Frame-Options, frame-ancestors) 진짜 브라우저로 열게 한다."""
    if not public(url):
        return {'ok': False}
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36', 'Accept': 'text/html,*/*'})
        with urllib.request.build_opener(Hop).open(req, timeout=8) as r:
            final, xfo, csp = r.geturl(), r.headers.get('X-Frame-Options', ''), ' '.join(r.headers.get_all('Content-Security-Policy') or [])
    except Exception:
        return {'ok': False}
    ancestors = next((p.split()[1:] for p in csp.split(';') if p.split()[:1] == ['frame-ancestors']), None)
    framed = final.startswith('https://') and not xfo.strip() and (ancestors is None or '*' in ancestors)
    return {'ok': True, 'frame': framed, 'url': final}


LOCAL = ['--local'] if '--local' in sys.argv else []        # 이 PC에서만 시험할 때. 인터넷에 열지 않는다


def settings():
    try:
        saved = json.loads((HOME / 'settings.json').read_text('utf-8'))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


class Log:
    """화면에 찍던 기록을 파일로. 너무 커지면 앞을 버린다."""

    MOST = 2_000_000

    def __init__(self, file):
        self.file, self.lock = file, threading.Lock()
        self.open()

    def open(self):
        size = 0
        try:
            size = self.file.stat().st_size if self.file.exists() else 0
            if size > self.MOST:
                self.file.write_bytes(self.file.read_bytes()[-300_000:])
                size = 300_000
        except OSError:
            size = 0                             # 지금은 못 줄인다. 다시 이만큼 쌓이면 또 해 본다
        self.out, self.room = self.file.open('a', encoding='utf-8', errors='replace'), self.MOST - size

    def write(self, line):
        with self.lock:
            try:
                self.out.write(line)
                self.out.flush()
                self.room -= len(line.encode('utf-8', 'replace'))
                if self.room < 0:                # 켜져 있는 동안에도 끝없이 커지지 않게
                    self.out.close()
                    self.open()
            except (OSError, ValueError):
                pass                             # 디스크가 꽉 차도 VOX는 멈추지 않는다

    def flush(self):
        pass


class Host:
    def __init__(self):
        own = settings()
        lang.use(own.get('lang', 'en'))
        self.wheel = Pin(HOME, 'helm.json')
        self.studio, self.apps, self.inside = Studio(), {}, set()     # Code Mode에서 만든 앱을 PC에서 열어 볼 때 쓴다. apps: 주소의 비밀 글자 → 앱 폴더
        self.pin, self.window, self.server, self.leaving = Pin(HOME), None, None, False
        self.key, self.watchers, self.lock = secrets.token_urlsafe(24), [], threading.Lock()
        self.last, self.begun, self.update = [], 0, Update(self)
        self.child, self.guest, self.needed, self.fell = None, False, False, []         # 화면 구석의 작은 복스(widget.py)와, 그것이 저절로 꺼진 때들
        try:
            self.own = json.loads((HOME / 'host.json').read_text('utf-8'))
        except (OSError, ValueError):
            self.own = {}
        self.state = {'wheel': self.wheel.size, 'step': 'setup', 'what': '', 'done': 0, 'total': 0, 'url': '', 'qr': [], 'lines': [], 'phone': False, 'face': 'idle', 'nap': False, 'ready': {}, 'tries': 0, 'pin': self.pin.size,
                      'lang': own.get('lang', 'en'), 'eyes': own.get('eyes', 'blue'), 'hat': own.get('hat', 'none'), 'paws': own.get('paws', 'eyes'), 'stickers': own.get('stickers', ''), 'login': self.autostart(), 'keep': self.own.get('keep', True), 'check': self.own.get('check', True), 'looked': '', 'update': None, 'fresh': self.fresh(), 'cloud': self.own.get('cloud') is True, 'home': housed(self.own.get('home')), 'desk': False, 'app': None, 'ring': None, 'ask': None, 'helm': False, 'drivers': 0, 'deskable': WINDOWS or bool(os.getenv('DISPLAY')), 'version': NAME, 'windows': WINDOWS}

    def fresh(self):
        """방금 새 버전으로 바뀌었으면 그 버전. 한 번만 알려 준다."""
        before, self.own['version'] = self.own.get('version'), VERSION
        if before != VERSION:
            HOME.mkdir(parents=True, exist_ok=True)
            self.save()
        return NAME if before and number(before) < number(VERSION) else ''

    # ------------------------------------------------ 상태 알리기
    def tell(self, **new):
        with self.lock:
            if all(self.state.get(k) == v for k, v in new.items()):
                return
            self.state.update(new)
            for q, _ in self.watchers:
                q.put(new)

    def to_window(self, m):
        """이 앱 창의 페이지에만 전한다. 상태로 남기지 않는다."""
        with self.lock:
            for q, near in self.watchers:
                if not near:
                    q.put(m)

    def pass_on(self, m):
        """대화에서 일어난 일을 작은 복스와 PC 대화 창에만 전한다. 여기에는 남기지 않는다."""
        with self.lock:
            for q, near in self.watchers:
                if near:
                    q.put({'talk': m})

    # ------------------------------------------------ 서버
    def work(self):
        """설치 → 서버 켜기 → 지켜보기. 죽으면 다시 켠다."""
        quick = 0
        while not self.leaving:
            try:
                self.tell(step='setup', what=L('Getting ready', '준비하는 중'), done=0, total=0, lines=[])
                shown = [0.]

                def report(what, done, total):
                    if time.monotonic() - shown[0] > .2 or what != self.state['what']:
                        shown[0] = time.monotonic()
                        self.tell(what=what, done=done, total=total)
                command, env = Prepare(report).run()
            except Stopped as e:
                self.tell(step='failed', lines=[str(e)])
                self.pause(60)
                continue
            except Exception as e:
                print(traceback.format_exc(), flush=True)
                self.tell(step='failed', lines=[f'{type(e).__name__}: {e}'[:200]])
                self.pause(60)
                continue
            self.begun = time.monotonic()
            self.tell(step='opening', what='', done=0, total=0)
            code = self.serve(command + LOCAL + (['--cloud'] if self.own.get('cloud') is True else []), env)
            if self.leaving:
                return
            self.tell(ring=None, ask=None, helm=False)      # 서버와 함께 끝난 일들
            self.visit()
            quick = quick + 1 if time.monotonic() - self.begun < 60 else 0
            print(L(f'· The server stopped ({code}). Starting it again.', f'· 서버가 멈췄어 ({code}). 다시 켤게.'), flush=True)
            if quick >= 3:
                self.tell(step='failed', phone=False, lines=[L('VOX keeps stopping. The last lines of the log:', 'VOX가 자꾸 멈춰. 기록의 마지막 부분이야:'), *self.last[-4:]])
                self.pause(120)
                quick = 0

    def pause(self, seconds):
        self.wake = threading.Event()
        self.wake.wait(seconds)

    def serve(self, command, env):
        self.server = subprocess.Popen(command, env=env, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', **QUIET)
        for line in self.server.stdout:
            if line.startswith('\x1e'):
                try:
                    self.heard(json.loads(line[1:]))
                except (ValueError, KeyError):
                    pass
            else:
                print(line, end='', flush=True)
                if line.strip():
                    self.last = [*self.last, line.strip()[:160]][-20:]
        return self.server.wait()

    def heard(self, m):
        ev = m['ev']
        if ev == 'door':
            step = {'opening': 'opening', 'certificate': 'opening', 'cloud': 'opening', 'pin': 'opening', 'open': 'open', 'problem': 'problem'}[m['s']]
            self.tell(step=step, what={'certificate': L('Getting a security certificate', '보안 인증서를 받는 중'), 'cloud': L('Connecting through Cloudflare', 'Cloudflare로 잇는 중')}.get(m['s'], ''), **{k: m[k] for k in ('url', 'qr', 'lines') if k in m})
        elif ev == 'ready':
            lang.use(m['lang'])
            self.tell(ready={k: m[k] for k in ('hear', 'voice', 'mind')}, nap=m.get('nap') is True, lang=m['lang'], eyes=m['eyes'], hat=m.get('hat', 'none'), paws=m.get('paws', 'eyes'), stickers=m.get('stickers', ''), handsoff=m.get('handsoff') is True)
            if m['mind'] == 'ready':
                self.tell(get=None)
        elif ev == 'get':
            self.tell(get={'name': m['name'], 'done': m['done'], 'total': m['total']} if m['name'] else None)
        elif ev == 'stuck':
            self.tell(stuck=m['why'])
        elif ev == 'phone':
            self.tell(phone=m['on'], face='idle', tries=0 if m['on'] else self.state['tries'])
        elif ev == 'face':
            self.tell(face=m['s'])
        elif ev == 'pin':
            self.tell(pin=m['size'])
        elif ev == 'tries':
            self.tell(tries=m['n'])
        elif ev == 'desk':
            self.pass_on(m['m'])
        elif ev == 'box':                       # JS 스킬. 이 창의 페이지(skillbox.js)만 받는다
            self.to_window({'box': m['m']})
        elif ev == 'ring':
            self.toll(m if m['on'] else None)
        elif ev == 'ask':                       # 미리 허락받은 일을 하기 전에 30초 동안 물어본다
            self.tell(ask=m if m['on'] else None)
            self.visit()
        elif ev == 'helm':                      # 폰에서 이 PC를 조종하는 동안에는 PC 화면에 꼭 보이게 한다
            self.tell(helm=m['on'])
            self.visit()
        elif ev == 'tower':                     # 주소가 안 바뀌는 홈 화면 앱(vox/tower.py)
            self.tell(app={k: m[k] for k in ('on', 'link', 'code', 'qr')})
        elif ev == 'drivers':
            self.tell(drivers=m['n'])

    # ------------------------------------------------ 데스크탑 모드: 화면 구석의 작은 복스
    def toll(self, m):
        """알람이 울린다. 데스크탑 모드가 꺼져 있으면 작은 복스가 울리는 동안만 왔다 가고, 그럴 수 없는 PC에서는 이 앱의 창을 연다."""
        self.tell(ring=m)
        self.visit()

    def visit(self):
        """데스크탑 모드가 꺼져 있어도 작은 복스가 꼭 있어야 하는 동안만 부른다."""
        self.needed = on = any(self.state[k] for k in ('ring', 'ask', 'helm'))
        if not on and self.guest:
            threading.Timer(6.2, lambda child=self.child: self.guest and child is self.child and not self.needed and self.desk(False)).start()
        elif on and not self.child:
            if self.state['deskable']:
                self.desk(True, guest=True)
            elif self.window:
                self.window.show()

    def desk(self, on, hello=False, guest=False):
        child, self.child, self.guest = self.child, None, on and guest
        if child:
            try:
                child.stdin.close()              # 입력이 끊기면 스스로 꺼진다
            except OSError:
                pass
        if on:
            try:
                self.child = child = subprocess.Popen([sys.executable, '-m', 'vox.widget'], cwd=ROOT, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                child.stdin.write(json.dumps({'url': f'http://127.0.0.1:{self.port}/{self.key}/', 'hello': hello, 'guest': guest, 'spot': self.own.get('spot'), 'house': self.own.get('house')}).encode() + b'\n')      # 주소에 비밀 글자가 있어서 명령줄에는 적지 않는다
                child.stdin.flush()
                threading.Thread(target=self.tend, args=(child,), daemon=True).start()
            except OSError as e:
                print(f'· desktop: {e}', flush=True)
                on = False
        else:
            self.order(do='desk', m={'t': 'bye'})
        self.tell(desk=on and not guest)

    def tend(self, child):
        """작은 복스를 지켜본다. 혼자 꺼지면 다시 부르고, 자꾸 꺼지면 그만둔다."""
        for n, line in enumerate(child.stdout):
            if line.startswith(b'\x1e'):         # 끌어다 놓은 파일의 자리. 페이지를 거치지 않고 바로 서버로 간다
                try:
                    m = json.loads(line[1:])
                    if 'spot' in m or 'house' in m:      # 복스나 집을 옮겼다. 다음에도 거기 있는다
                        self.own.update({k: m[k] for k in ('spot', 'house') if k in m})
                        self.save()
                    else:
                        self.order(do='drop', paths=m['paths'], to=m['to'], mine=m['mine'])
                except (ValueError, TypeError, KeyError):
                    pass
            elif n < 20:
                print('· desktop:', line.decode('utf-8', 'replace').strip()[:300], flush=True)
        code = child.wait()
        if child is not self.child or self.leaving:
            return
        if self.guest:
            self.desk(False)
            return
        self.fell = [t for t in self.fell if time.monotonic() - t < 120] + [time.monotonic()]
        self.desk(code != 3 and len(self.fell) < 3)

    def order(self, **what):
        try:
            self.server.stdin.write(json.dumps(what) + '\n')
            self.server.stdin.flush()
        except (AttributeError, OSError, ValueError):
            pass

    # ------------------------------------------------ 창에서 누른 것
    def do(self, m):
        what = m.get('do')
        if what == 'pin':
            try:
                if self.wheel.right(str(m.get('pin', ''))[:16]):        # 조종 PIN과 같으면 안 된다
                    return {'error': L('Use a different number from your control PIN.', '조종 PIN이랑 다른 번호로 해 줘.')}
                self.pin.set(str(m.get('pin', ''))[:16])
            except ValueError as e:
                return {'error': str(e)}
            self.order(do='pin')
            self.tell(pin=self.pin.size, tries=0)
        elif what == 'apps':
            return {'items': [{k: x[k] for k in ('id', 'title', 'when')} for x in self.studio.list()][:200]}
        elif what == 'app-run':
            d = self.studio.find(str(m.get('id')))
            if not d:
                return {}
            token = secrets.token_urlsafe(24)
            self.apps = dict([*self.apps.items()][-20:]) | {token: d}
            if m.get('inside') is True:          # 복스 컴퓨터 안에서 연다. 그 칸은 출처가 없어서(sandbox) frame-ancestors로는 늘 막히므로 이 주소만 뺀다. 주소는 비밀 글자라 다른 곳은 모른다
                self.inside = {*list(self.inside)[-19:], token}
            return {'url': f'/made/{token}', 'token': token}
        elif what == 'box':                      # JS 스킬을 돌릴 칸. 한 번만 열 수 있는 주소
            token = secrets.token_urlsafe(24)
            self.boxes = [*getattr(self, 'boxes', [])[-9:], token]
            return {'url': f'/box/{token}'}
        elif what == 'rig':                      # 복스의 컴퓨터. 앱처럼 떼어 놓고 띄운다
            token = secrets.token_urlsafe(24)
            self.apps = dict([*self.apps.items()][-20:]) | {token: 'rig'}
            return {'url': f'/made/{token}', 'token': token}
        elif what == 'app-keep' and self.apps.get(str(m.get('token'))) == 'rig':
            return {'ok': self.studio.store(m.get('data'), file=HOME / 'rig.json')}
        elif what == 'app-keep':                 # 앱이 저장해 달라고 한 것
            if d := self.apps.get(str(m.get('token'))):
                return {'ok': self.studio.store(m.get('data'), d)}
        elif what == 'web-peek':                 # 복스 컴퓨터의 VOXbrowser가 열려는 사이트
            return peek(str(m.get('url', ''))[:2000])
        elif what == 'open-web':                 # 막아 둔 사이트는 사람이 누르면 진짜 브라우저로 연다
            url = str(m.get('url', ''))[:2000]
            u = urllib.parse.urlsplit(url)
            if u.scheme in ('http', 'https') and u.hostname and not (u.username or u.password):
                threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
                return {'ok': True}
            return {'ok': False}
        elif what == 'wheel':                    # 조종 PIN. 빈칸이면 지운다
            pin = str(m.get('pin', ''))[:16]
            try:
                if not pin:
                    self.wheel.file.unlink(missing_ok=True)
                    self.wheel.load()
                elif self.pin.right(pin):
                    return {'error': L('Use a different number from your sign-in PIN.', '로그인 PIN이랑 다른 번호로 해 줘.')}
                else:
                    self.wheel.set(pin)
            except ValueError as e:
                return {'error': str(e)}
            self.order(do='wheel')
            self.tell(wheel=self.wheel.size)
        elif what == 'check':
            return {'error': why} if (why := weak(str(m.get('pin', '')))) else {}
        elif what == 'again':
            self.order(do='again')
            if hasattr(self, 'wake'):
                self.wake.set()
        elif what == 'set' and m.get('key') in ('lang', 'eyes'):
            if self.state['ready']:
                self.order(do='set', key=m['key'], value=m.get('value'))
            elif m['key'] == 'lang' and m.get('value') in ('en', 'ko'):       # 서버가 아직 없으면 직접 적어 둔다
                (HOME / 'settings.json').write_text(json.dumps({**settings(), 'lang': m['value']}, ensure_ascii=False, indent=1), 'utf-8')
                lang.use(m['value'])
                self.tell(lang=m['value'])
        elif what == 'login':
            self.autostart(bool(m.get('on')))
            self.tell(login=self.autostart())
        elif what == 'cloud':                   # 인터넷으로 나가는 길을 바꾸는 일이라 PC 앞에서만 할 수 있다
            self.own['cloud'] = m.get('on') is True
            self.save()
            self.tell(cloud=self.own['cloud'])
            self.order(do='cloud', on=self.own['cloud'])
        elif what == 'desk':
            self.own['desk'] = m.get('on') is True
            self.save()
            self.fell = []
            self.desk(self.own['desk'], hello=True)
        elif what == 'talk' and isinstance(m.get('m'), dict):      # 작은 복스와 PC 대화 창에서 한 말
            self.order(do='desk', m=m['m'])
        elif what == 'home':                    # 복스네 집을 꾸몄다
            if not (home := housed(m.get('home'))):
                return {'error': 'home'}
            self.own['home'] = home
            self.save()
            self.tell(home=home)
        elif what == 'keep':
            self.own['keep'] = bool(m.get('on'))
            self.save()
            self.tell(keep=self.own['keep'])
        elif what == 'auto':                    # 새 버전을 알아서 볼지
            self.own['check'] = m.get('on') is True
            self.save()
            self.tell(check=self.own['check'])
        elif what == 'look':
            self.tell(looked='looking')
            self.update.nudge.set()
        elif what == 'update':
            threading.Thread(target=self.update.go, daemon=True).start()
        elif what == 'page':                    # 받는 곳을 브라우저로 연다. 주소는 정해져 있다
            webbrowser.open(SITE)
        elif what == 'log':
            subprocess.Popen(['explorer', '/select,', str(HOME / 'vox.log')] if WINDOWS else ['xdg-open', str(HOME / 'vox.log')], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif what == 'takeover':
            threading.Thread(target=self.takeover, daemon=True).start()
        elif what == 'show' and self.window:
            self.window.show()
        elif what == 'app':                     # 홈 화면 앱을 켜고 끈다
            self.order(do='tower', on=m.get('on') is True)
        elif what == 'undrive':                 # 폰으로 조종해도 된다고 했던 것을 모두 거둔다
            self.order(do='undrive')
        elif what == 'quit':
            threading.Thread(target=self.quit, daemon=True).start()
        return {}

    def save(self):
        (HOME / 'host.json').write_text(json.dumps(self.own), 'utf-8')

    def closing(self):
        """창을 닫을 때. 계속 켜 두기로 했으면 True, 아니면 끄기 시작한다."""
        if self.own.get('keep', True) and self.state['step'] != 'busy':
            if not self.own.get('told'):
                self.own['told'] = True
                self.save()
                self.window.notice(L('VOX is still on', 'VOX는 계속 켜져 있어'), L('Open VOX again to see it or turn it off.', '다시 보거나 끄려면 VOX를 한 번 더 열어 줘.'))
            return True
        threading.Thread(target=self.quit, daemon=True).start()
        return False

    def quit(self, then=None):
        """끈다. then이 있으면 끄고 나서 그 명령으로 바뀐다(업데이트한 뒤 다시 켜기)."""
        self.leaving = True
        self.tell(step='bye')
        if self.server and self.server.poll() is None:
            self.order(do='stop')
            try:
                self.server.wait(12)
            except subprocess.TimeoutExpired:
                self.server.kill()
        (HOME / 'app.json').unlink(missing_ok=True)
        print(L('· VOX is off.', '· VOX를 껐어.'), flush=True)
        if then:
            os.execv(then[0], then)
        os._exit(0)

    def autostart(self, on=None):
        """컴퓨터에 로그인할 때 함께 켜기. on이 없으면 지금 상태만 본다."""
        if WINDOWS:
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run') as k:
                if on:
                    winreg.SetValueEx(k, 'VOX', 0, winreg.REG_SZ, f'"{sys.executable}" --hidden')
                try:
                    if on is False:
                        winreg.DeleteValue(k, 'VOX')
                    return bool(winreg.QueryValueEx(k, 'VOX')[0])
                except OSError:
                    return False
        file = Path(os.getenv('XDG_CONFIG_HOME') or Path.home() / '.config') / 'autostart/vox.desktop'
        if on:
            file.parent.mkdir(parents=True, exist_ok=True)
            command = 'vox' if Path('/usr/bin/vox').exists() and str(ROOT).startswith('/usr') else f'"{ROOT / "start.sh"}"'
            file.write_text(f'[Desktop Entry]\nType=Application\nName=VOX\nExec={command} --hidden\nIcon=vox\nX-GNOME-Autostart-enabled=true\n', 'utf-8')
        elif on is False:
            file.unlink(missing_ok=True)
        return file.exists()

    # ------------------------------------------------ 하나만 켜지게
    def alone(self):
        """처음 켠 것이면 True."""
        HOME.mkdir(parents=True, exist_ok=True)
        self.guard = open(HOME / 'start.lock', 'a')
        try:
            if WINDOWS:
                import msvcrt
                msvcrt.locking(self.guard.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    @staticmethod
    def wake_other():
        """이미 켜져 있는 VOX 앱의 창을 앞으로 부른다."""
        try:
            there = json.loads((HOME / 'app.json').read_text('utf-8'))
            url = f'http://127.0.0.1:{int(there["port"])}'
            req = urllib.request.Request(f'{url}/{there["key"]}/do', b'{"do":"show"}', {'Origin': url, 'Content-Type': 'application/json'})
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=4).read()
            return True
        except (OSError, ValueError, KeyError):
            return False

    def takeover(self):
        """앱이 아닌 옛 VOX(터미널에서 켠 것)를 끄고 이어받는다."""
        lock, mine = (HOME / 'start.lock').stat(), os.getpid()
        for p in Path('/proc').glob('[0-9]*'):
            try:
                if int(p.name) != mine and any((s := f.stat()).st_ino == lock.st_ino and s.st_dev == lock.st_dev for f in (p / 'fd').iterdir()) and b'vox' in (p / 'cmdline').read_bytes().split(b'\0'):
                    os.kill(int(p.name), signal.SIGINT)
            except OSError:
                pass
        end = time.monotonic() + 20
        while time.monotonic() < end:
            if self.alone():
                self.start()
                return
            time.sleep(.5)
        self.tell(lines=[L('It didn\'t stop. Close the terminal where it is running, then try again.', '안 꺼져. 그걸 켠 터미널을 닫고 다시 해 줘.')])

    def start(self):
        threading.Thread(target=self.work, daemon=True).start()
        threading.Thread(target=self.update.run, daemon=True).start()
        if self.own.get('desk') is True and self.state['deskable']:
            self.desk(True)

    # ------------------------------------------------ 창 안의 페이지
    def page(self):
        host = self

        class Page(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def path_in(self):
                """비밀 글자가 맞고, 이 창에서 온 요청일 때만."""
                key, _, rest = self.path.lstrip('/').partition('/')
                if self.headers.get('Host') != f'127.0.0.1:{host.port}' or not secrets.compare_digest(key.encode(), host.key.encode()):
                    self.reply(404)
                    return None
                return rest.partition('?')[0]

            def reply(self, code, body=b'', kind='application/json'):
                self.send_response(code)
                for k, v in (('Content-Type', kind), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer'),
                             ('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-src 'self'; frame-ancestors 'none'")):
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def made(self):
                """만든 앱 하나. AI가 쓴 코드라서 이 창의 비밀 주소를 모르게 따로 된 주소로 주고, 다른 출처로 떼어 놓고, 인터넷도 막는다."""
                token = self.path[6:].partition('?')[0]
                d = host.apps.get(token) if self.headers.get('Host') == f'127.0.0.1:{host.port}' else None
                rig = d == 'rig'
                page = d and (host.studio.wrap((WEB / 'rig.html').read_text('utf-8') + '<script>' + (WEB / 'hand.js').read_text('utf-8') + '</script>', HOME / 'rig.json') if rig else host.studio.look(d))
                if not page:
                    self.reply(404)
                    return
                body = page.encode()
                self.send_response(200)
                for k, v in (('Content-Type', KINDS['html']), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer'), ('Content-Security-Policy', GUARD.replace("connect-src 'none'", f"connect-src data: blob:; frame-src https: http://127.0.0.1:{host.port}").replace('font-src data:', 'font-src data: blob:') if rig else GUARD.replace("; frame-ancestors 'self'", '') if token in host.inside else GUARD), ('Permissions-Policy', 'microphone=(), camera=(), geolocation=()')):
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def box(self):
                """JS 스킬이 도는 칸. 출처가 없는 칸(sandbox) 안의 worker에서 돌고, 인터넷도 이 PC도 못 부른다."""
                token = self.path[5:].partition('?')[0]
                boxes = getattr(host, 'boxes', [])
                if self.headers.get('Host') != f'127.0.0.1:{host.port}' or token not in boxes:
                    self.reply(404)
                    return
                boxes.remove(token)
                nonce = secrets.token_urlsafe(16)
                body = (WEB / 'box.html').read_text('utf-8').replace('NONCE', nonce).encode()
                self.send_response(200)
                for k, v in (('Content-Type', KINDS['html']), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer'),
                             ('Content-Security-Policy', f"sandbox allow-scripts; default-src 'none'; script-src 'nonce-{nonce}' blob:; worker-src blob:; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors http://127.0.0.1:{host.port}"),
                             ('Permissions-Policy', 'microphone=(), camera=(), geolocation=()')):
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path.startswith('/made/'):
                    self.made()
                    return
                if self.path.startswith('/box/'):
                    self.box()
                    return
                name = self.path_in()
                if name is None:
                    return
                if name in ('events', 'talks'):
                    self.stream(name == 'talks')
                elif name in FILES:
                    body = (WEB / FILES[name]).read_bytes()
                    if FILES[name].endswith('.html'):
                        body = body.replace(b'lang="en"', f'lang="{host.state["lang"]}"'.encode(), 1).replace(b'data-eyes="blue"', f'data-eyes="{host.state["eyes"]}"'.encode(), 1)
                    self.reply(200, body, KINDS[FILES[name].rsplit('.', 1)[-1]])
                else:
                    self.reply(404)

            def do_POST(self):
                name, size = self.path_in(), int(self.headers.get('Content-Length') or 0)
                if name is None:
                    return
                if name != 'do' or self.headers.get('Origin') != f'http://127.0.0.1:{host.port}' or size > 8_000_000:
                    self.close_connection = True
                    self.reply(403)
                    return
                try:
                    m = json.loads(self.rfile.read(size))
                    self.reply(200, json.dumps(host.do(m) if isinstance(m, dict) else {}, ensure_ascii=False).encode())
                except ValueError:
                    self.reply(400)

            def stream(self, near):
                q = queue.Queue()
                with host.lock:
                    q.put(dict(host.state))
                    host.watchers.append((q, near))
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                try:
                    while True:
                        try:
                            new = q.get(timeout=15)
                            self.wfile.write(f'data: {json.dumps(new, ensure_ascii=False)}\n\n'.encode())
                        except queue.Empty:
                            self.wfile.write(b':\n\n')
                        self.wfile.flush()
                except OSError:
                    pass
                finally:
                    self.close_connection = True
                    with host.lock:
                        host.watchers.remove((q, near))
        server = ThreadingHTTPServer(('127.0.0.1', 0), Page)
        server.daemon_threads = True
        self.port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        file = HOME / 'app.json'
        file.unlink(missing_ok=True)
        with os.fdopen(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f:
            json.dump({'port': self.port, 'key': self.key}, f)
        return f'http://127.0.0.1:{self.port}/{self.key}/'


def terminal(host):
    """창 없이 터미널에서. 원격으로 들어와서 켤 때 쓴다."""
    import getpass
    if not host.alone():
        sys.exit(L('✗ VOX is already running.', '✗ VOX가 이미 켜져 있어.'))
    while not host.pin.size or '--pin' in sys.argv:
        try:
            host.pin.set(getpass.getpass(L('Choose a PIN (6 to 8 digits): ', 'PIN을 정해 줘 (숫자 6~8자리): ')).strip())
            break
        except ValueError as e:
            print(e)
        except (EOFError, KeyboardInterrupt):
            sys.exit()
    shown = ['', -1]

    def report(what, done, total):
        now = int(done / total * 10) if total else -1
        if [what, now] != shown:
            shown[:] = [what, now]
            print(f'· {what}' + (f'  {now * 10}%  ({total / 1e9:.1f}GB)' if total else ''), flush=True)
    try:
        command, env = Prepare(report).run()
    except Stopped as e:
        sys.exit(f'✗ {e}')
    except KeyboardInterrupt:
        sys.exit()
    os.set_inheritable(host.guard.fileno(), True)
    os.chdir(ROOT)
    os.execve(command[0], [c for c in command if c != '--app'] + LOCAL + [x for x in sys.argv if x == '--cloud'], env)


def main():
    if not WINDOWS:
        os.umask(0o077)
        if os.geteuid() == 0:
            sys.exit('Run VOX as yourself, without sudo.')
    HOME.mkdir(parents=True, exist_ok=True)
    if '--version' in sys.argv:
        print(NAME)
        return
    host = Host()
    if '--terminal' in sys.argv and not WINDOWS:
        terminal(host)
        return
    first = host.alone()
    if not first and host.wake_other():
        return
    sys.stdout = sys.stderr = Log(HOME / 'vox.log')
    print(time.strftime(f'\n—— VOX {NAME}  %Y-%m-%d %H:%M:%S'), flush=True)
    url = host.page()
    if first:
        host.start()
    else:
        host.tell(step='busy')
    from . import window
    if not WINDOWS:
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(s, lambda *a: threading.Thread(target=host.quit, daemon=True).start())
    try:
        host.window = window.Window(host, url, '--hidden' in sys.argv and first and bool(host.pin.size))
        host.window.run()
    except Exception as e:
        if WINDOWS:                             # 아무 말 없이 꺼지면 이유를 알 길이 없다
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, L(f'VOX couldn\'t open its window: {e}\n\nLog: {HOME}\\vox.log', f'VOX 창을 열지 못했어: {e}\n\n기록: {HOME}\\vox.log'), 'VOX', 0x10)
        host.quit()
        raise


if __name__ == '__main__':
    main()
