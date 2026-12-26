"""귀와 목소리. 전부 이 PC에서 처리하고 녹음은 저장하지 않는다."""
import asyncio
import ctypes
import glob
import hashlib
import io
import os
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

import numpy as np
from . import find, lang
from . import settings as conf
from .lang import L
from .prepare import HOME
from .voice import RATE as NATURAL
from .voice import Unable, Voice

RATE = 16000
WAKE = re.compile(r'^.{0,3}?(?:(?:헤이|해이|헤잇|에이|헤|해|hey|hay|hei|a)(?:복스|폭스|박스|벅스|복쓰|복수|북스|목스|보크스|복즈|복시|팍스|vox|box|fox|vax|voks|vocs|bogs)'
                  r'(?:야|아)?|(?:복스|vox)(?:야|아|$))', re.I)
# 목소리마다 만들어 본 웃음소리를 웃음 감지기로 채점해서, 제일 웃음 같았던 것들 (문장, 난수 씨앗)
HAHA = ('<laugh>하하하하하!', '<laugh> 아하하하, 하하하하!', '아하하하하하하!', '<laugh> 하하하, 하하하하하!')
GIGGLES = {'F1': ((HAHA[3], 110), (HAHA[3], 107), (HAHA[1], 107),), 'F2': ((HAHA[0], 1044), (HAHA[1], 53), (HAHA[2], 2),), 'F3': ((HAHA[3], 104), (HAHA[1], 105), (HAHA[3], 53),),
           'F4': ((HAHA[1], 106), (HAHA[2], 110), (HAHA[2], 1044),), 'F5': ((HAHA[0], 53), (HAHA[3], 103), (HAHA[2], 1044),), 'M1': ((HAHA[0], 106), (HAHA[3], 106), (HAHA[2], 108),),
           'M2': ((HAHA[2], 101),), 'M3': ((HAHA[0], 53), (HAHA[0], 1044),), 'M4': ((HAHA[3], 109), (HAHA[1], 107), (HAHA[3], 2),), 'M5': ((HAHA[0], 110), (HAHA[0], 2), (HAHA[1], 1044),)}
HALLUCINATION = re.compile(r'시청해\s*주셔서|구독과?\s*좋아요|좋아요와?\s*구독|자막\s*(제공|by)|MBC\s*뉴스|KBS\s*뉴스|이\s*시각\s*세계|한글자막|다음\s*영상에서|영상편지')
WAKE_EN = re.compile(r"^\W*(?:(?:um|uh|oh|okay|ok|so|and)\W+)?(?:(?:hey|hay|hei|hi|he|yo|ay|a)\W*(?:there\W+)?(?:vox|vocks?|vocs?|voks?|vax|vaux|vos|vogs|vochs|volks|box|fox|folks|vaks|box)|vox)\b(?:'s)?", re.I)
HALLUCINATION_EN = re.compile(r"thanks? (you )?(so much |very much )?for watching|(like and |and )subscribe|subtitles? by|captions? by|amara\.org|transcri(bed|ption) by|see you in the next video|^\W*you\W*$", re.I)


STUTTER = re.compile(r'([^\s하허호히흐헤크푸ㅋㅎhaeo]\S{1,11}?)(?:[\s,.]*\1){5,}')           # 잡음을 듣고 같은 말을 되풀이하는 것
# "켜 줘"가 "켜져", "켜죠"로 들리는 일이 잦다. 앞에 다른 말이 있을 때만 고친다("꺼져!"는 그대로)
ASKED = re.compile(r'(?<=\S\s)(켜|꺼|틀어|열어|닫아|줄여|키워|높여|낮춰|올려|내려|만들어|찾아|알려|보내|적어|써|찍어|잠가|넘겨|바꿔|실행해|들어가|지워|옮겨|읽어|보여|멈춰)\s?(?:져|죠|저|쥐|조)(?=[.!~]*$)')


def meant(text):
    return ASKED.sub(r'\1 줘', text)


