from pathlib import Path
import os, time, io, sqlite3, zipfile, threading, hashlib, traceback, re
from datetime import datetime
from contextlib import contextmanager, asynccontextmanager
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageFont
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Response, Request
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from query import parse,metadata,byname
import indexer, json, focus, fixed, adapter
from types import SimpleNamespace
from contextlib import ExitStack
ROOT=Path(__file__).resolve().parent
DB=Path(os.getenv('GL_DB',str(ROOT/'library.db')))
model=None
ocr=None
state={'status':'正在启动','device':'','ready':False}
lock=threading.Lock()
Image.MAX_IMAGE_PIXELS=36000000

@contextmanager
def db():
    con=sqlite3.connect(DB,timeout=25)
    con.row_factory=sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    try:
        with con:yield con
    finally:con.close()

def jpeg(im):
    s=io.BytesIO()
    im.save(s,'JPEG',quality=94,subsampling=0)
    return s.getvalue()

def pack(im):
    full=jpeg(im)
    thumb=im.copy()
    thumb.thumbnail((630,430))
    return full,jpeg(thumb)

def init():
    with db() as con:
        con.execute('PRAGMA journal_mode=WAL')
        con.execute('''CREATE TABLE IF NOT EXISTS photos(
            id INTEGER PRIMARY KEY AUTOINCREMENT, demo INTEGER, cam TEXT, stamp TEXT, source TEXT,
            checked INTEGER DEFAULT 0, pic BLOB, thumb BLOB, digest TEXT UNIQUE)''')
        indexer.schema(con)
        focus.init(con)
        if con.execute('select count(*) from photos where demo=1').fetchone()[0]:return
        if not (ROOT/'demo.png').is_file():return
        sheet=Image.open(ROOT/'demo.png').convert('RGB')
        font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',11) if Path('C:/Windows/Fonts/msyh.ttc').is_file() else ImageFont.load_default()
        hours=[15,9,14,16,10,11,8,17,12,16,15,18,13,7,14,17]
        for i,h in enumerate(hours):
            x=i%4*384;y=i//4*256
            im=sheet.crop((x+2,y+2,x+382,y+254))
            d=ImageDraw.Draw(im)
            d.rounded_rectangle((5,229,57,247),4,fill='#182536')
            d.text((11,230),'AI 生成' if hasattr(font,'path') else 'AI',font=font,fill='white')
            con.execute('insert into photos(demo,cam,stamp,source,pic,thumb,digest) values(1,?,?,?,?,?,?)',
                        (f'CAM-{i%4+1:02d}',f'2026-12-18T{h:02d}:{(17*i+12)%60:02d}:{(7*i+8)%60:02d}','模拟时间',*pack(im),f'demo-{i}'))

def boot():
    global model,ocr
    try:
        path=ROOT/'models/cn.bin'
        if not path.exists():raise RuntimeError('缺少 models/cn.bin')
        state['status']='正在校验模型'
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!='7198e28a6741c77c78df6ada4f4071aedb3ee3c57425f5fff0cf8603bc04a14d':raise RuntimeError('模型校验失败')
        state['status']='正在加载 Chinese-CLIP'
        from engine import Retriever
        model=Retriever()
        from overlay import CornerReader
        ocr=CornerReader()
        state['device']=model.name
        state['status']='正在建立本地索引'
        with db() as con:
            while rows:=con.execute('select id,pic from photos p where not exists (select 1 from features f where f.id=p.id) limit 4').fetchall():
                ims=[Image.open(io.BytesIO(r['pic'])).convert('RGB') for r in rows]
                matrix,details=model.images(ims)
                focus.embed(model.regions,model,ims,details)
                for r,v,info in zip(rows,matrix,details):
                    focus.save(con,r['id'],info)
                    indexer.store(con,r['id'],v,info)
            model.text(['行人'])
        state.update(status='本地模型就绪',ready=True)
        threading.Thread(target=watch,daemon=True).start()
    except Exception as e:
        traceback.print_exc()
        state['status']='模型加载失败 · '+str(e)[:120]

