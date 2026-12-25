"""설정에서 바로 들려줄 목소리 견본을 만든다. 목소리를 바꾸면 다시 돌린다: <VOX 파이썬> packaging/voices.py <받아 둔 목소리 파일이 있는 VOX 폴더>"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from vox import lang, settings  # noqa: E402
from vox.speech import Speech  # noqa: E402
from vox.voice import Voice  # noqa: E402

s = Speech(settings.defaults())
s.natural, s.natural_state = Voice(Path(sys.argv[1])), 'ready'
for code, line in (('ko', '안녕, 나 복스야! 이런 목소리로 말할게.'), ('en', 'Hi, I\'m Vox! This is how I sound.')):
    lang.use(code)
    for v in settings.VOICES:
        s.set['voice'] = v
        (ROOT / 'web' / f'voice-{code}-{v}.mp3').write_bytes(s.speak(line))
s.natural.stop()
