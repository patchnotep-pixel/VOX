"""웹 서버와 대화 진행. 인증된 기기 하나와 웹소켓으로 이어진다."""
import asyncio
import base64
import functools
import hashlib
import json
import re
import secrets
import time
from pathlib import Path

from aiohttp import WSMsgType, web

from . import NAME, rig
from . import music
from . import settings as conf
from .builder import GUARD, QUESTION, Studio, lines, plainly, tidy
from .lang import L, words
from .brain import EYES, INFO
from .helm import Helm
from .trip import HANDS, LEASH, Leash
from .view import View
from .desktop import ToolError
from .link import tell
from .errands import Errands
from .mail import Mail
from .parcel import PIECE, Parcels, finish
from .rings import LATER, OFF, Rings
from .speech import RATE, Ear, give_back, split_wake
from .tower import SITE, Bells, Tower
from .unpack import Unpack
from .safe import HANDSOFF, KEYS as SAFE_KEYS, Safe
from .skilled import MAKE, Skilled
from .badged import Badged
from .minded import Minded
from .marketed import Marketed
from .stored import Stored
from .skills import Bad
from .shield import ORIGIN, WHO, chat_only

WEB = Path(__file__).resolve().parent.parent / 'web'
FILES = {'': 'index.html', 'main.js': 'main.js', 'lang.js': 'lang.js', 'tower.js': 'tower.js', 'settings.js': 'settings.js', 'face.js': 'face.js', 'wear.js': 'wear.js', 'dress.js': 'dress.js', 'mail.js': 'mail.js', 'alarm.js': 'alarm.js', 'skill.js': 'skill.js', 'store.js': 'store.js', 'badge.js': 'badge.js', 'mind.js': 'mind.js', **{f'tester-{c}.webp': f'tester-{c}.webp' for c in ('blue', 'pink', 'mint', 'violet')}, 'bell.mp3': 'bell.mp3', 'bells.webp': 'bells.webp', 'pc.js': 'pc.js', 'helm.js': 'helm.js', 'chat.js': 'chat.js', 'bag.js': 'bag.js', 'code.js': 'code.js', 'mic.js': 'mic.js', 'style.css': 'style.css',
         'hands.webp': 'hands.webp', 'snap.webp': 'snap.webp', 'cover.webp': 'cover.webp', 'inter.woff2': 'inter.woff2', 'inter-ext.woff2': 'inter-ext.woff2', 'icon.png': 'icon.png',
         **{n: n for n in (f'voice-{c}-{v}.mp3' for c in ('en', 'ko') for v in conf.VOICES)},
         **{n: n for n in ('stickers.webp', 'hats.webp', *(f'hat-{h}.webp' for h in conf.RULES['hat'][1] if h != 'none'))}}
PAUSES = {'short': .42, 'normal': .62, 'long': 1.15}      # 이만큼(초) 조용하면 말이 끝난 것으로 본다
LAUGHING = re.compile(r'[하허호히흐헤크푸ㅋㅎ아\s.,!~?]{2,}|\W*(?:(?:a?(?:ha){2,}h?|(?:he){2,}h?|(?:ho){2,}|ha|heh|lol|lmao)(?:\W+|$))+', re.I)      # 길게 웃어도 금방 끝나게, 낱말 사이는 한 가지로만 읽힌다


@functools.cache
def edition():
    """폰 페이지의 판 번호. 홈 화면 앱이 이 PC와 똑같은 판을 골라서 띄운다."""
    h = hashlib.sha256()
    for name in sorted(set(FILES.values())):
        h.update(name.encode() + b'\0' + hashlib.sha256((WEB / name).read_bytes()).digest())
    return h.hexdigest()[:16]


