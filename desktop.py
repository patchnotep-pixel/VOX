"""Closed set of desktop capabilities. Arguments never go through a shell."""
import io, os, re, shutil, subprocess, time, tempfile
from pathlib import Path
from urllib.parse import quote_plus,urlsplit
from PIL import Image
from portal import Portal

APPS={
 'firefox':('firefox','firefox'),
 'chrome':('google-chrome|google-chrome-stable|chromium|chromium-browser','chrome|chromium'),
 'files':('nautilus','nautilus'),
 'editor':('gnome-text-editor|gedit|mousepad','gnome-text-edit|gedit|mousepad'),
 'calculator':('gnome-calculator|kcalc|galculator','gnome-calculato|kcalc|galculator'),
 'code':('code|codium','code|codium'),
 'steam':('steam','steam'),
 'spotify':('spotify','spotify'),
 'discord':('discord','Discord|discord'),
 'vlc':('vlc','vlc'),
 'settings':('gnome-control-center','gnome-control-c'),
 'terminal':('gnome-terminal|kgx|konsole|xfce4-terminal',''),
 'writer':('libreoffice',''),
}
BROWSER={'new':'ctrl+t','close':'ctrl+w','reopen':'ctrl+shift+t','next':'ctrl+tab',
         'prev':'ctrl+shift+tab','back':'alt+left','forward':'alt+right','reload':'ctrl+r','address':'ctrl+l'}
KEYS={'enter','space','esc','tab','backspace','up','down','left','right','pageup','pagedown','home','end',
      'ctrl+c','ctrl+v','ctrl+a','ctrl+z','ctrl+s','ctrl+f','alt+tab','alt+f4','f5','f11'}
LABELS={'open':'앱 열기','close':'앱 종료 요청','url':'웹 열기','web':'웹 검색','browser':'현재 창에 브라우저 단축키',
        'key':'현재 창에 키 입력','type':'클립보드에 복사 후 현재 창에 붙여넣기','move':'마우스 이동 (가로, 세로)',
        'click':'마우스 클릭','scroll':'세로 스크롤','screen':'화면 캡처 및 로컬 분석','find':'파일 검색',
        'mkdir':'폴더 만들기','rename':'이동 또는 이름 변경','copy':'파일 복사','trash':'휴지통으로 이동',
        'note':'새 텍스트 파일 작성','forget':'저장한 대화와 기억 지우기'}
def run(args,**opts):
    return subprocess.run(args,capture_output=True,timeout=opts.pop('timeout',10),check=True,**opts).stdout
def launch(args):
    subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                     close_fds=True,start_new_session=True,cwd=Path.home())
def roots():
    paths={}
    for role,default in [('DOCUMENTS','Documents'),('DOWNLOAD','Downloads'),('DESKTOP','Desktop'),
                         ('PICTURES','Pictures'),('MUSIC','Music'),('VIDEOS','Videos')]:
        try: path=Path(run(['xdg-user-dir',role]).decode().strip())
        except (OSError,subprocess.SubprocessError): path=Path.home()/default
        if path.is_dir() and path!=Path.home() and not path.is_symlink() and path.resolve().is_relative_to(Path.home()):
            paths[default]=path.resolve()
    scope=Path.home()/'VOX'
    if scope.resolve()==Path(__file__).resolve().parent: scope=Path.home()/'VOX Files'
    if not scope.exists(): scope.mkdir(mode=0o700)
    if scope.is_dir() and not scope.is_symlink(): paths['VOX']=scope
    return paths

