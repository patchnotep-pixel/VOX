"""Ubuntu / GNOME portal integration. No elevated input daemon."""
import sys, secrets, time
from pathlib import Path
from urllib.parse import urlsplit, unquote

BUS='org.freedesktop.portal.Desktop'
ROOT='/org/freedesktop/portal/desktop'
RD='org.freedesktop.portal.RemoteDesktop'
KEY={'ctrl':29,'alt':56,'shift':42,'tab':15,'enter':28,'backspace':14,'esc':1,
     'space':57,'left':105,'right':106,'up':103,'down':108,'home':102,'end':107,
     'pageup':104,'pagedown':109,'f5':63,'f11':87,'f4':62,
     'v':47,'c':46,'a':30,'z':44,'t':20,'w':17,'l':38,'r':19,'f':33,'s':31}
class Portal:
    def __init__(self):
        sys.path.append('/usr/lib/python3/dist-packages')
        from gi.repository import GLib, Gio
        self.g=GLib
        self.bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        self.session=None

    def call(self,interface,method,sig,*args):
        return self.bus.call_sync(BUS,ROOT,interface,method,self.g.Variant(sig,tuple(args)),
                                  None,0,10000,None).unpack()

    def request(self,iface,method,sig,*args,**opts):
        g=self.g
        ctx=g.MainContext.new()
        ctx.push_thread_default()
        token='vox'+secrets.token_hex(10)
        path=ROOT+'/request/'+self.bus.get_unique_name()[1:].replace('.','_')+'/'+token
        result=[]
        def response(bus,sender,p,inter,signal,params,*a):
            if p==path: result.append(params.unpack())
        sub=self.bus.signal_subscribe(BUS,'org.freedesktop.portal.Request','Response',None,None,0,response)
        try:
            options={k:g.Variant(*v) for k,v in opts.items()}
            options['handle_token']=g.Variant('s',token)
            path=self.call(iface,method,'('+sig+'a{sv})',*args,options)[0]
            end=time.monotonic()+75
            while not result and time.monotonic()<end:
                ctx.iteration(False)
                time.sleep(.015)
            if not result:
                try: self.bus.call_sync(BUS,path,'org.freedesktop.portal.Request','Close',None,None,0,2000,None)
                except Exception: pass
                raise RuntimeError('Ubuntu의 공유 승인 시간이 지났어.')
            if result[0][0]: raise RuntimeError('Ubuntu에서 공유를 허용하지 않았어.')
            return result[0][1]
        finally:
            self.bus.signal_unsubscribe(sub)
            ctx.pop_thread_default()

    def screenshot(self):
        res=self.request('org.freedesktop.portal.Screenshot','Screenshot','s','',interactive=('b',False))
        url=urlsplit(res['uri'])
        if url.scheme!='file' or url.netloc: raise RuntimeError('캡처 파일을 열 수 없어.')
        path=Path(unquote(url.path))
        try: return path.read_bytes()
        finally:
            if '/doc/' not in str(path) and path.suffix.lower()=='.png':
                path.unlink(missing_ok=True)

    def authorize(self):
        if not self.session:
            handle=self.request(RD,'CreateSession','',session_handle_token=('s','s'+secrets.token_hex(10)))['session_handle']
            self.request(RD,'SelectDevices','o',handle,types=('u',3))
            access=self.request(RD,'Start','os',handle,'')
            if access.get('devices',0)&3 != 3: raise RuntimeError('키보드와 마우스 공유를 모두 허용해 줘.')
            self.session=handle

    def send(self,action,value):
        self.authorize()
        def notify(method,sig,*args):
            self.call(RD,'Notify'+method,'(oa{sv}'+sig+')',self.session,{},*args)
        try:
            if action=='move': notify('PointerMotion','dd',*value)
            if action=='click':
                for state in [1,0]: notify('PointerButton','iu',272+(value=='right'),state)
            if action=='scroll': notify('PointerAxisDiscrete','ui',0,value)
            if action=='key':
                keys=value.split('+')
                for state,seq in [(1,keys),(0,keys[::-1])]:
                    for k in seq:
                        notify('KeyboardKeycode','iu',KEY[k],state)
                        time.sleep(.018)
        except Exception:
            self.session=None
            raise
