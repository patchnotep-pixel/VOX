"""배지(7.0.0). 복스와 지내며 한 일에 붙는 작은 기념. 모두 이 PC의 badges.json에만 적히고 어디로도 보내지 않는다."""
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from . import STAGE
from .lang import L

# 갈래 순서. 화면은 이 순서대로 묶어 보여 준다
CATS = {'gift': ('Special', '특별'), 'talk': ('Talking', '이야기'), 'pc': ('On the PC', 'PC 일'), 'skill': ('Skills', '스킬'), 'safe': ('Safety', '안전'), 'style': ('Style', '꾸미기'), 'secret': ('Secret', '비밀')}

# (id, 갈래, 무엇을 세는지, 목표, 이름, 받는 법, 숨겼을 때 보이는 힌트)
BADGES = (
    ('hello', 'talk', 'talk', 1, ('First Hello', '첫 인사'), ('Talk to Vox for the first time.', '복스와 처음 이야기하기.'), None),
    ('chatty', 'talk', 'talk', 100, ('Chatterbox', '수다쟁이'), ('Talk with Vox 100 times.', '복스와 100번 이야기하기.'), None),
    ('bestie', 'talk', 'talk', 1000, ('Best Friends', '단짝'), ('Talk with Vox 1,000 times.', '복스와 1,000번 이야기하기.'), None),
    ('voice', 'talk', 'voice', 1, ('Out Loud', '목소리로'), ('Ask Vox something by voice.', '목소리로 복스에게 부탁하기.'), None),
    ('days3', 'talk', 'days', 3, ('Three in a Row', '사흘 연속'), ('Use Vox 3 days in a row.', '3일 연속으로 복스 쓰기.'), None),
    ('days7', 'talk', 'days', 7, ('Week Buddy', '일주일 친구'), ('Use Vox 7 days in a row.', '7일 연속으로 복스 쓰기.'), None),
    ('days30', 'talk', 'days', 30, ('Month Buddy', '한 달 친구'), ('Use Vox 30 days in a row.', '30일 연속으로 복스 쓰기.'), None),
    ('errand', 'pc', 'pc', 1, ('First Errand', '첫 심부름'), ('Have Vox do something on your PC.', '복스에게 PC 일 시키기.'), None),
    ('hands', 'pc', 'pc', 100, ('Busy Hands', '바쁜 손'), ('Vox does 100 things on your PC.', '복스가 PC에서 100가지 일 하기.'), None),
    ('parcel', 'pc', 'parcel', 1, ('Special Delivery', '택배 왔어요'), ('Send a file from your phone to the PC.', '폰에서 PC로 파일 보내기.'), None),
    ('alarm', 'pc', 'alarm', 1, ('Right on Time', '칼같이'), ('Set an alarm or a routine.', '알람이나 루틴 만들기.'), None),
    ('app', 'pc', 'app', 1, ('App Maker', '앱 장인'), ('Build an app in Code Mode.', 'Code Mode로 앱 만들기.'), None),
    ('skill', 'skill', 'skill', 1, ('Skill Up', '첫 스킬'), ('Use a skill.', '스킬 한 번 쓰기.'), None),
    ('skills50', 'skill', 'skill', 50, ('Skill Master', '스킬 달인'), ('Use skills 50 times.', '스킬 50번 쓰기.'), None),
    ('gallery', 'skill', 'gallery', 1, ('Collector', '수집가'), ('Add a skill from the Official list.', '공식 목록에서 스킬 넣기.'), None),
    ('smith', 'skill', 'smith', 1, ('Skill Smith', '스킬 대장장이'), ('Make a skill just by talking.', '말로 스킬 만들기.'), None),
    ('swap', 'skill', 'swap', 1, ('File Swap', '주고받기'), ('Add or save a skill file.', '스킬 파일을 넣거나 저장하기.'), None),
    ('safe', 'safe', 'safe', 1, ('Safety First', '안전제일'), ('Turn on Hands off.', '손 떼기 켜 보기.'), None),
    ('vault', 'safe', 'vault', 1, ('Vault Keeper', '금고지기'), ('Lock a folder so Vox can\'t touch it.', '복스가 못 건드리게 폴더 잠그기.'), None),
    ('gate', 'safe', 'gate', 1, ('Gatekeeper', '문지기'), ('Set a device to chat only.', '기기 하나를 "대화만"으로 정하기.'), None),
    ('look', 'style', 'look', 1, ('Fresh Look', '새 단장'), ('Change Vox\'s hat or eyes.', '복스 모자나 눈 바꾸기.'), None),
    ('closet', 'style', 'hats', 5, ('Wardrobe', '옷장'), ('Put 5 different hats on Vox.', '복스에게 모자 5가지 씌워 보기.'), None),
    ('owl', 'secret', 'owl', 1, ('Night Owl', '올빼미'), ('Talk to Vox between midnight and 4 a.m.', '밤 12시에서 새벽 4시 사이에 복스와 이야기하기.'), ('Some friends only come out at night.', '어떤 친구는 밤에만 나와.')),
    ('bird', 'secret', 'bird', 1, ('Early Bird', '일찍 일어난 새'), ('Talk to Vox between 5 and 7 a.m.', '새벽 5시에서 7시 사이에 복스와 이야기하기.'), ('The early bird gets this one.', '일찍 일어나는 새가 받아.')),
    ('boop', 'secret', 'boop', 3, ('Boop!', '콕!'), ('Tickle Vox 3 times by tapping its head fast.', '복스 머리를 빠르게 톡톡 쳐서 3번 간지럽히기.'), ('Vox has a ticklish spot…', '복스한테는 간지러운 데가 있어…')),
    ('dance', 'secret', 'dance', 1, ('Dance Partner', '댄스 파트너'), ('Dance with Vox to music.', '노래에 맞춰 복스와 춤추기.'), ('Put on some music.', '노래를 틀어 봐.')),
    ('legend', 'secret', 'legend', 1, ('Vox Legend', '복스 전설'), ('Earn every other badge.', '다른 배지를 모두 모으기.'), ('Collect everything.', '전부 모아 봐.')),
)
# 선물. 해서 받는 것이 아니라 주는 것이라 받기 전에는 보이지 않고, 몇 개 모았는지에도 받았을 때만 센다
GIFTS = (
    ('tester', 'gift', 'gift', 1, ('Alpha Tester', '알파 테스터'), ('You tried VOX before 7.0 was finished. Thank you for testing! Its color follows Vox\'s eyes.', '7.0이 완성되기 전부터 VOX를 써 줬어. 테스트해 줘서 고마워! 색은 복스 눈 색을 따라가.'), None),
)
BY = {b[0]: b for b in BADGES + GIFTS}
TESTER_BEFORE = 1798470000          # 2026-12-29 00:00 KST. 이보다 먼저 생긴 VOX 자료가 있으면 7.0 전부터 쓴 사람이다
ALPHA = bool(STAGE)                     # 알파 빌드
OLD = ('settings.json', 'pin.json', 'devices.json', 'host.json', 'app.json', 'mail.json', 'memory.db', 'alarms.json', 'helm.json', 'rig.json', 'engine.url')