class Desktop:
    def __init__(self,dirs=None):
        self.dirs=dirs if dirs is not None else roots()
        self.wayland=os.environ.get('XDG_SESSION_TYPE')=='wayland' or bool(os.getenv('WAYLAND_DISPLAY'))
        self.portal=None

    def path(self,name):
        parts=name.split('/')
        if len(parts)<2 or parts[0] not in self.dirs or any(not s or s.startswith('.') or s!=s.strip() for s in parts):
            raise ValueError('허용된 폴더 아래의 경로를 지정해 줘. 예를 들면 VOX/메모.txt야.')
        root=self.dirs[parts[0]]
        p=root
        for part in parts[1:]:
            p=p/part
            if p.is_symlink(): raise ValueError('바로가기는 수정할 수 없어.')
        if p.resolve()!=p or root.is_symlink(): raise ValueError('폴더 경로를 확인해 줘.')
        if p==Path(__file__).resolve().parent or Path(__file__).resolve().is_relative_to(p) or p.is_relative_to(Path(__file__).resolve().parent):
            raise ValueError('실행 중인 VOX 패키지는 수정할 수 없어.')
        return p

    def validate(self,item):
        if not isinstance(item,dict): raise ValueError('작업 형식 오류')
        op=item.get('op')
        a,b=(item.get(k,'') for k in ('arg','to'))
        if not isinstance(op,str) or op not in LABELS or not all(isinstance(s,str) and len(s)<=800 and not re.search(r'[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]',s) for s in [a,b]):
            raise ValueError('지원하지 않는 작업이야.')
        a=a.strip()
        ok=bool(a)
        if op in ('open','close'): ok=a in APPS and (op=='open' or APPS[a][1])
        if op=='browser': ok=a in BROWSER
        if op=='key': ok=a in KEYS
        if op=='click': ok=a in ('left','right')
        if op=='scroll': ok=bool(re.fullmatch('-?[0-9]{1,2}',a)) and 1<=abs(int(a))<=20
        if op=='move': ok=bool(re.fullmatch(r'-?\d{1,4},\s?-?\d{1,4}',a)) and all(abs(int(i))<=2000 for i in a.split(','))
        if op=='url':
            u=urlsplit(a)
            ok=u.scheme in ('https','http') and bool(u.hostname) and not u.username and not u.password and not re.search(r'[\s\\]',a)
        if op in ('mkdir','copy','rename','trash','note'):
            self.path(a)
            if op in ('copy','rename'): self.path(b)
            if op=='note': ok=a.lower().endswith(('.txt','.md')) and bool(b)
        if op not in ('copy','rename','note'): b=''
        if op in ('screen','forget'): ok=True
        if op=='forget': a=''
        if not ok: raise ValueError('이 작업을 실행할 수 없어. 대상이나 입력값을 확인해 줘.')
        return dict(op=op,arg=a,to=b)

    def describe(self,item):
        op,a,b=item['op'],item['arg'],item['to']
        if op=='browser': a+=' ('+BROWSER[a]+')'
        return LABELS[op]+(' · '+a if a else '')+(' → '+b if b else '')

    def authorize_input(self):
        if self.wayland:
            if self.portal is None: self.portal=Portal()
            self.portal.authorize()

    def device(self,op,a):
        if self.wayland:
            if self.portal is None: self.portal=Portal()
            self.portal.send(op,a)
        else:
            if op=='move': cmd=['mousemove_relative','--',*map(str,a)]
            if op=='key': cmd=['key','--clearmodifiers','+'.join({'enter':'Return','esc':'Escape','space':'space',
                'pageup':'Page_Up','pagedown':'Page_Down','left':'Left','right':'Right','up':'Up','down':'Down',
                'home':'Home','end':'End','tab':'Tab','backspace':'BackSpace','f4':'F4','f5':'F5','f11':'F11'}.get(k,k) for k in a.split('+'))]
            if op=='scroll': cmd=['click','--repeat',str(abs(a)),'5' if a>0 else '4']
            if op=='click': cmd=['click','3' if a=='right' else '1']
            run(['xdotool',*cmd])

    def capture(self):
        if self.wayland:
            if self.portal is None: self.portal=Portal()
            data=self.portal.screenshot()
        else:
            with tempfile.TemporaryDirectory() as folder:
                snap=Path(folder)/'screen.png'
                run(['scrot',str(snap)])
                data=snap.read_bytes()
        with Image.open(io.BytesIO(data)) as im:
            im.thumbnail((1600,1000))
            out=io.BytesIO()
            im.convert('RGB').save(out,'JPEG',quality=88)
            return out.getvalue()

    def search(self,q):
        found=[]
        start=time.monotonic()
        for label,base in self.dirs.items():
            if base.is_symlink(): continue
            for folder,dirs,files in os.walk(base):
                if time.monotonic()-start>6: return '시간 제한까지 찾은 항목\n'+'\n'.join(found)
                dirs[:]=sorted(d for d in dirs if not d.startswith('.') and d not in ('node_modules','__pycache__') and not (Path(folder)/d).is_symlink())
                for name in dirs+sorted(files):
                    if not name.startswith('.') and q.casefold() in name.casefold():
                        p=Path(folder)/name
                        if p.is_symlink(): continue
                        found.append(label+'/'+str(p.relative_to(base)))
                        if len(found)==20: return '처음 20개\n'+'\n'.join(found)
        return '\n'.join(found) or '일치하는 이름이 없어.'

    def perform(self,item):
        op,a,b=(item[k] for k in ('op','arg','to'))
        if op=='find': return self.search(a)
        if op in ('open','close'):
            programs,procs=APPS[a]
            if op=='open':
                program=next((shutil.which(n) for n in programs.split('|') if shutil.which(n)),None)
                if not program: raise ValueError(a+' 앱을 찾지 못했어.')
                launch([program]+(['--writer'] if a=='writer' else []))
                time.sleep(.65)
                return a+' 실행을 요청했어.'
            import signal
            ids=[]
            for pid in Path('/proc').glob('[0-9]*'):
                try:
                    if pid.stat().st_uid==os.getuid() and (pid/'comm').read_text().strip() in procs.split('|'):
                        if Path(os.readlink(pid/'exe')).name[:15] in procs.split('|'):
                            if not any(x.startswith(b'--type=') for x in (pid/'cmdline').read_bytes().split(b'\0')): ids.append(int(pid.name))
                except OSError: pass
            if not ids: raise ValueError('종료할 앱을 찾지 못했어.')
            for pid in ids:
                try: os.kill(pid,signal.SIGTERM)
                except ProcessLookupError: pass
            return a+' 종료를 요청했어.'
        if op in ('url','web'):
            launch(['xdg-open',a if op=='url' else 'https://www.google.com/search?q='+quote_plus(a)])
            time.sleep(1)
            return '기본 브라우저로 열기를 요청했어.'
        if op=='type':
            if self.wayland:
                subprocess.run(['wl-copy'],input=a.encode(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=4,check=True)
            else:
                cp=subprocess.Popen(['xclip','-selection','clipboard','-in'],stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                cp.communicate(a.encode(),timeout=4)
                if cp.returncode: raise ValueError('클립보드에 복사할 수 없어.')
            self.device('key','ctrl+v')
        elif op=='browser': self.device('key',BROWSER[a])
        elif op=='move': self.device(op,tuple(map(int,a.split(','))))
        elif op=='scroll': self.device(op,int(a))
        elif op in ('click','key'): self.device(op,a)
        elif op in ('mkdir','note','rename','copy','trash'):
            p=self.path(a)
            if op=='mkdir': p.mkdir()
            elif op=='note':
                with p.open('x',encoding='utf8') as f: f.write(b+'\n')
            else:
                if not p.is_file(): raise ValueError('일반 파일만 이동, 복사, 휴지통으로 보낼 수 있어.')
                if op=='trash': run(['gio','trash',str(p)])
                else:
                    dst=self.path(b)
                    if op=='rename':
                        os.link(p,dst,follow_symlinks=False)
                        p.unlink()
                    else:
                        if p.stat().st_size>512*1024*1024: raise ValueError('512MB 이하만 복사할 수 있어.')
                        with p.open('rb') as src,dst.open('xb') as target:
                            shutil.copyfileobj(src,target)
            return self.describe(item)+' 완료'
        else: raise ValueError('작업을 처리할 수 없어.')
        time.sleep(.18)
        return self.describe(item)+' 완료'
