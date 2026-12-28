"""복스의 손을 지키는 곳. 7.0.0.

- 할 수 있는 일을 종류별로 켜고(on), 매번 묻고(ask), 끈다(off). 설정의 p_<종류>.
- 손 떼기(handsoff): 켜 두면 PC에는 아무것도 하지 않는다. 폰에서 다시 켤 때는 PIN을 한 번 더 넣는다.
- 지키는 폴더: 사용자가 고른 폴더는 읽지도 바꾸지도 않는다. 목록은 guarded.json에 있고, 복스가 스스로 고칠 수 없다(VOX 폴더 안이라 손이 닿지 않는다).
- 기록: 복스가 한 일, 거절당한 일, 막힌 일을 actions.jsonl에 적는다. 이 PC에만 남는다.
- 스킬은 설치할 때 허락받은 종류만 쓸 수 있다.
"""
import contextvars
import json
import os
import threading
import time
from pathlib import Path

from .lang import L

WHO = contextvars.ContextVar('who', default='phone')      # 지금 일을 시킨 쪽: phone, pc, routine, skill:<id>
GRANTED = contextvars.ContextVar('granted', default=None)  # 스킬이 쓰는 중이면 허락받은 종류들
ORIGIN = contextvars.ContextVar('origin', default='')       # 처음 부탁한 곳: phone:<기기 표시>, pc, routine. 스킬 안에서도 그대로 남는다
def chat_only():
    return L('This device is set to chat only, so it can\'t make me use the PC. Change it from another device in Settings › Safety › Devices.',
             '이 기기는 "대화만"으로 정해 둬서 PC 일은 못 시켜. 다른 기기의 설정 › 안전 › 기기에서 바꿀 수 있어.')

KIND = {}
for _k, _tools in {
    'look': ('look_screen', 'terminal_read', 'system_info'),
    'files': ('find_files', 'list_folder', 'read_file', 'open_file'),
    'change': ('write_file', 'move_file', 'copy_file', 'make_folder', 'trash_file'),
    'apps': ('open_app', 'close_app', 'open_url', 'web_search', 'play_video', 'browser', 'media', 'volume'),
    'hands': ('type_text', 'press_keys', 'click', 'scroll', 'move_mouse'),
    'terminal': ('terminal_run', 'terminal_setup', 'terminal_type', 'terminal_choose', 'terminal_key'),
    'power': ('power',),
    'memory': ('remember', 'recall'),
}.items():
    for _t in _tools:
        KIND[_t] = _k
KINDS = ('look', 'files', 'change', 'apps', 'hands', 'terminal', 'power', 'memory')
SET = ('look', 'files', 'change', 'apps', 'hands', 'terminal', 'power')       # 설정에서 고를 수 있는 것
MODES = ('on', 'ask', 'off')


def kind_name(k):
    return {'look': L('Looking at the screen', '화면 보기'), 'files': L('Opening and reading files', '파일 열고 읽기'), 'change': L('Changing files', '파일 바꾸기'),
            'apps': L('Apps and websites', '앱과 웹사이트'), 'hands': L('Mouse and keyboard', '마우스와 키보드'), 'terminal': L('Terminal', '터미널'),
            'power': L('Shut down and restart', '끄기와 다시 시작'), 'memory': L('Remembering things', '기억하기')}[k]


