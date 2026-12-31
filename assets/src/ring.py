"""ring.py: the loading picture, in the two forms the two stages of the start need. Drawn here; letters: Aileron (CC0), which comes with Pillow.
 loading.q2a  for the cover over the desktop (frames for /opt/q3look/loading.py)
 ring.h       for picture.c in the start image (ring, title and small letters as brightness)"""
import math,struct,zlib,pathlib
from PIL import Image,ImageDraw,ImageFont
HERE=pathlib.Path(__file__).resolve().parent; BASE,HEAD=(30,40,58),(150,214,255); STEPS=64
def tail(a):                                     # a: how far behind the head, 0..255
    return max(0.0,1-a/190)**2.2 if a<250 else (a-250)/6
def soft(a): return max(0.0,1-a/190)**2.2 if a<226 else (lambda t:t*t*(3-2*t))((a-226)/30)      # the glow runs ahead a little
TAIL=[tail(a) for a in range(256)]; SOFT=[soft(a) for a in range(256)]
def ring(R,w,glow):                              # per pixel: ring, glow, angle
    n=int(R+w/2+glow*2.4)*2; out=[]
    for y in range(n):
        for x in range(n):
            dx,dy=x-n/2+.5,y-n/2+.5; r=math.hypot(dx,dy)
            out.append((min(1,max(0,w/2+.5-abs(r-R))),math.exp(-((r-R)/glow)**2)*.42*min(1,max(0,(n/2-r)/(glow*.5))),int(math.atan2(dx,-dy)/2/math.pi*256)&255))
    return n,out
def words(text,size,spread=0):
    f=ImageFont.load_default(size=size); w=int(sum(f.getlength(c)+spread for c in text))+4; q=Image.new("L",(w,int(size*1.35)),0); d=ImageDraw.Draw(q); x=2
    for c in text: d.text((x,0),c,font=f,fill=255); x+=f.getlength(c)+spread
    return q
def film():
    n,px=ring(96,9,22); title=words("SteamOS",52,2); W,H=max(n,title.width)+8,n+30+title.height; t=title.load(); frames=[]
    for s in range(STEPS+20):                    # the first 20 fade in, then it goes round
        show=min(1,(s+1)/20); head=s*256//STEPS; b=bytearray(W*H*4); left=(W-n)//2
        for i,(c,g,a) in enumerate(px):
            if c or g>.004:
                k=TAIL[(head-a)&255]; m=SOFT[(head-a)&255]; at=((i//n)*W+left+i%n)*4
                for j in range(3): b[at+2-j]=min(255,int((c*(BASE[j]+(HEAD[j]-BASE[j])*k)+g*HEAD[j]*m*(1-c))*show))
        for y in range(title.height):
            for x in range(title.width):
                if t[x,y]:
                    at=((n+30+y)*W+(W-title.width)//2+x)*4; v=int(t[x,y]*.92*show); b[at:at+3]=bytes((v,v,v))
        frames.append(bytes(b))
    z=[zlib.compress(f,9) for f in frames]
    (HERE/"loading.q2a").write_bytes(b"Q2A1"+struct.pack("<5I",W,H,30,len(z),20)+struct.pack("<%dI"%len(z),*map(len,z))+b"".join(z))
    q=[Image.frombytes("RGB",(W,H),frames[i],"raw","BGRX") for i in (5,30,45,75)]; sheet=Image.new("RGB",(W*4,H))
    for i,f in enumerate(q): sheet.paste(f,(i*W,0))
    sheet.save(HERE/"loading.png"); print("film",W,H,len(frames),"frames",sum(map(len,z)),"bytes"); return n
def array(name,kind,values):
    return f"static const {kind} {name}[] = {{\n"+"\n".join("\t"+",".join(map(str,values[i:i+32]))+"," for i in range(0,len(values),32))+"\n};\n"
def header():
    Z=1412/964.2; n,px=ring(96*Z,9*Z,22*Z); title=words("SteamOS",round(52*Z),2*Z); out=[f"/* Made by usb/look/ring.py. Letters: Aileron (CC0). */\nenum {{ RING = {n}, TITLE_W = {title.width}, TITLE_H = {title.height}, TITLE_TOP = {round(30*Z)}, STEPS = {STEPS}, "]
    f=ImageFont.load_default(size=40); hh=54; wide=[max(1,math.ceil(f.getlength(chr(c)))) for c in range(32,127)]; at=[0]; atlas=[]
    for c,w in zip(range(32,127),wide):
        q=Image.new("L",(w,hh),0); ImageDraw.Draw(q).text((0,0),chr(c),font=f,fill=255); atlas+=q.tobytes(); at.append(len(atlas))
    out[0]+=f"LETTER_H = {hh} }};\n"
    out+=[array("ring_line","unsigned char",[round(c*255) for c,_,_ in px]),array("ring_glow","unsigned char",[round(g*255) for _,g,_ in px]),array("ring_angle","unsigned char",[a for _,_,a in px]),array("ring_tail","unsigned char",[round(v*255) for v in TAIL]),array("ring_soft","unsigned char",[round(v*255) for v in SOFT]),
          array("title","unsigned char",list(title.tobytes())),array("letter_at","int",at),array("letter_wide","unsigned char",wide),array("letters","unsigned char",atlas)]
    (HERE/"ring.h").write_text("".join(out),newline="\n"); print("header: ring",n,"title",title.size,"letters",len(atlas))
film(); header()
