"""설정. 이 PC의 settings.json에만 저장한다. 사용자가 바꾼 것만 적어 두고, 나머지는 기본값을 쓴다."""
import json
import re
from pathlib import Path

from . import lang

ROOT = Path(__file__).resolve().parent.parent
VOICES = tuple(k + str(n) for k in 'FM' for n in range(1, 6))
SEARCHES = ('google', 'naver', 'duckduckgo', 'bing')
# 이름: (기본값, 고를 수 있는 값). (작은 수, 큰 수)는 범위, 정수 하나는 글자 수 제한, 정규식은 글의 모양
RULES = {
    'lang': ('en', {'en', 'ko'}),
    'voice': ('F2', set(VOICES)), 'natural': (True, bool), 'speed': (100, (70, 150)), 'volume': (100, (0, 150)), 'chimes': (True, bool),
    'wake': (True, bool), 'follow': (8, {0, 5, 8, 15, 30}), 'pause': ('normal', {'short', 'normal', 'long'}), 'laugh': (True, bool),
    'autotask': (True, bool), 'askall': (False, bool), 'search': (None, set(SEARCHES)),
    'length': ('normal', {'short', 'normal', 'long'}), 'mood': ('normal', {'calm', 'normal', 'wild'}), 'name': ('', 30), 'style': ('', 300),
    'remember': (True, bool),
    'news': (True, bool),
    'bell_alarm': (True, bool), 'bell_done': (True, bool), 'bell_ask': (True, bool), 'bell_mail': (True, bool),
    'eyes': ('blue', {'blue', 'mint', 'violet', 'pink', 'amber', 'white'}), 'hands': (True, bool), 'trip': (True, bool), 'groove': (True, bool), 'snap': (False, bool), 'motion': ('normal', {'calm', 'normal', 'lively'}),
    'hat': ('none', {'none', 'santa', 'beanie', 'crown', 'wizard', 'chef', 'cowboy', 'party', 'cap', 'grad', 'frog'}), 'stickers': ('', re.compile(r'(?:[a-z]{2,12},[lrabhs],-?\d{1,3},-?\d{1,3},\d{2,3},-?\d{1,3}(?:;(?!$)|$)){0,24}')),
    'text': ('normal', {'small', 'normal', 'large', 'huge'}), 'captions': (True, bool), 'screen': (True, bool), 'doze': (4, {0, 2, 4, 10, 30}),
    'stay': (24, {1, 24, 168}), 'rest': (10, {0, 5, 10, 30}),
    # 7.0.0 안전: 종류마다 on(위험한 것만 묻기), ask(매번 묻기), off(못 하게). 손 떼기. 파이썬 스킬(전부 할 수 있으니 기본은 끔)
    'p_look': ('on', {'on', 'ask', 'off'}), 'p_files': ('on', {'on', 'ask', 'off'}), 'p_change': ('on', {'on', 'ask', 'off'}), 'p_apps': ('on', {'on', 'ask', 'off'}),
    'p_hands': ('on', {'on', 'ask', 'off'}), 'p_terminal': ('on', {'on', 'ask', 'off'}), 'p_power': ('ask', {'ask', 'off'}),
    'handsoff': (False, bool), 'pyskills': (False, bool),
}


def defaults():
    return {k: v[0] or lang.L('google', 'naver') if k == 'search' else v[0] for k, v in RULES.items()}


class Settings:
    def __init__(self, home):
        self.file, self.own = home / 'settings.json', {}
        try:
            saved = json.loads(self.file.read_text())
        except (OSError, ValueError):
            saved = {}
        for k, v in (saved.items() if isinstance(saved, dict) else ()):
            if self.good(k, v):
                self.own[k] = v
        lang.use(self['lang'])

    @staticmethod
    def good(key, value):
        rule = RULES.get(key, (None, set()))[1]
        if rule is bool:
            return isinstance(value, bool)
        if isinstance(rule, tuple):
            return type(value) is int and rule[0] <= value <= rule[1]
        if isinstance(rule, re.Pattern):
            return isinstance(value, str) and rule.fullmatch(value) is not None
        if isinstance(rule, int):
            return isinstance(value, str) and len(value) <= rule
        return type(value) in (int, str) and value in rule

    def __getitem__(self, key):
        if key in self.own:
            return self.own[key]
        return lang.L('google', 'naver') if key == 'search' else RULES[key][0]

    def all(self):
        return {k: self[k] for k in RULES}

    def set(self, key, value):
        if isinstance(value, str):
            value = re.sub(r'\s+', ' ', value).strip()
        if not self.good(key, value):
            return False
        self.own[key] = value
        self._save()
        return True

    def reset(self):
        """언어만 남기고 처음 상태로."""
        self.own = {k: v for k, v in self.own.items() if k == 'lang'}
        self._save()

    def _save(self):
        new = self.file.with_suffix('.new')
        new.write_text(json.dumps(self.own, ensure_ascii=False, indent=1))
        new.replace(self.file)
        lang.use(self['lang'])


REPO = re.compile(r'https://github\.com/[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}')


def repo():
    """GitHub 주소. repo.txt에 적혀 있거나, git으로 받았으면 그 주소."""
    try:
        text = (ROOT / 'repo.txt').read_text().strip()
        if REPO.fullmatch(text):
            return text
    except OSError:
        pass
    try:
        found = re.search(r'\[remote "origin"\][^\[]*?url\s*=\s*(?:https://(?:[^@/\s]+@)?github\.com/|git@github\.com:)([\w-]+/[\w.-]+)', (ROOT / '.git/config').read_text())
        return 'https://github.com/' + found[1].removesuffix('.git') if found else ''
    except OSError:
        return ''


def set_repo(text):
    """앱에서 붙여 넣은 주소를 repo.txt에 적는다. 폴더를 GitHub에 올리면 모두의 앱에 함께 들어간다."""
    m = re.match(r'\s*(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9._-]{1,100})', text)
    if not m or not (name := m[2].removesuffix('.git').strip('.')):
        return False
    try:
        (ROOT / 'repo.txt').write_text(f'https://github.com/{m[1]}/{name}\n')
    except OSError:
        return False
    return True