LOGGED = {'open_app': ('Opened {name}', '{name} 열기'), 'close_app': ('Closed {name}', '{name} 끄기'), 'open_url': ('Opened {url}', '{url} 열기'),
          'web_search': ('Searched for "{query}"', '"{query}" 검색'), 'play_video': ('Played "{query}"', '"{query}" 재생'), 'browser': ('Browser: {action}', '브라우저: {action}'),
          'type_text': ('Typed "{text}"', '"{text}" 입력'), 'press_keys': ('Pressed {keys}', '{keys} 누르기'), 'click': ('Clicked "{target}"', '"{target}" 누르기'),
          'scroll': ('Scrolled {direction}', '스크롤 {direction}'), 'move_mouse': ('Moved the mouse', '마우스 옮기기'), 'look_screen': ('Looked at the screen', '화면 보기'),
          'find_files': ('Looked for "{name}"', '"{name}" 찾기'), 'list_folder': ('Looked in {path}', '{path} 들여다보기'), 'open_file': ('Opened {path}', '{path} 열기'),
          'read_file': ('Read {path}', '{path} 읽기'), 'write_file': ('Wrote {path}', '{path} 쓰기'), 'move_file': ('Moved {source} to {target}', '{source} → {target} 옮기기'),
          'copy_file': ('Copied {source} to {target}', '{source} → {target} 복사'), 'make_folder': ('Made the folder {path}', '{path} 폴더 만들기'), 'trash_file': ('Put {path} in the trash', '{path} 휴지통에 버리기'),
          'volume': ('Volume: {action}', '소리: {action}'), 'media': ('Media: {action}', '미디어: {action}'), 'terminal_run': ('Ran in the terminal: {command}', '터미널 실행: {command}'),
          'terminal_setup': ('Went through setup in the terminal', '터미널 설정 진행'), 'terminal_type': ('Sent to the terminal: "{text}"', '터미널에 "{text}" 보내기'),
          'terminal_choose': ('Picked number {number}', '{number}번 고르기'), 'terminal_key': ('Pressed {key} in the terminal', '터미널에서 {key}'), 'terminal_read': ('Read the terminal', '터미널 읽기'),
          'remember': ('Remembered something', '기억해 두기'), 'recall': ('Thought back', '기억 찾아보기'), 'system_info': ('Checked the PC', 'PC 상태 보기'), 'power': ('Power: {action}', '전원: {action}')}


# 아직 안 한 일을 읽어 줄 때 (스킬 만들기, 스킬 화면). 영어는 시키는 말, 한국어는 명사형
PLAN_EN = {'open_app': 'open {name}', 'close_app': 'close {name}', 'open_url': 'open {url}', 'web_search': 'search for "{query}"', 'play_video': 'play "{query}"',
           'type_text': 'type "{text}"', 'press_keys': 'press {keys}', 'click': 'click "{target}"', 'scroll': 'scroll {direction}', 'move_mouse': 'move the mouse',
           'look_screen': 'look at the screen', 'find_files': 'look for "{name}"', 'list_folder': 'look in {path}', 'open_file': 'open {path}', 'read_file': 'read {path}',
           'write_file': 'write {path}', 'move_file': 'move {source} to {target}', 'copy_file': 'copy {source} to {target}', 'make_folder': 'make the folder {path}',
           'remember': 'remember something', 'recall': 'think back', 'system_info': 'check the PC', 'terminal_read': 'read the terminal'}
ACTS = {'volume': {'up': ('turn the volume up', '소리 키우기'), 'down': ('turn the volume down', '소리 줄이기'), 'mute': ('mute the sound', '음소거'), 'unmute': ('unmute the sound', '음소거 풀기'),
                   'set': ('set the volume to {percent}%', '소리 {percent}%로 맞추기')},
        'media': {'play': ('play', '재생'), 'pause': ('pause', '일시 정지'), 'next': ('next track', '다음 곡'), 'previous': ('previous track', '이전 곡')},
        'browser': {'new_tab': ('open a new tab', '새 탭 열기'), 'close_tab': ('close the tab', '탭 닫기'), 'reopen_tab': ('reopen the closed tab', '닫은 탭 다시 열기'),
                    'next_tab': ('go to the next tab', '다음 탭으로'), 'prev_tab': ('go to the previous tab', '이전 탭으로'), 'back': ('go back', '뒤로 가기'),
                    'forward': ('go forward', '앞으로 가기'), 'reload': ('reload the page', '새로 고침'), 'find': ('find on the page', '페이지에서 찾기')},
        'scroll': {'up': ('scroll up', '위로 스크롤'), 'down': ('scroll down', '아래로 스크롤')}}


def _fill(text, step):
    vals = {k: (str(v)[:60] + '…' if len(str(v)) > 60 else str(v)) for k, v in step.items()}

    class Blank(dict):
        def __missing__(self, key):
            return ''
    return text.format_map(Blank(vals))


def planned(step):
    """아직 안 한 걸음 하나를 읽어 줄 말. "set the volume to 30%" / "소리 30%로 맞추기"."""
    act = ACTS.get(step.get('do'), {}).get(step.get('action'))
    if act:
        return _fill(L(*act), step)
    en, ko = LOGGED.get(step.get('do'), (step.get('do', '?'), step.get('do', '?')))
    return _fill(L(PLAN_EN.get(step.get('do'), en), ko), step)


