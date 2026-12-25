"""말한 이름으로 앱을 찾는다. 이름 그대로, 영어 이름, 비슷한 소리 순서로 맞춰 보고, 메뉴에 없으면 설치 폴더를 뒤진다.
운영체제에서 앱 목록을 읽는 코드는 linux.py와 windows.py에 있다.
"""
import json
import os
import re
import time
from difflib import SequenceMatcher
from pathlib import Path

HANGUL = re.compile('[가-힣]')
# 한국어로 부르는 이름 → 원래 영어 이름. 여기 없는 이름은 AI가 영어로 바꾼다
KNOWN = {
    '로블록스': 'roblox', '로블': 'roblox', '로블록스플레이어': 'roblox player', '로블록스스튜디오': 'roblox studio', '마인크래프트': 'minecraft', '마크': 'minecraft', '마인크래프트런처': 'minecraft launcher',
    '발로란트': 'valorant', '발로': 'valorant', '리그오브레전드': 'league of legends', '롤': 'league of legends', '롤토체스': 'league of legends', '라이엇': 'riot client', '라이엇클라이언트': 'riot client',
    '오버워치': 'overwatch', '배틀그라운드': 'pubg', '배그': 'pubg', '메이플스토리': 'maplestory', '메이플': 'maplestory', '던전앤파이터': 'dungeon fighter', '던파': 'dungeon fighter', '피파온라인': 'fc online', '피온': 'fc online',
    '서든어택': 'sudden attack', '서든': 'sudden attack', '로스트아크': 'lost ark', '로아': 'lost ark', '원신': 'genshin impact', '포트나이트': 'fortnite', '어몽어스': 'among us', '테라리아': 'terraria', '스타듀밸리': 'stardew valley',
    '스타크래프트': 'starcraft', '스타': 'starcraft', '디아블로': 'diablo', '하스스톤': 'hearthstone', '배틀넷': 'battle.net', '에픽게임즈': 'epic games launcher', '에픽': 'epic games launcher', '지오메트리대시': 'geometry dash', '지메대': 'geometry dash',
    '이터널리턴': 'eternal return', '팰월드': 'palworld', '엘든링': 'elden ring', '언더테일': 'undertale', '할로우나이트': 'hollow knight', '레프트포데드': 'left 4 dead', '카운터스트라이크': 'counter-strike', '카스': 'counter-strike', '심즈': 'the sims',
    '붕괴스타레일': 'honkai star rail', '스타레일': 'honkai star rail', '젠레스존제로': 'zenless zone zero', '명조': 'wuthering waves', '블루스택': 'bluestacks', '블루스택스': 'bluestacks', '녹스': 'nox', '엘디플레이어': 'ldplayer',
    '스팀': 'steam', '디스코드': 'discord', '디코': 'discord', '카카오톡': 'kakaotalk', '카톡': 'kakaotalk', '라인': 'line', '텔레그램': 'telegram', '슬랙': 'slack', '줌': 'zoom', '팀즈': 'microsoft teams', '스카이프': 'skype', '왓츠앱': 'whatsapp',
    '크롬': 'chrome', '구글크롬': 'google chrome', '파이어폭스': 'firefox', '엣지': 'edge', '웨일': 'whale', '네이버웨일': 'naver whale', '오페라': 'opera', '브레이브': 'brave',
    '포토샵': 'photoshop', '일러스트레이터': 'illustrator', '프리미어': 'premiere pro', '프리미어프로': 'premiere pro', '애프터이펙트': 'after effects', '라이트룸': 'lightroom', '인디자인': 'indesign', '아크로뱃': 'acrobat', '피그마': 'figma', '캔바': 'canva',
    '클립스튜디오': 'clip studio paint', '메디방': 'medibang', '크리타': 'krita', '김프': 'gimp', '잉크스케이프': 'inkscape', '블렌더': 'blender', '스케치업': 'sketchup', '오토캐드': 'autocad', '페인트': 'paint', '이비스페인트': 'ibispaint',
    '유니티': 'unity', '유니티허브': 'unity hub', '언리얼': 'unreal', '고도': 'godot', '비주얼스튜디오': 'visual studio', '비주얼스튜디오코드': 'visual studio code', '브이에스코드': 'visual studio code', '파이참': 'pycharm', '인텔리제이': 'intellij', '안드로이드스튜디오': 'android studio',
    '깃허브데스크탑': 'github desktop', '커서': 'cursor', '클로드': 'claude', '챗지피티': 'chatgpt', '올라마': 'ollama', '노션': 'notion', '옵시디언': 'obsidian', '에버노트': 'evernote',
    '엑셀': 'excel', '파워포인트': 'powerpoint', '피피티': 'powerpoint', '워드': 'word', '원노트': 'onenote', '아웃룩': 'outlook', '원드라이브': 'onedrive', '한글': 'hwp', '한컴오피스': 'hancom office', '한글과컴퓨터': 'hancom office', '리브레오피스': 'libreoffice',
    '스포티파이': 'spotify', '멜론': 'melon', '아이튠즈': 'itunes', '애플뮤직': 'apple music', '지니': 'genie', '팟플레이어': 'potplayer', '곰플레이어': 'gom player', '브이엘씨': 'vlc', '케이엠플레이어': 'kmplayer', '오디오시티': 'audacity', '오데시티': 'audacity',
    '오비에스': 'obs studio', '오비에스스튜디오': 'obs studio', '반디캠': 'bandicam', '반디집': 'bandizip', '알집': 'alzip', '알약': 'alyac', '세븐집': '7-zip', '꿀뷰': 'honeyview', '다빈치리졸브': 'davinci resolve', '다빈치': 'davinci resolve', '캡컷': 'capcut', '베가스': 'vegas pro', '에프엘스튜디오': 'fl studio',
    '토렌트': 'torrent', '큐비토렌트': 'qbittorrent', '팀뷰어': 'teamviewer', '애니데스크': 'anydesk', '버추얼박스': 'virtualbox', '브이엠웨어': 'vmware', '도커': 'docker', '와이어샤크': 'wireshark', '로지텍': 'logitech g hub', '지포스익스피리언스': 'geforce experience', '엔비디아': 'nvidia app',
}
SPOKEN = {}
for _k, _v in KNOWN.items():
    SPOKEN.setdefault(re.sub(r'[\s·_\-:.,]+', '', _v), []).append(_k)
