"""웹 서버와 대화 진행. 인증된 기기 하나와 웹소켓으로 이어진다."""
import asyncio
import json
import re
import secrets
import time
from pathlib import Path

from aiohttp import WSMsgType, web

from .brain import INFO
from .desktop import ToolError
from .net import PORT
from .speech import RATE, Ear, split_wake

WEB = Path(__file__).resolve().parent.parent / 'web'
FILES = {'': 'index.html', 'main.js': 'main.js', 'face.js': 'face.js', 'chat.js': 'chat.js', 'mic.js': 'mic.js', 'style.css': 'style.css',
         'hands.webp': 'hands.webp', 'icon.png': 'icon.png'}
SESSION_HOURS = 24
FOLLOW_UP = 8            # 대답한 뒤 "헤이 복스" 없이도 듣는 시간(초)
YES = re.compile(r'^(응+|어+|그래|그럼|네+|넵|예|엉|좋아|오케이|ok|okay|맞아|부탁해|당연하지|해|해\s*줘|해도\s*돼|진행해|실행해|ㅇㅇ|'
                 r'꺼\s*줘|버려\s*줘|눌러\s*줘|열어\s*줘|넣어\s*줘|잠가\s*줘|꺼|버려|눌러|열어|넣어|잠가)([\s,.!~]|$)', re.I)
NO = re.compile(r'아니|안\s*돼|하지\s*마|취소|싫어|됐어|그만|멈춰|노노|놉|^no|말아|마$', re.I)
STOP = re.compile(r'^(그만|멈춰|스톱|스탑|조용|취소|됐어|닥쳐|쉿|그만해|멈춰봐|그만\s*말해|조용히\s*해)', re.I)
SLEEP = re.compile(r'^(잘\s*자|자도\s*돼|이제\s*자|잠들어|가서\s*자|쉬어도?\s*돼?)[.!~]*$')
UNFINISHED = re.compile(r'(고|서|며|면|는데|은데|다음에?|뒤에|후에|그리고|하고|이랑|랑|을|를|에|에서|한테|이라고)[,.…]*$')   # 말이 아직 안 끝난 것 같은 꼬리
LAUGHING = re.compile(r'[하허호히흐헤크푸ㅋㅎ아\s.,!~?]{2,}')
FORGET = re.compile(r'(기억|대화|기록).{0,6}(전부|모두|다|싹)?\s*(지워|삭제|초기화|잊어)')
DOING = {'open_app': '{name} 켜는 중', 'close_app': '{name} 끄는 중', 'open_url': '사이트 여는 중', 'web_search': '"{query}" 찾는 중', 'play_video': '"{query}" 트는 중', 'terminal_run': '터미널에서 {command}', 'terminal_setup': '설정 넘기는 중', 'terminal_type': '"{text}" 보내는 중',
         'click': '"{target}" 누르는 중', 'type_text': '적는 중', 'look_screen': '화면 보는 중', 'find_files': '파일 찾는 중', 'recall': '떠올리는 중'}


