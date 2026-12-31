import json
from PIL import Image
I=[Image.open(f'qcap/{m}.png').convert('RGB').split() for m in range(7)]
out=[]
for ch in range(3):
    A=[I[m][ch].load() for m in range(7)]
    for eye in(0,1):
        x0=eye*2064; cx,cy=(1123,964) if eye==0 else (940,951)
        for ax,(p,n,r) in enumerate(((0,1,4),(2,3,5))):
            D=lambda x,y:A[p][x0+x,y]-A[n][x0+x,y]
            def cross(horizontal,line,step=1):
                res=[]; L=2064 if horizontal else 2208
                at=(lambda k:(k,line)) if horizontal else (lambda k:(line,k))
                last=None
                for k in range(2,L-2):
                    x,y=at(k)
                    if A[6][x0+x,y]<120: last=None; continue
                    d=D(x,y)
                    if last is not None and (last<0)!=(d<0):
                        # both sides must reach clear black/white within a few pixels
                        a=max(abs(D(*at(max(0,k-j)))) for j in range(1,9)); b=max(abs(D(*at(min(L-1,k+j)))) for j in range(0,8))
                        if a>90 and b>90 and all((D(*at(k-j))<0)==(last<0) for j in(1,2,3)) and all((D(*at(k+j))<0)==(d<0) for j in(0,1,2)):
                            f=k-1+last/(last-d); q=A[r][x0+x,y]; res.append((f if horizontal else x,y if horizontal else f,d>0,q))
                    last=d
                return res
            # ramp table: brightness of the ramp at known edges, counted out from the middle
            line=cross(ax==0,cy if ax==0 else cx)
            mid=min(range(len(line)),key=lambda i:abs((line[i][0]-cx) if ax==0 else (line[i][1]-cy)))
            tab=[]
            for i,(x,y,up,q) in enumerate(line): tab.append(((i-mid)*(1 if ax==0 else -1)*.05,q,up))
            out.append(dict(ch=ch,eye=eye,ax=ax,tab=tab,mid=line[mid],raw=[c for h in(True,False) for l in range(24,(2208 if h else 2064)-20,24) for c in cross(h,l)]))
            print(ch,eye,ax,'edges',len(out[-1]['raw']),'table',tab[0][:2],tab[mid][:3],tab[-1][:2],'middle edge at',[round(v,1) for v in line[mid][:2]],flush=True)
json.dump(out,open('edges.json','w'))