# 이름 뒤에 붙어도 같은 앱인 말
EXTRA = re.compile(r'\b(player|launcher|app|desktop|client|browser|stable|x64|x86|64-?bit|32-?bit|\(.*?\)|v?\d+(\.\d+)+|20\d\d|for windows|for linux)\b|\(.*?\)|[™®©]', re.I)
# 다른 뜻으로 부르지 않은 한, 같은 이름의 본체보다 뒤로 미루는 것
ASIDE = re.compile(r'studio|editor|settings?|config|help|manual|readme|website|documentation|server|tools?\b|sdk|demo|beta|safe mode|설정|도움말|설명서|웹사이트|스튜디오', re.I)
NEVER = re.compile(r'uninst|unins\d|제거|삭제|setup|install|crash|report|updat|redist|vcredist|dxsetup|helper|handler|service|elevat|repair|cleanup|webview|cefsharp|subprocess|squirrel|notification|proxy|diagnos|bugsplat|prereq|anticheat|eac_', re.I)


def flat(s):
    return re.sub(r'[\s·_\-]+', '', s).lower()


def bare(s):
    """이름끼리 견줄 때는 문장부호와 상표 기호도 뺀다."""
    return re.sub(r'[\s·_\-:.,!\'™®©]+', '', s or '').lower()


