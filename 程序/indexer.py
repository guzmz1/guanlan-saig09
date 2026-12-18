"""Compact streaming search. Each photo has four normalized 512-D embeddings."""
import json
import numpy as np
PAGE=50

def schema(con):
    con.executescript("""
        CREATE TABLE IF NOT EXISTS features(id INTEGER PRIMARY KEY REFERENCES photos(id) ON DELETE CASCADE,
            data BLOB NOT NULL, info TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_time ON photos(demo,stamp DESC,id DESC,cam,checked);
        CREATE INDEX IF NOT EXISTS by_cam ON photos(demo,cam COLLATE NOCASE,stamp DESC,id DESC,checked);
        CREATE TABLE IF NOT EXISTS inbox(path TEXT PRIMARY KEY,sig TEXT,status TEXT);
    """)

def compact(v):
    scale=np.maximum(np.abs(v).max(axis=1,keepdims=True),1e-9)/127.
    return scale.astype('<f4').tobytes()+np.rint(v/scale).clip(-127,127).astype('i1').tobytes()

def store(con,key,v,info):
    con.execute('insert or replace into features values(?,?,?)',(key,compact(v),json.dumps(info,separators=(',',':'))))

def where(demo,cam,day,lo,hi,review):
    sql=['p.demo=?'];args=[int(demo)]
    if cam:
        sql.append('p.cam=? collate nocase');args.append(cam)
    if day:
        sql.append('p.stamp>=? and p.stamp<?');args.extend([day,day+'Z'])
    if review:
        sql.append('p.checked=?');args.append(int(review))
    if lo or hi:
        op='or' if lo and hi and lo>hi else 'and'
        sql.append(f"p.stamp<>'' and (substr(p.stamp,12,5)>=? {op} substr(p.stamp,12,5)<=?)")
        args.extend([lo or '00:00',hi or '23:59'])
    return ' and '.join(sql),args

def rank(cur,vec,offset,con,colors,hat):
    # block size keeps the working set independent of the vector corpus
    chunks=[]
    while batch:=cur.fetchmany(2048):
        blob=b''.join(r[1] for r in batch)
        raw=np.frombuffer(blob,dtype='u1').reshape(len(batch),2064)
        scales=raw[:,:16].view('<f4')
        mat=raw[:,16:].view('i1').reshape(-1,4,512)
        sim=np.einsum('ijk,k->ij',mat,vec,dtype=np.float32)*scales
        best=sim.argmax(axis=1)
        scores=sim[:,0]*.37+sim.max(axis=1)*.63
        chunks.append((np.fromiter((r[0] for r in batch),dtype=np.int64),scores,best))
    if not chunks:return [],{},0
    ids,scores,views=[np.concatenate(x) for x in zip(*chunks)]
    if colors or hat:
        # Re-rank a fixed shortlist so changing pages never reorders candidates.
        top=np.argsort(-scores,kind="stable")[:160]
        keys=ids[top].tolist()
        info={r[0]:json.loads(r[1]) for r in con.execute("select id,info from features where id in ("+",".join("?"*len(keys))+")",keys)}
        for j in top:
            obj=info[ids[j]]
            if hat:
                kind,color,weight=hat
                options=obj.get('hats',[])
                if options:
                    def affinity(entry):
                        k,values,swatch=entry
                        delta=max(values) if kind==1 else values[kind-2]
                        left,top_,right,bottom=obj['boxes'][k]
                        delta-=.035*max(0,1-(bottom-top_)/.6)
                        if color>=0:
                            delta+=.09*min(swatch[color]/40,1.)
                        return delta
                    winner=max(options,key=affinity)
                    k=winner[0]
                    delta=affinity(winner)
                    scores[j]+=weight*np.clip(delta*.96,-.06,.14)
                    if delta>-.025:views[j]=k
                else:scores[j]-=.055*weight
            values=obj.get('colors',[])
            if not values:continue
            def bonus(c):
                return sum((.046 if k==0 else .028)*min(1.,c[k][color]/43) for k,color in colors)
            vi=views[j]-1
            if 0<=vi<len(values):scores[j]+=bonus(values[vi])
            elif vi<0:scores[j]+=.75*max(map(bonus,values))
    order=np.lexsort((-ids,-scores))[offset:offset+PAGE]
    return ids[order].tolist(),dict(zip(ids[order].tolist(),views[order].tolist())),len(ids)

def lookup(con,vec,demo,cam='',day='',lo='',hi='',review='',offset=0,colors=(),hat=False):
    sql,args=where(demo,cam,day,lo,hi,review)
    cams=[r[0] for r in con.execute('select distinct cam from photos where demo=? order by cam collate nocase',(demo,))]
    counts=dict(con.execute('select demo,count(*) from photos group by demo'))
    if vec is None:
        total=con.execute('select count(*) from photos p where '+sql,args).fetchone()[0]
        keys=[r[0] for r in con.execute('select id from photos p where '+sql+' order by stamp desc,id desc limit ? offset ?',args+[PAGE,offset])]
        views={}
    else:
        cur=con.execute('select f.id,f.data from photos p join features f on p.id=f.id where '+sql,args)
        keys,views,total=rank(cur,vec,offset,con,colors,hat)
    entries={}
    if keys:
        cols='p.id,p.demo,p.stamp,p.source,p.cam,p.checked,f.info'
        for r in con.execute(f"select {cols} from photos p left join features f on p.id=f.id where p.id in ("+','.join('?'*len(keys))+')',keys):
            item=dict(r);info=json.loads(item.pop('info') or '{}')
            idx=views.get(r['id'],0)
            item.update(dark=info.get('dark',False),objects=info.get('objects',0),box=info['boxes'][idx] if idx else None)
            entries[r['id']]=item
    return dict(rows=[entries[k] for k in keys if k in entries],total=total,offset=offset,cams=cams,counts=counts)
