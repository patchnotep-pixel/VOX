"""스킬. 7.0.0.

스킬 하나는 .voxskill 파일 하나(JSON)다. 정해진 말을 하면 그 스킬이 돈다.
- steps: 복스가 원래 쓰는 도구를 정해진 순서대로 쓴다. 가장 안전하고, 말로 만든 스킬도 이것이다.
- js: PC의 VOX 창 안, 떼어 놓은 칸(sandbox iframe 안의 worker)에서 돈다. 인터넷도, VOX도, 파일도 직접은 못 만지고 vox.do()로 부탁만 한다.
- python: 이 PC의 스킬 폴더에 사람이 직접 넣은 것만, 설정에서 켜 두었을 때만 돈다. 무엇이든 할 수 있으니 "전부 할 수 있음"으로 보여 준다.
어느 쪽이든 PC에 하는 일은 shield.py를 지나간다. 설치할 때 허락한 종류만 쓸 수 있고, 위험한 일은 그때그때 묻고, 기록에 남는다.

공식 스킬은 앱과 함께 오는 skills/ 폴더에 있다. 앱을 업데이트하면(서명 확인) 같이 새것이 된다.
"""
import asyncio
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

from . import lang
from .lang import L
from .shield import KIND, KINDS

ROOT = Path(__file__).resolve().parent.parent
OFFICIAL = ROOT / 'skills'
ID = re.compile(r'[a-z0-9][a-z0-9-]{1,39}')
SLOT = re.compile(r'\{([a-z][a-z0-9_]{0,15})\}')
VERSION = re.compile(r'\d{1,4}(?:\.\d{1,4}){0,3}')
LEAD = re.compile(r'^(?:(?:hey\s+)?vox[,!\s]+|복스야?[,!\s]+|please\s+|can you\s+|could you\s+)', re.I)
TAIL = re.compile(r'(?:\s*좀)?\s*(?:해\s*)?(?:줘요?|줄래|주라|주세요|봐)$|\s+(?:please|for me|now)$', re.I)
CODE_MAX, STEPS_MAX = 64000, 12


def norm(s):
    s = re.sub(r'\s+', ' ', str(s).strip().lower())
    while True:
        new = TAIL.sub('', LEAD.sub('', re.sub(r'[\s.!?~,。]+$', '', s))).strip()
        if new == s:
            return s
        s = new


def both(v, n, need=True):
    """{'en','ko'} 둘 다 채운다. 하나만 있으면 그걸로."""
    if isinstance(v, str):
        v = {'en': v, 'ko': v}
    if not isinstance(v, dict):
        if need:
            raise ValueError('name')
        return {'en': '', 'ko': ''}
    en, ko = (str(v.get(k) or '').strip()[:n] for k in ('en', 'ko'))
    if need and not (en or ko):
        raise ValueError('name')
    return {'en': en or ko, 'ko': ko or en}


class Bad(ValueError):
    pass


