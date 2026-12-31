#!/usr/bin/python3
"""Loading screen: covers the flat desktop while SteamVR starts, stops or restarts. From the port's bootanim.py, with our own picture (look/ring.py).
When VR stays off on purpose or does not come up, or the terminal is asked for (/run/q3terminal), the desktop shows. Root, q3-loading.service."""
import ctypes as C,os,signal,struct,time,zlib
from pathlib import Path
HOLD=8;GIVEUP=150;AGAIN=3   # s: stopped before the desktop shows; longest wait; pause before a logo that ends plays again
TERMINAL='/run/q3terminal'
STATE='/run/q3sbootanim.state'   # pid while the black window covers the desktop; "desktop" when q2desktop/xterm may show
LOG_PATH='/var/log/q3s/loading.txt';LOG_LIMIT=512*1024
def log(msg,path=None):
    p=Path(path or LOG_PATH);line='%s loading: %s\n'%(time.strftime('%Y-%m-%d %H:%M:%S'),msg)
    try:
        p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists() and p.stat().st_size>LOG_LIMIT:
            p.write_bytes(p.read_bytes()[-(LOG_LIMIT//2):])
        with p.open('a',encoding='utf-8',errors='replace') as f:f.write(line)
    except OSError:pass
def set_state(value):
    try:
        p=Path(STATE)
        if value=='cover':p.write_text(str(os.getpid()))
        elif value=='desktop':p.write_text('desktop')
        elif value=='clear':
            if p.exists() and p.read_text().strip() in (str(os.getpid()),'desktop'):p.unlink()
    except OSError:pass
class Movie:
    def __init__(self,path):
        self.d=Path(path).read_bytes()
        if self.d[:4]!=b'Q2A1':raise ValueError('not a frame file')
        self.w,self.h,self.fps,n,self.loop=struct.unpack('<5I',self.d[4:24])
        if not(0<self.w<=1024 and 0<self.h<=1024 and 0<self.fps<=90 and 0<n<=2000 and self.loop<n):raise ValueError('bad frame file')
        sizes=struct.unpack('<%dI'%n,self.d[24:24+4*n]);self.at=[24+4*n]
        for s in sizes:self.at.append(self.at[-1]+s)
        if self.at[-1]!=len(self.d):raise ValueError('cut off frame file')
    def index(self,t):
        """Frame at t seconds."""
        n=len(self.at)-1;i=int(t*self.fps)
        if i<n:return i
        if self.loop<n-1:return self.loop+(i-n)%(n-self.loop)
        return min(i%(n+AGAIN*self.fps),n-1)
    def frame(self,i):
        f=zlib.decompress(self.d[self.at[i]:self.at[i+1]])
        if len(f)!=self.w*self.h*4:raise ValueError('bad frame')
        return f
def vr_has_panel(mark='/dev/shm/q2vr.active'):
    """SteamVR's display layer writes its number here while it owns the screens. (The desktop has a connection to the display program too, so that says nothing.)"""
    try:
        with open(mark) as f:return os.path.exists('/proc/%d'%int(f.read().split()[0]))
    except (OSError,ValueError,IndexError):return False
class Rule:
    """What the screen shows: 'vr' (covered, but nothing moves), 'logo' or 'desktop'."""
    def __init__(self,now,auto):self.since=now;self.stopped=None;self.auto=auto;self.was='logo' if auto else 'desktop'
    def step(self,now,state,panel,request=False):
        if panel:self.was='vr';self.stopped=None;self.auto=False;return self.was
        if state=='stopped' and not request and not self.auto:
            if self.stopped is None:self.stopped=now
        else:self.stopped=None
        if self.was=='desktop':
            if self.stopped is None and not self.gaveup(now,state):self.was='logo';self.since=now
            return self.was
        if self.was=='vr':self.was='logo';self.since=now
        if self.stopped is not None and now-self.stopped>HOLD:self.was='desktop';self.failed=None
        elif now-self.since>GIVEUP:self.was='desktop';self.failed=state;self.auto=False
        return self.was
    failed=None
    def gaveup(self,now,state):
        """After giving up, the logo only comes back once something has changed."""
        if self.failed is not None and state==self.failed:return True
        self.failed=None;return False
class Window:
    def __init__(self,name=b':0'):
        x=self.x=C.CDLL('libX11.so.6');P=C.c_void_p;L=C.c_ulong;I=C.c_int;U=C.c_uint
        for f,r,a in (('XOpenDisplay',P,(C.c_char_p,)),('XDefaultScreen',I,(P,)),('XDefaultRootWindow',L,(P,)),('XDisplayWidth',I,(P,I)),('XDisplayHeight',I,(P,I)),
                      ('XDefaultVisual',P,(P,I)),('XDefaultDepth',I,(P,I)),('XDefaultGC',P,(P,I)),('XCreateSimpleWindow',L,(P,L,I,I,U,U,U,L,L)),
                      ('XChangeWindowAttributes',I,(P,L,L,P)),('XMapRaised',I,(P,L)),('XRaiseWindow',I,(P,L)),('XUnmapWindow',I,(P,L)),('XClearWindow',I,(P,L)),('XSync',I,(P,I)),('XStoreName',I,(P,L,C.c_char_p)),
                      ('XCreateImage',P,(P,P,U,I,I,P,U,U,I,I)),('XPutImage',I,(P,L,P,P,I,I,I,I,U,U)),('XFree',I,(P,)),
                      ('XCreateBitmapFromData',L,(P,L,C.c_char_p,U,U)),('XCreatePixmapCursor',L,(P,L,L,P,P,U,U)),('XDefineCursor',I,(P,L,L))):
            g=getattr(x,f);g.restype=r;g.argtypes=a
        self.d=x.XOpenDisplay(name)
        if not self.d:raise OSError('no X server')
        s=x.XDefaultScreen(self.d);self.W=x.XDisplayWidth(self.d,s);self.H=x.XDisplayHeight(self.d,s)
        if x.XDefaultDepth(self.d,s)!=24:raise OSError('the desktop is not 24 bit')
        self.vis=x.XDefaultVisual(self.d,s);self.gc=x.XDefaultGC(self.d,s)
        self.w=x.XCreateSimpleWindow(self.d,x.XDefaultRootWindow(self.d),0,0,self.W,self.H,0,0,0);x.XStoreName(self.d,self.w,b'q3-loading')
        a=(C.c_ubyte*112)();C.cast(C.byref(a,88),C.POINTER(I))[0]=1   # XSetWindowAttributes.override_redirect: openbox leaves it alone
        x.XChangeWindowAttributes(self.d,self.w,1<<9,a)
        b=x.XCreateBitmapFromData(self.d,self.w,b'\0'*8,8,8);c=(C.c_ubyte*16)()   # no mouse pointer over the logo
        x.XDefineCursor(self.d,self.w,x.XCreatePixmapCursor(self.d,b,b,c,c,0,0));self.up=False
    def show(self,on):
        if on!=self.up:(self.x.XMapRaised if on else self.x.XUnmapWindow)(self.d,self.w);self.up=on
        elif on:self.x.XRaiseWindow(self.d,self.w)
        self.x.XSync(self.d,0)
    def clear(self):self.x.XClearWindow(self.d,self.w);self.x.XSync(self.d,0)   # window background pixel 0: pure black
    def put(self,w,h,data,x=None,y=None):
        if x is None:x=(self.W-w)//2
        if y is None:y=(self.H-h)//2
        buf=C.create_string_buffer(data,len(data));im=self.x.XCreateImage(self.d,self.vis,24,2,0,buf,w,h,32,w*4)
        self.x.XPutImage(self.d,self.w,self.gc,im,0,0,x,y,w,h);self.x.XSync(self.d,0);self.x.XFree(im)
def text(path,default=''):
    try:return Path(path).read_text().strip()
    except OSError:return default
def movie():
    try:return Movie('/opt/q3look/loading.q2a')
    except (OSError,ValueError,struct.error) as e:log('no picture: %s'%e);return None
def main():
    try:signal.signal(signal.SIGTERM,lambda *_:sys_exit(0))
    except (ValueError,OSError):pass
    auto=not any(map(os.path.exists,('/var/lib/quest3/novrstart','/var/lib/quest3/nosteam'))) and os.path.exists('/home/steamos/.local/share/Steam/config/loginusers.vdf')   # nobody signed in: Steam's sign-in must be seen
    log('start pid %d auto %s'%(os.getpid(),auto))
    win=None
    try:
        while win is None:
            try:win=Window()
            except OSError:time.sleep(.2)
        log('X display %dx%d'%(win.W,win.H))
        rule=Rule(time.monotonic(),auto and float(text('/proc/uptime','999').split()[0])<120);was=None;film=None;shown=-1;due=0
        while True:
            now=time.monotonic()
            if now>=due:
                due=now+.25
                what=rule.step(now,text('/tmp/q3svr/state','stopped'),vr_has_panel(),os.path.exists('/tmp/q3svr/start'))
                if os.path.exists(TERMINAL):what='desktop'
                if what!=was:
                    log({'vr':'SteamVR has the panel (black)','logo':'Playing the logo','desktop':'Showing the desktop'}[what]+((' (%s)'%rule.failed) if what=='desktop' and rule.failed else ''))
                    set_state('desktop' if what=='desktop' else 'cover')
                    if what=='logo':
                        film=movie();start=now;shown=-1;win.clear()
                    elif what=='vr':film=None;win.clear()   # black until SteamVR lets go
                    win.show(what!='desktop');was=what
                elif what!='desktop':win.show(True)
            if was=='logo' and film:
                i=film.index(now-start)
                if i!=shown:
                    try:
                        win.put(film.w,film.h,film.frame(i));shown=i
                    except (ValueError,zlib.error) as e:log('Frame file: %s'%e);film=None
                time.sleep(.008)
            else:time.sleep(.25)
    except SystemExit:pass
    except Exception as e:log('ERROR %s: %s'%(type(e).__name__,e));raise
    finally:
        set_state('clear')
        if win:
            try:win.show(False)
            except Exception:pass
        log('stop pid %d'%os.getpid())
def sys_exit(code):raise SystemExit(code)
if __name__=='__main__':main()
