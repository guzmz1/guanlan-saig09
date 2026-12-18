import re
from datetime import datetime
import unicodedata

def number(v):
    if v.isdigit():return int(v)
    def n(c):return '零一二三四五六七八九'.index(c.replace('两','二'))
    if '十' in v:
        a,b=v.split('十')
        return (n(a) if a else 1)*10+(n(b) if b else 0)
    return n(v)

num=r'(?:\d{1,2}|[一二]?十[一二三四五六七八九]?|[零一二两三四五六七八九])'
clock=re.compile(rf'(凌晨|清晨|早上|早晨|上午|中午|下午|傍晚|晚上|夜里)?({num})(?:[:](\d{{2}})|[时点](半|{num}分?)?)(?:钟)?(以后|之后|后|之前|以前|前)?')
def parse(q):
    q=re.sub(r'\s+','',unicodedata.normalize('NFKC',q))
    cam=''
    date=''
    d=re.search(r'(?<!\d)(20\d\d)[年./-]?(\d{1,2})[月./-]?(\d{1,2})日?(?!\d)',q)
    if d:
        date=datetime(*map(int,d.groups())).date().isoformat()
        q=q[:d.start()]+q[d.end():]
    q=re.sub(r'(?:第)?([一二两三四五六七八九十])号(摄像头|机位|镜头|相机)',lambda m:str(number(m[1]))+'号'+m[2],q)

    m=re.search(r'(?:(?:CAM|CH|通道|机位|摄像头)[-_]?0*(\d{1,4})|(?:第)?(\d{1,4})号(?:摄像头|机位|镜头|相机))',q,re.I)
    if m:
        cam='CAM-%02d'%int(m[1] or m[2])
        q=q[:m.start()]+q[m.end():]
    hits=list(clock.finditer(q))[:2]
    lo=hi=period=''
    for i,m in enumerate(hits):
        period=m[1] or period
        h=number(m[2]);mm=30 if m[4]=='半' else number((m[3] or m[4] or '0').rstrip('分'))
        if h<12 and period in ('下午','晚上','傍晚','夜里'): h+=12
        elif h<6 and period=='中午':h+=12
        elif h==12 and period in ('凌晨','晚上'):h=0
        if h>23 or mm>59:raise ValueError('时间超出范围，请用 00:00 到 23:59')
        t=f'{h:02d}:{mm:02d}'
        if i or (len(hits)==1 and '前' in (m[5] or '')):hi=t
        else:
            lo=t
            if len(hits)==1 and not m[5]:hi=t if (m[3] or m[4]) else f'{h:02d}:59'
    if hits:q=q[:hits[0].start()]+q[hits[-1].end():] if len(hits)==1 or re.fullmatch(r'[-—到至~和,]*',q[hits[0].end():hits[-1].start()]) else clock.sub('',q)
    else:
        for k,l,h in [('上午','06:00','11:59'),('下午','12:00','17:59'),('晚上','18:00','23:59'),('早上','05:00','09:59'),('凌晨','00:00','05:59'),('中午','11:00','13:59')]:
            if k in q:q=q.replace(k,'');lo=l;hi=h;break
    q=re.sub(r'^(?:请|帮我|查找|寻找|找一下|搜索|查询|找出|找|看看|有没有|一下|查|我想|给我|显示|从|在|到|的|拍到的|出现的|之间|画面中|画面里|[、,。])+','',q)
    q=re.sub(r'(?:的照片|的图片|的抓拍图|吗|呢|[?？。!！])+$','',q)
    return dict(text=q.strip(' ,。'),start=lo,end=hi,cam=cam,day=date)


from datetime import timezone,timedelta
CST=timezone(timedelta(hours=8))
# Require a full date and clock. Do not invent a time from a date-only name.
CAL=re.compile(r'(?<!\d)(20\d{2})[-_.年]?(\d{1,2})[-_.月]?(\d{1,2})日?[ T_.-]*(\d{1,2})[:时点_.-]?(\d{2})(?:[:分_.-]?(\d{2}))?(?:秒)?(?:[.,_-]?\d{3})?(?!\d)')
EPOCH=re.compile(r'(?<!\d)(1[5-9]\d{8}(?:\d{3})?)(?!\d)')
CAMERA=re.compile(r'(?:CAM(?:ERA)?|CH(?:ANNEL)?|通道|机位|摄像头|镜头|IPC)[ _-]*(\d{1,4})(?!\d)|(\d{1,4})号(?:摄像头|机位|镜头)',re.I)
def byname(filename):
    stem=unicodedata.normalize('NFKC',filename).replace('\\','/').split('/')[-1].rsplit('.',1)[0]
    m=CAMERA.search(stem)
    camera='CAM-%02d'%int(m[1] or m[2]) if m else ''
    hits=set()
    # Disallow backtracking from malformed 14/17 digit calendar stamps.
    for m in CAL.finditer(stem):
        try:
            value=m[0]
            if value.isdigit() and len(value) not in (12,14,17):continue
            when=datetime(*map(int,m.groups('00')))
            hits.add(when.isoformat())
        except ValueError:pass
    if len(hits)==1:return hits.pop(),camera,'文件名'
    if len(hits)>1:return '',camera,'文件名含多个时间'
    times=EPOCH.findall(stem)
    if len(times)==1 and (len(times[0])==13 or re.search(r'(?:timestamp|epoch|ts)[_-]?'+times[0],stem,re.I)):
        value=times[0]
        dt=datetime.fromtimestamp(int(value[:10]),CST).replace(tzinfo=None)
        return dt.isoformat(),camera,'文件名时间戳 UTC+8'
    return '',camera,'时间未知'

def metadata(im,filename,manual,camera):
    when,cam,src=byname(filename)
    cam=camera.strip() or cam or 'CAM-01'
    if manual:return manual,cam,'手动指定'
    try:
        ex=im.getexif()
        dt=ex.get_ifd(34665).get(36867) or ex.get(36867)
        original=datetime.strptime(dt,'%Y:%m:%d %H:%M:%S').isoformat()
        if not when:when,src=original,'EXIF'
        elif when!=original:src+=' · 与 EXIF 不同'
    except Exception:pass
    return when,cam,src
