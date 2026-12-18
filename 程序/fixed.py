"""Fixed-view background estimation. Uses no identity or tracking information."""
import io,re
import numpy as np
from scipy import ndimage
from PIL import Image
W,H=160,96
def sample(im):
    gray=np.asarray(im.resize((W,H),Image.Resampling.BILINEAR).convert('L'),np.float32)
    return gray-np.median(gray)

def compatible(src,other):
    # A few matching colours alone do not establish a shared view.
    a=src[8:-8,4:-4];b=other[8:-8,4:-4]
    if min(a.std(),b.std())<9:return False
    if np.mean(np.abs(a-b)<17)<.71:return False
    ca=np.clip(a,-65,65);cb=np.clip(b,-65,65)
    return np.mean(ca*cb)>.69*np.sqrt(np.mean(ca*ca)*np.mean(cb*cb))

def changed(src,refs):
    if len(refs)<2:return []
    bg=np.median(np.stack(refs+[src]),axis=0)
    mask=np.abs(src-bg)>28
    mask[:7]=False;mask[-7:]=False;mask[:,:3]=False;mask[:,-3:]=False
    if mask.mean()>.24:return []
    blob=ndimage.maximum_filter(mask,size=(4,4))
    groups,count=ndimage.label(blob)
    rects=[]
    for i,(sy,sx) in enumerate(ndimage.find_objects(groups),1):
        n=np.count_nonzero(mask[sy,sx]&(groups[sy,sx]==i))
        if n<12:continue
        x,y,u,v=sx.start,sy.start,sx.stop,sy.stop
        dx=max(2,(u-x)*.14);dy=max(2,(v-y)*.14)
        rects.append((n,[max(0,(x-dx)/W),max(0,(y-dy)/H),min(1,(u+dx)/W),min(1,(v+dy)/H)]))
    return [box for n,box in sorted(rects,reverse=True)[:3]]

def load(con,key):
    with Image.open(io.BytesIO(con.execute('select thumb from photos where id=?',(key,)).fetchone()[0])) as im:
        return im.convert('RGB')

def compare(con,items,q,vec,model):
    groups={}
    for _,row in items:
        groups.setdefault((row['demo'],row['cam']),[]).append(row)
    matched=0;changes=0
    inputs=[];links=[]
    for (demo,cam),rows in groups.items():
        # Same camera only, including neighbours outside the user's query time.
        ids=[r[0] for r in con.execute('select id from photos where demo=? and cam=? collate nocase order by stamp desc,id desc limit 24',(demo,cam))]
        if len(ids)<3:continue
        samples={}
        for k in set(ids+[r['id'] for r in rows]):
            im=load(con,k)
            samples[k]=(sample(im),im.width/im.height)
        for row in rows:
            key=row['id'];a,ratio=samples[key]
            refs=[samples[k][0] for k in ids if k!=key and abs(samples[k][1]/ratio-1)<.04 and compatible(a,samples[k][0])]
            if len(refs)<2:continue
            matched+=1
            row['referenceCount']=len(refs)
            boxes=changed(a,refs)
            row['changes']=len(boxes)
            if not boxes:continue
            changes+=1
            im=load(con,key)
            for box in boxes:
                px=tuple(int(n*m) for n,m in zip(box,(im.width,im.height,im.width,im.height)))
                inputs.append(np.asarray(im.resize((224,224),Image.Resampling.BICUBIC,box=px)))
                links.append((row,box))
    if inputs:
        scores=np.concatenate([model.visual(inputs[j:j+12]) for j in range(0,len(inputs),12)])@vec
        # Use changed areas only as additional evidence, never reject a static match.
        for (row,box),score in zip(links,scores):
            if score>row.get('_similarity',-1):
                row['_similarity']=float(score)
                row['changeBox']=box
    stationary=bool(re.search('停放|停着|静止|固定|路边停|停靠|一排|停在',q))
    for item in items:
        row=item[1]
        if 'referenceCount' not in row:continue
        sim=row.pop('_similarity',None)
        if sim is None or stationary:continue
        # Both the subject and change rectangle must overlap for a motion bonus.
        a,b,c,d=row['changeBox']
        region=row.get('box')
        if region:
            x,y,u,v=region
            inter=max(0,min(c,u)-max(a,x))*max(0,min(d,v)-max(b,y))
            coverage=inter/max(.0001,min((c-a)*(d-b),(u-x)*(v-y)))
        else:coverage=0
        item[0]+=float(np.clip((sim-.18)*2.7,0,.36))+.10*min(1,coverage)
        if not region and sim>.23:row['box']=row['changeBox']
    return matched,changes