class Talk(Errands, Unpack, Rings, Bells, Safe, Skilled, Badged, Minded, Marketed, Stored):
    """한 사용자와의 대화 흐름. 화면(클라이언트)이 바뀌어도 이어진다."""

    def __init__(self, speech, brain, library, settings, gate, home=None):
        self.speech, self.brain, self.library, self.set, self.lock = speech, brain, library, settings, gate
        brain.memory.keep = settings['remember']
        self.studio = Studio()       # Code Mode에서 만드는 앱
        self.fixes = 0               # 앱에서 오류가 나면 알아서 고칠 수 있는 남은 횟수
        self.making = ''             # 지금 쓰고 있는 코드
        self.oops = None             # 하던 일이 끝나면 볼 앱 오류
        self.tried, self.trying = None, None      # 폰에서 써 보는 중인 앱과 그 결과
        self.building = False        # 코드를 쓰는 중. 다 쓰고 말하는 동안은 아니다
        self.voicing = None          # 목소리를 바꾼 뒤 들려주는 중
        self.mail = Mail(home, settings, self.mail_show, self.mail_came, lambda: self.ws is not None) if home else None
        self.tower = Tower(home, lambda **k: tell('tower', **k)) if home else None
        self.skills_ready(home or Path(__import__('tempfile').mkdtemp()))
        self.badges_ready(home or self.book.dir.parent)
        self.points_ready(home or self.book.dir.parent)
        if getattr(brain, 'shield', None):
            brain.shield.ledger.hook = self.badge_row      # PC에서 한 일과 스킬은 활동 기록을 보고 센다
        self.earlier = [], False
        if home:
            self.rings(home)
            put = self.alarms.put

            def kept(x):                     # 알람이나 루틴을 하나 저장하면 배지를 센다
                r = put(x)
                if r and x.get('kind') != 'timer':
                    self.badge('alarm')
                return r
            self.alarms.put = kept
        self.parcels, self.spoke = Parcels(home) if home else None, -9999      # 폰이나 PC에서 받은 파일, 마지막으로 파일 이야기를 한 때
        self.turns = []              # 말로 했든 글로 했든 주고받은 말 전부. 메시지 창에 그대로 보인다
        self.paper = False           # 폰에서 메시지 창을 열어 두었는지
        self.writing = False         # 지금 하는 부탁이 메시지 창에서 온 것인지. 길게 대답해도 된다
        self.desk, self.spot = False, None      # PC 화면에 작은 복스가 나와 있는지, 그 자리(화면을 1로 본 값)
        self.partner = False                     # 폰이 복스를 보고 있어서 같이 춤출 수 있는지
        self.groove, self.out = None, True       # PC에서 나오는 노래의 박자를 듣는 귀(music.py), 구석의 복스가 보이는 자리에 나와 있는지
        self.near = ''               # 지금 하는 부탁이 PC에서 온 것이면 'widget'이나 'chat'
        self.draft = ''              # 지금 쓰고 있는 답. 다시 접속한 화면에 앞부분부터 보여 준다
        self.hushed = False          # 글로 물은 것에는 글로만 대답한다
        self.pull = self.warming = self.dozing = None
        self.used, self.resting, self.rose = time.monotonic(), False, False      # 마지막으로 쓴 때, AI를 내려 두고 쉬는 중인지, 막 깨어났는지
        self.up, self.tidied = asyncio.Event(), 0      # 머리가 그래픽카드에 올라와 있는지, 빈 메모리를 돌려준 때
        self.up.set()
        self.ws = None
        self.token = None            # 지금 연결된 기기의 로그인 표
        self.ear = None
        self.awake_until = 0
        self.asleep = False
        self.sound = True
        self.job = None              # 지금 처리 중인 부탁
        self.leash = Leash()         # 그 일의 줄. 끊으면 더는 누르지 않는다
        self.away = False            # 폰에서 PC로 건너가 일하는 중인지
        pc = brain.pc
        self.helm = Helm(gate, pc.screen.real, pc.trip.hand, pc.terminal_active, pc.screen.known)      # 폰으로 PC를 조종하는 자리
        self.helm.changed, self.helm.touched, self.loop, self.handy = self.helmed, self.grabbed, None, False
        self.helm.here = lambda token: self.ws is not None and self.token == token and gate.valid(token)
        self.view = View(pc.screen)
        self.view.helm = self.helm
        self.asking = None           # (id, future, 질문)
        self.speaking = 0            # 클라이언트가 재생을 마쳐야 하는 말의 번호
        self.serial = 0
        self.state = 'idle'
        self.partial = False
        self.woke = False            # 이번 말이 "헤이 복스"로 시작했는지
        self.segment = 0
        self.mode = 'normal'         # 'task'면 할 일 패널이 함께 보이고, 'code'면 말하는 대로 앱을 만든다
        self.auto = False            # 복잡한 부탁 때문에 저절로 바뀐 것인지
        self.tasks = []
        self.last, self.after = '', ''          # 방금 시킨 말, 그 일이 끝나면 이어서 할 말
        self.began, self.ended = 0, -99         # 이번 말이 시작된 때, 방금 시킨 말이 끝난 때
        self.acted = self.clear = False         # 이미 뭔가 했는지, 내가 말하지 않을 때 시작된 말인지
        self.held, self.holding = '', None      # "~하고" 처럼 끝나지 않은 말을 잠깐 들고 있는다
        self.laughed = 0
        self.watch = None

    def note(self, role, text, files=()):
        if self.mode == 'code':              # 앱마다 나눈 말은 그 앱과 함께 남는다
            self.studio.note(role, text)
            return
        self.final = text if role == 'assistant' and not self.near_phone() else ''      # 폰 화면에 떠 있을 때 한 말은 이미 봤다
        self.turns = [*self.turns, {'role': role, 'text': text, **({'files': [p.card() for p in files]} if files else {})}][-60:]

    def shown(self):
        return self.studio.turns if self.mode == 'code' else self.turns

    # -------------------------------------------- 보내기
    DESK = {'state', 'heard', 'wait', 'bit', 'say', 'open', 'confirm', 'confirmed', 'quiet', 'turn', 'hint', 'trip', 'chat', 'tasks', 'warming', 'hear', 'models', 'pull', 'picks', 'ring', 'alarms'}      # PC의 작은 복스와 대화 창에도 보이는 것

    async def send(self, **msg):
        if self.desk and msg['t'] in self.DESK and self.mode != 'code':
            tell('desk', m=msg)
        ws = self.ws
        if ws and not ws.closed:
            try:
                await ws.send_str(json.dumps(msg, ensure_ascii=False))
            except (ConnectionError, RuntimeError):
                pass

    async def face(self, state, **more):
        self.state = state
        tell('face', s=state)
        await self.send(t='state', s=state, **more)

    def ready(self):
        s = self.speech
        return {'hear': s.stt_state, 'voice': s.tts_state, 'mind': 'ready' if self.brain.ready else 'loading'}

    async def attach(self, ws):
        old, self.ws = self.ws, ws
        if old and not old.closed:
            await old.send_str('{"t":"replaced"}')
            await old.close()
        self.ear = None
        self.paper = False
        self.awake_until = 0
        if self.brain.ready and not self.elsewhere() and not self.resting:
            asyncio.create_task(self.brain.open_eyes())
        talking, self.speaking = bool(self.speaking), 0      # 끊긴 기기에 들려주던 말은 더 기다리지 않는다
        await self.send(t='hello', wheel=self.lock.wheel.size, ready=self.ready(), busy=bool(self.job) and not talking, state=self.state if self.job else 'idle', mode=self.mode, away=self.away, see=self.lock.looking(self.token), helm=self.helm.on(self.token), held=self.paused(), tasks=self.tasks, chat=self.shown(), bag=[p.card() for p in self.parcels.unsent()] if self.parcels else [], draft=self.draft, model=self.library.coder if self.mode == 'code' else self.library.current,
                        app=self.studio.view(), making=self.making, tunes=music.able(), settings=self.set.all(), version=NAME, repo=conf.repo(), bell=self.bell_view(), shop=self.points.shop())
        await self.send(t='badge-count', **self.badges.count())
        await self.badge_gifts()
        asyncio.create_task(self.cue('phone'))
        if self.mail:
            await self.mail_show()
        if self.asking:
            await self.send(t='confirm', id=self.asking[0], text=self.asking[2])
        if self.mail:
            await self.alarms_show()
            if self.ringing:
                await self.send(t='ring', **self.ring_view())
        self.stir()

    # -------------------------------------------- 듣기
    def awake(self):
        return time.monotonic() < self.awake_until or not self.set['wake'] and not self.asleep

    async def wake(self):
        self.stir()                             # 부르자마자 깨우기 시작한다. 말을 마칠 때쯤이면 꽤 올라와 있다
        self.asleep = False
        self.awake_until = time.monotonic() + 10
        await self.face('wake')

    async def audio(self, pcm):
        if self.speech.stt_state != 'ready':
            return
        if not self.ear:
            self.ear = Ear(self.speech.vad)
        if self.set['laugh'] and self.speech.laugh and self.speech.laugh.feed(pcm) and not self.speaking and not self.job and not self.asking:
            await self.laugh()
        for kind, voice in self.ear.feed(pcm, PAUSES[self.set['pause']]):
            if kind == 'start':
                if self.holding:
                    self.holding.cancel()
                    self.holding = None
                self.segment += 1
                self.woke = False
                self.began, self.clear = time.monotonic(), not self.speaking
                if (self.awake() or self.asking) and not self.speaking:
                    self.awake_until = max(self.awake_until, time.monotonic() + 20)
                    if not self.asking:
                        await self.face('listening')
            elif kind == 'more':
                # 부르기 전에는 앞부분만 확인한다. 방 안의 대화를 계속 받아 적지 않는다.
                if not self.partial and (self.awake() or self.woke or len(voice) < RATE * 3.5) and not self.job:
                    self.partial = True
                    asyncio.create_task(self._partial(voice, self.segment))
            else:
                await self._utter(voice)

    async def laugh(self):
        """네가 웃으면 따라 웃는다. 부르지 않았으면 웃기만 하고 대화를 열지는 않는다."""
        if time.monotonic() - self.laughed < 7:
            return
        self.laughed = time.monotonic()
        self.asleep = False
        await self.send(t='laugh')
        if self.sound and self.speech.giggles and self.ws and not self.ws.closed:
            await self.ws.send_bytes(b'\xff\xff\xff\xff\0\1' + secrets.choice(self.speech.giggles))

    async def gate(self):
        """클라이언트가 조용해져서 소리 보내기를 멈췄다."""
        if self.ear and self.ear.talking:
            await self._utter(self.ear.finish())

    async def _recognize(self, voice, final=False):
        return await asyncio.get_running_loop().run_in_executor(self.speech.hear_pool, self.speech.recognize, voice, final)

    async def _partial(self, voice, segment):
        try:
            text = await self._recognize(voice)
            if segment != self.segment or not self.ear or not self.ear.talking or self.speaking:
                return
            called, rest = split_wake(text)
            if called and not self.woke and not self.awake():
                self.woke = True
                await self.wake()
            if (self.woke or self.awake()) and not self.asking:
                await self.send(t='hear', text=rest if called else text)
        finally:
            self.partial = False

    async def _utter(self, voice):
        woke, segment, now = self.woke, self.segment, time.monotonic()
        going_on = self.clear and self.began - self.ended < 2      # 방금 시킨 말에 바로 이어서 한 말
        if not (self.awake() or woke or self.asking) and len(voice) > RATE * 12:
            return                                  # 부르지 않은 긴 소리(TV 등)는 버린다
        direct = (self.awake() or woke) and not self.speaking
        text = await self._recognize(voice, True)
        called, rest = split_wake(text, whole=True)
        if self.asking:
            if not self.speaking or words(text).NO.search(text):     # 질문을 읽는 내 목소리를 "응"으로 듣지 않게
                await self._answer(rest if called else text)
            return
        if text and LAUGHING.fullmatch(text):
            if self.set['laugh'] and not self.speaking and not self.job:
                await self.laugh()
            return
        if self.mail and self.ringing and text and len(text) < 40 and (OFF.match(rest if called else text) or LATER.search(rest if called else text)):      # 울리는 중에는 부르지 않아도 알아듣는다
            await self.clockwork(rest if called else text)
            return
        if words(text).STOP.match(rest if called else text) and (self.speaking or self.job):
            await self.stop()
            return
        if going_on and text and not called and len(text) > 2 and (self.job or self.speaking) and not self.paper:
            self.ended = now
            if self.job and self.acted:
                self.after = f'{self.after} {text}'.strip()      # 이미 시작했으면 끝나고 나서
                await self.send(t='hear', text=self.after)
            else:
                line = f'{self.last} {text}' if self.job else text
                await self.stop(quiet=True)
                await self.ask(line, aloud=True)
            return
        if not text or not (called or direct):
            if direct and segment == self.segment:
                await self.face('idle')
            return
        if self.job:
            if called and rest and self.mode == 'task':
                await self.more(rest)
            elif called:
                await self.send(t='hint', text=L('I\'ll listen when I\'m done with this. Say "stop" to stop me.', '지금 하던 거 끝내고 들을게. 멈추려면 "그만"이라고 해.'))
            return
        if called and not rest or woke and not called and len(text) < 2:
            await self.stop(quiet=True)
            await self.wake()
            await asyncio.sleep(.35)
            await self.face('listening')
            return
        line = f'{self.held} {rest if called else text}'.strip()
        if words(line).UNFINISHED.search(line) and len(line) < 500:
            # 생각하느라 잠깐 쉰 것일 수 있다. 조금 기다렸다가 이어진 말과 합친다.
            self.held = line
            self.awake_until = time.monotonic() + 8
            await self.face('listening')
            await self.send(t='hear', text=line + ' …')
            self.holding = asyncio.create_task(self._release())
            return
        self.held, self.ended = '', now
        await self.stop(quiet=True)
        await self.ask(line, aloud=True)

    async def _release(self):
        await asyncio.sleep(3.6 if self.set['pause'] == 'long' else 2.2)
        line, self.held, self.holding = self.held, '', None
        if line and not self.job:
            await self.stop(quiet=True)
            await self.ask(line, aloud=True)

    async def more(self, text):
        """Task Mode에서 일하는 중에 더 시킨 것은 목록 끝에 붙인다."""
        if self.brain.board is None:             # 목록에 있는 일이 아니면 평소처럼 새 부탁으로 바꾼다
            await self.stop(quiet=True)
            await self.ask(text)
        else:
            self.note('user', text)
            await self.send(t='turn', role='user', text=text)
            await self.brain.add(text, self)

    async def _answer(self, text):
        if words(text).NO.search(text):
            self.resolve(False)
        elif words(text).YES.match(text.strip()):
            self.resolve(True)
        elif text:
            await self.send(t='hint', text=L('Say "yes" or "no".', '"응" 아니면 "아니"라고 해 줘.'))

    # -------------------------------------------- 처리
    async def ask(self, text, aloud=False, desk='', files=()):
        if aloud and not desk and text.strip():
            self.badge('voice')
        text = text.strip()[:6000 if desk == 'chat' or not desk and self.paper or self.mode == 'code' else 600]
        if not text and not files:
            return
        if self.job:
            await self.send(t='hint', text=L('Let me finish this first.', '하던 거 먼저 끝낼게.'))
            return
        self.stir()
        self.last, self.acted = text, self.mode == 'code'
        self.job = asyncio.create_task(self._run(text, aloud, desk=desk, files=files))

    async def _run(self, text, aloud, fix=False, desk='', files=(), steps=None):
        try:
            self.near, self.writing = desk, desk == 'chat' if desk else self.paper
            self.asleep, self.hushed = False, bool(desk) or self.writing and not aloud      # PC에서 글로 물으면 폰이 갑자기 말하지 않는다
            self.leash, self.handy = Leash(), False
            LEASH.set(self.leash)
            WHO.set('routine' if steps else 'pc' if desk else 'phone')
            ORIGIN.set('routine' if steps else 'pc' if desk else f'phone:{self.phone}')
            if fix:
                self.stir()
                await self.risen()
                await self._fix(text)
                return
            if steps:
                files = []
            elif self.parcels and self.mode != 'code':
                files = files or ([] if desk else self.parcels.loose())      # 맡겨 둔 채로 말로 물으면 그것 이야기다
            else:
                files = []
            self.note('user', text, files)
            if not steps:
                self.badge('talk')
            await self.send(t='heard', text=text, desk=desk, **({'files': [p.card() for p in files]} if files else {}))
            await self.face('thinking')
            if self.mode == 'code' and not steps:
                self.fixes = 1
                await self.risen()
                await self.build(text, aloud)
                return
            if steps:                           # 때가 되었거나 화면에서 누른 루틴
                self.trusted = steps['sure']
                await self.risen()
                await self.carry(steps['steps'][0], aloud, steps)
                return
            if self.mail and not files and (left := await self.clockwork(text)):
                if left is True:
                    return
                text = left                     # 알람은 적어 두었고, 남은 말은 지금 할 일이다
            if HANDSOFF.match(text):
                await self.hands_off_now()
                return
            if words(text).SLEEP.match(text) and not self.writing:
                await self.say(L('Good night. Call me if you need me.', '응, 잘 자. 필요하면 불러.'), 'tired')
                self.asleep = True
                self.awake_until = 0
                await self.face('sleeping')
                return
            if words(text).FORGET.search(text):
                if await self.confirm(L('Erase all our conversations and everything I remember?', '나눈 대화랑 기억해 둔 거 전부 지울까?')):
                    self.brain.memory.forget()
                    self.empty()
                    await self.send(t='chat', items=[])
                    await self.say(L('All gone. Nice to meet you!', '다 지웠어. 우리 처음 만난 거야.'), 'surprised')
                else:
                    await self.say(L('Okay, I\'ll keep it all.', '알았어, 그대로 둘게.'), 'happy')
                return
            if not steps and not files and self.mode != 'code' and (hit := self.book.match(text)):
                await self.use_skill(*hit, text, aloud)      # 스킬은 AI가 쉬고 있어도 돈다
                return
            await self.risen()
            if not steps and not files and self.mode != 'code' and MAKE.search(text) and len(text) > 14 and self.brain.ready:
                try:
                    emotion, line = await self.make_skill(text)
                except Bad as e:
                    emotion, line = 'confused', str(e)
                await self.say(line, emotion)
                return
            if files and not text:
                await self.received(files)
                return
            if self.mail and not files and await self.errand(text):
                return
            if not self.brain.ready:
                await self.say(L('I\'m still waking up. My AI model is loading, so give me a moment.', '아직 머리가 덜 깼어. AI 모델을 준비하고 있으니까 조금만 기다려 줘.'), 'tired')
                return
            before = [] if files or not self.parcels else self.parcels.recent()      # 조금 전에 준 파일 이야기일 수도 있다
            if files or before and self.meant(text):
                if await self.unpack(text, files or before, bool(files), aloud):
                    return
                before = []
            self.earlier = before if time.monotonic() - self.spoke < 600 else [], aloud
            await self.carry(text, aloud)
        except asyncio.CancelledError:
            raise
        except ToolError as e:
            await self.say(str(e), 'error')
        except Exception as e:
            print(L('Request error:', '처리 오류:'), type(e).__name__, str(e)[:200])
            await self.say(L('Oops, I got tangled up. Say that once more.', '어, 나 지금 뭔가 꼬였어. 한 번만 다시 말해 줘.'), 'error')
        finally:
            self.used, self.trusted = time.monotonic(), False
            if not self.leash.go.is_set():          # 사람이 잡고 있는 동안 손 쓸 일 없이 끝났다
                self.leash.loose()
                asyncio.create_task(self.send(t='helm', on=self.helm.on(self.token), held=False))
            if self.away and not self.leash.cut:
                asyncio.create_task(self.home())
            if self.job is asyncio.current_task():
                self.job, self.building = None, False
                if not self.leash.cut:
                    self.report()
                if self.after:
                    text, self.after = self.after, ''
                    asyncio.create_task(self.ask(text, aloud=True))
                elif self.oops:
                    m, self.oops = self.oops, None
                    asyncio.create_task(self.app_error(m))

    def empty(self):
        """나눈 말과 맡아 둔 파일을 함께 비운다."""
        self.turns, self.spoke = [], -9999
        if self.parcels:
            self.parcels.clear()

    # -------------------------------------------- 메시지 창에서 하는 대화
    async def chat(self, text, aloud):
        """고른 모델로 그냥 대화한다. 답은 나오는 대로 보여 주고, 말로 물었을 때만 소리로도 읽어 준다."""
        try:
            answer = await self.pour(self.library.stream(self.turns, self.brain.memory.facts(25), self.brain.found), lambda said: self.brain.memory.add(text, said[:300], self.brain.back))
        except ToolError as e:
            await self.send(t='turn', role='note', text=str(e))
            await self.face('error')
            return
        if answer.strip() and aloud and self.sound:
            await self.read_out(answer)
        await self.face('idle')

    async def pour(self, stream, kept=lambda said: None, shown=True):
        """모델이 쓰는 답을 나오는 대로 메시지 창에 보여 준다. 멈추라고 해도 그때까지 쓴 것은 남는다. shown이 아니면 다 모으기만 한다."""
        if not shown:
            return ''.join([bit async for bit in stream])
        await self.voiced()
        answer, sent, last, self.draft = '', 0, 0, ''
        try:
            async for bit in stream:
                if not answer:
                    await self.face('speaking')
                answer += bit
                if time.monotonic() - last > .05:
                    last = time.monotonic()
                    piece, sent, self.draft = answer[sent:], len(answer), answer
                    await self.send(t='bit', text=piece)
        finally:
            self.draft = ''
            await asyncio.shield(self.send(t='bit', text=answer[sent:], end=True))
            if answer.strip():
                self.note('assistant', answer.strip())
                kept(answer.strip())
        if not answer.strip():
            await self.send(t='turn', role='note', text=L('This model didn\'t say anything. Ask again or switch to another model.', '이 모델이 아무 말도 안 했어. 다시 물어보거나 다른 모델로 바꿔 줘.'))
        return answer

    async def read_out(self, answer):
        """메시지 창에 쓴 답의 앞부분을 소리로."""
        plain = re.sub(r'\s+', ' ', re.sub(r'```.*?(```|$)', ' ', answer, flags=re.S))
        await self.say(' '.join(self.speech.sentences(plain)[:4])[:300], 'speaking', shown=True)

    async def handed(self, text):
        """PC에 시키는 말이 아니라 그냥 묻는 말이었다. 조금 전에 준 파일을 두고 하는 말이면 그 파일을 보고 대답한다."""
        (files, aloud), self.earlier = self.earlier, ([], False)
        return bool(files) and await self.unpack(text, files, False, aloud)

    async def received(self, files):
        """말없이 파일만 줬다. 무엇을 할 수 있는지 보여 주고 물어본다."""
        self.parcels.use(files)
        self.spoke, kinds = time.monotonic(), {p.kind for p in files}
        one = kinds.pop() if len(kinds) == 1 else ''
        what = {'photo': L('the photo', '사진'), 'paper': L('the document', '문서'), 'film': L('the video', '동영상'), 'sound': L('the sound file', '소리 파일')}.get(one, L('it', '파일'))
        await self.say(L(f'I got {what}! What should I do with it?', f'{what} 받았어! 뭐 해 줄까?'), 'happy')
        first = {'photo': [L('What\'s in this photo?', '이 사진 설명해 줘'), L('Copy out the text', '글자 다 적어 줘')], 'paper': [L('Summarize this', '이거 요약해 줘'), L('What matters most here?', '뭐가 제일 중요해?')]}.get(one, [])
        if self.writing:
            await self.send(t='picks', items=[*first, L('Save it to the desktop', '바탕화면에 저장해 줘'), L('Open it on the PC', 'PC에서 열어 줘')])

    # -------------------------------------------- Code Mode: 말하는 대로 앱 만들기
    async def build(self, text, aloud, fix=False):
        """앱을 만들거나 고치고, 폰에서 먼저 써 본다. 이상한 게 있으면 두 번까지 고친다."""
        said = await self._write(text)
        if said is None:
            await self.face('idle')
            return
        studio, best, bad = self.studio, None, None
        if said[1]:
            for left in (2, 1, 0):
                bad = await self._try()
                same = best and best[2] == bad
                if bad and (not best or len(bad) < best[1]):
                    best = studio.at, len(bad), bad
                if not bad or not left or best[1] < len(bad):
                    break
                await self.send(t='turn', role='note', text=L(f'I tried it out and found something, so I\'m fixing it: {plainly(bad[0])}', f'써 보니까 이상한 게 있어서 고치는 중이야: {plainly(bad[0])}'))
                await self.send(t='wait')
                await self.face('thinking')
                try:
                    if not (await self._write(self._mend(bad, same)))[1]:
                        break
                except ToolError as e:                            # 못 고쳐도 만든 앱은 그대로 쓸 수 있다
                    print(L('Couldn\'t fix it by itself:', '스스로 못 고침:'), str(e)[:120])
                    break
            if bad and best[0] != studio.at:                      # 고쳐도 나아지지 않았다. 괜히 건드린 것은 되돌린다
                studio.go(best[0])
                bad = best[2]
            self.building = False
            await self.send(t='app', app=studio.view(), show=True, fine=bad == [])
            if not bad:
                self.badge('app')
            if bad:
                await self.send(t='app-bad', text=plainly(bad[0]), raw=bad[0])
        if aloud and self.sound:
            await self.say(' '.join(self.speech.sentences(re.sub(r'[`*#]', '', said[0]))[:3])[:300], 'success' if said[1] else 'speaking', shown=True)
            await self.face('idle')
        elif said[1] and not bad:
            asyncio.create_task(self._proud())
        else:
            await self.face('idle')

    async def _write(self, text):
        """코드를 써서 저장한다. (한 말, 새 버전이 생겼는지). 코딩 모델이 없으면 None."""
        studio, seen, first, again = self.studio, 0, '', ''
        line = studio.plan(text)
        if not line and not await self.library.coding():
            await self.say(L('I need a model that\'s good at coding first. Pick one from the list.', '코딩 잘하는 모델이 먼저 있어야 해. 목록에서 하나 골라 줘.'), 'curious')
            await self.send(t='need-coder')
            return None
        self.building = True
        said, code = line, studio.base if line else ''
        try:
            if studio.way == 'ready':                    # 미리 만들어 시험해 둔 앱을 꺼내 온다
                await self.face('building')
                self.making = studio.base
                await self.send(t='code', text=studio.base, start=True, lines=lines(studio.base))
                if not line:                             # 모델은 고치기만 하고, 쓰는 법은 준비된 말로 알려 준다
                    first = L('I have a good one to start from, so I\'m fitting it to what you asked.', '이건 준비해 둔 게 있어! 부탁한 대로 맞추는 중이야.')
                    await self.send(t='bit', text=first)
            if line:
                await self.send(t='bit', text=line)
                await asyncio.sleep(.7)
            for turn in range(0 if line else 3):
                answer, sent, last, new = '', 0, 0, ''
                if turn:
                    await self.send(t='code', text='', start=True)
                async for bit in self.library.write(studio.ask(text, again), studio.room(again)):
                    answer += bit
                    if studio.lost(answer):              # 고치지는 않고 설명만 한다. 그만 듣고 다시 시킨다
                        break
                    if time.monotonic() - last < .07:
                        continue
                    last = time.monotonic()
                    said, new = studio.read(answer)
                    if not turn and not first and len(said) > seen:
                        seen, self.draft, piece = len(said), said, said[seen:]
                        await self.send(t='bit', text=piece)
                    if len(new) > sent:
                        if not sent:
                            await self.face('building')
                        sent, self.making, piece = len(new), new, new[sent:]
                        await self.send(t='code', text=piece, lines=lines(new))
                said, code, again = studio.take(answer, turn)
                if not turn and not first:
                    first, piece = said, said[seen:]
                    if piece.strip():
                        await self.send(t='bit', text=piece)
                if not again:
                    break
                if turn == 2 or self.library.cut and studio.room(again) > 2600:
                    raise ToolError(L('That got too long for me to finish. Ask for something smaller, or one change at a time.', '너무 길어서 끝까지 못 썼어. 조금 작게, 아니면 하나씩 나눠서 부탁해 줘.'))
            said = (first or said).strip()
            if not code and not QUESTION.search(text) and said:
                raise ToolError(L('This model only talked and didn\'t write the change. Say it another way, or pick another model.', '이 모델이 말만 하고 고치지는 않았어. 다르게 말해 보거나 다른 모델을 골라 줘.'))
            if not code and not said:
                raise ToolError(L('This model didn\'t write anything. Ask again or pick another model.', '이 모델이 아무것도 안 썼어. 다시 부탁하거나 다른 모델을 골라 줘.'))
            more = ' ' + studio.line if studio.way == 'ready' and not line else '' if said else L('Here it is. Try it!', '다 됐어. 한번 써 봐!')
            if code and studio.missed:                   # 한 척하지 않는다
                more += L(' One part didn\'t get changed, so check it and tell me again.', ' 근데 한 군데는 못 바꿨어. 보고 다시 말해 줘.')
            if more:
                said += more
                await self.send(t='bit', text=more)
        finally:
            self.draft = self.making = ''
            await asyncio.shield(self.send(t='bit', text='', end=True))
        if code:
            studio.keep(tidy(code))
        studio.note('assistant', said)
        if code:
            studio.note('app', studio.title, v=studio.at, lines=lines(code))
        else:
            self.building = False
        return said, bool(code)

    async def _try(self):
        """방금 만든 앱을 폰의 칸에서 VOX가 먼저 써 본다. 찾은 문제들, 폰이 없거나 대답이 없으면 None."""
        app = self.studio.view()
        if not self.ws or self.ws.closed:
            return None
        self.tried = asyncio.get_running_loop().create_future()
        self.trying = app['id'], app['v']
        await self.face('testing')
        await self.send(t='app', app={**app, 'url': app['url'] + '?try=1'}, made=True, trying=True)
        try:
            return await asyncio.wait_for(self.tried, 9)
        except asyncio.TimeoutError:
            return None
        except asyncio.CancelledError:                   # 멈추라고 했다. 앱은 그대로 쓸 수 있게 둔다
            await asyncio.shield(self.send(t='app', app=self.studio.view(), show=True))
            raise
        finally:
            self.trying = None

    async def app_tried(self, m):
        if self.trying == (m.get('id'), m.get('v')) and not self.tried.done() and isinstance(m.get('bad'), list):
            self.tried.set_result([re.sub(r'\s+', ' ', x)[:240] for x in m['bad'][:4] if isinstance(x, str) and x.strip()])

    def _mend(self, bad, same=False):
        """찾은 문제를 모델에게 할 말로. 줄 번호가 있으면 그 줄도 보여 준다."""
        rows, out = self.studio.code().split('\n'), []
        for x in bad:
            m = re.search(r'\(line (\d+)\)', x)
            row = rows[int(m[1]) - 1].strip()[:200] if m and 0 < int(m[1]) <= len(rows) else ''
            out.append('- ' + x + (f'\n  That line is: {row}' if row and 'vox-base' not in row else ''))
        return 'Running the app shows this problem:\n' + '\n'.join(out) + '\nSay in one short sentence what was wrong, then fix it in every place that has it. Change nothing else.' + (' Your last fix did not help: the same problem is still there, so look at the other lines that use the same thing.' if same else '') + L('', '\n(답은 한국어 반말로)')

    async def _proud(self):
        """다 만들고 잠깐 좋아한다. 그사이에도 되돌리거나 다음 부탁을 할 수 있다."""
        mark = self.serial
        await self.face('proud')
        await asyncio.sleep(1.9)
        if not self.job and not self.speaking and self.serial == mark:
            await self.face('idle')

    async def _fix(self, error):
        """앱을 돌려 보니 난 오류를 한 번은 알아서 고친다."""
        await self.send(t='turn', role='note', text=L(f'It hit an error, so I\'m fixing it: {plainly(error)}', f'오류가 나서 고치는 중이야: {plainly(error)}'))
        await self.send(t='wait')
        await self.face('thinking')
        await self.build(self._mend([error]), False, fix=True)

    async def app_show(self, **more):
        await self.send(t='chat', items=self.studio.turns, app=self.studio.view(), **more)

    async def app_list(self, _=None):
        await self.send(t='apps', items=[{'id': x['id'], 'title': x['title'], 'v': x['v'], 'when': x['when']} for x in self.studio.list()][:200], now=self.studio.id)

    async def app_open(self, m):
        await self.stop(quiet=True)
        self.fixes = 0
        self.studio.open(str(m.get('id')))
        await self.app_show(show=True)

    async def app_go(self, m):
        if self.building:
            await self.send(t='hint', text=L('Let me finish this first.', '하던 거 먼저 끝낼게.'))
        elif type(m.get('v')) is int:
            self.fixes = 0
            self.studio.go(m['v'])
            await self.send(t='app', app=self.studio.view())

    async def app_data(self, m):
        if m.get('id') == self.studio.id:
            self.studio.store(m.get('data'))

    async def app_code(self, _):
        await self.send(t='source', text=self.studio.code())

    async def app_drop(self, m):
        await asyncio.to_thread(self.studio.drop, str(m.get('id')), self.brain.pc.trash_file)
        if not self.studio.dir:
            await self.app_show()
        await self.app_list()

    async def app_error(self, m):
        """앱이 돌다가 난 오류. 방금 만든 것이면 바로 고치고, 아니면 알려만 준다."""
        s, text = self.studio, re.sub(r'\s+', ' ', str(m.get('text')))[:240]
        if m.get('id') != s.id or m.get('v') != s.at:
            return
        if self.job:                                 # 열리자마자 난 오류는 다 됐다고 말하는 중에 온다. 끝나고 본다
            self.oops = self.oops or m
            return
        if self.fixes > 0:
            self.fixes -= 1
            self.job = asyncio.create_task(self._run(text, False, fix=True))
        else:
            await self.send(t='app-bad', text=plainly(text), raw=text)

    APP = {'apps': app_list, 'app-open': app_open, 'app-go': app_go, 'app-data': app_data, 'app-code': app_code, 'app-drop': app_drop, 'app-error': app_error, 'app-tried': app_tried}

    async def models(self):
        code = self.mode == 'code'
        try:
            await self.send(t='models', **await self.library.state(code))
        except ToolError as e:
            await self.send(t='models', error=str(e), current=self.library.coder if code else self.library.current, have=[], offer=[], pull=self.library.pulling, code=code)

    async def pick(self, name, code=False):
        before = self.library.coder if code else self.library.current
        await self.library.use(name, code)
        if name != before or code:
            self.settle(before)

    async def install(self, name):
        """앱에서 바로 모델을 받는다. 화면을 닫아도 PC에서는 계속 받는다."""
        async def report():
            await self.send(t='pull', **self.library.pulling)
        code = self.mode == 'code'
        try:
            name = await self.library.pull(name, report)
            await self.pick(name, code)
            await self.models()
            await self.send(t='turn', role='note', text=L(f'{name} is installed. I\'ll build with it from now on.', f'{name} 다 받았어. 이제 이걸로 만들게.') if code else L(f'{name} is installed. I\'ll answer with it from now on.', f'{name} 다 받았어. 이제 이걸로 대답할게.'))
        except ToolError as e:
            await self.models()
            await self.send(t='pull', error=str(e))
        except asyncio.CancelledError:
            await self.models()

    # -------------------------------------------- 할 일 목록
    async def set_mode(self, mode, auto=False):
        if mode != self.mode or not auto:
            self.auto = auto
        if mode != self.mode:
            coding = 'code' in (mode, self.mode)
            if coding and self.job and (self.building or self.mode != 'code'):     # 만들던 앱이나 하던 PC 일을 말없이 끊지 않는다
                await self.send(t='mode', mode=self.mode)
                await self.send(t='hint', text=L('Let me finish this first. Tap stop if you don\'t need it.', '하던 거 먼저 끝낼게. 필요 없으면 멈추기를 눌러 줘.'))
                return
            self.mode = mode
            await self.send(t='mode', mode=mode)
            if coding:
                await self.stop(quiet=True)
                if mode == 'code':
                    try:
                        await self.library.coding()
                    except ToolError:
                        pass
                await self.send(t='chat', items=self.shown(), app=self.studio.view() if mode == 'code' else None, model=self.library.coder if mode == 'code' else self.library.current)
                if mode == 'code' and not self.library.coder:
                    await self.send(t='need-coder')
                    return                           # 모델을 고르기 전까지는 평소 모델을 내리지 않는다
                self.settle()

    def elsewhere(self):
        """기본 모델 말고 따로 고른 모델을 쓰는 중인지."""
        return self.library.current != self.library.HOME_MODEL or self.mode == 'code'

    def settle(self, *before):
        """고른 모델을 그래픽 메모리에 미리 올린다. 그래야 첫 대답이 안 늦는다."""
        def loaded():
            self.speech.wake()
            self.up.set()
            return bool(self.job)

        async def go():
            if self.dozing and not self.dozing.done():       # 내리던 것과 엇갈리지 않게
                await asyncio.wait([self.dozing])
            await self.send(t='warming', on=True)
            await asyncio.to_thread(self.speech.rest)      # 모델이 먼저, 목소리는 남은 자리에
            try:
                lib = self.library
                if self.mode == 'code':              # 코딩 모델은 커서, 평소 모델은 모두 자리를 비켜 준다
                    for name in {*before, self.brain.mind, lib.current, EYES} - {lib.coder, ''}:
                        await lib.release(name)
                    await lib.prepare(code=True)
                    await self.send(t='warming', on=False)
                    self.speech.wake()
                    return
                old, self.brain.mind = self.brain.mind, await lib.mind()
                for name in {*before, old, lib.coder} - {self.brain.mind, lib.current, ''}:
                    await lib.release(name)
                if self.elsewhere():
                    await self.library.prepare()
                await self.brain.warm(loaded)        # 생각하는 모델 다음에 목소리, 그다음에 눈
                await self.speech.settled()
                if not self.elsewhere():
                    await self.brain.open_eyes()
            except ToolError:
                self.speech.wake()
            finally:
                if self.warming is asyncio.current_task():
                    self.up.set()
            await self.send(t='warming', on=False)
        if self.warming:
            self.warming.cancel()
        self.warming = asyncio.create_task(go())

    # -------------------------------------------- 쉬기: 한동안 시킨 일이 없으면 AI를 내려서 PC를 비워 준다. 귀는 남아서 부르는 소리를 듣는다
    MINUTE = 60

    def stir(self):
        """누가 복스를 찾았다. 쉬고 있었으면 깨운다."""
        self.used = time.monotonic()
        if self.resting:
            self.resting, self.rose = False, True
            self.settle()

    def busy(self):
        """지금 AI를 내리면 안 되는지."""
        going = any(t and not t.done() for t in (self.pull, self.warming))
        return bool(self.job or self.speaking or self.asking or self.holding or self.trying or self.brain.waiting or going) or self.speech.natural_state in ('fetching', 'loading')

    async def doze(self):
        self.resting = True
        self.up.clear()
        await asyncio.to_thread(self.speech.rest)
        lib = self.library
        for name in {self.brain.mind, lib.current, lib.coder, lib.HOME_MODEL, EYES} - {'', None}:
            if not self.resting:                 # 내리는 사이에 불렀다
                return
            await lib.release(name)
        print(L('· Nobody needs me right now, so I freed the graphics card. Call me and I\'ll be back.', '· 지금은 할 일이 없어서 그래픽카드를 비워 뒀어. 부르면 다시 올게.'), flush=True)

    async def idle(self, every=10):
        while True:
            await asyncio.sleep(every)
            try:
                now, s = time.monotonic(), self.speech
                if self.busy():
                    self.used = now
                elif self.set['rest'] and self.brain.ready and not self.resting and now - self.used > self.set['rest'] * self.MINUTE:
                    self.dozing = asyncio.create_task(self.doze())
                    await asyncio.wait([self.dozing])
                    self.tidied = 0
                if 'loading' not in (s.stt_state, s.tts_state) and not self.busy() and now - self.used > every and (self.used > self.tidied or now - self.tidied > 600):
                    self.tidied = now
                    await asyncio.to_thread(give_back)
            except Exception as e:               # noqa: BLE001 — 쉬지 못해도 하던 일은 계속한다
                print(f'· rest: {type(e).__name__} {e}', flush=True)

    async def risen(self):
        """쉬다가 깨는 중이면 머리가 다 올라올 때까지 기다린다."""
        if not self.up.is_set():
            await self.send(t='hint', text=L('I was resting. Give me a moment to wake up.', '쉬고 있었어. 금방 깰게, 잠깐만.'))
            await self.up.wait()

    async def voiced(self):
        """막 깨어났으면 첫마디부터 늘 쓰던 목소리로 말하게 조금 기다린다."""
        if self.rose and self.up.is_set():
            self.rose = False
            try:
                await asyncio.wait_for(self.speech.settled(), 5)
            except asyncio.TimeoutError:
                pass

    async def board(self, tasks):
        """brain이 목록이 바뀔 때마다 부른다. 복잡한 부탁이면 저절로 Task Mode가 된다."""
        self.tasks = tasks
        if self.mode != 'task' and self.set['autotask']:
            await self.set_mode('task', auto=True)
        await self.send(t='tasks', tasks=tasks)

    async def plain(self):
        """간단한 부탁으로 돌아오면, 저절로 열렸던 패널은 저절로 닫는다."""
        if self.auto and self.mode == 'task' and all(x['state'] == 'done' for x in self.tasks):
            await self.set_mode('normal', auto=True)

    def follow_up(self):
        """클로드처럼 오래 걸리는 일은 지켜보다가 끝나거나 물어보면 알려 준다."""
        if self.brain.waiting and not (self.watch and not self.watch.done()):
            self.watch = asyncio.create_task(self._watch())

    async def _watch(self):
        news = await self.brain.watch()
        while news and (self.job or self.speaking or self.asking or self.mode == 'code'):       # 앱을 만드는 중이면 끝나고 알려 준다
            await asyncio.sleep(.5)
        if news:
            self.job = asyncio.create_task(self._tell(news))

    async def _tell(self, news):
        self.near, self.writing, self.hushed = '', self.paper, self.paper or self.desk and not self.ws
        LEASH.set(leash := Leash())
        self.leash = leash
        try:
            emotion, line = await self.brain.tell(news, self)
            await self.say(line, emotion)
            self.report()
            self.follow_up()
        except ToolError as e:
            await self.say(str(e), 'confused')
        finally:
            if self.job is asyncio.current_task():
                self.job = None

    async def step(self, step):
        self.acted, self.handy = True, step['do'] in HANDS
        label = words().DOING.get(step['do'], '')
        if step['do'] in HANDS and not self.away and self.set['trip'] and self.mode != 'code':
            await self.depart()
        await self.face('looking' if step['do'] in INFO else 'working', label=label.format(**step)[:80] if label else '')

    # -------------------------------------------- 폰으로 PC 조종하기(helm.py). 사람이 만지면 복스는 손을 놓고, "이어서"를 누르면 달라진 화면을 보고 이어서 한다
    WAIT = 600                           # 이만큼(초) 기다려도 이어서 하라는 말이 없으면 그만둔다

    def helmed(self, **what):
        """조종석이 알려 온 것. 손을 움직이는 줄에서 올 수도 있다."""
        if self.loop:
            self.loop.call_soon_threadsafe(self._helmed, what)

    def _helmed(self, what):
        if 'ask' in what:
            ident = what['ask']
            tell('ask', on=bool(ident), id=ident, text=what.get('text', ''))
            tell('desk', m={'t': 'confirm', 'id': ident, 'text': what['text'], 'both': True} if ident else {'t': 'confirmed', 'end': not self.job})
            return
        if 'on' in what:
            print(L(f'· The phone is controlling the PC ({self.helm.name})', f'· 폰에서 PC를 조종하기 시작했어 ({self.helm.name})') if what['on'] else L('· The phone let go of the PC', '· 폰이 PC 조종을 끝냈어'), flush=True)
            tell('helm', on=what['on'])
            tell('drivers', n=len(self.lock.drivers))
            tell('desk', m={'t': 'helm', 'on': what['on']})
            self.stir()
        asyncio.create_task(self.send(t='helm', **{'on': self.helm.on(self.token), **what}))

    def paused(self):
        return bool(self.job) and not self.leash.go.is_set()

    def grabbed(self):
        """폰에서 화면을 만졌다. 복스가 손을 쓰고 있었으면 놓고 기다린다."""
        leash = self.leash
        if self.job and (self.away or self.handy) and leash.hold():
            self.loop.call_later(self.WAIT, lambda: self.leash is leash and self.paused() and asyncio.create_task(self.stop()))
            asyncio.create_task(self.send(t='helm', on=True, held=True))
            asyncio.create_task(asyncio.to_thread(self.brain.pc.trip.rest, leash))

    async def go_on(self):
        if self.paused():
            await asyncio.to_thread(self.brain.pc.trip.back)
            self.leash.loose()
            await self.send(t='helm', on=self.helm.on(self.token), held=False)

    # -------------------------------------------- PC에 다녀오기
    async def depart(self):
        self.away, trip = True, self.brain.pc.trip
        spot = self.spot if self.desk else None      # 구석에 작은 복스가 있으면 폰에서 시킨 일도 그 복스가 커서가 되어 한다. 화면에 둘이 보이지 않게
        after = .7 if self.ws and not self.near else .16 if spot else 0
        await self.send(t='trip', on=True, see=self.lock.looking(self.token), out=bool(spot) and trip.able(), after=after)
        await asyncio.to_thread(trip.come, self.set['eyes'], after, spot)

    async def home(self):
        if not self.away:
            return
        self.away = False
        await asyncio.shield(asyncio.create_task(self._back()))        # 말을 끊어도 폰에는 꼭 돌아온다

    async def _back(self):
        gone = await asyncio.to_thread(self.brain.pc.trip.leave)
        await self.send(t='trip', on=False, gone=gone)
        if gone and (self.ws or self.desk):
            await asyncio.sleep(.5)

    async def confirm(self, question, wait=90, silent=False):
        """silent: 대답이 없을 때 어떻게 할지."""
        if self.mail and self.trusted:
            self.trusted = False
            return await self.countdown(question)
        ident = secrets.token_hex(8)
        future = asyncio.get_running_loop().create_future()
        self.asking, voice = (ident, future, question), None
        try:
            await self.face('confirmation')
            await self.send(t='confirm', id=ident, text=question, both=silent)
            self.ding('ask', question, keep=int(wait))
            voice = asyncio.create_task(self.say(question, 'confirmation', hold=True))      # 다 말하기 전에 대답해도 바로 움직인다
            ok = await asyncio.wait_for(future, wait)
            self.note('user', L('Yes', '응') if ok else L('No', '아니'))
            await self.send(t='turn', role='user', text=self.turns[-1]['text'])
            return ok
        except asyncio.TimeoutError:
            return silent
        finally:
            if voice:
                voice.cancel()
            self.asking = None
            await self.send(t='confirmed', end=self.job is not asyncio.current_task())       # 멈춘 거면 이어서 할 일이 없다

    def resolve(self, ok, ident=None):
        if self.asking and (ident is None or ident == self.asking[0]) and not self.asking[1].done():
            self.asking[1].set_result(bool(ok))
            self.speaking = 0
            asyncio.create_task(self.send(t='quiet'))

    async def say(self, line, emotion='idle', detail='', hold=False, shown=False, aside=False):
        """말을 문장별로 합성해 보내고, 다 들려줄 때까지 기다린다."""
        line = line[:1].upper() + line[1:]
        if not hold and not aside:
            await self.home()               # 돌아와서 말한다
        await self.voiced()
        self.serial += 1
        ident = self.serial
        if not shown and not aside:
            self.note('assistant', f'{line}\n\n{detail}' if detail else line)
        voice = self.sound and not self.hushed and self.speech.tts_state == 'ready' and self.ws and not self.ws.closed
        parts = self.speech.sentences(line) if voice else []
        await self.send(t='say', id=ident, text=line, detail=detail, emotion=emotion, parts=len(parts), hold=hold, shown=shown, aside=aside)
        self.speaking = ident if parts else 0
        loop, total = asyncio.get_running_loop(), 0
        for i, part in enumerate(parts):
            sound = b''
            try:
                sound = await loop.run_in_executor(self.speech.say_pool, self.speech.speak, part)
            except Exception as e:
                print(L('Speech error:', '음성 합성 오류:'), type(e).__name__)
            if self.speaking != ident:
                return
            total += len(part) * .22 + 1
            if self.ws and not self.ws.closed:
                try:
                    await self.ws.send_bytes(ident.to_bytes(4, 'big') + bytes([i, i == len(parts) - 1]) + sound)
                except (ConnectionError, RuntimeError):
                    break
        if hold:
            return
        if self.hushed:
            await self.send(t='open', seconds=0)
            return
        end = time.monotonic() + (total + 3 if parts else min(6, 1.5 + len(line) * .05))
        while time.monotonic() < end and (self.speaking == ident or not parts):
            await asyncio.sleep(.05)
        if self.serial == ident:
            self.speaking = 0
            self.awake_until = time.monotonic() + self.set['follow']
            if self.ear:
                self.ear.reset()
            await self.send(t='open', seconds=self.set['follow'])

    async def stop(self, quiet=False):
        """말하기와 하던 일을 멈춘다. 이미 실행된 동작은 되돌리지 않는다."""
        busy, self.after, self.oops = bool(self.job) or bool(self.speaking), '', None
        self.speaking = 0
        self.serial += 1
        if self.asking:
            self.resolve(False)
        self.leash.snap()
        if self.job:
            self.job.cancel()
            self.job, self.building = None, False
        await self.home()
        if busy:
            await self.send(t='quiet')
            if not quiet:
                self.awake_until = time.monotonic() + self.set['follow']
                await self.face('idle')

    # -------------------------------------------- 설정
    SETTINGS = {'set', 'defaults', 'facts', 'learn', 'unlearn', 'forget-all', 'status', 'new-pin', 'leave-all', 'repo'}

    async def share(self):
        await self.send(t='settings', settings=self.set.all(), repo=conf.repo(), tunes=music.able(), shop=self.points.shop())

    async def set_(self, m):
        key, before = m.get('key'), self.set.all()
        if key in SAFE_KEYS:                        # 안전 설정은 따로 다룬다(느슨하게 바꾸려면 PIN)
            await self.safe_set(m)
            return
        if not isinstance(key, str) or not self.wear_allowed(key, m.get('value')) or not self.set.set(key, m.get('value')):
            await self.share()                      # 받을 수 없는 값(사지 않은 눈 색이나 모자도)이면 화면을 원래대로 돌려놓는다
            return
        await self.changed(before)

    async def defaults(self, _):
        before = self.set.all()
        self.set.reset()
        await self.changed(before)

    async def changed(self, before):
        """바꾼 설정을 바로 적용한다."""
        new = self.set.all()
        self.brain.memory.keep = new['remember']
        if new['hat'] != before['hat'] or new['eyes'] != before['eyes']:
            self.badge('look')
        if new['hat'] != before['hat']:
            self.badge('hat', value=new['hat'])
        if new['handsoff'] and not before['handsoff']:
            self.badge('safe')
        await self.share()
        if any(new[k] != before[k] for k in ('groove', 'snap')):
            self.tune()
        if new['lang'] != before['lang']:
            self.held = ''
            if self.brain.ready and not self.elsewhere() and not self.job:
                asyncio.create_task(self._relearn())
        if new['natural'] != before['natural']:
            await asyncio.to_thread(self.speech.wake if new['natural'] else self.speech.rest)
        if new['voice'] != before['voice'] and self.speech.tts:
            asyncio.create_task(self._practice(new['voice']))
        if new['voice'] != before['voice'] and self.speaking and not self.job:
            await self.stop(quiet=True)             # 새 목소리는 폰이 넣어 둔 소리로 바로 들려준다
        if any(new[k] != before[k] for k in ('speed', 'lang')) and not self.job:
            await self.stop(quiet=True)
            if self.voicing:
                self.voicing.cancel()
            self.hushed = False
            self.voicing = asyncio.create_task(self.say(L('Hi, I\'m Vox. This is how I sound.', '안녕, 나 복스야. 이런 목소리로 말할게.'), 'happy', aside=True))

    async def _practice(self, voice):
        """목소리를 고르고 나서 조금 뒤에, 하나씩. 여러 개를 눌러 보는 동안이나 대답할 때 걸리적거리지 않게."""
        await asyncio.sleep(4)
        loop, n = asyncio.get_running_loop(), 0
        while await loop.run_in_executor(self.speech.say_pool, self.speech.giggle, voice, n):
            n += 1

    async def _relearn(self):
        """바뀐 언어의 지시문을 미리 읽혀 둔다. 첫 대답이 느리지 않게."""
        try:
            await self.brain.warm()
        except ToolError:
            pass

    async def facts(self, _=None):
        await self.send(t='facts', items=self.brain.memory.facts(200))

    async def learn(self, m):
        if isinstance(m.get('text'), str) and m['text'].strip():
            self.brain.memory.remember(re.sub(r'\s+', ' ', m['text']))
        await self.facts()

    async def unlearn(self, m):
        if isinstance(m.get('text'), str):
            self.brain.memory.drop(m['text'])
        await self.facts()

    async def forget_all(self, _):
        self.brain.memory.forget()
        self.empty()
        if self.mode != 'code':
            await self.send(t='chat', items=[])
        await self.facts()

    async def status(self, _):
        s = self.speech
        rows = [x for x in (await asyncio.to_thread(self.brain.pc.system_info)).split('\n')[1:]] if self.brain.pc else []
        ears = {'ready': L('ready', '준비됨') + (L(', on the graphics card', ', 그래픽카드') if s.device == 'cuda' else L(', on the CPU', ', CPU')), 'loading': L('getting ready', '준비 중'), 'error': L('not working', '안 됨')}[s.stt_state]
        voice = {'ready': L('ready', '준비됨'), 'loading': L('getting ready', '준비 중'), 'error': L('not working', '안 됨')}[s.tts_state]
        if s.tts_state == 'ready':
            voice += f' ({s.why()})'
        rows += [L(f'Ears: {ears}', f'귀: {ears}'), L(f'Voice: {voice}', f'목소리: {voice}'),
                 L(f'Thinks with {self.brain.mind}, sees with {EYES}', f'생각은 {self.brain.mind}, 화면은 {EYES}')]
        if self.resting:
            rows.append(L('Resting now, so the graphics card is free. Call me and I\'ll wake up.', '지금은 쉬는 중이라 그래픽카드를 비워 뒀어. 부르면 깰게.'))
        await self.send(t='status', rows=rows)

    async def new_pin(self, m):
        """폰에서 PIN 바꾸기. 지금 PIN을 맞게 눌러야 바꿀 수 있다(빌린 폰으로 몰래 못 바꾸게). 바꾼 기기만 남고 나머지는 다시 로그인한다."""
        if self.lock.pin.size:                        # 지금 PIN부터 확인한다. 틀린 횟수를 세서 여기로 PIN을 마구 넣어 보지도 못한다
            try:
                await asyncio.to_thread(self.lock.prove, str(m.get('now', ''))[:16], getattr(self, 'device', ''))
            except PermissionError as e:
                await self.send(t='pin', ok=False, why=str(e))
                return
            except ValueError as e:
                await self.send(t='pin', ok=False, why=str(e) if 'PIN' in str(e) else L('That\'s not your current PIN.', '지금 PIN이 아니야.'))
                return
        try:
            await asyncio.to_thread(self.lock.pin.set, str(m.get('pin', ''))[:16])
        except ValueError as e:
            await self.send(t='pin', ok=False, why=str(e))
            return
        self.lock.renewed(self.token)
        if self.tower:
            self.tower.drop(but=self.phone)
        print(L('· The PIN was changed from the phone.', '· 폰에서 PIN을 바꿨어.'), flush=True)
        tell('pin', size=self.lock.pin.size)
        await self.send(t='pin', ok=True)

    async def leave_all(self, _=None):
        self.lock.forget()
        if self.tower:
            self.tower.drop()
        await self.shut()

    def tune(self):
        """노래를 들을 때인지 다시 본다. 작은 복스가 구석에 나와 있거나, 폰이 복스를 보고 있을 때만 듣는다."""
        want = (self.desk and self.out or self.ws is not None and self.partner) and self.set['groove'] and music.able()
        if want and not self.groove:
            loop = asyncio.get_running_loop()

            def both(m):                         # 듣는 실에서 부른다
                if m.get('t') == 'beat' and m.get('on') and self.partner and self.ws:
                    loop.call_soon_threadsafe(self.badge, 'dance')
                tell('desk', m={**m, 'snap': self.set['snap']})
                loop.call_soon_threadsafe(lambda: self.ws and self.partner and asyncio.create_task(self.send(**m)))
            self.groove = music.Groove(both, lambda sound: self.speech.laugh.music(sound) if self.speech.laugh else 1)
        if self.groove:
            self.groove.hear(want)

    async def shut(self):
        """지금 연결된 기기를 내보낸다."""
        self.studio.keys.clear()
        await self.stop(quiet=True)
        if self.ws and not self.ws.closed:
            await self.ws.close()

    async def repo(self, m):
        if not isinstance(m.get('url'), str) or not conf.set_repo(m['url'][:200]):
            await self.send(t='repo-bad')
        await self.share()

    # -------------------------------------------- 클라이언트가 보낸 것
    PASSING = {'ping', 'seen', 'bell', 'status', 'played', 'sound', 'gate', 'sleep', 'facts', 'mic', 'mail', 'alarms', 'ring-off', 'ring-later', 'dance', 'boop', 'mind', 'market', 'market-get', 'store'}      # 폰이 알아서 보내는 것. 이것만으로는 깨지 않는다

    async def message(self, m, desk=''):
        t = m.get('t')
        if t not in self.PASSING:
            self.stir()
        if t == 'ping':
            await self.send(t='pong', ready=self.ready())
        elif t == 'dance':
            self.partner = m.get('on') is True
            self.tune()
        elif t == 'boop':                        # 머리를 빠르게 톡톡 쳐서 간지럽혔다(폰에서만 웃는다)
            self.badge('boop')
        elif t == 'gate':
            await self.gate()
        elif t == 'tap' and self.mail and self.ringing:      # 자명종처럼 머리를 톡 치면 조금 뒤에 다시
            await self.ring_end('later')
        elif t == 'tap':
            if self.job or self.speaking:
                await self.stop()
            else:
                await self.wake()
        elif t == 'halt':
            await self.stop()
        elif t == 'helm-off':
            self.helm.leave()
        elif t == 'helm-go':
            await self.go_on()
        elif t == 'text' and isinstance(m.get('text'), str):
            files = self.parcels.pick(m.get('files')) if self.parcels and self.mode != 'code' else []
            if files:
                await self.stop(quiet=True)
                await self.ask(m['text'], desk=desk, files=files)
            elif self.asking:
                await self._answer(m['text'])
            elif self.job and self.mode == 'task' and not words(m['text']).STOP.match(m['text']):
                await self.more(m['text'].strip()[:600])
            else:
                await self.stop(quiet=True)
                await self.ask(m['text'], desk=desk)
        elif t == 'take-back' and isinstance(m.get('id'), str):      # 고른 파일을 도로 뺐다
            if self.parcels and (p := self.parcels.all.get(m['id'])) and not p.sent:
                await asyncio.to_thread(self.parcels.drop, p.id)
        elif t == 'confirm':
            self.resolve(m.get('ok') is True, m.get('id'))
        elif t == 'played' and m.get('id') == self.speaking:
            self.speaking = 0
        elif t == 'sound':
            self.sound = m.get('on') is True
        elif t == 'writing':
            self.paper = m.get('on') is True
        elif t == 'mode' and m.get('mode') in ('task', 'normal', 'code'):
            await self.set_mode(m['mode'])
        elif t == 'models':
            await self.models()
        elif t == 'model' and isinstance(m.get('name'), str):
            try:
                await self.pick(m['name'], self.mode == 'code')
            except ToolError as e:
                await self.send(t='pull', error=str(e))
            await self.models()
        elif t == 'pull' and isinstance(m.get('name'), str):
            if not self.pull or self.pull.done():
                self.pull = asyncio.create_task(self.install(m['name']))
            else:
                await self.send(t='pull', error=L('Let me finish the current download first.', '지금 받는 것부터 끝내고 할게.'))
        elif t == 'pull-stop':
            if self.pull and not self.pull.done():
                self.pull.cancel()
        elif t == 'new':
            await self.stop(quiet=True)
            if self.mode == 'code':
                self.studio.new()
                await self.app_show()
                return
            self.empty()
            await self.send(t='chat', items=[])
        elif t in self.APP:
            if self.mode == 'code':
                try:
                    await self.APP[t](self, m)
                except ToolError as e:
                    await self.send(t='turn', role='note', text=str(e))
        elif t in self.MAIL and self.mail:
            self.errs = {x for x in getattr(self, 'errs', ()) if not x.done()}
            if len(self.errs) < 8:
                self.errs.add(asyncio.create_task(self.mailbox(m)))
        elif t in self.MARKET and self.mail:          # 마켓도 우체국에 있어서 느릴 수 있다. 다른 일을 막지 않게 따로 한다
            self.errs = {x for x in getattr(self, 'errs', ()) if not x.done()}
            if len(self.errs) < 8:
                self.errs.add(asyncio.create_task(self.market_message(m)))
        elif t in self.RINGS and self.mail:
            await self.ring_message(m)
        elif t in self.BELLS and not desk:
            await self.bell_message(m)
        elif t in self.SKILLS:
            await self.skill_message(m)
        elif t in self.BADGE:
            await self.badge_message(m)
        elif t in self.MIND:
            await self.mind_message(m)
        elif t in self.STORE:
            await self.store_message(m)
        elif t in self.SETTINGS or t in self.SAFE:
            await getattr(self, 'set_' if t == 'set' else t.replace('-', '_'))(m)
        elif t == 'sleep':
            self.asleep, self.awake_until = True, 0
            self.state = 'sleeping'
        elif t == 'mic' and not m.get('on'):
            self.ear, self.awake_until = None, 0

    # -------------------------------------------- 데스크탑 모드: PC 화면의 작은 복스와 대화 창(vox/widget.py)이 보낸 것. 앱 창을 거쳐서만 온다
    AT_DESK = {'text', 'halt', 'confirm', 'new', 'models', 'model', 'pull', 'pull-stop', 'here', 'take-back', 'ring-off', 'ring-later', 'alarm-drop'}

    async def at_desk(self, m):
        t, spot = m.get('t'), m.get('spot')
        if t == 'hi':
            if isinstance(spot, list) and len(spot) == 2 and all(type(v) in (int, float) and 0 <= v <= 1 for v in spot):
                self.spot = spot
            self.desk, self.brain.pc.trip.veil = True, lambda on: tell('desk', m={'t': 'veil', 'on': on})
            self.tune()
            tell('desk', m={'t': 'hello', 'ready': self.ready(), 'busy': bool(self.job), 'state': self.state if self.job else 'idle', 'away': self.away, 'tasks': self.tasks, 'chat': self.turns, 'draft': self.draft, 'model': self.library.current,
                            'ask': {'id': self.asking[0], 'text': self.asking[2]} if self.asking else self.helm.question(), 'helm': bool(self.helm.token)})
            if self.mail:
                tell('desk', m={'t': 'alarms', **self.alarms.view()})
                if self.ringing:
                    tell('desk', m={'t': 'ring', **self.ring_view()})
        elif t == 'bye':
            self.desk, self.brain.pc.trip.veil = False, None
            self.tune()
        elif t == 'out':                         # 구석에 있는지, 집에 갔거나 비켜 있는지
            self.out = m.get('on') is True
            self.tune()
        elif t == 'snap' and self.set['snap'] and self.groove and type(m.get('at')) in (int, float):
            self.groove.click(m['at'] / 1000)
        elif t == 'peek' and self.parcels and isinstance(m.get('id'), str):      # 대화 창에 그릴 작은 그림
            if (p := self.parcels.all.get(m['id'])) and p.pic:
                tell('desk', m={'t': 'peek', 'id': p.id, 'src': 'data:image/jpeg;base64,' + base64.b64encode(p.pic).decode()})
        elif t == 'rig':                         # 복스가 자기 컴퓨터를 쓰는 중이다. 화면을 받고 다음에 할 일을 돌려준다
            asyncio.create_task(self.rig(m))
        elif t == 'helm-cut':                    # PC에서 끊었다
            self.helm.leave('pc')
        elif t == 'confirm' and self.helm.answer(m.get('id'), m.get('ok')):      # 폰이 조종해도 되는지. PC에서만 대답할 수 있다
            pass
        elif t == 'box':                         # VOX 창의 떼어 놓은 칸에서 도는 JS 스킬
            await self.box_message(m)
        elif t == 'handsoff':                    # PC 앞에서는 PIN 없이 손 떼기를 켜고 끈다
            await self.safe_set({'key': 'handsoff', 'value': m.get('on') is True}, pc=True)
        elif t in self.AT_DESK:
            if self.mode == 'code' and t in ('text', 'new', 'models', 'model'):      # 앱 만들기는 폰에서 본다. 여기서는 평소처럼
                await self.set_mode('normal')
            await self.message(m, 'chat' if m.get('long') is True else 'widget')

    async def rig(self, m):
        ident, goal, own = str(m.get('id'))[:20], str(m.get('goal') or '')[:300], m.get('own') is True      # own: 아무도 안 시켰는데 복스가 혼자 하는 일
        if self.job or not self.brain.ready or own and self.resting:      # 혼자 놀려고 쉬는 AI를 깨우지는 않는다
            tell('desk', m={'t': 'rig', 'id': ident, 'goal': goal, 'act': 'later'})
            return
        if not own:
            self.stir()
        try:
            if not goal:                         # 아무도 안 시켰다. 하고 싶은 것을 스스로 정한다
                goal, said = await rig.wish(self.brain, m.get('seen'), m.get('lately'))
                tell('desk', m={'t': 'rig', 'id': ident, 'goal': goal, 'act': 'wish', 'say': said})
                return
            got = await rig.think(self.brain, goal, m.get('seen'), m.get('did'), m.get('stuck') is True, m.get('tried'))
        except (ToolError, ValueError, KeyError, TypeError) as e:
            got = {'act': 'stop', 'say': str(e)[:160] if isinstance(e, ToolError) else ''}
        tell('desk', m={'t': 'rig', 'id': ident, 'goal': goal, **got})

    async def dropped(self, paths, to, mine=False):
        """PC에서 끌어다 놓았거나 고른 파일. 화면에는 이름과 작은 그림만 보내고, 어디에 있는지는 여기서만 안다."""
        if not self.parcels or not isinstance(paths, list) or to not in ('widget', 'chat'):
            return
        near = [x for x in paths if isinstance(x, str) and (x.startswith(('/', '\\\\')) or x[1:3] in (':\\', ':/'))]
        got = await asyncio.to_thread(self.parcels.adopt, near, mine)
        self.stir()
        tell('desk', m={'t': 'bag', 'to': to, 'items': [p.card() for p in got], 'left': 'far' if len(near) < len(paths) else 'many' if len(near) > len(got) else ''})