def split_wake(text, whole=False):
    """(불렀는지, 부른 말을 뺀 나머지). whole: 말이 끝난 뒤의 전체 문장이면 "헤이"만 들려도 부른 것으로 친다."""
    if lang.code == 'en' and not lang.HANGUL.search(text):
        m = WAKE_EN.match(text)
        if m and re.match(r'\W*a\b', m[0], re.I) and not re.search('vo', m[0], re.I):
            m = None                                        # "A box of …" 은 부른 게 아니다
        if not m and whole and re.fullmatch(r'\W*(hey|hey there)\W*', text, re.I):
            return True, ''
        return (True, text[m.end():].strip(' ,.!?~-')) if m else (False, text.strip())
    keep = [i for i, c in enumerate(text) if c.isalnum()]
    if whole and ''.join(text[i] for i in keep) in ('헤이', '해이'):
        return True, ''
    m = WAKE.match(''.join(text[i] for i in keep))
    if not m:
        return False, text.strip()
    rest = text[keep[m.end()]:] if m.end() < len(keep) else ''
    return True, rest.strip(' ,.!?~')


def give_back():
    """다 쓴 메모리를 PC에 돌려준다. 여러 스레드가 모델을 읽고 나면 리눅스에서는 빈 메모리 1GB 넘게가 프로그램에 남아 있다."""
    if sys.platform.startswith('linux'):
        try:
            ctypes.CDLL('libc.so.6').malloc_trim(0)
        except (OSError, AttributeError):           # glibc가 아닌 리눅스
            pass


def load_cuda():
    """pip으로 받은 CUDA 라이브러리를 먼저 올려 둔다. 드라이버는 건드리지 않는다."""
    base = next((p for p in [*sys.path, str(HOME / 'gpu')] if os.path.isdir(os.path.join(p, 'nvidia/cublas'))), None)
    if base and sys.platform == 'win32':
        folders = [os.path.join(base, 'nvidia', x, 'bin') for x in ('cublas', 'cudnn')]
        for f in folders:
            os.add_dll_directory(f)
        os.environ['PATH'] = os.pathsep.join([*folders, os.environ.get('PATH', '')])        # ctranslate2는 PATH에서 찾는다
    elif base:
        for lib in sorted(glob.glob(base + '/nvidia/cublas/lib/libcublas*.so.12') + glob.glob(base + '/nvidia/cudnn/lib/libcudnn*.so.9')):
            try:
                ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                pass


class Vad:
    """Silero VAD를 실시간으로. 32ms마다 말소리 확률을 낸다."""

    def __init__(self):
        from faster_whisper.vad import get_vad_model
        self.net = get_vad_model().session
        self.reset()

    def reset(self):
        self.h = np.zeros((1, 1, 128), np.float32)
        self.c = np.zeros((1, 1, 128), np.float32)
        self.tail = np.zeros(64, np.float32)

    def __call__(self, window):
        x = np.concatenate([self.tail, window])[None]
        self.tail = window[-64:]
        p, self.h, self.c = self.net.run(None, {'input': x, 'h': self.h, 'c': self.c})
        return float(np.ravel(p)[0])


EYES_ROOM = 4000              # MB. 화면 보는 모델이 그래픽카드에 다 올라가는 데 필요한 자리


class Ear:
    """들어오는 소리를 말 단위로 자른다. feed()는 ('start'|'more'|'end', 소리) 목록을 돌려준다."""
    WINDOW = 512

    def __init__(self, vad):
        self.vad = vad
        self.reset()

    def reset(self):
        self.vad.reset()
        self.rest = np.zeros(0, np.float32)
        self.before, self.voice = [], []
        self.talking, self.loud, self.quiet, self.since = False, 0, 0, 0

    def feed(self, pcm, pause=.62, longest=28):
        self.rest = np.concatenate([self.rest, np.frombuffer(pcm, '<i2').astype(np.float32) / 32768])
        out = []
        while len(self.rest) >= self.WINDOW:
            w, self.rest = self.rest[:self.WINDOW], self.rest[self.WINDOW:]
            p = self.vad(w)
            if not self.talking:
                self.before = (self.before + [w])[-19:]
                self.loud = self.loud + 1 if p > .5 else 0
                if self.loud >= 3:
                    self.talking, self.voice, self.before = True, self.before, []
                    self.quiet = self.since = 0
                    out.append(('start', None))
                continue
            self.voice.append(w)
            self.quiet = 0 if p > .35 else self.quiet + 1
            self.since += 1
            if self.quiet * .032 >= pause or len(self.voice) * .032 >= longest:
                out.append(('end', self.finish()))
            elif self.since * .032 >= .55:
                self.since = 0
                out.append(('more', np.concatenate(self.voice)))
        return out

    def finish(self):
        voice = np.concatenate(self.voice) if self.voice else np.zeros(0, np.float32)
        self.talking, self.voice, self.loud, self.quiet = False, [], 0, 0
        self.vad.reset()
        return voice


