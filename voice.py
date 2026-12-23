import os, threading, tempfile
from pathlib import Path

class Voice:
    def __init__(self):
        self.stt=self.tts=None
        self.stt_state=self.tts_state='loading'
        self.asr_lock=threading.Lock()
        self.tts_lock=threading.Lock()
    def load(self):
        if os.getenv('VOX_LITE')=='1':
            self.stt_state=self.tts_state='off'
            return
        print('음성 인식과 한국어 목소리를 준비 중… 첫 실행은 모델을 내려받아.')
        try:
            from faster_whisper import WhisperModel
            self.stt=WhisperModel(os.getenv('VOX_WHISPER','base'),device='cpu',compute_type='int8',cpu_threads=4)
            self.stt_state='ready'
            print('✓ Whisper')
        except Exception as e:
            self.stt_state='error'
            print('Whisper 준비 실패',e)
        try:
            from supertonic import TTS
            engine=TTS(auto_download=True)
            self.style=engine.get_voice_style(voice_name=os.getenv('VOX_VOICE','F2'))
            self.tts=engine
            self.tts_state='ready'
            print('✓ Supertonic')
        except Exception as e:
            self.tts_state='error'
            print('Supertonic 준비 실패',e)
    def recognize(self,pcm):
        import numpy as np
        audio=np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768
        if np.max(np.abs(audio))<.012: return ''
        with self.asr_lock:
            segments,_=self.stt.transcribe(audio,language='ko',beam_size=1,condition_on_previous_text=False,
                 temperature=0,initial_prompt='헤이 복스, Hey Vox. 컴퓨터, 유튜브, 크롬, 파이어폭스.',no_speech_threshold=.55)
            return ' '.join(s.text.strip() for s in segments if s.no_speech_prob<.7).strip()[:800]
    def speak(self,text):
        with self.tts_lock,tempfile.TemporaryDirectory() as folder:
            wav,_=self.tts.synthesize(text=text[:220],voice_style=self.style,lang='ko',total_steps=6,speed=1.05)
            p=Path(folder)/'voice.wav'
            self.tts.save_audio(wav,str(p))
            return p.read_bytes()
