"""YOLOX-Tiny ROI proposals, on-device only."""
from pathlib import Path
import numpy as np
import onnxruntime as ort
from PIL import Image,ImageFilter
import re

class Regions:
    def __init__(self):
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=3
        self.session=ort.InferenceSession(str(Path(__file__).parent/'models/yolox_tiny.onnx'),opts,providers=['CPUExecutionProvider'])
        self.name=self.session.get_inputs()[0].name
        self.grid=np.concatenate([np.indices((416//s,416//s))[::-1].reshape(2,-1).T for s in (8,16,32)])
        self.stride=np.concatenate([np.full(((416//s)**2,1),s,np.float32) for s in (8,16,32)])
    def proposals(self,im):
        w,h=im.size
        r=416/max(w,h)
        a=np.full((416,416,3),114,np.float32)
        size=(max(1,int(w*r)),max(1,int(h*r)))
        a[:size[1],:size[0]]=np.asarray(im.resize(size,Image.Resampling.BILINEAR))[:,:,::-1]
        z=self.session.run(None,{self.name:a.transpose(2,0,1)[None].copy()})[0][0]
        labels=np.argmax(z[:,5:],axis=1)
        score=z[:,4]*np.max(z[:,5:],axis=1)
        mid=(z[:,:2]+self.grid)*self.stride/r
        wh=np.exp(z[:,2:4])*self.stride/r
        selected=[];people=[]
        priority=score*(.62+.38*np.minimum(1,np.sqrt((wh[:,0]*wh[:,1])/(w*h))/.4))
        for i in np.argsort(-priority)[:300]:
            if score[i]<.23:continue
            if labels[i] not in (0,1,2,3,5,7):continue
            x,y=np.maximum(0,mid[i]-wh[i]/2)
            u,v=np.minimum([w,h],mid[i]+wh[i]/2)
            if u-x<12 or v-y<18:continue
            area=(u-x)*(v-y)
            if area>w*h*.88:continue
            def overlap(b):
                x1,y1,x2,y2=b
                inter=max(0,min(u,x2)-max(x,x1))*max(0,min(v,y2)-max(y,y1))
                return inter/(area+(x2-x1)*(y2-y1)-inter)
            if any(overlap(b)>.44 for b in selected):continue
            selected.append((x,y,u,v));people.append(bool(labels[i]==0))
            if len(selected)==3:break
        return selected,people
    def views(self,im):
        w,h=im.size
        lum=np.asarray(im.resize((72,72)).convert('L')).mean()
        dark=lum<76
        if dark:
            gamma=max(.48,lum/100)
            table=[round(255*(x/255)**gamma) for x in range(256)]
            im=im.point(table*3)
        im=im.filter(ImageFilter.UnsharpMask(radius=1.5,percent=55,threshold=6))
        boxes=[(0,0,w,h)]
        proposals,people=self.proposals(im)
        for x,y,u,v in proposals:
            dx=max(.18*(u-x),(.63*(v-y)-(u-x))/2)
            dy=.08*(v-y)
            boxes.append((max(0,int(x-dx)),max(0,int(y-dy)),min(w,int(u+dx)),min(h,int(v+dy))))
        if w/h>=1.2:
            edge=min(w,round(.96*h))
            boxes.extend((x,0,x+edge,h) for x in [(w-edge)//2,0,w-edge])
        else:
            boxes.extend([(w//8,h//8,w-w//8,h-h//8),(0,0,w,round(.7*h)),(0,round(.3*h),w,h)])
        meta={'dark':bool(dark),'objects':len(proposals),'boxes':[[round(a/b,5) for a,b in zip(box,(w,h,w,h))] for box in boxes[:4]]}
        meta['colors']=[swatches(im.crop(b)) for b in boxes[1:len(proposals)+1]]
        extras=[]
        for i,(x,y,u,v) in enumerate(proposals):
            if not people[i] or v-y<39:continue
            center=(x+u)/2
            side=max((v-y)*.43,(u-x)*.73)
            crop=(int(max(0,center-side/2)),int(max(0,y-.055*(v-y))),int(min(w,center+side/2)),int(min(h,y+side*.86)))
            extras.append((i+1,np.asarray(im.resize((224,224),Image.Resampling.BICUBIC,box=crop))))
        return [np.asarray(im.resize((224,224),Image.Resampling.BICUBIC,box=b)) for b in boxes[:4]],meta,extras

def prompts(q):
    # Contrast the described clothing/bag combination against swapped colours.
    texts=[q,'一张'+q+'的照片']
    weights=[.75,.25]
    pat=r'([红黄蓝绿黑白灰紫橙粉棕])色?(?:的)?(?:上衣|衣服|外套|夹克|短袖|大衣|卫衣|T恤|衣).*?([红黄蓝绿黑白灰紫橙粉棕])色?(?:的)?(?:双肩包|背包|书包|包)'
    m=re.search(pat,q,re.I)
    if m and m[1]!=m[2]:
        a,b=m.groups()
        texts.extend([f'一个穿着{a}色上衣的人',f'{b}色的双肩背包',f'穿{b}色衣服背{a}色背包的人'])
        weights=[.72,.22,.33,.14,-.41]
    return texts,np.array(weights,np.float32)

PALETTE='红黄蓝绿黑白灰紫橙粉棕'
def swatches(im):
    # Coarse, overlapping anatomical zones. Only used as a soft ranking signal.
    a=np.asarray(im.resize((48,72)).convert('HSV'),np.float32)
    h,s,v=a[:,:,0]*360/255,a[:,:,1]/255,a[:,:,2]/255
    sat=(s>.32)&(v>.17)
    masks=np.stack([sat&((h<17)|(h>340)),sat&(h>=40)&(h<70),sat&(h>180)&(h<256),
        sat&(h>=70)&(h<=180), (v<.36)&(s<.58), (v>.68)&(s<.23),
        (v>=.36)&(v<=.68)&(s<.25),sat&(h>=256)&(h<305),sat&(h>=17)&(h<40),
        (h>=305)&(v>.54)&(s>.17),sat&(h>10)&(h<40)&(v<.62)])
    sleeves=np.concatenate([masks[:,18:36,10:18],masks[:,18:36,30:38]],axis=2)
    bag=masks[:,20:38,18:30]
    return np.rint(np.array([sleeves.mean((1,2)),bag.mean((1,2))])*100).astype(int).tolist()

def conditions(q):
    out=[]
    for i,what in enumerate([r'(?:上衣|外套|夹克|短袖|大衣|卫衣|T恤|衬衫|衣服|衣)',r'(?:双肩包|背包|书包)']):
        m=re.search('(['+PALETTE+'])色?的?'+what,q,re.I)
        if m:out.append((i,PALETTE.index(m[1])))
    return out