class Laugh:
    """웃음소리 감지. 구글 YAMNet(16MB)을 CPU에서 0.5초마다 2ms 남짓 돌린다."""
    URL = 'https://huggingface.co/zeropointnine/yamnet-onnx/resolve/main/yamnet.onnx'
    SHA = '1510041dce24a2e9e84ec546807ac408ae496da6d1ed41bc3ccba649623f8e19'
    SIZE, KINDS = 15600, slice(13, 19)                      # 0.975초, 웃음에 해당하는 여섯 종류

    def __init__(self, home):
        import onnxruntime
        path = home / 'yamnet.onnx'
        good = lambda: path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == self.SHA  # noqa: E731
        if not good():
            with urllib.request.urlopen(self.URL, timeout=60) as r:
                path.write_bytes(r.read())
            if not good():
                path.unlink()
                raise OSError(L('The laughter model file is damaged', '웃음 감지 모델이 손상됐어'))
        o = onnxruntime.SessionOptions()
        o.intra_op_num_threads = 1
        self.net = onnxruntime.InferenceSession(str(path), o, providers=['CPUExecutionProvider'])
        self.reset()

    def reset(self):
        self.sound, self.new, self.last = np.zeros(0, np.float32), 0, 0

    def score(self, sound):
        return float(self.net.run(['output_0'], {'waveform': sound.astype(np.float32)})[0].mean(0)[self.KINDS].max())

    def music(self, sound):
        """노래일 가능성(0~1). sound는 16kHz로 0.975초."""
        return float(self.net.run(['output_0'], {'waveform': sound.astype(np.float32)})[0].mean(0)[132])

    def feed(self, pcm):
        """확실한 한 번, 또는 그럴듯한 두 번이 이어지면 웃은 것으로 본다."""
        fresh = np.frombuffer(pcm, '<i2').astype(np.float32) / 32768
        self.sound = np.concatenate([self.sound, fresh])[-self.SIZE:]
        self.new += len(fresh)
        if self.new < RATE // 2 or len(self.sound) < self.SIZE:
            return False
        self.new = 0
        if np.sqrt(np.mean(self.sound ** 2)) < .004:
            self.last = 0
            return False
        now, before = self.score(self.sound), self.last
        self.last = now
        return now > .4 or now > .22 and before > .22