@asynccontextmanager
async def lifespan(app):
    init()
    threading.Thread(target=boot,daemon=True).start()
    yield
app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost'])
@app.middleware('http')
async def security(req:Request,next_call):
    origin=req.headers.get('origin')
    if (origin and origin!='http://'+req.headers['host']) or req.headers.get('sec-fetch-site')=='cross-site':
        return Response(status_code=403)
    res=await next_call(req)
    res.headers['Cache-Control']='no-store'
    res.headers['Content-Security-Policy']="default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'"
    return res
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
@app.get('/')
def home():return FileResponse(ROOT/'static/index.html')

@app.get('/status')
def status():return dict(state,ranker=bool(adapter.weights),demo=(ROOT/'demo.png').is_file())

def ready():
    if not state['ready']:raise HTTPException(503,state['status'])

@app.post('/search')
def search(q:str=Form(''),lib:str=Form('demo'),cam:str=Form(''),start:str=Form(''),end:str=Form(''),day:str=Form(''),review:str=Form(''),offset:int=Form(0),mode:str=Form('auto'),trained:bool=Form(True)):
    t=time.perf_counter()
    if len(q)>160:raise HTTPException(400,'请将描述缩短到 160 字以内')
    try:parts=parse(q)
    except ValueError as e:raise HTTPException(400,str(e))
    if mode not in ('auto','fast'):raise HTTPException(400,'无效模式')
    day=day or parts['day']
    desc=parts['text']
    hat=bool('帽' in desc and not re.search('安全帽|头盔|连帽|兜帽|没戴|不戴|未戴|没有戴',desc))
    if desc:ready()
    hat=hat and (ROOT/'models/AI生成_帽型对照.png').is_file()
    if hat:
        hat=2 if re.search('棒球帽|鸭舌帽',desc) else 3 if re.search('渔夫帽|遮阳帽|草帽|宽檐帽',desc) else 4 if re.search('针织帽|毛线帽',desc) else 1
        from regions import PALETTE
        c=re.search('(['+PALETTE+'])色?的?(?:鸭舌|棒球|遮阳|渔夫|毛线|针织|宽檐|草)?帽',desc)
        hat=(hat,PALETTE.index(c[1]) if c else -1,.48 if re.search('遛|牵|骑|拉|抱|提|背|穿|推|拎|拿',desc) else 1.)
    cam=cam or parts['cam']
    start=start or parts['start']
    end=end or parts['end']
    if review not in ('','0','1','2') or offset<0:raise HTTPException(400,'筛选条件无效')
    vec=None
    adjusted=None
    if desc:
        with lock:vec=model.encode(desc)
        if trained:vec,adjusted=adapter.adapt(desc,vec)
    with db() as con:
        con.execute('BEGIN')
        from regions import conditions
        result=indexer.lookup(con,vec,lib=='demo',cam,day,start,end,review,offset,conditions(desc),hat)
        rows=result['rows']
        checked=0
        note=''
        if rows and desc and offset==0:
            first=focus.rerank(con,rows[:20],desc,vec)
            if mode=='auto':
                with lock:
                    checked,changes=fixed.compare(con,first,desc,vec,model)
                note=f'同背景 {checked} 张 · 有变化 {changes} 张' if checked else '未找到至少 3 张同机位同背景图片，按常规检索'
            else:note='常规检索'
            rows[:len(first)]=[item[1] for item in sorted(first,key=lambda x:-x[0])]
        if offset>0 and desc:note='后续页按初始相似度排列'
    return dict(**result,compared=checked,note=note,parsed=dict(trained=adjusted,text=desc,cam=cam,start=start,end=end,day=day,hat=bool(hat)),ms=round((time.perf_counter()-t)*1000,1))