def check(data, python=False, tools=None):
    """받은 스킬이 규칙에 맞으면 깨끗하게 다듬은 것을, 아니면 Bad(이유)."""
    from .brain import TOOLS
    tools = tools or TOOLS
    if isinstance(data, (str, bytes)):
        try:
            data = json.loads(data)
        except ValueError:
            raise Bad(L('This isn\'t a VOX skill file.', 'VOX 스킬 파일이 아니야.'))
    if not isinstance(data, dict) or data.get('vox_skill') != 1:
        raise Bad(L('This isn\'t a VOX skill file.', 'VOX 스킬 파일이 아니야.'))
    sid = str(data.get('id', ''))
    if not ID.fullmatch(sid):
        raise Bad(L('The skill has no proper id (2-40 small letters, numbers and dashes).', '스킬 id가 이상해 (영어 소문자, 숫자, - 로 2~40자).'))
    try:
        name = both(data.get('name'), 40)
    except ValueError:
        raise Bad(L('The skill has no name.', '스킬에 이름이 없어.'))
    out = {'vox_skill': 1, 'id': sid, 'name': name, 'about': both(data.get('about'), 240, False), 'version': str(data.get('version') or '1.0'),
           'author': str(data.get('author') or '').strip()[:40], 'kind': data.get('kind'), 'limit': data.get('limit', 60)}
    if not VERSION.fullmatch(out['version']):
        raise Bad(L('The version should look like 1.0.0.', '버전은 1.0.0 같은 모양이어야 해.'))
    if out['kind'] not in ('steps', 'js', 'python'):
        raise Bad(L('The skill must be "steps", "js" or "python".', '스킬 종류는 steps, js, python 중 하나여야 해.'))
    if out['kind'] == 'python' and not python:
        raise Bad(L('Python skills can do anything on the PC, so they can\'t be added from here. Put the file in the skills folder on the PC and turn on Python skills in Settings.',
                    '파이썬 스킬은 PC에서 뭐든 할 수 있어서 여기서는 못 넣어. PC의 스킬 폴더에 파일을 직접 넣고, 설정에서 파이썬 스킬을 켜 줘.'))
    if type(out['limit']) is not int or not 5 <= out['limit'] <= 300:
        out['limit'] = 60
    inputs = data.get('inputs') or {}
    if not isinstance(inputs, dict) or len(inputs) > 4 or not all(re.fullmatch(r'[a-z][a-z0-9_]{0,15}', str(k)) for k in inputs):
        raise Bad(L('A skill can have at most 4 inputs, named with small letters.', '입력은 4개까지, 영어 소문자 이름으로.'))
    out['inputs'] = {k: both(v, 40, False) for k, v in inputs.items()}
    say = data.get('say')
    if isinstance(say, list):
        say = {'en': say, 'ko': say}
    if not isinstance(say, dict):
        raise Bad(L('The skill needs words that start it ("say").', '스킬을 부를 말(say)이 필요해.'))
    out['say'] = {}
    for k in ('en', 'ko'):
        got = say.get(k) or []
        if not isinstance(got, list):
            raise Bad(L('"say" must be a list of phrases.', 'say는 말 목록이어야 해.'))
        good = []
        for p in got[:12]:
            p = re.sub(r'\s+', ' ', str(p)).strip()
            if not 2 <= len(p) <= 60 or len(norm(p)) < 2:
                raise Bad(L(f'The phrase "{p[:40]}" is too short or too long.', f'"{p[:40]}"는 너무 짧거나 길어.'))
            if any(s not in out['inputs'] for s in SLOT.findall(p)):
                raise Bad(L(f'"{p[:40]}" uses an input the skill doesn\'t have.', f'"{p[:40]}"에 없는 입력이 들어 있어.'))
            if re.fullmatch(r'(?:\{[a-z0-9_]+\}\s*)+', p):
                raise Bad(L('A phrase needs real words, not only inputs.', '말에는 입력 말고 진짜 말이 있어야 해.'))
            good.append(p)
        out['say'][k] = good
    if not out['say']['en'] and not out['say']['ko']:
        raise Bad(L('The skill needs words that start it ("say").', '스킬을 부를 말(say)이 필요해.'))
    needs = data.get('needs') or []
    if not isinstance(needs, list) or any(n not in KINDS for n in needs):
        raise Bad(L('The skill asks for a permission VOX doesn\'t know.', 'VOX가 모르는 권한을 달라고 해.'))
    if out['kind'] == 'steps':
        steps = data.get('steps')
        if not isinstance(steps, list) or not 1 <= len(steps) <= STEPS_MAX:
            raise Bad(L(f'A steps skill needs 1 to {STEPS_MAX} steps.', f'steps 스킬은 1~{STEPS_MAX}단계여야 해.'))
        clean = []
        for s in steps:
            if not isinstance(s, dict) or s.get('do') not in tools or s.get('do') == 'talk':
                raise Bad(L('One of the steps isn\'t something VOX can do.', 'VOX가 할 수 없는 단계가 있어.'))
            spec, one = tools[s['do']], {'do': s['do']}
            for key, rule in spec.items():
                if key not in s:
                    if rule.get('type') == 'boolean':
                        continue
                    raise Bad(L(f'The step "{s["do"]}" is missing "{key}".', f'"{s["do"]}" 단계에 "{key}"가 없어.'))
                v = s[key]
                if rule.get('type') == 'string' and isinstance(v, str) and len(v) <= 500 and ('enum' not in rule or v in rule['enum']):
                    if any(x not in out['inputs'] for x in SLOT.findall(v)):
                        raise Bad(L('A step uses an input the skill doesn\'t have.', '단계에 없는 입력이 들어 있어.'))
                elif rule.get('type') == 'integer' and type(v) is int and -100000 <= v <= 100000 or rule.get('type') == 'boolean' and isinstance(v, bool):
                    pass
                else:
                    raise Bad(L(f'The step "{s["do"]}" has a wrong "{key}".', f'"{s["do"]}" 단계의 "{key}" 값이 이상해.'))
                one[key] = v
            if set(s) - set(spec) - {'do'}:
                raise Bad(L(f'The step "{s["do"]}" has something extra in it.', f'"{s["do"]}" 단계에 모르는 값이 있어.'))
            clean.append(one)
        out['steps'] = clean
        out['needs'] = sorted({KIND[s['do']] for s in clean if s['do'] in KIND}, key=KINDS.index)      # 쓰는 도구에서 바로 안다
    else:
        code = data.get('code')
        if not isinstance(code, str) or not code.strip() or len(code) > CODE_MAX:
            raise Bad(L('The skill has no code, or too much of it.', '스킬 코드가 없거나 너무 길어.'))
        out['code'] = code
        out['needs'] = sorted(set(needs), key=KINDS.index)
    return out