class App:
    COOKIE, DEVICE = '__Host-vox', '__Host-vox-device'

    def __init__(self, gate, talk, hosts, scheme='https', cloud=False):
        self.gate, self.talk, self.hosts, self.scheme, self.cloud = gate, talk, set(hosts), scheme, cloud
        self.trust = lambda protocol: None      # 로그인한 연결의 자리를 지켜 달라고 문지기(net.Listener)에게 알린다
        self.visitors = set()

    def build(self):
        app = web.Application(middlewares=[self.guard], client_max_size=4096)
        app.router.add_post('/pair', self.pair)
        app.router.add_get('/hi', self.hi)
        app.router.add_post('/leave', self.leave)
        app.router.add_get('/ws', self.socket)
        app.router.add_post('/look', self.look)
        app.router.add_get('/see', self.see)
        app.router.add_post('/give', self.give)
        app.router.add_post('/give/{id}', self.piece)
        app.router.add_get('/peek/{id}', self.peek)
        app.router.add_get('/ring', self.chime)
        app.router.add_get('/app/{key}', self.made)
        app.router.add_get('/{name}', self.static)
        app.router.add_get('/', self.static)
        return app

    @web.middleware
    async def guard(self, req, handler):
        if req.headers.get('Host') not in self.hosts:
            raise web.HTTPNotFound()
        far = self.far(req)
        if far and req.method == 'OPTIONS':      # 브라우저가 미리 물어보는 것
            return web.Response(status=204, headers={**self.CORS, 'Access-Control-Allow-Methods': 'GET, POST', 'Access-Control-Allow-Headers': 'Authorization, Content-Type, X-At, X-Device', 'Access-Control-Max-Age': '7200'})
        if (req.method == 'POST' or req.path in ('/ws', '/see')) and not far and req.headers.get('Origin') != f'{self.scheme}://{req.host}':
            raise web.HTTPForbidden()
        try:
            res = await handler(req)
        except web.HTTPException as e:
            if far:                              # 왜 안 되는지는 앱도 읽을 수 있게
                e.headers.update(self.CORS)
            raise
        if far and not res.prepared:
            res.headers.update(self.CORS)
        if not res.prepared and 'Content-Security-Policy' not in res.headers:
            res.headers.update({
                'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data: blob:; "
                                           f"connect-src 'self' {'wss' if self.scheme == 'https' else 'ws'}://{req.host}; worker-src 'self'; "
                                           "media-src 'self' blob:; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
                'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-cache',
                'Cross-Origin-Opener-Policy': 'same-origin', 'Cross-Origin-Resource-Policy': 'same-origin',
                'Permissions-Policy': 'microphone=(self), camera=(), geolocation=()'})
        return res

    # 홈 화면 앱(종탑)은 heyvox.pages.dev에서 열려서 이 PC로 말을 건다. 켜 두었을 때 그 출처 하나만 들인다
    CORS = {'Access-Control-Allow-Origin': SITE, 'Vary': 'Origin'}

    def far(self, req):
        tower = self.talk.tower
        return bool(tower and tower.on and req.headers.get('Origin') == SITE)

    def ticket(self, req):
        """(로그인 표, 기기 표). PC가 준 페이지는 쿠키로, 홈 화면 앱은 머리말로 낸다."""
        if not self.far(req):
            return req.cookies.get(self.COOKIE), req.cookies.get(self.DEVICE, '')
        given = [x.strip() for x in req.headers.get('Sec-WebSocket-Protocol', '').split(',')]
        if len(given) == 3 and given[0] == 'vox':
            return given[1], given[2]
        kind, _, token = req.headers.get('Authorization', '').partition(' ')
        return token if kind == 'Bearer' else None, req.headers.get('X-Device', '')[:64]

    async def hi(self, req):
        """홈 화면 앱이 이 PC가 맞는지, 어떤 판을 띄우면 되는지 묻는다. 로그인 화면에 어차피 보이는 것만 알려 준다."""
        seal = self.talk.tower.sealed(req.query.get('n')) if self.far(req) else None
        if not seal:
            raise web.HTTPNotFound()
        return web.json_response({'v': 1, 's': seal, 'w': edition(), 'pin': self.gate.pin.size or 4, 'lang': self.talk.set['lang'], 'eyes': self.talk.set['eyes']})

    def who(self, req):
        """어디서 왔나. 기록에만 쓴다."""
        return re.sub(r'[^0-9a-fA-F.:]', '', req.headers.get('Cf-Connecting-Ip', ''))[:45] or req.remote if self.cloud else req.remote

    async def static(self, req):
        name = FILES.get(req.match_info.get('name', ''))
        if not name:
            raise web.HTTPNotFound()
        if name == 'index.html' and (who := self.who(req)) not in self.visitors and len(self.visitors) < 500:
            self.visitors.add(who)
            print(L(f'· Someone opened the page ({who})', f'· 접속 화면이 열렸어 ({who})'))
        if name == 'index.html':                 # 로그인 화면부터 고른 언어와 눈 색으로
            return web.Response(text=(WEB / name).read_text('utf-8').replace('lang="en"', f'lang="{self.talk.set["lang"]}"', 1).replace('data-eyes="blue"', f'data-eyes="{self.talk.set["eyes"]}"', 1).replace('data-pin="4"', f'data-pin="{self.gate.pin.size or 4}"', 1), content_type='text/html')
        return web.FileResponse(WEB / name)

    async def made(self, req):
        """만든 앱. AI가 쓴 코드라서 VOX와 다른 출처(sandbox)로 떼어 놓고 인터넷도 막는다. 주소는 로그인한 기기에만 알려 준 비밀이다."""
        page = self.talk.studio.page(req.match_info['key'], 'try' in req.query)
        if page is None:
            raise web.HTTPNotFound()
        return web.Response(text=page, content_type='text/html', headers={
            'Content-Security-Policy': GUARD + (f' {SITE}' if self.talk.tower and self.talk.tower.on else ''), 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-store',
            'Permissions-Policy': 'microphone=(), camera=(), geolocation=()'})

    async def pair(self, req):
        try:
            try:
                pin = str((await req.json()).get('pin', ''))[:16]
            except web.HTTPException:
                raise
            except Exception:                    # 모르는 사람이 보낸 엉터리 글. 기록에 남기지 않는다
                raise ValueError from None
            token, device = await asyncio.to_thread(self.gate.login, pin, self.ticket(req)[1])
        except PermissionError as e:
            return web.json_response({'error': str(e)}, status=429)
        except ValueError as e:
            return web.json_response({'error': str(e) if 'PIN' in str(e) else L('Try again.', '다시 입력해 줘.')}, status=403)
        print(L(f'✓ Correct PIN, device connected ({self.who(req)})', f'✓ PIN 확인, 기기가 연결됐어 ({self.who(req)})'))
        if self.far(req):                        # 다른 출처에서는 쿠키가 안 간다. 앱이 직접 갖고 있는다
            return web.json_response({'ok': True, 'token': token, 'device': device})
        res = web.json_response({'ok': True})
        res.set_cookie(self.COOKIE, token, max_age=self.gate.set['stay'] * 3600, secure=True, httponly=True, samesite='Strict', path='/')
        res.set_cookie(self.DEVICE, device, max_age=400 * 86400, secure=True, httponly=True, samesite='Strict', path='/')
        return res

    async def look(self, req):
        """PC 화면을 보거나 조종하기 전에 PIN을 한 번 더 확인한다. 로그인한 기기만 물어볼 수 있다."""
        (token, device), talk = self.ticket(req), self.talk
        if not self.gate.valid(token):
            raise web.HTTPUnauthorized()
        try:
            try:
                m = await req.json()
                pin, drive = str(m.get('pin', ''))[:16], m.get('drive') is True
            except web.HTTPException:
                raise
            except Exception:
                raise ValueError from None
            sure = drive and bool(self.gate.wheel.size)       # 조종 PIN을 따로 정해 두었다
            if sure:
                await asyncio.to_thread(self.gate.steer, pin, device, token)
            elif not (drive and not pin and self.gate.fresh(token)):
                await asyncio.to_thread(self.gate.look, pin, device, token)
        except PermissionError as e:
            return web.json_response({'error': str(e)}, status=429)
        except ValueError as e:
            return web.json_response({'error': str(e) if 'PIN' in str(e) else L('Try again.', '다시 입력해 줘.')}, status=403)
        if not drive:
            return web.json_response({'ok': True})
        if talk.ws is None or talk.token != token:
            raise web.HTTPConflict()
        try:
            talk.loop = asyncio.get_running_loop()
            if await asyncio.to_thread(talk.brain.pc.screen.locked):
                raise ToolError(L('The PC is locked.', 'PC가 잠겨 있어.'))
            if talk.shield.limited(self.gate.mark(device) if device else ''):
                raise ToolError(chat_only())
            return web.json_response({'ok': True, 'helm': talk.helm.sit(token, device, self.kind(req), sure)})
        except ToolError as e:
            return web.json_response({'ok': True, 'helm': 'no', 'why': str(e)})

    @staticmethod
    def kind(req):
        """무슨 기기인지. PC에서 물어볼 때 보여 준다."""
        agent = req.headers.get('User-Agent', '')
        return next((name for sign, name in (('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', L('Android phone', '안드로이드 폰')), ('Macintosh', 'Mac'), ('Windows', L('Windows PC', '윈도우 PC'))) if sign in agent), L('device', '다른 기기'))

    async def see(self, req):
        """PC 화면을 보여 주는 길. 복스와 이야기하고 있는 바로 그 폰에만, PIN을 다시 확인한 동안만 연다."""
        token, talk = self.ticket(req)[0], self.talk

        def allowed():
            return self.gate.looking(token, True) and talk.ws is not None and talk.token == token
        if not allowed():
            raise web.HTTPUnauthorized()
        self.trust(req.protocol)
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=16384, compress=False, protocols=('vox',))
        await ws.prepare(req)
        print(L(f'· The phone is watching the PC screen ({self.who(req)})', f'· 폰에서 PC 화면을 보고 있어 ({self.who(req)})'), flush=True)
        try:
            await talk.view.serve(ws, allowed, token)
        finally:
            print(L('· The phone stopped watching the PC screen', '· 폰이 PC 화면 보기를 끝냈어'), flush=True)
            if not ws.closed:
                await ws.close()
        return ws

    # -------------------------------------------- 파일 맡기기
    def mine(self, req):
        """복스와 이야기하고 있는 바로 그 폰인지. 맞으면 연결의 자리를 지켜 준다."""
        token, talk = self.ticket(req)[0], self.talk
        if not self.gate.valid(token) or talk.token != token or not talk.parcels:
            raise web.HTTPUnauthorized()
        self.trust(req.protocol)
        return talk.parcels

    async def give(self, req):
        """이름과 크기를 먼저 듣고, 받을 수 있으면 번호를 준다."""
        parcels = self.mine(req)
        try:
            m = await req.json()
            p = await asyncio.to_thread(parcels.begin, m.get('name'), m.get('size'))
        except ToolError as e:
            return web.json_response({'error': str(e)}, status=400)
        except (ValueError, AttributeError):
            raise web.HTTPBadRequest from None
        return web.json_response({'id': p.id})

    async def piece(self, req):
        """파일의 한 조각. 끊기면 폰이 어디까지 왔는지 듣고 그 자리부터 다시 보낸다. 마지막 조각까지 오면 무엇을 받았는지 알려 준다."""
        parcels = self.mine(req)
        p, size = parcels.all.get(req.match_info['id']), req.content_length
        if not p or not p.mine:
            raise web.HTTPNotFound()
        if p.busy or req.headers.get('X-At') != str(p.got) or p.got == p.size:
            return web.json_response({'at': p.got, **({'item': p.card()} if p.got == p.size and not p.busy else {})}, status=409)
        if not size or size > min(PIECE, p.size - p.got):
            raise web.HTTPRequestEntityTooLarge(max_size=PIECE, actual_size=size or 0)
        p.busy, p.at = True, time.monotonic()
        try:
            data = await asyncio.wait_for(req.content.readexactly(size), 180)
            await asyncio.to_thread(parcels.write, p, data)
        except (asyncio.IncompleteReadError, asyncio.TimeoutError):      # 오다가 끊겼다. 이 조각은 없던 것으로 한다
            raise web.HTTPBadRequest from None
        except OSError as e:
            parcels.drop(p.id)
            return web.json_response({'error': L(f'I couldn\'t save that file on the PC. ({e.strerror})', f'PC에 파일을 저장하지 못했어. ({e.strerror})')}, status=400)
        finally:
            p.busy = False
        if p.got == p.size:
            item = await finish(parcels, p)
            self.talk.badge('parcel')
            return web.json_response({'at': p.got, 'item': item})
        return web.json_response({'at': p.got})

    async def peek(self, req):
        """맡긴 사진의 작은 그림."""
        p = self.mine(req).all.get(req.match_info['id'])
        if not p or not p.pic:
            raise web.HTTPNotFound()
        return web.Response(body=p.pic, content_type='image/jpeg')

    async def chime(self, req):
        """지금 울리는 알람이 할 말. 폰이 종소리 사이사이에 튼다."""
        self.mine(req)
        file = self.talk.ringing and self.talk._voice(self.talk.ringing)
        if not file or not file.exists():
            return web.Response(status=204)
        return web.Response(body=await asyncio.to_thread(file.read_bytes), content_type='audio/mpeg')

    async def leave(self, req):
        token, device = self.ticket(req)
        if self.gate.sessions.pop(token, None) and device and self.talk.tower:      # 로그아웃한 폰에는 알림도 안 보낸다
            self.talk.tower.drop(self.gate.mark(device))
        res = web.json_response({'ok': True})
        res.del_cookie(self.COOKIE, path='/', secure=True, httponly=True, samesite='Strict')
        return res

    @staticmethod
    async def careful(job):
        """메시지 하나가 잘못돼도 연결은 끊지 않는다."""
        try:
            await job
        except Exception as e:
            print(L('Message error:', '메시지 처리 오류:'), type(e).__name__, str(e)[:200], flush=True)

    async def socket(self, req):
        token, device = self.ticket(req)
        if not self.gate.valid(token):
            raise web.HTTPUnauthorized()
        self.trust(req.protocol)
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=256 * 1024, compress=False, protocols=('vox',))
        await ws.prepare(req)
        self.talk.token, self.talk.phone, self.talk.hidden = token, self.gate.mark(device) if device else '', False
        self.talk.device = device or ''               # PIN을 다시 확인할 때 이 기기가 아는 기기인지 세는 데 쓴다
        self.talk.shield.seen(self.talk.phone, req.headers.get('User-Agent', '')[:300])      # 기기 목록(설정 › 안전 › 기기)
        await self.talk.attach(ws)
        tell('phone', on=True)
        try:
            async for msg in ws:
                if not self.gate.valid(token) or self.talk.ws is not ws:
                    break
                if msg.type == WSMsgType.BINARY:
                    if len(msg.data) % 2 == 0:
                        await self.careful(self.talk.audio(msg.data))
                elif msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except ValueError:
                        continue
                    if isinstance(data, dict):
                        await self.careful(self.talk.message(data))
        finally:
            if self.talk.ws is ws:
                tell('phone', on=False)
                self.talk.ws = None
                self.talk.partner = False        # 폰이 나갔으니 노래 듣기도 다시 본다
                self.talk.tune()
                self.talk.unseen()
                self.talk.ear = None
                self.talk.speaking = 0
        return ws
