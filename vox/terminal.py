"""VOX가 쓰는 터미널. 화면을 눈으로 짐작하지 않고 글자를 그대로 읽고 쓴다. 리눅스는 tmux, 윈도우는 콘솔 창(console.py).

PC 화면에도 같은 창이 떠서 무엇을 하는지 볼 수 있고, 직접 이어서 써도 된다.
글을 넣기 전에는 앞에 있는 게 셸인지 프로그램인지 꼭 확인한다. 클로드에게 할 말이 셸 명령으로 실행되면 안 된다.
"""
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field

SHELLS = {'bash', 'zsh', 'fish', 'sh', 'dash', 'ksh', 'powershell', 'pwsh', 'cmd'}
ASSISTANTS = {'claude', 'codex', 'gemini'}      # 말을 받는 AI 도우미. 이것들만 확인 없이 글을 보낸다
# 보기만 하거나 프로그램을 켜기만 하는 명령. 나머지는 실행 전에 그대로 보여 주고 물어본다.
HARMLESS = re.compile(r'(?!.*[\r\n\v\f])(?:(claude|codex|gemini)(\s+(-c|--continue|--resume|--version))?|pwd|whoami|hostname(\s+-[IifsdA])?|clear|top|htop|date(\s+(-[uRI]|\+[\w%:/.-]+))?|uptime(\s+-[ps])?|nvidia-smi(\s+-[Lq])?|'
                      r'(ls|dir|df|free|ps)(\s+-[\w-]+)*(\s+(?!\S*/\.\w|\.\w)[\w./~가-힣-]+)?|cd(\s+[\w./~ 가-힣-]+)?|'
                      r'git\s+(status(\s+(-s|-sb|--short))?|log(\s+(--oneline|--stat|--graph|-p|-\d+))*|diff(\s+(--stat|--cached|--staged|--name-only))*|branch(\s+(-a|-r|-v|-vv|--list|--show-current))*)|'
                      r'(node|npm|npx|pnpm|yarn|bun|deno|python3?|pip3?|uv|ruby|gem|perl|php|java|javac|kotlin|go|rustc|cargo|gcc|g\+\+|clang|cmake|make|git|gh|docker|podman|dotnet|ffmpeg|tmux|curl|wget|code|ollama|flutter|swift)\s+(--version|-V)|(node|npm|yarn|pnpm)\s+-v|java\s+-version)')
LOGIN = re.compile(r'select login method|sign in|log ?in to|paste code|browser didn.t open|password|passphrase|비밀번호|암호|api key|username for|verification code|one-time|token:', re.I)
ENTER = re.compile(r'press (enter|return|any key)|enter to continue|엔터를', re.I)
YESNO = re.compile(r'[\[(]\s*(y(es)?\s*/\s*n(o)?|예\s*/\s*아니요)\s*(/[^\])]*)?[\])]', re.I)
BUSY = re.compile(r'esc to interrupt|ctrl\+c to (stop|interrupt)', re.I)
LOOKS = re.compile(r'theme|text style|color|syntax|글자|테마', re.I)
GOOD = re.compile(r'^(yes|y|allow|trust|proceed|continue|accept|ok|예|네|허용|계속)\b', re.I)
MORE = re.compile(r"always|don.t ask|auto mode|session|every|switch|항상|다시 묻지", re.I)
RULE = re.compile(r'^[\s─━═╌-]{12,}$')


@dataclass
class Look:
    kind: str                       # shell / input / busy / login / enter / yesno / menu / other
    program: str
    text: str
    question: str = ''
    options: list = field(default_factory=list)
    at: int = 0