@app.get('/image/{key}')
def image(key:int,small:bool=False):
    with db() as con:
        r=con.execute('select '+('thumb' if small else 'pic')+' from photos where id=?',(key,)).fetchone()
        if not r:raise HTTPException(404,'图片不存在')
        return Response(r[0],media_type='image/jpeg')

def validate(camera,manual):
    if len(camera)>32 or re.search(r'[\x00-\x1f]',camera):raise HTTPException(400,'请检查摄像头名称')
    if manual:
        try:return datetime.fromisoformat(manual).replace(tzinfo=None).isoformat(timespec='seconds')
        except ValueError:raise HTTPException(400,'时间格式无效')
    return ''

@app.post('/preview')
def preview(names:list[str]):
    if len(names)>5000:raise HTTPException(400,'每次最多预览 5000 个名称')
    return [byname(n[:512]) for n in names]

@app.post('/add')
def add(files:list[UploadFile]=File(...),cam:str=Form(''),stamp:str=Form('')):
    ready()
    if len(files)>8:raise HTTPException(400,'每批最多 8 张')
    stamp=validate(cam,stamp)
    items=[];bad=0;dup=0
    for f in files:
        try:
            if f.size>32*1024*1024:raise ValueError()
            with Image.open(f.file,formats=['JPEG','PNG','WEBP','BMP']) as raw:
                if raw.width*raw.height>36000000 or getattr(raw,'is_animated',False):raise ValueError()
                tm,c,src=metadata(raw,f.filename or '',stamp,cam)
                im=ImageOps.exif_transpose(raw).convert('RGB')
                im.info.clear()
                from query import byname
                if (not tm or not (cam.strip() or byname(f.filename or '')[1])) and im.width>=600:
                    try:
                        when,which=ocr.read(im)
                        if when and not tm:tm,src=when,'画面 OCR · 待核对'
                        if which and not cam.strip() and not byname(f.filename or '')[1]:
                            c=which
                            if 'OCR' not in src:src+=' · 机位 OCR'
                    except Exception:traceback.print_exc()
                full,thumb=pack(im)
                digest=hashlib.sha256(full+str((tm,c)).encode()).hexdigest()
                im.thumbnail((1280,1280))
                items.append((im,c,tm,src,full,thumb,digest))
        except Exception:bad+=1
    if items:
        with lock:
            ims=[x[0] for x in items]
            mat,details=model.images(ims)
            focus.embed(model.regions,model,ims,details)
        with db() as con:
            for item,v,info in zip(items,mat,details):
                cur=con.execute('insert or ignore into photos(demo,cam,stamp,source,pic,thumb,digest) values(0,?,?,?,?,?,?)',item[1:])
                if cur.rowcount:
                    focus.save(con,cur.lastrowid,info)
                    indexer.store(con,cur.lastrowid,v,info)
                dup+=1-cur.rowcount
    return dict(added=len(items)-dup,bad=bad,dup=dup,unknown=sum(not x[2] for x in items),conflict=sum('不同' in x[3] for x in items))

@app.post('/edit/{key}')
def edit(key:int,checked:int=Form(...),cam:str=Form(...),stamp:str=Form('')):
    stamp=validate(cam,stamp)
    if not cam.strip() or checked not in [0,1,2]:raise HTTPException(400,'请填写摄像头')
    with db() as con:
        con.execute("""update photos set checked=?,cam=?,source=case when stamp=? then source else ? end,stamp=? where id=?""",
                    (checked,cam.strip(),stamp,'手动指定' if stamp else '时间未知',stamp,key))
    return {'ok':True}