# 설치 전 보안 검사(7.0.0). 칸 안에서는 어차피 막히지만, 그런 걸 하려는 스킬이면 넣기 전에 알려 준다
RISKY = (
    (r'\b(fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts)\b', 'high', ('tries to reach the internet', '인터넷에 연결하려고 해')),
    (r'\beval\s*\(|\bFunction\s*\(|set(Timeout|Interval)\s*\(\s*[\'"`]', 'high', ('runs code it builds from text, which hides what it does', '글자로 코드를 만들어 돌려서 무엇을 하는지 숨겨')),
    (r'\batob\b|\bString\.fromCharCode\b|[A-Za-z0-9+/=]{300,}|(\\x[0-9a-fA-F]{2}){8,}|(\\u[0-9a-fA-F]{4}){8,}', 'high', ('has scrambled or hidden text in it', '알아보기 힘들게 섞은 글이 들어 있어')),
    (r'\b(indexedDB|localStorage|sessionStorage|document\.cookie|caches)\b', 'note', ('tries to store things in the VOX window', 'VOX 창에 뭔가 저장하려고 해')),
    (r'while\s*\(\s*(true|1)\s*\)|for\s*\(\s*;\s*;\s*\)', 'note', ('has a loop that may only stop at the time limit', '시간 제한이 돼야 멈출 수도 있는 반복이 있어')),
)
LINK = re.compile(r'https?://[^\s"\']+\.(exe|msi|bat|cmd|ps1|sh|scr|jar|vbs|dmg|deb|appimage)\b|\b(curl|wget|powershell|Invoke-WebRequest|iex|rm\s+-rf|del\s+/[sq]|format\s+[a-z]:)', re.I)


def scan(s):
    """스킬에서 걱정되는 것들. [(high|note, 말)]. 비어 있으면 문제없다."""
    out, text = [], s.get('code') or json.dumps(s.get('steps') or [], ensure_ascii=False)
    if s.get('kind') == 'js':
        for rule, level, words in RISKY:
            if re.search(rule, text):
                out.append((level, L(*words)))
    if LINK.search(text):
        out.append(('high', L('mentions a program download or a command that can delete or run things', '프로그램 내려받기나 지우고 실행하는 명령이 들어 있어')))
    for k, words in (('terminal', ('can type in the terminal (Vox asks first)', '터미널에 입력할 수 있어 (복스가 먼저 물어봐)')), ('power', ('can switch off or restart the PC (Vox asks first)', 'PC를 끄거나 다시 켤 수 있어 (복스가 먼저 물어봐)')),
                     ('change', ('can move, rename or delete files (Vox asks first)', '파일을 옮기거나 이름을 바꾸거나 지울 수 있어 (복스가 먼저 물어봐)'))):
        if k in (s.get('needs') or []):
            out.append(('note', L(*words)))
    if s.get('kind') == 'python':
        out.append(('high', L('is a Python skill, so it can do anything on the PC', '파이썬 스킬이라 PC에서 무엇이든 할 수 있어')))
    return [{'level': a, 'text': b} for a, b in out]


def pattern(phrase):
    """말 하나를 정규식으로. 띄어쓰기는 있어도 없어도 된다. {이름}은 그 자리의 말을 받는다."""
    parts, at = [], 0
    p = norm(phrase)
    for m in SLOT.finditer(p):
        parts.append(r'\s*'.join(map(re.escape, p[at:m.start()].split(' '))) if p[at:m.start()].strip() else (r'\s*' if p[at:m.start()] else ''))
        parts.append(f'(?P<{m.group(1)}>.+?)')
        at = m.end()
    rest = p[at:]
    parts.append(r'\s*'.join(map(re.escape, rest.split(' '))) if rest.strip() else '')
    return re.compile(''.join(parts), re.I)


