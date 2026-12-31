#!/usr/bin/python3
"""Room around SteamVR's menus. background_set.py [PICTURE | off]: changes it at once in the running SteamVR, which remembers it. Run as steamos."""
import ctypes as c,sys,glob,os
want=sys.argv[1] if len(sys.argv)>1 else "/opt/q3look/background.png"
lib=c.CDLL("/opt/steamvr/bin/linuxarm64/libopenvr_api.so" if os.path.exists("/opt/steamvr/bin/linuxarm64/libopenvr_api.so") else (glob.glob("/opt/steamvr/**/libopenvr_api.so",recursive=True)+glob.glob("/usr/lib/libopenvr_api.so*"))[0])
e=c.c_int(); lib.VR_InitInternal2(c.byref(e),2,None)
if e.value: sys.exit("SteamVR does not answer: %d"%e.value)
lib.VR_GetGenericInterface.restype=c.c_void_p; t=lib.VR_GetGenericInterface(b"FnTable:IVRSettings_003",c.byref(e))
if not t: sys.exit("no settings")
t=c.cast(t,c.POINTER(c.c_void_p)); s=c.c_char_p; i=c.c_int32; f=lambda i,*a:c.CFUNCTYPE(None,*a)(t[i]); err=lambda:c.byref(c.c_int()); S=b"steamvr"
if want=="off":
    for k in (b"background",b"backgroundUseDomeProjection",b"backgroundCameraHeight",b"backgroundDomeRadius",b"showFloor",b"environmentMode",b"showGridCircles",b"gridColor"): f(10,s,s,c.c_void_p)(S,k,err())
else:
    f(1,s,s,c.c_bool,c.c_void_p)(S,b"showFloor",False,err()); f(1,s,s,c.c_bool,c.c_void_p)(S,b"backgroundUseDomeProjection",True,err()); f(3,s,s,c.c_float,c.c_void_p)(S,b"backgroundCameraHeight",1.6,err()); f(3,s,s,c.c_float,c.c_void_p)(S,b"backgroundDomeRadius",12.0,err()); f(1,s,s,c.c_bool,c.c_void_p)(S,b"showGridCircles",False,err()); f(4,s,s,s,c.c_void_p)(S,b"gridColor",b"#00000000",err())   # as a dome: only then no lines on the floor
    f(2,s,s,i,c.c_void_p)(S,b"environmentMode",int(os.environ.get("MODE","0")),err()); f(4,s,s,s,c.c_void_p)(S,b"background",want.encode(),err())
lib.VR_ShutdownInternal(); print("set",want)