class Gate:
    """PIN 로그인. 실패가 쌓일수록 잠기는 시간이 길어져서 9000가지를 다 넣어 볼 수 없다."""
    WAITS = (60, 300, 1800, 7200, 43200)

    def __init__(self):
        self.pin = str(1000 + secrets.randbelow(9000))
        self.fails = 0
        self.until = 0
        self.sessions = {}

    def login(self, pin):
        now = time.monotonic()
        if now < self.until:
            left = int(self.until - now)
            raise PermissionError(f'너무 많이 틀려서 잠겼어. {left // 60 + 1}분 뒤에 다시 해 줘. PC에서 VOX를 다시 켜도 풀려.')
        if not secrets.compare_digest(pin.encode(), self.pin.encode()):
            self.fails += 1
            if self.fails % 5 == 0:
                wait = self.WAITS[min(self.fails // 5, len(self.WAITS)) - 1]
                self.until = now + wait
                print(f'⚠ PIN이 {self.fails}번 틀려서 {wait // 60}분 동안 로그인을 잠갔어.')
                raise PermissionError(f'다섯 번 틀려서 {wait // 60}분 동안 잠겼어.')
            raise ValueError(f'PIN이 달라. {5 - self.fails % 5}번 남았어.')
        self.fails = 0
        token = secrets.token_urlsafe(32)
        self.sessions[token] = now + SESSION_HOURS * 3600
        return token

    def valid(self, token):
        end = self.sessions.get(token or '', 0)
        if end < time.monotonic():
            self.sessions.pop(token, None)
            return False
        return True


class Talk:
    """한 사용자와의 대화 흐름. 화면(클라이언트)이 바뀌어도 이어진다."""

    def __init__(self, speech, brain, library):
        self.speech, self.brain, self.library = speech, brain, library
        self.turns = []              # Chat Mode에서 주고받은 말
        self.pull = self.warming = None
        self.ws = None
        self.ear = None
        self.awake_until = 0
        self.asleep = False
        self.sound = True
        self.job = None              # 지금 처리 중인 부탁
        self.asking = None           # (id, future, 질문)
        self.speaking = 0            # 클라이언트가 재생을 마쳐야 하는 말의 번호
        self.serial = 0
        self.state = 'idle'
        self.partial = False
        self.woke = False            # 이번 말이 "헤이 복스"로 시작했는지
        self.segment = 0
        self.mode = 'normal'         # 'task'면 할 일 패널, 'chat'이면 글로 하는 대화창
        self.auto = False            # 복잡한 부탁 때문에 저절로 바뀐 것인지
        self.tasks = []
        self.held, self.holding = '', None      # "~하고" 처럼 끝나지 않은 말을 잠깐 들고 있는다
        self.laughed = 0
        self.watch = None

    # -------------------------------------------- 보내기
    async def send(self, **msg):
        ws = self.ws
        if ws and not ws.closed:
            try:
                await ws.send_str(json.dumps(msg, ensure_ascii=False))
            except (ConnectionError, RuntimeError):
                pass

    async def face(self, state, **more):
        self.state = state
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
        self.awake_until = 0
        if self.brain.ready and not self.elsewhere():
            asyncio.create_task(self.brain.open_eyes())
        await self.send(t='hello', ready=self.ready(), busy=bool(self.job), state=self.state if self.job else 'idle', mode=self.mode, tasks=self.tasks, chat=self.turns, model=self.library.current)
        if self.asking:
            await self.send(t='confirm', id=self.asking[0], text=self.asking[2])

    # -------------------------------------------- 듣기
    def awake(self):
        return time.monotonic() < self.awake_until

    async def wake(self):
        self.asleep = False
        self.awake_until = time.monotonic() + FOLLOW_UP + 2
        await self.face('wake')

    async def audio(self, pcm):
        if self.speech.stt_state != 'ready':
            return
        if not self.ear:
            self.ear = Ear(self.speech.vad)
        if self.speech.laugh and self.speech.laugh.feed(pcm) and not self.speaking and not self.job and not self.asking:
            await self.laugh()
        for kind, voice in self.ear.feed(pcm):
            if kind == 'start':
                if self.holding:
                    self.holding.cancel()
                    self.holding = None
                self.segment += 1
                self.woke = False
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

    async def _recognize(self, voice):
        return await asyncio.get_running_loop().run_in_executor(self.speech.hear_pool, self.speech.recognize, voice)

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
        woke, segment = self.woke, self.segment
        if not (self.awake() or woke or self.asking) and len(voice) > RATE * 12:
            return                                  # 부르지 않은 긴 소리(TV 등)는 버린다
        direct = (self.awake() or woke) and not self.speaking
        text = await self._recognize(voice)
        called, rest = split_wake(text, whole=True)
        if self.asking:
            if not self.speaking or NO.search(text):     # 질문을 읽는 내 목소리를 "응"으로 듣지 않게
                await self._answer(rest if called else text)
            return
        if text and LAUGHING.fullmatch(text):
            if not self.speaking and not self.job:
                await self.laugh()
            return
        if STOP.match(rest if called else text) and (self.speaking or self.job):
            await self.stop()
            return
        if not text or not (called or direct):
            if direct and segment == self.segment:
                await self.face('idle')
            return
        if self.job:
            if called and rest and self.mode == 'task':
                await self.more(rest)
            elif called:
                await self.send(t='hint', text='지금 하던 거 끝내고 들을게. 멈추려면 "그만"이라고 해.')
            return
        if called and not rest or woke and not called and len(text) < 2:
            await self.stop(quiet=True)
            await self.wake()
            await asyncio.sleep(.35)
            await self.face('listening')
            return
        words = f'{self.held} {rest if called else text}'.strip()
        if UNFINISHED.search(words) and len(words) < 500:
            # 생각하느라 잠깐 쉰 것일 수 있다. 조금 기다렸다가 이어진 말과 합친다.
            self.held = words
            self.awake_until = time.monotonic() + 8
            await self.face('listening')
            await self.send(t='hear', text=words + ' …')
            self.holding = asyncio.create_task(self._release())
            return
        self.held = ''
        await self.stop(quiet=True)
        await self.ask(words, aloud=True)

    async def _release(self):
        await asyncio.sleep(2.2)
        words, self.held, self.holding = self.held, '', None
        if words and not self.job:
            await self.stop(quiet=True)
            await self.ask(words, aloud=True)

    async def more(self, text):
        """Task Mode에서 일하는 중에 더 시킨 것은 목록 끝에 붙인다."""
        if self.brain.board is None:             # 목록에 있는 일이 아니면 평소처럼 새 부탁으로 바꾼다
            await self.stop(quiet=True)
            await self.ask(text)
        else:
            await self.brain.add(text, self)

    async def _answer(self, text):
        if NO.search(text):
            self.resolve(False)
        elif YES.match(text.strip()):
            self.resolve(True)
        elif text:
            await self.send(t='hint', text='"응" 아니면 "아니"라고 해 줘.')

    # -------------------------------------------- 처리
    async def ask(self, text, aloud=False):
        text = text.strip()[:6000 if self.mode == 'chat' else 600]
        if not text:
            return
        if self.job:
            await self.send(t='hint', text='하던 거 먼저 끝낼게.')
            return
        self.job = asyncio.create_task(self._run(text, aloud))

    async def _run(self, text, aloud):
        try:
            self.asleep = False
            await self.send(t='heard', text=text)
            await self.face('thinking')
            if SLEEP.match(text) and self.mode != 'chat':
                await self.say('응, 잘 자. 필요하면 불러.', 'tired')
                self.asleep = True
                self.awake_until = 0
                await self.face('sleeping')
                return
            if FORGET.search(text):
                if await self.confirm('나눈 대화랑 기억해 둔 거 전부 지울까?'):
                    self.brain.memory.forget()
                    self.turns = []
                    await self.send(t='chat', items=[])
                    await self.say('다 지웠어. 우리 처음 만난 거야.', 'surprised')
                else:
                    await self.say('알았어, 그대로 둘게.', 'happy')
                return
            if not self.brain.ready:
                await self.say('아직 머리가 덜 깼어. AI 모델을 준비하고 있으니까 조금만 기다려 줘.', 'tired')
                return
            if self.mode == 'chat':
                await self.chat(text, aloud)
                return
            emotion, words, detail = await self.brain.handle(text, self)
            await self.say(words, emotion, detail)
            self.follow_up()
        except asyncio.CancelledError:
            raise
        except ToolError as e:
            await self.say(str(e), 'error')
        except Exception as e:
            print('처리 오류:', type(e).__name__, str(e)[:200])
            await self.say('어, 나 지금 뭔가 꼬였어. 한 번만 다시 말해 줘.', 'error')
        finally:
            if self.job is asyncio.current_task():
                self.job = None

    # -------------------------------------------- Chat Mode
    async def chat(self, text, aloud):
        """고른 모델로 그냥 대화한다. 답은 나오는 대로 보여 주고, 말로 물었을 때만 소리로도 읽어 준다."""
        self.turns.append({'role': 'user', 'text': text})
        answer, sent, last = '', 0, 0
        try:
            async for bit in self.library.stream(self.turns, self.brain.memory.facts(25)):
                if not answer:
                    await self.face('speaking')
                answer += bit
                if time.monotonic() - last > .05:
                    last = time.monotonic()
                    await self.send(t='bit', text=answer[sent:])
                    sent = len(answer)
        except ToolError as e:
            await self.send(t='turn', role='note', text=str(e))
            await self.face('error')
            return
        finally:
            await asyncio.shield(self.send(t='bit', text=answer[sent:], end=True))
            if answer.strip():
                self.turns = [*self.turns, {'role': 'assistant', 'text': answer.strip()}][-60:]
            elif self.turns and self.turns[-1]['role'] == 'user':
                self.turns.pop()
        if not answer.strip():
            await self.send(t='turn', role='note', text='이 모델이 아무 말도 안 했어. 다시 물어보거나 다른 모델로 바꿔 줘.')
        elif aloud and self.sound:
            plain = re.sub(r'\s+', ' ', re.sub(r'```.*?(```|$)', ' ', answer, flags=re.S))
            await self.say(' '.join(self.speech.sentences(plain)[:4])[:300], 'speaking', shown=True)
        await self.face('idle')

    async def models(self):
        try:
            await self.send(t='models', **await self.library.state())
        except ToolError as e:
            await self.send(t='models', error=str(e), current=self.library.current, have=[], offer=[], pull=self.library.pulling)

    async def pick(self, name):
        before = self.library.current
        await self.library.use(name)
        if name != before and self.mode == 'chat':
            self.settle(before)

    async def install(self, name):
        """앱에서 바로 모델을 받는다. 화면을 닫아도 PC에서는 계속 받는다."""
        async def report():
            await self.send(t='pull', **self.library.pulling)
        try:
            name = await self.library.pull(name, report)
            await self.pick(name)
            await self.models()
            await self.send(t='turn', role='note', text=f'{name} 다 받았어. 이제 이걸로 대답할게.')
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
            leaving, self.mode = self.elsewhere(), mode
            if leaving or self.elsewhere():
                self.settle(self.library.current)
            await self.send(t='mode', mode=mode)

    def elsewhere(self):
        """Chat Mode에서 따로 고른 모델을 쓰는 중인지."""
        return self.mode == 'chat' and self.library.current != self.library.HOME_MODEL

    def settle(self, before):
        """지금 필요한 모델을 그래픽 메모리에 미리 올린다. 그래야 첫 대답이 안 늦는다."""
        async def go():
            await self.send(t='warming', on=True)
            try:
                if self.elsewhere():
                    if before != self.library.current:
                        await self.library.release(before)
                    await self.library.prepare()
                else:
                    await self.library.release(before)
                    await self.brain.warm()
                    await self.brain.open_eyes()
            except ToolError:
                pass
            await self.send(t='warming', on=False)
        if self.warming:
            self.warming.cancel()
        self.warming = asyncio.create_task(go())

    async def board(self, tasks):
        """brain이 목록이 바뀔 때마다 부른다. 복잡한 부탁이면 저절로 Task Mode가 된다."""
        self.tasks = tasks
        if self.mode != 'task':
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
        while news and (self.job or self.speaking or self.asking):
            await asyncio.sleep(.5)
        if news:
            self.job = asyncio.create_task(self._tell(news))

    async def _tell(self, news):
        try:
            emotion, words = await self.brain.tell(news, self)
            await self.say(words, emotion)
            self.follow_up()
        except ToolError as e:
            await self.say(str(e), 'confused')
        finally:
            if self.job is asyncio.current_task():
                self.job = None

    async def step(self, step):
        label = DOING.get(step['do'], '')
        await self.face('looking' if step['do'] in INFO else 'working', label=label.format(**step)[:80] if label else '')

    async def confirm(self, question):
        ident = secrets.token_hex(8)
        future = asyncio.get_running_loop().create_future()
        self.asking, voice = (ident, future, question), None
        try:
            await self.face('confirmation')
            await self.send(t='confirm', id=ident, text=question)
            voice = asyncio.create_task(self.say(question, 'confirmation', hold=True))      # 다 말하기 전에 대답해도 바로 움직인다
            return await asyncio.wait_for(future, 90)
        except asyncio.TimeoutError:
            return False
        finally:
            if voice:
                voice.cancel()
            self.asking = None
            await self.send(t='confirmed')

    def resolve(self, ok, ident=None):
        if self.asking and (ident is None or ident == self.asking[0]) and not self.asking[1].done():
            self.asking[1].set_result(bool(ok))
            self.speaking = 0
            asyncio.create_task(self.send(t='quiet'))

    async def say(self, words, emotion='idle', detail='', hold=False, shown=False):
        """말을 문장별로 합성해 보내고, 다 들려줄 때까지 기다린다."""
        self.serial += 1
        ident = self.serial
        voice = self.sound and self.speech.tts_state == 'ready' and self.ws and not self.ws.closed
        parts = self.speech.sentences(words) if voice else []
        await self.send(t='say', id=ident, text=words, detail=detail, emotion=emotion, parts=len(parts), hold=hold, shown=shown)
        self.speaking = ident if parts else 0
        loop, total = asyncio.get_running_loop(), 0
        for i, part in enumerate(parts):
            sound = b''
            try:
                sound = await loop.run_in_executor(self.speech.say_pool, self.speech.speak, part)
            except Exception as e:
                print('음성 합성 오류:', type(e).__name__)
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
        end = time.monotonic() + (total + 3 if parts else min(6, 1.5 + len(words) * .05))
        while time.monotonic() < end and (self.speaking == ident or not parts):
            await asyncio.sleep(.05)
        if self.serial == ident:
            self.speaking = 0
            self.awake_until = time.monotonic() + FOLLOW_UP
            if self.ear:
                self.ear.reset()
            await self.send(t='open', seconds=FOLLOW_UP)

    async def stop(self, quiet=False):
        """말하기와 하던 일을 멈춘다. 이미 실행된 동작은 되돌리지 않는다."""
        busy = bool(self.job) or bool(self.speaking)
        self.speaking = 0
        self.serial += 1
        if self.asking:
            self.resolve(False)
        if self.job:
            self.job.cancel()
            self.job = None
        if busy:
            await self.send(t='quiet')
            if not quiet:
                self.awake_until = time.monotonic() + FOLLOW_UP
                await self.face('idle')

    # -------------------------------------------- 클라이언트가 보낸 것
    async def message(self, m):
        t = m.get('t')
        if t == 'ping':
            await self.send(t='pong', ready=self.ready())
        elif t == 'gate':
            await self.gate()
        elif t == 'tap':
            if self.job or self.speaking:
                await self.stop()
            else:
                await self.wake()
        elif t == 'text' and isinstance(m.get('text'), str):
            if self.asking:
                await self._answer(m['text'])
            elif self.job and self.mode == 'task' and not STOP.match(m['text']):
                await self.more(m['text'].strip()[:600])
            else:
                await self.stop(quiet=True)
                await self.ask(m['text'])
        elif t == 'confirm':
            self.resolve(m.get('ok') is True, m.get('id'))
        elif t == 'played' and m.get('id') == self.speaking:
            self.speaking = 0
        elif t == 'sound':
            self.sound = m.get('on') is True
        elif t == 'mode' and m.get('mode') in ('task', 'normal', 'chat'):
            await self.set_mode(m['mode'])
        elif t == 'models':
            await self.models()
        elif t == 'model' and isinstance(m.get('name'), str):
            try:
                await self.pick(m['name'])
            except ToolError as e:
                await self.send(t='pull', error=str(e))
            await self.models()
        elif t == 'pull' and isinstance(m.get('name'), str):
            if not self.pull or self.pull.done():
                self.pull = asyncio.create_task(self.install(m['name']))
            else:
                await self.send(t='pull', error='지금 받는 것부터 끝내고 할게.')
        elif t == 'pull-stop':
            if self.pull and not self.pull.done():
                self.pull.cancel()
        elif t == 'new':
            await self.stop(quiet=True)
            self.turns = []
            await self.send(t='chat', items=[])
        elif t == 'sleep':
            self.asleep, self.awake_until = True, 0
            self.state = 'sleeping'
        elif t == 'mic' and not m.get('on'):
            self.ear, self.awake_until = None, 0


class App:
    COOKIE = '__Host-vox'

    def __init__(self, gate, talk, hosts, scheme='https'):
        self.gate, self.talk, self.hosts, self.scheme = gate, talk, set(hosts), scheme
        self.visitors = set()

    def build(self):
        app = web.Application(middlewares=[self.guard], client_max_size=4096)
        app.router.add_post('/pair', self.pair)
        app.router.add_post('/leave', self.leave)
        app.router.add_get('/ws', self.socket)
        app.router.add_get('/{name}', self.static)
        app.router.add_get('/', self.static)
        return app

    @web.middleware
    async def guard(self, req, handler):
        if req.host not in self.hosts:
            raise web.HTTPNotFound()
        if (req.method == 'POST' or req.path == '/ws') and req.headers.get('Origin') != f'{self.scheme}://{req.host}':
            raise web.HTTPForbidden()
        res = await handler(req)
        if not res.prepared:
            res.headers.update({
                'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                                           f"connect-src 'self' {'wss' if self.scheme == 'https' else 'ws'}://{req.host}; worker-src 'self'; "
                                           "media-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
                'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-cache',
                'Permissions-Policy': 'microphone=(self), camera=(), geolocation=()'})
        return res

    async def static(self, req):
        name = FILES.get(req.match_info.get('name', ''))
        if not name:
            raise web.HTTPNotFound()
        if name == 'index.html' and req.remote not in self.visitors and len(self.visitors) < 500:
            self.visitors.add(req.remote)
            print(f'· 접속 화면이 열렸어 ({req.remote})')
        return web.FileResponse(WEB / name)

    async def pair(self, req):
        try:
            data = await req.json()
            token = self.gate.login(str(data.get('pin', ''))[:16])
        except PermissionError as e:
            return web.json_response({'error': str(e)}, status=429)
        except (ValueError, AttributeError) as e:
            return web.json_response({'error': str(e) if 'PIN' in str(e) else '다시 입력해 줘.'}, status=403)
        print(f'✓ PIN 확인, 기기가 연결됐어 ({req.remote})')
        res = web.json_response({'ok': True})
        res.set_cookie(self.COOKIE, token, max_age=SESSION_HOURS * 3600, secure=True, httponly=True, samesite='Strict', path='/')
        return res

    async def leave(self, req):
        self.gate.sessions.pop(req.cookies.get(self.COOKIE), None)
        res = web.json_response({'ok': True})
        res.del_cookie(self.COOKIE, path='/', secure=True, httponly=True, samesite='Strict')
        return res

    async def socket(self, req):
        token = req.cookies.get(self.COOKIE)
        if not self.gate.valid(token):
            raise web.HTTPUnauthorized()
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=256 * 1024, compress=False)
        await ws.prepare(req)
        await self.talk.attach(ws)
        try:
            async for msg in ws:
                if not self.gate.valid(token) or self.talk.ws is not ws:
                    break
                if msg.type == WSMsgType.BINARY:
                    if len(msg.data) % 2 == 0:
                        await self.talk.audio(msg.data)
                elif msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except ValueError:
                        continue
                    if isinstance(data, dict):
                        await self.talk.message(data)
        finally:
            if self.talk.ws is ws:
                self.talk.ws = None
                self.talk.ear = None
        return ws