def fill(value, inputs):
    if isinstance(value, str):
        return SLOT.sub(lambda m: inputs.get(m.group(1), ''), value)
    return value


class SkillBook:
    def __init__(self, home, settings):
        self.dir, self.set = Path(home) / 'skills', settings
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.dir / 'state.json'
        try:
            saved = json.loads(self.state_file.read_text('utf-8'))
            self.state = {k: v for k, v in saved.items() if ID.fullmatch(k) and isinstance(v, dict)} if isinstance(saved, dict) else {}
        except (OSError, ValueError):
            self.state = {}
        self.load()

    def load(self):
        self.official, self.mine, self.broken = {}, {}, []
        for f in sorted(OFFICIAL.glob('*.voxskill')) if OFFICIAL.is_dir() else ():
            try:
                s = check(f.read_text('utf-8'))
                self.official[s['id']] = s | {'official': True}
            except (OSError, Bad):
                pass
        for f in sorted(self.dir.glob('*.voxskill')):
            try:
                s = check(f.read_text('utf-8'), python=True)
            except (OSError, Bad) as e:
                self.broken.append((f.name, str(e)))
                continue
            if s['id'] in self.official or f.stem != s['id']:
                self.broken.append((f.name, L('The file name must be the skill id.', '파일 이름이 스킬 id와 같아야 해.')))
                continue
            self.mine[s['id']] = s | {'official': False, 'file': str(f)}
            if s['kind'] == 'python' and s['id'] not in self.state:      # 사람이 PC 폴더에 넣은 파이썬 스킬: 처음에는 꺼 둔다
                self.state[s['id']] = {'on': False, 'granted': [], 'added': round(time.time())}
        self.patterns = {}
        seen_file = self.dir / 'seen.json'
        try:
            seen = set(json.loads(seen_file.read_text('utf-8')))
        except (OSError, ValueError, TypeError):
            seen = set()
        fresh = [sid for sid, s in self.official.items() if not s['needs'] and sid not in seen and sid not in self.state]
        for sid in fresh:                         # PC를 건드리지 않는 공식 스킬은 처음부터 켜 둔다. 지우면 다시 생기지 않는다
            self.state[sid] = {'on': True, 'granted': [], 'added': round(time.time())}
        if fresh:
            self._keep()
            seen_file.write_text(json.dumps(sorted(seen | set(fresh))), 'utf-8')

    def _keep(self):
        new = self.state_file.with_suffix('.new')
        new.write_text(json.dumps(self.state, ensure_ascii=False), 'utf-8')
        os.replace(new, self.state_file)

    def get(self, sid):
        return self.mine.get(sid) or self.official.get(sid)

    def installed(self):
        return [s for sid, s in {**self.official, **self.mine}.items() if sid in self.state]

    def runnable(self, s):
        st = self.state.get(s['id'])
        return bool(st and st.get('on')) and (s['kind'] != 'python' or self.set['pyskills'])

    def granted(self, s):
        st = self.state.get(s['id']) or {}
        if s['kind'] == 'python':
            return set(KINDS)
        return {k for k in st.get('granted', []) if k in s['needs']}

    # ------------------------------------------------ 바꾸기
    def add(self, sid, granted):
        """공식 스킬을 켠다, 또는 이미 있는 내 스킬의 권한을 정한다."""
        s = self.get(sid)
        if not s:
            raise Bad(L('I can\'t find that skill.', '그 스킬을 못 찾았어.'))
        self.state[sid] = {'on': True, 'granted': [k for k in granted if k in s['needs']] if s['kind'] != 'python' else [], 'added': round(time.time())}
        self._keep()
        self.patterns.pop(sid, None)
        return s

    def install(self, text, granted):
        s = check(text)
        if s['id'] in self.official:
            raise Bad(L('An official skill already uses that id.', '공식 스킬이 이미 그 id를 쓰고 있어.'))
        if len(self.mine) >= 100 and s['id'] not in self.mine:
            raise Bad(L('That\'s 100 skills already. Remove one first.', '벌써 스킬이 100개야. 하나 먼저 지워 줘.'))
        f = self.dir / f'{s["id"]}.voxskill'
        new = f.with_suffix('.new')
        new.write_text(json.dumps(s, ensure_ascii=False, indent=1), 'utf-8')
        os.replace(new, f)
        self.load()
        return self.add(s['id'], granted)

    def toggle(self, sid, on):
        if sid in self.state:
            self.state[sid]['on'] = bool(on)
            self._keep()

    def grant(self, sid, kind, on):
        s, st = self.get(sid), self.state.get(sid)
        if s and st and kind in s['needs']:
            g = set(st.get('granted', []))
            g.add(kind) if on else g.discard(kind)
            st['granted'] = sorted(g, key=KINDS.index)
            self._keep()

    def drop(self, sid):
        self.state.pop(sid, None)
        self._keep()
        if sid in self.mine:
            try:
                Path(self.mine[sid]['file']).unlink()
            except OSError:
                pass
        self.load()

    def export(self, sid):
        s = self.get(sid)
        if not s:
            raise Bad(L('I can\'t find that skill.', '그 스킬을 못 찾았어.'))
        keep = {k: v for k, v in s.items() if k not in ('official', 'file')}
        return f'{sid}.voxskill', json.dumps(keep, ensure_ascii=False, indent=1)

    # ------------------------------------------------ 알아듣기
    def match(self, text):
        """켜 둔 스킬 중에 이 말에 딱 맞는 것: (스킬, 입력들) 또는 None. 말 전체가 맞아야 한다."""
        said = norm(text)
        if not said or len(said) > 200:
            return None
        for s in self.installed():
            if not self.runnable(s):
                continue
            if s['id'] not in self.patterns:
                self.patterns[s['id']] = [pattern(p) for p in s['say']['en'] + s['say']['ko']]
            for p in self.patterns[s['id']]:
                if m := p.fullmatch(said):
                    return s, {k: v.strip()[:200] for k, v in m.groupdict().items()}
        return None

    def view(self, s, runs=()):
        st, ln = self.state.get(s['id']) or {}, lang.code
        return {'id': s['id'], 'name': s['name'][ln], 'about': s['about'][ln], 'version': s['version'], 'author': s['author'] or ('VOX' if s['official'] else ''),
                'kind': s['kind'], 'official': s['official'], 'needs': s['needs'], 'granted': sorted(self.granted(s), key=KINDS.index), 'added': s['id'] in self.state,
                'on': bool(st.get('on')), 'blocked': s['kind'] == 'python' and not self.set['pyskills'], 'say': (s['say'][ln] or s['say']['en' if ln == 'ko' else 'ko'])[:4],
                'runs': list(runs)[:5]}


