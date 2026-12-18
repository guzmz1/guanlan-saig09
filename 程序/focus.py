"""Multiscale object proposals for local retrieval. No identity or tracking."""
import numpy as np
from PIL import Image, ImageOps
from dataclasses import dataclass
from math import log

@dataclass
class Target:
    label:int
    conf:float
    xyxy:tuple

def overlap(a,b):
    x,y,r,s=a;u,v,w,z=b
    inter=max(0,min(w,r)-max(x,u))*max(0,min(s,z)-max(y,v))
    return inter/max((r-x)*(s-y)+(w-u)*(z-v)-inter,1e-6)

def scan(detector,im):
    w,h=im.size
    if w<32 or h<32:return []
    # Image plus overlapping tiles, in local image coordinates
    windows=[(0,0,w,h)]
    if max(w,h)>=640:
        ww=min(w,max(384,round(w*.43)));hh=min(h,max(384,round(h*.67)))
        windows.extend((x,y,x+ww,y+hh) for x in sorted({0,(w-ww)//2,w-ww}) for y in sorted({0,h-hh}))
    found=[]
    for left,top,right,bottom in windows:
        sub=im.crop((left,top,right,bottom));sw,sh=sub.size
        scale=416/max(sw,sh)
        a=np.full((416,416,3),114,np.float32)
        size=(max(1,int(sw*scale)),max(1,int(sh*scale)))
        a[:size[1],:size[0]]=np.asarray(sub.resize(size,Image.Resampling.BILINEAR))[:,:,::-1]
        z=detector.session.run(None,{detector.name:a.transpose(2,0,1)[None].copy()})[0][0]
        labels=np.argmax(z[:,5:],axis=1)
        score=z[:,4]*np.max(z[:,5:],axis=1)
        mid=(z[:,:2]+detector.grid)*detector.stride/scale
        wh=np.exp(z[:,2:4])*detector.stride/scale
        for i in np.argsort(-score)[:160]:
            label=int(labels[i]);conf=float(score[i])
            if conf<.115:break
            if label not in (0,1,2,3,5,7,15,16,24,25,26,28):continue
            if conf<.19 and label not in (1,3):continue
            x,y=np.maximum(0,mid[i]-wh[i]/2)
            u,v=np.minimum([sw,sh],mid[i]+wh[i]/2)
            if u-x<9 or v-y<14:continue
            if (x<2 and left>0) or (u>sw-2 and right<w) or (y<2 and top>0) or (v>sh-2 and bottom<h):conf*=.55
            if conf<.11:continue
            found.append(Target(label,conf,tuple(map(int,(left+x,top+y,left+u,top+v)))))
    out=[]
    for item in sorted(found,key=lambda x:-x.conf):
        if any(overlap(item.xyxy,t.xyxy)>.45 and (item.label==t.label or item.label in (1,3) and t.label in (1,3)) for t in out):continue
        out.append(item)
        if len(out)>=70:break
    return out

LABELS={0:'行人',1:'自行车',2:'轿车',3:'两轮车',5:'客车',7:'货车',15:'猫',16:'狗',24:'背包',25:'伞',26:'提包',28:'行李箱'}
def find_regions(det,im):
    w,h=im.size
    ds=scan(det,im)
    results=[]
    people=[d for d in ds if d.label==0]
    for d in ds:
        x,y,u,v=d.xyxy
        bw,bh=u-x,v-y
        pair=0.
        if d.label in (1,3):
            # Upper-body placement relative to wheelbase, not just same-image presence.
            for other in people:
                l,t,r,b=other.xyxy
                cx=(l+r)/2
                if not (x-bw*.12<cx<u+bw*.12 and t<y+.31*bh and b>y-.1*bh and b<v+bh*.29):continue
                if b-t>2.8*bh or b-t<bh*.38:continue
                pair=max(pair,min(d.conf,other.conf))
            rect=(x-.36*bw,y-1.1*bh,u+.36*bw,v+.22*bh)
        else:
            pad=max(bw,bh)*.19
            rect=(x-pad,y-pad,u+pad,v+pad)
        a,b,c,e=rect
        rect=(max(0,int(a)),max(0,int(b)),min(w,int(c)),min(h,int(e)))
        priority=d.conf*(.75+.25*min(1,max(bw,bh)/100))+.43*bool(d.label in (1,3,16,25,28))+.6*pair
        results.append((priority,d.label,rect,d.conf,pair))
    tiles=[]
    counts={}
    for _,k,box,conf,pair in sorted(results,reverse=True):
        if counts.get(k,0)>=(6 if k==0 else 3):continue
        if any(overlap(box,o['abs'])>.76 for o in tiles):continue
        counts[k]=counts.get(k,0)+1
        tiles.append(dict(k=k,abs=box,conf=round(conf,3),pair=round(pair,3)))
        if len(tiles)>=12:break
    for obj in tiles:
        obj['box']=[round(n/s,5) for n,s in zip(obj['abs'],(w,h,w,h))]
    return tiles

def embed(det,model,images,infos):
    crops=[];loc=[]
    for im,info in zip(images,infos):
        targets=find_regions(det,im)
        info['targets']=targets
        for t in targets:
            crops.append(np.asarray(im.resize((224,224),Image.Resampling.BICUBIC,box=t.pop('abs'))))
            loc.append(info)
    if crops:
        vectors=np.concatenate([model.visual(crops[i:i+12]) for i in range(0,len(crops),12)])
        for meta,vec in zip(loc,vectors):
            meta.setdefault('vectors',[]).append(vec)

def init(con):
    con.execute('create table if not exists detail(id integer primary key references photos(id) on delete cascade,vectors blob)')
def save(con,key,meta):
    if vs:=meta.pop('vectors',None):
        mat=np.rint(np.stack(vs)*400).clip(-127,127).astype('i1')
        con.execute('insert into detail values(?,?)',(key,mat.tobytes()))

import re
def intent(q):
    if re.search('外卖|配送|送餐|快递|送货',q):return 'delivery'
    if re.search('骑|蹬|骑行',q):
        if re.search('自行车|单车|脚踏车|山地车',q):return 'bicycle'
        return 'rider'
    return 'general'

def rerank(con,rows,q,vec):
    if not rows:return []
    keys=[v['id'] for v in rows]
    import json
    d={r[0]:(json.loads(r[1]),np.frombuffer(r[2],'i1').reshape(-1,512)) for r in con.execute(
        'select f.id,f.info,d.vectors from features f join detail d on f.id=d.id where f.id in ('+','.join('?'*len(keys))+')',keys)}
    kind=intent(q)
    out=[]
    for rank,row in enumerate(rows):
        key=row['id']
        # Base language match remains a fallback for scenes and missed detections.
        prior=1/(1+.19*rank)
        best=-1.;sel=None
        for target,x in zip(d[key][0]['targets'],d[key][1]) if key in d else []:
            k=target['k'];pair=target['pair']
            affinity=float(x@vec/400)
            value=affinity
            if kind!='general':
                if k in (1,3):
                    value+=.025*target['conf']+.10*pair
                    if kind=='bicycle':value+=.07 if k==1 else -.036
                    if kind=='delivery':value+=.042 if k==3 else .002
                elif k==0:value-=.03
                else:value-=.11
            if value>best:best,sel=value,target
        if kind=='general':
            score=prior
            if re.search('自行车|单车|脚踏车',q) and key in d:
                cycles=[t for t in d[key][0]['targets'] if t['k']==1 and t['conf']>.38]
                if cycles:
                    score+=.32+(.36 if len(cycles)>=2 and re.search('一排|很多|多辆|共享',q) else 0)
                    row['box']=cycles[0]['box']
        else:
            score=.27*prior+2.4*max(-.1,best-.18)
        region=sel['box'] if sel and kind!='general' else row.get('box')
        row['box']=region
        if kind!='general' and sel and sel['k'] in (1,3):
            row['hint']=LABELS[sel['k']]+('与行人位置重合' if sel['pair'] else '区域，需确认是否有人')
        else:row['hint']='局部候选' if region else '整图候选'
        out.append([score,row])
    return sorted(out,key=lambda item:-item[0])