def old_user(home):
    """7.0이 나오기 전부터 쓰던 PC인지. 그 전에 생긴 파일이나 그 전에 나눈 대화가 하나라도 있으면 그렇다."""
    home = Path(home)
    for n in OLD:
        try:
            if (home / n).stat().st_mtime < TESTER_BEFORE:
                return True
        except OSError:
            pass
    db = home / 'memory.db'
    if not db.is_file():
        return False
    try:
        con = sqlite3.connect(str(db), timeout=2)
        try:
            row = con.execute('select min(at) from (select at from turn union all select at from fact)').fetchone()
        finally:
            con.close()
        return bool(row and row[0] and row[0] < TESTER_BEFORE)
    except sqlite3.Error:
        return False


def _name(pair):
    return L(*pair)


class Badges:
    """센 것과 받은 배지. 여러 실에서 불러도 되게 잠금 하나로 지킨다."""

    def __init__(self, home):
        self.file, self.lock = Path(home) / 'badges.json', threading.Lock()
        first = not self.file.exists() and not self.file.with_name('badges.old.json').exists()
        self.v = self._load()
        if first and (ALPHA or old_user(home)):          # 7.0으로 처음 올라온 날 한 번만 본다. 알파를 쓰는 사람은 모두 테스터다
            self.v['tester'] = True
            self.v['got']['tester'] = round(time.time())
            self._save()

    def _load(self):
        try:
            v = json.loads(self.file.read_text('utf-8'))
        except (OSError, ValueError):
            v = {}
        if not isinstance(v, dict):
            v = {}
        got = v.get('got') if isinstance(v.get('got'), dict) else {}
        n = v.get('n') if isinstance(v.get('n'), dict) else {}
        got = {k: int(t) for k, t in got.items() if k in BY and type(t) in (int, float)}
        if v.get('tester') is True:
            got.setdefault('tester', round(time.time()))
        return {'got': got, 'tester': v.get('tester') is True,
                'n': {k: int(x) for k, x in n.items() if isinstance(k, str) and type(x) in (int, float) and x >= 0},
                'seen': [k for k in v.get('seen') or [] if k in BY][:len(BY)],
                'hats': [h for h in v.get('hats') or [] if isinstance(h, str)][:40],
                'day': v.get('day') if isinstance(v.get('day'), str) else '',
                'quiet': v.get('quiet') is True}

    def _save(self):
        new = self.file.with_suffix('.new')
        try:
            new.write_text(json.dumps(self.v, ensure_ascii=False), 'utf-8')
            os.replace(new, self.file)
        except OSError:
            pass

    # ------------------------------------------------ 세기
    def hit(self, ev, n=1, value=None, now=None):
        """일 하나를 센다. 새로 받은 배지 id 목록을 돌려준다."""
        now = time.time() if now is None else now
        with self.lock:
            c = self.v['n']
            if ev == 'talk':
                local = time.localtime(now)
                today, yesterday = time.strftime('%Y-%m-%d', local), time.strftime('%Y-%m-%d', time.localtime(now - 86400))
                if self.v['day'] != today:
                    c['days'] = c.get('days', 0) + 1 if self.v['day'] == yesterday else 1
                    self.v['day'] = today
                if local.tm_hour < 4:
                    c['owl'] = c.get('owl', 0) + 1
                elif 5 <= local.tm_hour < 7:
                    c['bird'] = c.get('bird', 0) + 1
            if ev == 'hat':
                if isinstance(value, str) and value != 'none' and value not in self.v['hats']:
                    self.v['hats'].append(value)
                c['hats'] = len(self.v['hats'])
            elif ev != 'days':
                c[ev] = c.get(ev, 0) + n
            new = [b[0] for b in BADGES if b[0] not in self.v['got'] and b[0] != 'legend' and c.get(b[2], 0) >= b[3]]
            for k in new:
                self.v['got'][k] = round(now)
            if 'legend' not in self.v['got'] and all(b[0] in self.v['got'] for b in BADGES if b[0] != 'legend'):
                self.v['got']['legend'] = round(now)
                new.append('legend')
            self._save()
        return new

    # ------------------------------------------------ 보여 주기
    def card(self, k):
        b = BY[k]
        return {'id': k, 'cat': b[1], 'name': _name(b[4]), 'about': _name(b[5]), 'got': self.v['got'].get(k, 0), 'gift': b in GIFTS}

    def unseen_gifts(self):
        with self.lock:
            return [g[0] for g in GIFTS if g[0] in self.v['got'] and g[0] not in self.v['seen']]

    def view(self):
        with self.lock:
            got, c, seen = dict(self.v['got']), dict(self.v['n']), set(self.v['seen'])
        out = []
        for k, cat, ev, goal, name, about, hint in BADGES:
            have, hidden = got.get(k, 0), hint is not None and k not in got
            out.append({'id': k, 'cat': cat, 'name': '???' if hidden else _name(name), 'about': _name(hint) if hidden else _name(about), 'got': have, 'secret': hint is not None, 'goal': goal,
                        'n': goal if have else min(goal, c.get(ev, 0)) if goal > 1 and not hidden else 0, 'new': bool(have) and k not in seen})
        gifts = [{'id': k, 'cat': cat, 'name': _name(name), 'about': _name(about), 'got': got[k], 'secret': False, 'goal': 1, 'n': 1, 'new': k not in seen, 'gift': True}
                 for k, cat, ev, goal, name, about, hint in GIFTS if k in got]
        return gifts + out

    def count(self):
        with self.lock:
            return {'got': len(self.v['got']), 'all': len(BADGES) + len([g for g in GIFTS if g[0] in self.v['got']]), 'new': len([k for k in self.v['got'] if k not in self.v['seen']]), 'quiet': self.v['quiet']}

    def cats(self):
        return {k: _name(v) for k, v in CATS.items()}

    def seen(self):
        with self.lock:
            self.v['seen'] = list(self.v['got'])
            self._save()

    def hush(self, on):
        with self.lock:
            self.v['quiet'] = bool(on)
            self._save()

    def reset(self):
        """센 것까지 모두 처음으로. 옛 파일은 badges.old.json으로 남겨 둔다."""
        with self.lock:
            try:
                if self.file.exists():
                    os.replace(self.file, self.file.with_name('badges.old.json'))
            except OSError:
                pass
            quiet, tester = self.v['quiet'], self.v.get('tester') is True
            self.v = {'got': {}, 'n': {}, 'seen': [], 'hats': [], 'day': '', 'quiet': quiet, 'tester': tester}
            if tester:                       # 선물은 처음으로 돌려도 남는다
                self.v['got']['tester'] = round(time.time())
            self._save()
