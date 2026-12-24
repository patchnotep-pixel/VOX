"""Language. English by default; settings.json switches it to Korean while running."""
import importlib
import re
import sys
import time
from pathlib import Path

code = 'en'
HANGUL = re.compile('[가-힣ㄱ-ㅎ]')
DAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')


def _system():
    """(English, Korean) name of the system this PC runs."""
    if sys.platform == 'win32':
        return 'Windows', '윈도우'
    try:
        name = re.search(r'^NAME="?([^"\n]+)', Path('/etc/os-release').read_text(), re.M)[1].split()[0]
    except (OSError, TypeError):
        name = 'Linux'
    return name, {'Ubuntu': '우분투', 'Debian': '데비안'}.get(name, name)


SYSTEM = _system()


def use(new):
    global code
    code = 'ko' if new == 'ko' else 'en'


def L(en, ko):
    """The text for the current language. Both sit side by side so neither gets forgotten."""
    return ko if code == 'ko' else en


def words(text=None):
    """Prompts and replies for the current language (vox/en.py or vox/ko.py).
    With text, the word patterns for the language that text is written in."""
    name = code if text is None else 'ko' if HANGUL.search(text) else 'en' if re.search('[A-Za-z]', text) else code
    return importlib.import_module('.' + name, __package__)


def here(prompt):
    """Names the system this PC really runs in a prompt."""
    return prompt.replace('an Ubuntu PC', ('an ' if SYSTEM[0][0] in 'AEIOU' else 'a ') + SYSTEM[0] + ' PC').replace('Ubuntu PC', SYSTEM[0] + ' PC').replace('우분투 PC', SYSTEM[1] + ' PC')


def now_line():
    t = time.localtime()
    return L(f'\nIt is {DAYS[t.tm_wday]}, {MONTHS[t.tm_mon - 1]} {t.tm_mday}, {t.tm_year}, {t.tm_hour % 12 or 12}:{t.tm_min:02} {"AM" if t.tm_hour < 12 else "PM"}.',
             f'\n지금은 {t.tm_year}년 {t.tm_mon}월 {t.tm_mday}일 {"월화수목금토일"[t.tm_wday]}요일 {t.tm_hour}시 {t.tm_min}분이야.')


def clock(asked):
    """시각과 날짜는 AI에게 묻지 않고 시계를 보고 말한다. AI는 예전 대화에 나온 시각을 따라 말할 때가 있다."""
    t = time.localtime()
    if re.search(r'time|시', asked.replace('시각', '').lower()):
        return L(f'It\'s {t.tm_hour % 12 or 12}:{t.tm_min:02} {"AM" if t.tm_hour < 12 else "PM"}.',
                 f'지금 {"오전" if t.tm_hour < 12 else "오후"} {t.tm_hour % 12 or 12}시{f" {t.tm_min}분이" if t.tm_min else ""}야.')
    return L(f'It\'s {DAYS[t.tm_wday]}, {MONTHS[t.tm_mon - 1]} {t.tm_mday}.', f'오늘은 {t.tm_mon}월 {t.tm_mday}일 {"월화수목금토일"[t.tm_wday]}요일이야.')
