"""Language. English by default; settings.json switches it to Korean while running."""
import importlib
import re
import time

code = 'en'
HANGUL = re.compile('[가-힣ㄱ-ㅎ]')
DAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')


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


def now_line():
    t = time.localtime()
    return L(f'\nIt is {DAYS[t.tm_wday]}, {MONTHS[t.tm_mon - 1]} {t.tm_mday}, {t.tm_year}, {t.tm_hour % 12 or 12}:{t.tm_min:02} {"AM" if t.tm_hour < 12 else "PM"}.',
             f'\n지금은 {t.tm_year}년 {t.tm_mon}월 {t.tm_mday}일 {"월화수목금토일"[t.tm_wday]}요일 {t.tm_hour}시 {t.tm_min}분이야.')