def read_menu(lines):
    """❯ 표시가 있는 선택지. 입력칸(위아래가 줄로 막힌 ❯)과 구분한다."""
    for i in range(len(lines) - 1, -1, -1):
        above, below = lines[i - 1] if i else '', lines[i + 1] if i + 1 < len(lines) else ''
        if re.match(r'^\s*[❯›>](\s|$)', lines[i]) and RULE.match(above) and RULE.match(below):
            return None                 # 입력칸이 열려 있으면 그 위의 ❯는 메뉴가 아니라 지난 대화다
        m = re.match(r'^(\s*[│|]?\s*)([❯›▸>])\s+(\S.*)$', lines[i])
        if not m:
            continue
        if m[2] == '>' and not re.match(r'\d+[.)]', m[3]):
            continue
        left = len(m[1]) + 2
        option = lambda s: s.strip() and not RULE.match(s) and len(s) - len(s.lstrip()) >= left - 1  # noqa: E731
        first = last = i
        while first > 0 and option(lines[first - 1]):
            first -= 1
        while last + 1 < len(lines) and option(lines[last + 1]):
            last += 1
        options = [re.sub(r'^[\s│|]*[❯›▸>]?\s*(\d+[.)]\s*)?(✔\s*)?', '', x).strip(' │') for x in lines[first:last + 1]]
        if len(options) < 2:
            continue
        top = first
        while top > 0 and first - top < 12 and not RULE.match(lines[top - 1] if '╌' not in lines[top - 1] else ''):
            top -= 1
        asked = [x.strip(' │') for x in lines[top:first] if x.strip() and not RULE.match(x)]
        return '\n'.join(asked[-7:]), options, i - first
    return None


class Terminal:
    """화면 읽기와 대답 고르기. 창을 열고, 글자를 가져오고, 키를 누르는 일은 아래 클래스들이 한다."""

    exe = None

    def alive(self):
        raise NotImplementedError

    def programs(self):
        raise NotImplementedError

    def text(self, back=0):
        raise NotImplementedError

    def key(self, *names):
        raise NotImplementedError

    def program(self):
        return next((p for _, p, on in self.programs() if on), '') if self.alive() else ''

    def look(self):
        text, program = self.text(), self.program()
        lines = [x for x in text.splitlines() if x.strip()]
        tail = '\n'.join(lines[-14:])
        if program in SHELLS:
            return Look('shell', program, text)
        menu = read_menu(lines)
        if LOGIN.search('\n'.join(lines[-16:])) and not (menu and LOOKS.search(menu[0])) and not self.boxed(lines):
            return Look('login', program, text, tail)
        if menu:
            return Look('menu', program, text, *menu)
        if BUSY.search('\n'.join(lines[-6:])):
            return Look('busy', program, text)
        if lines and YESNO.search(lines[-1]):
            return Look('yesno', program, text, '\n'.join(lines[-4:]))
        if ENTER.search('\n'.join(lines[-3:])):
            return Look('enter', program, text)
        return Look('input' if self.boxed(lines) else 'other', program, text)

    @staticmethod
    def boxed(lines):
        """위아래가 줄로 막힌 입력칸이 보이는지."""
        return any(re.match(r'^\s*[│|]?\s*[❯›>](\s|$)', x) and i and i + 1 < len(lines) and RULE.match(lines[i - 1]) for i, x in enumerate(lines))

    def quiet(self, limit=10, still=.9):
        """글자가 더 안 바뀔 때까지 기다렸다가 지금 상태를 돌려준다."""
        end, last, since = time.monotonic() + limit, None, time.monotonic()
        while time.monotonic() < end:
            now = self.text()
            if now != last:
                last, since = now, time.monotonic()
            elif time.monotonic() - since >= still:
                break
            time.sleep(.15)
        return self.look()

    @staticmethod
    def latest(text):
        """화면에서 마지막으로 보낸 말 뒤에 나온 부분만. 배너나 아래쪽 입력칸은 뺀다."""
        lines = [x for x in text.splitlines() if x.strip()]
        box = [i for i, x in enumerate(lines) if re.match(r'^\s*[❯›](\s|$)', x) and i and RULE.match(lines[i - 1])]
        if box:
            lines = lines[:box[-1] - 1]
        sent = [i for i, x in enumerate(lines) if re.match(r'^[❯›]\s+\S', x)]
        return '\n'.join(x for x in lines[sent[-1] + 1 if sent else 0:] if not RULE.match(x))

    def choose(self, look, want):
        self.key(*(['Down'] * (want - look.at) if want >= look.at else ['Up'] * (look.at - want)), 'Enter')

    def answer(self, look, yes):
        """허락하면 가장 좁은 '예'만 고른다. '항상 허용'은 고르지 않는다."""
        if look.kind == 'yesno':
            return self.key('y' if yes else 'n', 'Enter')
        if yes:
            fit = [i for i, o in enumerate(look.options) if GOOD.match(o) and not MORE.search(o)]
            if fit:
                return self.choose(look, fit[0])
        else:
            fit = [i for i, o in enumerate(look.options) if re.match(r'no\b|아니', o, re.I)]
            if fit:
                return self.choose(look, fit[0])
        self.key('Escape')

    def output(self, before, limit=30):
        """명령을 넣은 뒤 새로 나온 글자."""
        lines = [x for x in self.text(back=200).splitlines() if x.strip()]
        old = [x for x in before.splitlines() if x.strip()]
        for i in range(len(lines)):
            if old and lines[i] == old[-1]:
                lines = lines[i + 1:] or lines[-3:]
                break
        return '\n'.join(lines[-limit:])