def jamo(s):
    """한글을 자모로 푼다. 잘못 들은 "로블럭스"와 "로블록스"가 얼마나 가까운지 재려고."""
    out = []
    for c in s:
        n = ord(c) - 0xAC00
        out += [chr(0x1100 + n // 588), chr(0x1161 + n % 588 // 28)] + ([chr(0x11A7 + n % 28)] if n % 28 else []) if 0 <= n < 11172 else [c]
    return ''.join(out)


def alike(a, b):
    """0~1. 짧은 이름은 한 글자만 달라도 다른 앱이므로 견주지 않는다."""
    a, b = jamo(a), jamo(b)
    return SequenceMatcher(None, a, b, autojunk=False).ratio() if min(len(a), len(b)) >= 5 and abs(len(a) - len(b)) <= 3 else 0


def spellings(name, english=()):
    """찾아볼 이름들, 앞의 것이 먼저. 들은 그대로, 아는 영어 이름, AI가 바꾼 영어 이름, 비슷하게 들린 아는 이름."""
    q = bare(re.sub(r'^(the|my)\s+|\s*(앱|프로그램|어플|어플리케이션|애플리케이션|게임|\s(app|program|application|window|game))$', '', name.strip(), flags=re.I))
    out = [q]
    if q in KNOWN:
        out.append(KNOWN[q])
    out += SPOKEN.get(q, [])
    out += [e for e in english if e]
    if q not in KNOWN and HANGUL.search(q):
        near = max(KNOWN, key=lambda k: alike(q, k))
        if alike(q, near) >= .82:
            out.append(KNOWN[near])
    return list(dict.fromkeys(x for x in out if len(bare(x)) > 1 or HANGUL.search(x)))


def score(want, names, ident=''):
    """이름 하나가 앱 하나와 얼마나 맞는지. 0이면 아니다."""
    q, best = bare(want), 0
    if not q:
        return 0
    words = [w for w in re.split(r'[\s\-_:.]+', want.lower()) if w]
    for name in names:
        n = bare(name)
        if not n:
            continue
        core, parts = bare(EXTRA.sub(' ', name)), [w for w in re.split(r'[\s\-_:.()]+', name.lower()) if w]
        inside = any(parts[i:i + len(words)] == words for i in range(len(parts)))
        s = 100 if n == q else 95 if core == q else 0
        if not s and len(q) > 1 and inside:
            s = 80 if parts[:len(words)] == words else 70
        if not s and len(q) > 2:
            s = 65 if n.startswith(q) else 45 if q in n else 0
        if not s and alike(q, core or n) >= .86:
            s = 35
        if s and s < 95:
            s -= min(9, (len(n) - len(q)) / 4) + (12 if ASIDE.search(name) and not ASIDE.search(want) else 0)
        best = max(best, s)
    if best < 60 and len(q) > 2 and ident and q in bare(ident):
        best = 60 - (12 if ASIDE.search(ident) and not ASIDE.search(want) else 0)
    return best


def pick(apps, wants, least=30):
    """앱 목록 [(앱, 이름들, 아이디)]에서 가장 잘 맞는 앱. 앞의 이름으로 충분히 맞으면 뒤의 이름은 보지 않는다."""
    best = (0, None)
    for want in wants:
        for app, names, ident in apps:
            s = score(want, names, ident)
            if s > best[0]:
                best = (s, app)
        if best[0] >= 60:
            return best[1]
    return best[1] if best[0] >= least else None


def near(apps, wants):
    """못 찾았을 때 "혹시 이거?"라고 물어볼 이름 하나."""
    best = (0, '')
    for want in wants:
        for _, names, _ in apps:
            for n in names:
                a, b = jamo(bare(want)), jamo(bare(n))
                s = SequenceMatcher(None, a, b, autojunk=False).ratio() if len(a) > 3 and len(b) > 3 else 0
                if s > best[0]:
                    best = (s, n)
    return best[1] if best[0] >= .62 else ''


def moved(target, limit=400):
    """바로가기가 가리키던 파일이 없어졌을 때. 업데이트할 때마다 새 폴더에 깔리는 앱은 옆 폴더에 같은 이름으로 있다."""
    target = Path(target)
    if target.is_file():
        return target
    base, depth = target.parent, 0
    while not base.is_dir() and depth < 3 and base != base.parent:
        base, depth = base.parent, depth + 1
    if not depth or not base.is_dir() or base == base.parent or len(base.parts) < 4:
        return None                                        # 파일만 없어졌거나 앱이 통째로 지워졌다
    hits = []
    try:
        for n, sub in enumerate(base.iterdir()):
            if n > limit:
                break
            if sub.is_dir():
                rest = target.relative_to(base).parts[1:]
                if rest and (p := sub.joinpath(*rest)).is_file():
                    hits.append(p)
    except OSError:
        return None
    return max(hits, key=lambda p: p.stat().st_mtime, default=None)


def programs(roots, wants, suffixes=('.exe',), depth=4, seconds=7.0, any_name=False):
    """설치 폴더에서 실행 파일을 찾는다. 받은 파일이 들어가는 폴더(다운로드, 임시)는 roots에 넣지 않는다. any_name: 이미 그 앱의 폴더라서 파일 이름이 달라도 된다."""
    keys = [k for k in dict.fromkeys(bare(w) for w in wants) if len(k) > 2 and not HANGUL.search(k)]
    if not keys and not any_name:
        return None
    end, hits, level = time.monotonic() + seconds, [], [(Path(r), 0, any_name) for r in roots if r and Path(r).is_dir()]
    while level and time.monotonic() < end:                # 얕은 폴더부터
        after = []
        for folder, deep, inside in level:
            if time.monotonic() > end:
                break
            try:
                items = list(os.scandir(folder))
            except OSError:
                continue
            for i in items:
                try:
                    name = bare(i.name)
                    if i.is_dir(follow_symlinks=False):
                        if name in ('temp', 'tmp', 'cache', 'packagecache', 'downloads', 'nodemodules', 'crashpad', 'installer') or i.name.startswith('$'):
                            continue
                        mine = inside or any(k in name for k in keys)
                        if deep + 1 < depth + (2 if mine else 0) and (mine or deep < 2):
                            after.append((Path(i.path), deep + 1, mine))
                    elif i.is_file() and (i.name.lower().endswith(suffixes) or not suffixes and os.access(i.path, os.X_OK)) and not NEVER.search(i.name):
                        stem = bare(re.sub(r'\.(exe|appimage|sh|x86_64)$', '', i.name, flags=re.I))
                        s = max(100 if stem == k else 80 if stem.startswith(k) else 50 if k in stem else 25 if inside else 0 for k in keys or [' '])
                        if s:
                            hits.append((s - (15 if ASIDE.search(re.sub('beta', '', stem)) and not any(ASIDE.search(k) for k in keys) else 0) - deep, i.stat().st_mtime, i.stat().st_size, i.path))
                except OSError:
                    continue
        level = after
    if not hits:
        return None
    top = max(h[0] for h in hits)
    close = [h for h in hits if h[0] >= top - 3]
    return Path(max(close, key=lambda h: (h[1], h[2]))[3]) if top >= 40 else Path(max(close, key=lambda h: h[2])[3])


def title(stem):
    """실행 파일 이름을 사람이 부르는 이름으로. RobloxPlayerBeta → Roblox Player"""
    short = re.sub(r'([-_ ]?(beta|win(32|64)|x(64|86(_64)?)|shipping|[-_]v?\d[\d.]*))+$', '', stem, flags=re.I) or stem
    return re.sub(r'(?<=[a-z])(?=[A-Z])|_', ' ', short).strip()


def steam_games(roots, folder=False):
    """스팀에 깔린 게임 [(이름, 번호)]. 시작 메뉴에 바로가기가 없어도 찾는다. folder: 깔린 폴더까지."""
    out, seen = [], set()
    for root in roots:
        folders = [Path(root) / 'steamapps']
        try:
            text = (folders[0] / 'libraryfolders.vdf').read_text('utf-8', 'replace')
            folders += [Path(p.replace('\\\\', '\\')) / 'steamapps' for p in re.findall(r'"path"\s+"([^"]+)"', text)]
        except OSError:
            pass
        for f in folders:
            try:
                for m in f.glob('appmanifest_*.acf'):
                    text = m.read_text('utf-8', 'replace')
                    num, name = re.search(r'"appid"\s+"(\d+)"', text), re.search(r'"name"\s+"([^"]+)"', text)
                    if num and name and num[1] not in seen and not re.search(r'Proton|Steam Linux Runtime|Steamworks Common', name[1]):
                        seen.add(num[1])
                        where = re.search(r'"installdir"\s+"([^"]+)"', text)
                        out.append((name[1], num[1], str(f / 'common' / where[1]) if where else '') if folder else (name[1], num[1]))
            except OSError:
                continue
    return out


def epic_games(folder):
    """에픽게임즈에 깔린 게임 [(이름, 실행 파일)]."""
    out = []
    try:
        for m in Path(folder).glob('*.item'):
            try:
                d = json.loads(m.read_text('utf-8', 'replace'))
                exe = Path(d['InstallLocation']) / d['LaunchExecutable']
                if exe.is_file():
                    out.append((d['DisplayName'], str(exe)))
            except (OSError, ValueError, KeyError, TypeError):
                continue
    except OSError:
        pass
    return out


def tidy(apps, links, games, known):
    """[(이름, 앱 ID, 실행 파일, 탐색기에게 줄 것)]. 죽은 바로가기는 새 파일을 찾으면 그걸로 바꾸고, 못 찾으면 뺀다."""
    out, names, skip = [], set(), re.compile(r'https?:|.*uninstall|.*제거', re.I)
    by = {}
    for x in links:
        by.setdefault(flat(x['n']), []).append(x)
    for a in apps:
        name, ident = a['Name'], a['AppID']
        if skip.match(ident + name):
            continue
        mine = by.get(flat(name), [])
        good = next((x for x in mine if x['ok']), None)
        target = (good or (mine[0] if mine else {'t': ''}))['t']
        path = re.match(r'(\{[0-9A-Fa-f\-]{36}\})\\(.+)', ident)
        path = (known(path[1]) + '\\' + path[2]) if path else ident if re.match(r'[A-Za-z]:\\', ident) else ''
        gone = '!' not in ident and (bool(mine) and not good or bool(path) and path[1:2] == ':' and not good and not os.path.exists(path))
        if gone:
            new = moved(target or path)
            if new:
                out.append((name, str(new), str(new), str(new)))
                names.add(flat(name))
            continue
        out.append((name, ident, target if target.lower().endswith('.exe') else path if path.lower().endswith('.exe') else '', ''))
        names.add(flat(name))
    for x in links:                                        # 바탕화면에만 있는 앱과 게임
        if flat(x['n']) in names or skip.match(x['n']) or not x['t'] or not re.search(r'\.exe$|^(?!https?:|file:)[a-z][a-z0-9+.\-]{2,}://', x['t'], re.I):
            continue
        new = x['ok'] and x['p'] or moved(x['t'])
        if new:
            out.append((x['n'], str(new), x['t'] if x['ok'] and x['t'].lower().endswith('.exe') else '' if x['ok'] else str(new), str(new)))
            names.add(flat(x['n']))
    for name, where in games:
        if flat(name) not in names:
            out.append((name, where, where if where.lower().endswith('.exe') else '', where))
            names.add(flat(name))
    return out


# 많이들 부르지만 컴퓨터에 없을 수도 있는 것. 없다고 말해 주려 해도 먼저 알아들어야 한다
OFTEN = ('로블록스', '마인크래프트', '디스코드', '유튜브', '크롬', '카카오톡', '스팀')


def called(names, korean):
    """이 PC에 있는 앱 이름들 → 사람들이 소리 내어 부르는 말. 귀에 미리 알려 준다."""
    out = list(OFTEN) if korean else [KNOWN.get(n, 'YouTube').title() if n != '유튜브' else 'YouTube' for n in OFTEN]
    for name in names:
        short = re.sub(r'^(Adobe|Google|Microsoft|Mozilla) |( web)?( \d[\d.]*)?$', '', re.sub(r'\s+', ' ', EXTRA.sub('', name)).strip(), flags=re.I).strip()
        said = SPOKEN.get(bare(short)) or SPOKEN.get(bare(name))
        if korean and said:
            out.append(max(said, key=len) if len(max(said, key=len)) < 8 else said[0])
        elif korean and HANGUL.search(name):
            out.append(name[:14])
        elif not korean and said:
            out.append(short)
    return list(dict.fromkeys(out))