class Speech:
    def __init__(self, settings=None):
        self.set = settings or conf.defaults()
        self.styles = {}
        self.stt = self.tts = self.vad = self.laugh = None
        self.apps = []                                      # 이 PC에 있는 앱 이름. 부르는 말로 바꿔 귀에 미리 알려 준다
        self.count = threading.Lock()
        self.turn, self.looks, self.seen, self.roomy, self.again = threading.Lock(), 0, threading.Event(), False, 300
        self.clear = lambda: None                           # 화면 보는 모델을 그래픽카드에서 내리는 함수. brain이 정한다
        self.seen.set()
        self.natural, self.natural_state, self.got, self.asked, self.asleep, self.log = None, '', 0, -1e9, False, print      # 그래픽카드로 말하는 자연스러운 목소리 (voice.py)
        self.giggles = []
        self.device = ''
        self.stt_state = self.tts_state = 'loading'
        self.hear_pool = ThreadPoolExecutor(1, 'stt')
        self.say_pool = ThreadPoolExecutor(1, 'tts')

    def load(self, log, home=HOME):
        self.log, self.natural = log, Voice(home)

        def ears():
            try:
                from faster_whisper import WhisperModel
                self.vad = Vad()
                load_cuda()
                want = os.getenv('VOX_WHISPER')
                tries = [(want or 'large-v3-turbo', 'cuda', 'int8_float16'), (want or 'small', 'cpu', 'int8')]
                for model, device, kind in tries:
                    try:
                        stt = WhisperModel(model, device=device, compute_type=kind, cpu_threads=6)
                        list(stt.transcribe(np.zeros(RATE, np.float32), language=lang.code, beam_size=1)[0])
                        self.stt, self.device = stt, device
                        break
                    except (RuntimeError, ValueError, OSError) as e:
                        log(L(f'Couldn\'t set up speech recognition on {device}: {str(e)[:120]}', f'음성 인식을 {device}에서 준비하지 못했어: {str(e)[:120]}'))
                if not self.stt:
                    raise RuntimeError(L('no usable device', '사용할 수 있는 장치가 없음'))
                self.stt_state = 'ready'
                log(L('✓ Ears ready', '✓ 듣기 준비됨') + (L(' (graphics card)', ' (그래픽카드)') if self.device == 'cuda' else L(' (on the CPU, so a bit slow)', ' (CPU라서 조금 느려)')))
            except Exception as e:
                self.stt_state = 'error'
                log(L(f'✗ Couldn\'t set up speech recognition: {str(e)[:160]}', f'✗ 음성 인식을 준비하지 못했어: {str(e)[:160]}'))

        def mouth():
            try:
                from supertonic import TTS
                tts = TTS(auto_download=True)
                tts.synthesize(text=L('Hi.', '안녕.'), voice_style=self.style(tts), lang=lang.code, total_steps=5)
                self.tts, self.tts_state = tts, 'ready'
                log(L('✓ Voice ready', '✓ 목소리 준비됨'))
                self.practice()
            except Exception as e:
                self.tts_state = 'error'
                log(L(f'✗ Couldn\'t set up the voice: {str(e)[:160]}', f'✗ 목소리를 준비하지 못했어: {str(e)[:160]}'))
        def humor():
            try:
                self.laugh = Laugh(home)
            except Exception as e:
                log(L(f'· Laughter detection is off this time: {str(e)[:100]}', f'· 웃음 감지는 이번엔 쉴게: {str(e)[:100]}'))
        threading.Thread(target=humor, daemon=True).start()
        threading.Thread(target=ears, daemon=True).start()
        threading.Thread(target=mouth, daemon=True).start()

    def wake(self):
        """자연스러운 목소리를 뒤에서 켠다. 처음 한 번은 1.5GB를 받는다. 그동안, 그리고 이 PC에서 못 쓰면 가벼운 목소리로 말한다.
        생각하는 모델이 그래픽카드에 다 올라간 뒤에 부른다. 남은 자리만 쓰려고."""
        self.asleep = False
        if not self.natural or not self.set['natural'] or self.natural_state in ('fetching', 'loading', 'ready', 'lent', 'card', 'program', 'slow'):
            return
        self.natural_state, self.asked = 'loading', time.monotonic()

        def work():
            voice = self.natural
            try:
                if voice.missing():
                    voice.check()                           # 그래픽카드가 없는 PC에서 헛되이 받지 않게
                    self.natural_state = 'fetching'

                    def report(done, total):
                        self.got = done * 100 // max(1, total)
                    voice.fetch(report)
                    self.natural_state = 'loading'
                self.clear()
                voice.settle()
                self.roomy = voice.left >= EYES_ROOM
                voice.warm(self.set['voice'], lang.code == 'ko')
                with self.turn:
                    if self.asleep or self.looks and not self.roomy:      # 준비하는 사이에 다른 모델이 자리를 달라고 했다
                        voice.stop()
                        self.natural_state = '' if self.asleep else 'lent'
                        return
                    self.natural_state, self.again = 'ready', 300
                self.log(L('✓ Natural voice ready', '✓ 자연스러운 목소리 준비됨'))
            except Unable as e:
                self.natural_state, self.again = e.args[0], min(3600, self.again * 2)       # 자리가 늘 모자란 PC에서 자꾸 해 보지 않게
                self.log(L('· Speaking with the light voice for now', '· 지금은 가벼운 목소리로 말할게') + f' ({self.why()})')
            except (OSError, ValueError) as e:
                self.natural_state = 'net'
                self.log(L(f'· Couldn\'t get the natural voice yet: {str(e)[:120]}', f'· 자연스러운 목소리를 아직 못 받았어: {str(e)[:120]}'))
        threading.Thread(target=work, daemon=True).start()

    def rest(self):
        """큰 모델이 그래픽카드를 쓰게 자리를 비켜 준다. 다시 켜려면 wake()."""
        self.asleep = True
        with self.turn:
            if self.natural_state in ('ready', 'lent', 'memory', 'start'):
                self.natural_state = ''
                self.natural.stop()

    async def settled(self):
        """목소리가 자리를 잡을 때까지. 받는 중이면 기다리지 않는다."""
        while self.natural_state == 'loading':
            await asyncio.sleep(.1)

    # 그래픽카드가 8GB면 목소리와 화면 보는 모델이 함께 못 올라간다. 평소에는 목소리가 있고, 화면을 볼 때만 비켜 준다
    def holds(self):
        """화면 보는 모델을 미리 올려 두면 안 되는지."""
        return self.set['natural'] and not self.roomy and self.natural_state in ('loading', 'ready', 'lent')

    def lend(self):
        """화면을 보기 직전에. 말하던 문장은 끝까지 만들고 비켜 준다."""
        with self.count:
            self.looks += 1
            self.seen.clear()
        with self.turn:
            if self.natural_state == 'ready' and not self.roomy:
                self.natural_state = 'lent'
                self.natural.stop()

    def looked(self):
        with self.count:
            self.looks -= 1
            if not self.looks:
                self.seen.set()

    def back(self):
        """빌려준 자리를 돌려받는다. 보고 있으면 다 볼 때까지 기다린다."""
        end = time.monotonic() + 25
        while self.natural_state == 'lent' and time.monotonic() < end:
            self.seen.wait(5)
            with self.turn:
                if self.looks or self.natural_state != 'lent':
                    continue
                try:
                    self.clear()
                    self.natural.settle()
                    self.natural_state = 'ready'
                except (Unable, OSError, ValueError):
                    self.natural_state, self.asked = 'memory', time.monotonic()

    def return_soon(self):
        """대답을 생각하는 동안 미리 돌려받아 둔다. 그래야 첫마디가 안 늦는다."""
        if self.natural_state == 'lent':
            threading.Thread(target=self.back, daemon=True).start()

    def why(self):
        """지금 어떤 목소리로 말하는지, 상태 화면에 적을 말."""
        return {'ready': L('natural, on the graphics card', '자연스러운 목소리, 그래픽카드'), 'lent': L('natural, on the graphics card', '자연스러운 목소리, 그래픽카드'), 'loading': L('getting the natural voice ready', '자연스러운 목소리 준비 중'),
                'fetching': L(f'downloading the natural voice, {self.got}%', f'자연스러운 목소리 받는 중, {self.got}%'), 'net': L('light, the download will be tried again', '가벼운 목소리, 다시 받아 볼게'),
                'card': L('light, no graphics card I can use', '가벼운 목소리, 쓸 수 있는 그래픽카드가 없음'), 'memory': L('light, the graphics card is full', '가벼운 목소리, 그래픽카드에 자리가 없음'),
                'slow': L('light, the graphics card is too slow', '가벼운 목소리, 그래픽카드가 느림')}.get(self.natural_state, L('light', '가벼운 목소리'))

    def style(self, tts=None):
        name = self.set['voice']
        if name not in self.styles:
            self.styles[name] = (tts or self.tts).get_voice_style(voice_name=name)
        return self.styles[name]

    def giggle(self, voice, n):
        """고른 목소리의 웃음소리 하나를 미리 만들어 둔다. 그사이 목소리가 바뀌었으면 그만둔다."""
        if self.set['voice'] != voice:
            return False
        sound = self.speak(*GIGGLES[voice][n])
        self.giggles = [*(self.giggles if n else []), *([sound] if sound else [])]
        return n + 1 < len(GIGGLES[voice])

    def practice(self):
        voice, n = self.set['voice'], 0
        while self.giggle(voice, n):
            n += 1

    def recognize(self, audio, final=False):
        """final: 말이 끝난 뒤의 전체 문장. 앱 이름과 부탁하는 말투를 미리 알려 주고 더 꼼꼼히 듣는다."""
        if len(audio) < RATE * .25 or float(np.abs(audio).max()) < .006:
            return ''
        peak = float(np.abs(audio).max())
        if peak < .3:                                       # 멀리서 말한 작은 목소리를 키운다
            audio = audio * (.3 / peak)

        def listen(**how):
            parts = list(self.stt.transcribe(audio, language=lang.code, temperature=0, condition_on_previous_text=False, without_timestamps=True, **how)[0])
            text = ' '.join(s.text.strip() for s in parts if s.no_speech_prob < .75 and s.avg_logprob > -1.1 and s.compression_ratio < 2.6).strip()
            return ('' if (HALLUCINATION if lang.code == 'ko' else HALLUCINATION_EN).search(text) or STUTTER.search(text) else text), min((s.avg_logprob for s in parts), default=-9)
        plain = {'beam_size': 1, 'hotwords': L('Hey Vox', '헤이 복스')}
        if not final:
            return listen(**plain)[0][:600]
        text, sure = listen(beam_size=5, initial_prompt=self.hint())
        text = re.sub(r'^(앱|Apps?)\s*[,:]\s*', '', text)          # 미리 알려 준 목록의 머리말이 새어 나온 것
        if sure < -.5 or sure < -.3 and self.echo(text):    # 미리 알려 준 말을 잡음에서 지어낼 수 있다. 모르고 들어도 비슷할 때만 믿는다
            other = listen(**{**plain, 'beam_size': 5})[0]
            if SequenceMatcher(None, find.jamo(find.flat(text)), find.jamo(find.flat(other)), autojunk=False).ratio() < .6:
                text = other
                if find.bare(text) in ('vox', 'heyvox', '복스', '헤이복스'):     # 잡음만 듣고 부른 것으로 착각한 것
                    text = ''
        return meant(text)[:600] if lang.code == 'ko' else text[:600]

    def hint(self):
        """귀에 미리 알려 줄 말. 끄거나 지우는 말은 넣지 않는다. 잘못 들어도 해가 없게."""
        names = ', '.join(find.called(self.apps, lang.code == 'ko')[:24])
        return L('Hey Vox, open YouTube. Turn the volume down. What is the weather tomorrow?', '헤이 복스, 유튜브 켜 줘. 소리 줄여 줘. 내일 날씨 알려 줘.') + (L(f' Apps: {names}.', f' 앱: {names}.') if names else '')

    def echo(self, text):
        """들은 말이 미리 알려 준 말 그대로인지."""
        said = find.flat(text)
        return bool(said) and (said in find.flat(self.hint()) or any(said.startswith(find.flat(n)) and len(said) - len(find.flat(n)) < 4 for n in find.called(self.apps, lang.code == 'ko')))

    @staticmethod
    def readable(text):
        """기호와 단위를 소리 내어 읽을 말로."""
        text = re.sub(r'https?://\S+', L('link', '링크'), text)
        for a, b in ((r'(\d)\s*GB', L(r'\1 gigabytes', r'\1 기가바이트')), (r'(\d)\s*MB', L(r'\1 megabytes', r'\1 메가바이트')), (r'(\d)\s*%', L(r'\1 percent', r'\1 퍼센트')), (r'(\d)\s*(°C|℃)', L(r'\1 degrees', r'\1도')),
                     (r'\bPC\b', L('P C', '피시')), (r'\bVOX\b', L('Vox', '복스')), (r'\bAI\b', L('A I', '에이아이')), (r'[/_|→·]+', ' '), (r'[()\[\]{}"“”‘’\'<>]', '')):
            text = re.sub(a, b, text)
        return text.strip()

    @staticmethod
    def sentences(text):
        """첫 소리가 빨리 나오도록 문장 단위로 나눈다."""
        out = []
        for s in re.split(r'(?<=[.!?…])\s+|\n+', text):
            s = s.strip()
            if not re.search(r'\w', s):
                continue
            if out and (len(out[-1]) < 9 or re.search(r'(\d|\b(Mr|Mrs|Ms|Dr|St|vs|e\.g|i\.e))\.$', out[-1])):
                out[-1] += ' ' + s
            else:
                out.append(s)
        return out

    def speak(self, sentence, seed=None):
        """MP3 한 덩어리. 모바일 데이터에서도 가볍게."""
        import soundfile
        text = self.readable(sentence) if seed is None else sentence
        if not re.search(r'[가-힣A-Za-z0-9]', text):
            return b''
        voice, pace = self.set['voice'], self.set['speed'] / 100
        korean, wav, rate = lang.code == 'ko' or bool(lang.HANGUL.search(text)), None, NATURAL
        if seed is None and self.set['natural']:
            self.back()
            with self.turn:
                if self.natural_state == 'ready':
                    try:
                        wav = self.natural.speak(text[:400], voice, korean, pace)
                    except (Unable, OSError, ValueError):
                        self.natural_state, self.asked = 'memory', time.monotonic()
            if self.natural_state in ('memory', 'start', 'net') and time.monotonic() - self.asked > self.again:
                self.wake()                                 # 자리가 났을 수 있다
        if wav is None:
            rate = self.tts.sample_rate
            if seed is not None:
                np.random.seed(seed)
            how = {'lang': 'ko', 'total_steps': 8, 'speed': 1.0} if seed is not None else {'lang': 'ko' if korean else 'en', 'total_steps': 6, 'speed': 1.08 * pace}
            wav, length = self.tts.synthesize(text=text[:400], voice_style=self.style(), **how)
            wav = np.asarray(wav, np.float32).reshape(-1)[:int(float(np.ravel(length)[0]) * rate)]
        if not len(wav):
            return b''
        buf = io.BytesIO()
        soundfile.write(buf, np.clip(wav, -1, 1), rate, format='MP3', subtype='MPEG_LAYER_III')
        return buf.getvalue()