class Tmux(Terminal):
    def __init__(self, env, home):
        self.exe = shutil.which('tmux')
        self.env, self.home = env, home

    def tmux(self, *args, text=None):
        return subprocess.run([self.exe, '-L', 'vox', *args], input=text, capture_output=True, text=True, timeout=6, env=self.env, cwd=self.home)

    def alive(self):
        return bool(self.exe) and self.tmux('has-session', '-t', 'vox').returncode == 0

    def open(self):
        """없으면 만들고, 창이 안 보이면 띄운다."""
        if not self.alive():
            self.tmux('-f', '/dev/null', 'new-session', '-d', '-s', 'vox', '-x', '110', '-y', '34', '-c', str(self.home))
            for k, v in (('status', 'off'), ('mouse', 'on'), ('history-limit', '20000'), ('escape-time', '10'), ('default-terminal', 'tmux-256color'), ('set-titles', 'on'), ('set-titles-string', 'VOX')):
                self.tmux('set-option', '-g', k, v)
            time.sleep(.5)
        if not self.tmux('list-clients', '-t', 'vox').stdout.strip():
            attach = [self.exe, '-L', 'vox', 'attach', '-t', 'vox']
            for name, how in (('ptyxis', ['--new-window', '--']), ('gnome-terminal', ['--']), ('kgx', ['--']), ('xdg-terminal-exec', []), ('xterm', ['-e'])):
                if shutil.which(name):
                    subprocess.Popen([name, *how, *attach], env=self.env, cwd=self.home, start_new_session=True,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    break
            end = time.monotonic() + 5
            while time.monotonic() < end and not self.tmux('list-clients', '-t', 'vox').stdout.strip():
                time.sleep(.2)
            time.sleep(.4)

    def programs(self):
        """[(창 번호, 앞에서 도는 프로그램, 지금 보이는 창인지)]"""
        out = self.tmux('list-windows', '-t', 'vox', '-F', '#{window_index}\t#{pane_current_command}\t#{window_active}').stdout
        return [(a, b, c == '1') for a, b, c in (x.split('\t') for x in out.splitlines())]

    def show(self, shell):
        """셸(또는 도는 프로그램)이 있는 창을 앞으로. 이미 앞에 있으면 그대로."""
        found = [(not on, i) for i, p, on in self.programs() if (p in SHELLS) == shell]
        if found:
            self.tmux('select-window', '-t', f'vox:{min(found)[1]}')
        elif shell:
            self.tmux('new-window', '-t', 'vox', '-c', str(self.home))
            time.sleep(.4)
        return bool(found) or shell

    def text(self, back=0):
        out = self.tmux('capture-pane', '-p', '-J', '-t', 'vox', *(['-S', f'-{back}'] if back else [])).stdout
        return '\n'.join(x.rstrip() for x in out.splitlines()).strip('\n')

    def key(self, *names):
        for n in names:
            self.tmux('send-keys', '-t', 'vox', n)
            time.sleep(.06)

    def paste(self, text):
        self.tmux('load-buffer', '-b', 'vox', '-', text=text)
        self.tmux('paste-buffer', '-p', '-d', '-b', 'vox', '-t', 'vox')
        time.sleep(.25)