@app.post('/export')
def export(ids:str=Form(...)):
    try:keys=list(dict.fromkeys(int(s) for s in ids.split(',')))
    except ValueError:raise HTTPException(400,'无效选择')
    if len(keys)>300:raise HTTPException(400,'一次最多导出 300 张')
    out=io.BytesIO()
    with db() as con,zipfile.ZipFile(out,'w') as z:
        info=['排序,图片编号,摄像头,时间,时间来源,人工复核,素材']
        for i,key in enumerate(keys,1):
            r=con.execute('select * from photos where id=?',(key,)).fetchone()
            if not r:continue
            cam=re.sub(r'[^\w-]','_',r['cam']).lstrip('-') or 'CAM'
            stamp=r['stamp'].replace(':','-') or '未知时间'
            prefix='AI生成_' if r['demo'] else ''
            z.writestr(f'{i:03d}_{prefix}{cam}_{stamp}_{key}.jpg',r['pic'])
            info.append(','.join(map(str,[i,key,cam,r['stamp'],r['source'],['待复核','保留','排除'][r['checked']],'AI生成' if r['demo'] else '本地导入'])))
        z.writestr('检索结果_仅供人工复核.csv',('\r\n'.join(info)).encode('utf-8-sig'))
    return Response(out.getvalue(),media_type='application/zip',headers={'Content-Disposition':'attachment; filename="Guanlan.zip"'})

@app.post('/delete')
def delete(ids:str=Form(...)):
    try:keys=[(int(s),) for s in ids.split(',')]
    except ValueError:raise HTTPException(400,'无效选择')
    with db() as con:con.executemany('delete from photos where id=? and demo=0',keys)
    return {'ok':True}

INBOX=Path(os.getenv('GL_INBOX',str(ROOT/'自动入库')))
auto={'pending':0,'added':0,'dup':0,'bad':0,'last':'等待新图片','revision':0,'unknown':0,'conflict':0}
@app.get('/inbox')
def monitor():return auto

@app.post('/open-inbox')
def open_inbox():
    INBOX.mkdir(exist_ok=True)
    os.startfile(str(INBOX))
    return {'ok':True}

def watch():
    last={}
    while True:
        try:
            INBOX.mkdir(exist_ok=True)
            with db() as con:
                seen=dict(con.execute("select path,sig from inbox"))
            current={}
            todo=[]
            for p in INBOX.iterdir():
                if p.suffix.lower() not in ('.jpg','.jpeg','.png','.webp','.bmp') or p.is_symlink() or not p.is_file():continue
                st=p.stat()
                sig=f'{st.st_size}-{st.st_mtime_ns}'
                current[p.name]=sig
                if seen.get(p.name)!=sig and last.get(p.name)==sig:todo.append((p,sig))
            last=current
            auto['pending']=len(todo)
            for i in range(0,len(todo),4):
                batch=todo[i:i+4]
                with ExitStack() as stack:
                    upload=[]
                    for p,sig in batch:
                        f=stack.enter_context(p.open('rb'))
                        upload.append(SimpleNamespace(size=p.stat().st_size,file=f,filename=p.name))
                    res=add(upload,'','')
                if res['bad'] and len(batch)>1:
                    # Record unreadable files individually and leave good entries deduplicated.
                    badfiles=[]
                    for p,sig in batch:
                        try:
                            with Image.open(p,formats=['JPEG','PNG','WEBP','BMP']) as im:
                                if p.stat().st_size>32*1024*1024 or im.width*im.height>36000000 or getattr(im,'is_animated',False):raise ValueError()
                                im.load()
                        except Exception:badfiles.append(p.name)
                else:badfiles=[batch[0][0].name] if res['bad'] else []
                with db() as con:
                    con.executemany('insert or replace into inbox values(?,?,?)',[(p.name,sig,'bad' if p.name in badfiles else 'done') for p,sig in batch])
                for key in res:auto[key]+=res[key]
                auto['pending']-=len(batch)
                auto['last']='请检查 '+badfiles[0] if badfiles else '上次处理 '+datetime.now().strftime('%H:%M:%S')
                if res['added']:auto['revision']+=1
        except Exception as exc:
            auto['last']='待重试 · '+type(exc).__name__
            traceback.print_exc()
        time.sleep(2)

if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=int(os.getenv('GL_PORT','18032')),access_log=False)
