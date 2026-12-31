#!/usr/bin/python3
"""Shows the terminal as a panel in VR. It is a window on the desktop behind SteamVR, whose picture is the file Xvfb_screen0. Runs as long as the terminal."""
import ctypes as c,os,struct,subprocess,re,sys,time,mmap
LIB="/opt/steamvr/bin/linuxarm64/libopenvr_api.so"; SCREEN="/tmp/q3sfb/Xvfb_screen0"; FLAG="/run/q3terminal"; WIDE,FAR=1.3,1.5; u64,u32,i32,flt,s=c.c_uint64,c.c_uint32,c.c_int,c.c_float,c.c_char_p
class Pose(c.Structure): _fields_=[("m",flt*12),("v",flt*3),("av",flt*3),("res",i32),("valid",c.c_bool),("conn",c.c_bool)]
def window():
    """The terminal's place on the desktop: x, y, width, height."""
    t=subprocess.run(["xwininfo","-root","-tree"],capture_output=True,text=True,timeout=5).stdout
    m=re.search(r'\("q3terminal" "XTerm"\)\s+(\d+)x(\d+)\S*\s+\+(-?\d+)\+(-?\d+)',t); return m and (int(m[3]),int(m[4]),int(m[1]),int(m[2]))
class Screen:
    def __init__(z):
        with open(SCREEN,"rb") as f: z.m=mmap.mmap(f.fileno(),0,prot=mmap.PROT_READ)
        h=struct.unpack(">25I",z.m[:100]); z.start=h[0]+h[19]*12; z.w,z.h,z.line=h[4],h[5],h[12]
        if h[11]!=32: raise OSError("the desktop is not 32 bit")
    def cut(z,x,y,w,h):
        x0,y0=max(0,x),max(0,y); w,h=min(x+w,z.w)-x0,min(y+h,z.h)-y0
        if w<1 or h<1: return None
        a=b"".join(z.m[z.start+r*z.line+x0*4:z.start+r*z.line+(x0+w)*4] for r in range(y0,y0+h)); return w,h,a
def rgba(a):                                     # the desktop counts blue, green, red
    o=bytearray(b"\xff")*len(a); o[0::4],o[1::4],o[2::4]=a[2::4],a[1::4],a[0::4]; return bytes(o)
def ahead(m):
    """Straight ahead of the head and upright."""
    n=lambda v:[k/sum(q*q for q in v)**.5 for k in v]; x3=lambda a,b:[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    z=[m[2],m[6],m[10]]; x=x3((0,1,0),z); x=n(x if sum(k*k for k in x)>.01 else [m[0],m[4],m[8]]); y=x3(z,x); p=[m[3+4*i]-FAR*z[i] for i in range(3)]
    return [v for i in range(3) for v in (x[i],y[i],z[i],p[i])]
def show():
    lib=c.CDLL(LIB); e=i32(); lib.VR_InitInternal2(c.byref(e),2,None)
    if e.value: return
    lib.VR_GetGenericInterface.restype=c.c_void_p; lib.VR_GetGenericInterface.argtypes=[s,c.POINTER(i32)]
    def table(*names):
        for n in names:
            e=i32(); p=lib.VR_GetGenericInterface(b"FnTable:"+n,c.byref(e))
            if p and not e.value: return n,c.cast(p,c.POINTER(c.c_void_p))
        raise OSError("SteamVR has other interfaces: %s"%names[0])
    try:
        name,t=table(b"IVROverlay_028",b"IVROverlay_029",b"IVROverlay_027"); _,system=table(b"IVRSystem_026",b"IVRSystem_023",b"IVRSystem_022")
        at=lambda i:i+(i>44)+(i>66) if name.endswith(b"9") else i-(i>1)-(i>35) if name.endswith(b"7") else i
        f=lambda i,*a:c.CFUNCTYPE(i32,*a)(t[at(i)]); h=u64()
        def ok(what,x):
            if x: raise OSError("%s: %d"%(what,x))
        ok("create",f(1,s,s,c.POINTER(u64))(b"q3.terminal",b"Terminal",c.byref(h))); ok("width",f(22,u64,flt)(h,WIDE)); f(20,u64,u32)(h,90)
        poses=c.CFUNCTYPE(None,i32,flt,c.POINTER(Pose),u32)(system[12 if _==b"IVRSystem_026" else 11]); up=False; old=None; screen=Screen(); raw=f(62,u64,c.c_void_p,u32,u32,u32)
        while os.path.exists("/tmp/q3svr/pid") and os.path.exists(FLAG):
            w=window(); got=w and screen.cut(*w)
            if got and got!=old: b=rgba(got[2]); ok("picture",raw(h,c.cast(c.c_char_p(b),c.c_void_p),got[0],got[1],4)); old=got
            if got and not up:
                p=(Pose*1)(); poses(1,0.,p,1)
                if p[0].valid: ok("place",f(33,u64,i32,c.POINTER(flt))(h,1,(flt*12)(*ahead(list(p[0].m))))); ok("show",f(43,u64)(h)); up=True; print("shown",got[:2],flush=True)
            time.sleep(.2)
    finally: lib.VR_ShutdownInternal()
if __name__=="__main__":
    while os.path.exists(FLAG):
        if os.path.exists("/tmp/q3svr/pid"):
            try: show()
            except Exception as x: print(type(x).__name__,x,flush=True)
        time.sleep(2)