# ---------------------------------------------------------------- 파이썬 스킬을 돌리는 앞부분. 표준 출력은 VOX와 주고받는 길로만 쓴다
PRELUDE = r'''
import json as _j, sys as _s
_out, _in = _s.stdout, _s.stdin
_s.stdout = _s.stderr
_start = _j.loads(_in.readline())
class _Vox:
    input, lang = _start.get('input', {}), _start.get('lang', 'en')
    _n = 0
    def _call(self, op, **args):
        self._n += 1
        _out.write(_j.dumps({'t': 'op', 'op': op, 'n': self._n, 'args': args}) + '\n'); _out.flush()
        r = _j.loads(_in.readline())
        if not r.get('ok'):
            raise RuntimeError(r.get('value'))
        return r.get('value')
    def do(self, tool, **args): return self._call('do', tool=tool, args=args)
    def ask(self, text): return self._call('ask', text=str(text))
    def say(self, text): return self._call('say', text=str(text))
    def look(self, question): return self._call('do', tool='look_screen', args={'question': str(question)})
    def files(self, path): return self._call('files', path=str(path))
    def t(self, en, ko): return ko if self.lang == 'ko' else en
vox = _Vox()
result = None
'''
PROLOGUE = '\ntry:\n    exec(compile(_code, "skill", "exec"), globals())\n    _out.write(_j.dumps({"t": "end", "ok": True, "value": result}, default=str) + "\\n")\nexcept BaseException as _e:\n    _out.write(_j.dumps({"t": "end", "ok": False, "value": str(_e)[:300]}) + "\\n")\n_out.flush()\n'


def python_args(code):
    return [sys.executable, '-I', '-c', PRELUDE + f'_code = {code!r}\n' + PROLOGUE]
