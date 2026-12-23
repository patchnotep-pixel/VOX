"""귀와 목소리. 전부 이 PC에서 처리하고 녹음은 저장하지 않는다."""
import ctypes
import glob
import hashlib
import io
import os
import re
import sys
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

RATE = 16000
WAKE = re.compile(r'^.{0,3}?(?:(?:헤이|해이|헤잇|에이|헤|해|hey|hay|hei|a)(?:복스|폭스|박스|벅스|복쓰|복수|북스|목스|보크스|복즈|복시|팍스|vox|box|fox|vax|voks|vocs|bogs)'
                  r'(?:야|아)?|(?:복스|vox)(?:야|아|$))', re.I)
# 웃음 감지기로 채점해서 140여 개 중 제일 웃음 같았던 것들 (문장, 난수 씨앗)
GIGGLES = (('<laugh>하하하하하!', 1044), ('<laugh> 아하하하, 하하하하!', 53), ('아하하하하하하!', 2))
HALLUCINATION = re.compile(r'시청해\s*주셔서|구독과?\s*좋아요|좋아요와?\s*구독|자막\s*(제공|by)|MBC\s*뉴스|KBS\s*뉴스|한글자막|다음\s*영상에서|영상편지')


def split_wake(text, whole=False):
    """(불렀는지, 부른 말을 뺀 나머지). whole: 말이 끝난 뒤의 전체 문장이면 "헤이"만 들려도 부른 것으로 친다."""
    keep = [i for i, c in enumerate(text) if c.isalnum()]
    if whole and ''.join(text[i] for i in keep) in ('헤이', '해이'):
        return True, ''
    m = WAKE.match(''.join(text[i] for i in keep))
    if not m:
        return False, text.strip()
    rest = text[keep[m.end()]:] if m.end() < len(keep) else ''
    return True, rest.strip(' ,.!?~')


def load_cuda():
    """pip으로 받은 CUDA 라이브러리를 먼저 올려 둔다. 드라이버는 건드리지 않는다."""
    base = next((p for p in sys.path if os.path.isdir(os.path.join(p, 'nvidia/cublas'))), None)
    if base:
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
                self.before = (self.before + [w])[-12:]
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
                raise OSError('웃음 감지 모델이 손상됐어')
        o = onnxruntime.SessionOptions()
        o.intra_op_num_threads = 1
        self.net = onnxruntime.InferenceSession(str(path), o, providers=['CPUExecutionProvider'])
        self.reset()

    def reset(self):
        self.sound, self.new, self.last = np.zeros(0, np.float32), 0, 0

    def score(self, sound):
        return float(self.net.run(['output_0'], {'waveform': sound.astype(np.float32)})[0].mean(0)[self.KINDS].max())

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
    def __init__(self):
        self.stt = self.tts = self.vad = self.laugh = None
        self.giggles = []
        self.device = ''
        self.stt_state = self.tts_state = 'loading'
        self.hear_pool = ThreadPoolExecutor(1, 'stt')
        self.say_pool = ThreadPoolExecutor(1, 'tts')

    def load(self, log, home=Path.home() / '.local/share/vox'):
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
                        list(stt.transcribe(np.zeros(RATE, np.float32), language='ko', beam_size=1)[0])
                        self.stt, self.device = stt, device
                        break
                    except (RuntimeError, ValueError, OSError) as e:
                        log(f'음성 인식을 {device}에서 준비하지 못했어: {str(e)[:120]}')
                if not self.stt:
                    raise RuntimeError('사용할 수 있는 장치가 없음')
                self.stt_state = 'ready'
                log('✓ 듣기 준비됨' + (' (그래픽카드)' if self.device == 'cuda' else ' (CPU라서 조금 느려)'))
            except Exception as e:
                self.stt_state = 'error'
                log(f'✗ 음성 인식을 준비하지 못했어: {str(e)[:160]}')

        def mouth():
            try:
                from supertonic import TTS
                tts = TTS(auto_download=True)
                self.style = tts.get_voice_style(voice_name=os.getenv('VOX_VOICE', 'F2'))
                tts.synthesize(text='안녕.', voice_style=self.style, lang='ko', total_steps=5)
                self.tts, self.tts_state = tts, 'ready'
                log('✓ 목소리 준비됨')
                self.giggles = [x for x in (self.speak(t, seed) for t, seed in GIGGLES) if x]
            except Exception as e:
                self.tts_state = 'error'
                log(f'✗ 목소리를 준비하지 못했어: {str(e)[:160]}')
        def humor():
            try:
                self.laugh = Laugh(home)
            except Exception as e:
                log(f'· 웃음 감지는 이번엔 쉴게: {str(e)[:100]}')
        threading.Thread(target=humor, daemon=True).start()
        threading.Thread(target=ears, daemon=True).start()
        threading.Thread(target=mouth, daemon=True).start()

    def recognize(self, audio):
        if len(audio) < RATE * .25 or float(np.abs(audio).max()) < .006:
            return ''
        peak = float(np.abs(audio).max())
        if peak < .3:                                       # 멀리서 말한 작은 목소리를 키운다
            audio = audio * (.3 / peak)
        parts, _ = self.stt.transcribe(audio, language='ko', beam_size=1, temperature=0, condition_on_previous_text=False,
                                       hotwords='헤이 복스', without_timestamps=True)
        text = ' '.join(s.text.strip() for s in parts if s.no_speech_prob < .75 and s.avg_logprob > -1.1 and s.compression_ratio < 2.6)
        return '' if HALLUCINATION.search(text) else text.strip()[:600]

    @staticmethod
    def readable(text):
        """기호와 단위를 소리 내어 읽을 말로."""
        text = re.sub(r'https?://\S+', '링크', text)
        for a, b in ((r'(\d)\s*GB', r'\1 기가바이트'), (r'(\d)\s*MB', r'\1 메가바이트'), (r'(\d)\s*%', r'\1 퍼센트'), (r'(\d)\s*(°C|℃)', r'\1도'),
                     (r'\bPC\b', '피시'), (r'\bVOX\b', '복스'), (r'\bAI\b', '에이아이'), (r'[/_|→·]+', ' '), (r'[()\[\]{}"“”‘’\'<>]', '')):
            text = re.sub(a, b, text)
        return text.strip()

    @staticmethod
    def sentences(text):
        """첫 소리가 빨리 나오도록 문장 단위로 나눈다."""
        out = []
        for s in re.findall(r'[^.!?…]+[.!?…]*', text):
            s = s.strip()
            if not re.search(r'\w', s):
                continue
            if out and (len(out[-1]) < 9 or re.search(r'\d\.$', out[-1])):
                out[-1] += ('' if re.search(r'\d\.$', out[-1]) else ' ') + s
            else:
                out.append(s)
        return out

    def speak(self, sentence, seed=None):
        """MP3 한 덩어리. 모바일 데이터에서도 가볍게."""
        import soundfile
        text = self.readable(sentence) if seed is None else sentence
        if not re.search(r'[가-힣A-Za-z0-9]', text):
            return b''
        if seed is not None:
            np.random.seed(seed)
        wav, length = self.tts.synthesize(text=text[:400], voice_style=self.style, lang='ko', total_steps=6 if seed is None else 8, speed=1.08 if seed is None else 1.0)
        wav = np.asarray(wav, np.float32).reshape(-1)[:int(float(np.ravel(length)[0]) * self.tts.sample_rate)]
        buf = io.BytesIO()
        soundfile.write(buf, np.clip(wav, -1, 1), self.tts.sample_rate, format='MP3', subtype='MPEG_LAYER_III')
        return buf.getvalue()