def told(step):
    """기록에 남길 한 줄. 긴 글은 자른다."""
    en, ko = LOGGED.get(step.get('do'), (step.get('do', '?'), step.get('do', '?')))
    vals = {k: (str(v)[:60] + '…' if len(str(v)) > 60 else str(v)) for k, v in step.items()}

    class Blank(dict):
        def __missing__(self, key):
            return ''
    return L(en, ko).format_map(Blank(vals))


class Ledger:
    """복스가 한 일의 기록. 줄마다 JSON 하나. 너무 길어지면 오래된 절반을 버린다."""
    LIMIT = 512 * 1024

    def __init__(self, home):
        self.file, self.lock, self.hook = Path(home) / 'actions.jsonl', threading.Lock(), None      # hook: 줄이 붙을 때마다 부른다(배지)

    def add(self, who, step, result, note=''):
        """result: done, failed, denied(사용자가 거절), blocked(설정이나 권한에 막힘), run(스킬 시작)."""
        row = {'at': round(time.time()), 'who': who, 'do': step.get('do', ''), 'what': told(step) if step.get('do') else str(step.get('what', ''))[:120], 'result': result, 'note': str(note)[:160]}
        with self.lock:
            try:
                with open(self.file, 'a', encoding='utf-8') as f:
                    f.write(json.dumps(row, ensure_ascii=False) + '\n')
                if self.file.stat().st_size > self.LIMIT:
                    lines = self.file.read_text('utf-8').splitlines()
                    new = self.file.with_suffix('.new')
                    new.write_text('\n'.join(lines[len(lines) // 2:]) + '\n', 'utf-8')
                    os.replace(new, self.file)
            except OSError:
                pass
        if self.hook:
            try:
                self.hook(row)
            except Exception:
                pass
        return row

    def recent(self, n=150, who=None):
        with self.lock:
            try:
                lines = self.file.read_text('utf-8').splitlines()
            except OSError:
                return []
        out = []
        for line in reversed(lines):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if who is None or row.get('who') == who:
                out.append(row)
                if len(out) >= n:
                    break
        return out

    def clear(self):
        with self.lock:
            try:
                self.file.unlink()
            except OSError:
                pass


class Shield:
    def __init__(self, settings, home, pc=None):
        self.set, self.home, self.pc = settings, Path(home), pc
        self.ledger = Ledger(home)
        self.file = self.home / 'guarded.json'
        try:
            saved = json.loads(self.file.read_text('utf-8'))
            self.guarded = [str(p) for p in saved if isinstance(p, str)][:40] if isinstance(saved, list) else []
        except (OSError, ValueError):
            self.guarded = []
        self.dfile = self.home / 'devices.json'
        try:
            saved = json.loads(self.dfile.read_text('utf-8'))
            self.devices = {k: v for k, v in saved.items() if isinstance(k, str) and isinstance(v, dict)} if isinstance(saved, dict) else {}
        except (OSError, ValueError):
            self.devices = {}

    # ------------------------------------------------ 기기: 들어온 기기마다 "모두" 또는 "대화만"
    @staticmethod
    def label(agent):
        a = agent or ''
        kind = 'iPad' if 'iPad' in a else 'iPhone' if 'iPhone' in a else 'Android' if 'Android' in a else 'Mac' if 'Macintosh' in a else 'Windows' if 'Windows' in a else 'Linux' if 'Linux' in a else L('Device', '기기')
        app = 'Edge' if 'Edg/' in a else 'Chrome' if 'Chrome/' in a or 'CriOS' in a else 'Firefox' if 'Firefox' in a or 'FxiOS' in a else 'Safari' if 'Safari' in a else ''
        return f'{kind} · {app}' if app else kind

    def _dkeep(self):
        new = self.dfile.with_suffix('.new')
        new.write_text(json.dumps(self.devices, ensure_ascii=False), 'utf-8')
        os.replace(new, self.dfile)

    def seen(self, mark, agent=''):
        """기기가 들어왔다. 처음 보면 "모두"로 넣는다. 많아지면 오래 안 온 것부터 잊되 "대화만"은 잊지 않는다."""
        if not mark:
            return
        now = int(time.time())
        d = self.devices.setdefault(mark, {'label': self.label(agent), 'first': now, 'chat': False})
        d['last'], d['label'] = now, self.label(agent) if agent else d.get('label', '')
        if len(self.devices) > 20:
            for k in sorted((k for k, v in self.devices.items() if not v.get('chat') and k != mark), key=lambda k: self.devices[k].get('last', 0))[:len(self.devices) - 20]:
                self.devices.pop(k, None)
        self._dkeep()

    def limited(self, mark):
        return bool(mark) and bool(self.devices.get(mark, {}).get('chat'))

    def set_chat(self, mark, on):
        if mark not in self.devices:
            return False
        self.devices[mark]['chat'] = bool(on)
        self._dkeep()
        return True

    def device_list(self, me=''):
        return [{'id': k, 'label': v.get('label', ''), 'last': v.get('last', 0), 'chat': bool(v.get('chat')), 'me': k == me}
                for k, v in sorted(self.devices.items(), key=lambda x: -x[1].get('last', 0))]

    # ------------------------------------------------ 지키는 폴더
    def _keep(self):
        new = self.file.with_suffix('.new')
        new.write_text(json.dumps(self.guarded, ensure_ascii=False), 'utf-8')
        os.replace(new, self.file)

    def guard(self, name):
        """폴더 하나를 지키는 목록에 넣는다. 돌려주는 값: (됐는지, 보여 줄 이름이나 이유)."""
        if not self.pc:
            return False, ''
        try:
            real = self.pc.path(name, must=True)
        except Exception as e:
            return False, str(e)
        if not real.is_dir():
            real = real.parent
        if str(real) == str(self.pc.home):
            return False, L('I can\'t lock your whole home folder. Pick a folder inside it.', '홈 폴더 전체는 잠글 수 없어. 그 안의 폴더를 골라 줘.')
        if str(real) not in self.guarded:
            if len(self.guarded) >= 40:
                return False, L('That\'s already 40 folders. Remove one first.', '벌써 40개야. 하나 먼저 빼 줘.')
            self.guarded.append(str(real))
            self._keep()
        return True, self.show(real)

    def unguard(self, name):
        if name in self.guarded:
            self.guarded.remove(name)
            self._keep()
            return True
        return False

    def show(self, path):
        try:
            return '~/' + str(Path(path).relative_to(self.pc.home)).replace('\\', '/') if self.pc else str(path)
        except ValueError:
            return str(path)

    def listed(self):
        return [{'path': p, 'name': self.show(p)} for p in self.guarded]

    def locked(self, path):
        """이 경로가 지키는 폴더 안이면 그 폴더."""
        real = Path(path)
        for g in self.guarded:
            gp = Path(g)
            if real == gp or real.is_relative_to(gp) or gp.is_relative_to(real) and real != getattr(self.pc, 'home', None):
                return gp
        return None

    def _paths(self, step):
        for key in ('path', 'source', 'target'):
            if step.get(key) and self.pc:
                try:
                    yield self.pc.path(step[key], must=False)
                except Exception:
                    pass

    # ------------------------------------------------ 판단
    def mode(self, kind):
        return self.set[f'p_{kind}'] if kind in SET else 'on'

    def check(self, step):
        """('ok'|'ask'|'no', 이유나 질문). 시킨 쪽과 스킬 권한은 WHO, GRANTED에서 읽는다."""
        kind, who = KIND.get(step.get('do')), WHO.get()
        if kind is None:
            return 'ok', ''
        if self.set['handsoff'] and kind != 'memory':
            return 'no', L('My hands are off right now, so I won\'t touch the PC. You can turn them back on in Settings › Safety.', '지금은 손을 떼고 있어서 PC는 안 건드릴게. 설정 › 안전에서 다시 켤 수 있어.')
        if (o := ORIGIN.get()).startswith('phone:') and self.limited(o[6:]) and kind != 'memory':
            return 'no', chat_only()
        if self.mode(kind) == 'off':
            return 'no', L(f'"{kind_name(kind)}" is turned off in Settings › Safety, so I can\'t do that.', f'설정 › 안전에서 "{kind_name(kind)}" 항목을 꺼 둬서 그건 못 해.')
        granted = GRANTED.get()
        if granted is not None and kind not in granted:
            return 'no', L(f'This skill isn\'t allowed to use "{kind_name(kind)}".', f'이 스킬은 "{kind_name(kind)}" 권한이 없어.')
        if kind in ('files', 'change'):
            for p in self._paths(step):
                if g := self.locked(p):
                    return 'no', L(f'{self.show(g)} is a locked folder, so I won\'t open or change anything in it.', f'{self.show(g)}는 잠근 폴더라서 안을 열거나 바꾸지 않아.')
        if self.mode(kind) == 'ask':
            return 'ask', ''
        return 'ok', ''

    def log(self, step, result, note=''):
        return self.ledger.add(WHO.get(), step, result, note)
