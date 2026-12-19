const $=id=>document.getElementById(id);
const paths={
 layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
 folder:'M2 6q0-2 2-2h5l3 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2z',
 camera:'M3 6h12v12H3z M15 10l6-3v10l-6-3',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1m0 3v.1',
 upload:'M12 16V3m-6 6 6-6 6 6M3 15v5h18v-5',
 download:'M12 3v13m-6-6 6 6 6-6M3 16v5h18v-5',
 search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0 M16 16l5 5',
 x:'M6 6l12 12M6 18 18 6',
 reset:'M3 11a9 9 0 1 1 2 7M3 4v7h7',
 shield:'M12 2l9 4v5q0 7-9 11-9-4-9-11V6zM8 12l3 3 5-6',
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z'
};
const icon=k=>'<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[k]+'"/></svg>';
document.querySelectorAll('[data-i]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.i)));
let offset=0,total=0;let lib='local',cam='',rows=[],picked=new Set(),shown=0,pos=0,files=[],running=false,ranked=false,seq=0,timeout;
const verdicts=['待复核','保留','排除'];
function notify(msg){
 const t=$('toast');(document.querySelector('dialog[open]')||document.body).append(t);
 t.textContent=msg;t.hidden=false;clearTimeout(timeout);timeout=setTimeout(()=>t.hidden=true,4200)
}
async function post(url,payload,raw=false){
 const body=payload instanceof FormData?payload:new URLSearchParams(payload);
 const r=await fetch(url,{method:'POST',body});
 if(!r.ok){let x=await r.json().catch(()=>({}));throw Error(x.detail||'操作未完成，请检查本机程序')}
 return raw?r.blob():r.json()
}
function controls(){
 $('select').textContent=picked.size&&picked.size===rows.length?'取消全选':'全选本页';
 $('remove').hidden=!picked.size||lib==='demo';
 $('export').disabled=$('select').disabled=!rows.length;
 $('export').lastChild.textContent=picked.size?'导出所选 ('+picked.size+')':'导出本页';
 document.querySelectorAll('article').forEach((a,i)=>{
  const on=picked.has(rows[i].id);a.classList.toggle('selected',on);a.querySelector('input').checked=on;
 })
}
function more(){
 const until=Math.min(rows.length,shown+50);
 for(;shown<until;shown++){
  const i=shown,r=rows[i],a=document.createElement('article');
  a.tabIndex=0;
  a.innerHTML='<img loading="lazy" alt="候选图片"><input type="checkbox" aria-label="选择图片"><div class="meta"><time></time><div class="line">'+icon('camera')+'<span></span><em></em></div></div>';
  if(r.changeBox){const mark=document.createElement('span');mark.className='change';mark.textContent='有变化';a.append(mark)}
  a.querySelector('img').src='/image/'+r.id+'?small=1';
  a.querySelector('time').title=r.source;a.querySelector('time').textContent=r.stamp?r.stamp.replace('T',' '):'时间未知';
  a.querySelector('span').textContent=r.cam;
  if(r.source.includes('不同')){a.querySelector('time').style.color='#b54708';a.querySelector('time').append(' ⚠')}
  const v=a.querySelector('em');v.textContent=verdicts[r.checked];v.className='v'+r.checked;
  if(ranked){const badge=document.createElement('b');badge.className='rank'+(i+offset<5?' top':'');badge.textContent='#'+(offset+i+1);a.append(badge)}
  a.onclick=e=>{if(e.target.tagName==='INPUT'){
    e.target.checked?picked.add(r.id):picked.delete(r.id);controls()
  }else detail(i)};
  a.onkeydown=e=>{if(e.key==='Enter')detail(i)};
  $('grid').append(a);
 }
 $('pages').hidden=total<=50;
 $('more').disabled=offset+50>=total;$('backPage').disabled=!offset;
 $('pageNo').textContent='第 '+(1+offset/50)+' / '+Math.ceil(total/50)+' 页';controls()
}
function cameraList(list){
 $('cameras').replaceChildren();
 for(const c of ['',...list]){
  let b=document.createElement('button');b.innerHTML=icon(c?'camera':'grid')+'<span></span>';
  b.querySelector('span').textContent=c||'全部摄像头';b.className=cam===c?'active':'';
  b.title=c;b.onclick=()=>{cam=c;search()};$('cameras').append(b)
 }
}
async function search(page=0){
 if(typeof page!=='number')page=0;
 const id=++seq;
 try{
  $('go').disabled=true;$('go').textContent='检索中';
  const data=await post('/search',{lib,cam,trained:$('adapt').checked,mode:$('fixed').checked?'auto':'fast',offset:page,...Object.fromEntries(['q','start','end','day','review'].map(k=>[k,$(k).value]))});
  if(id!==seq)return;
  if(page&&page>=data.total)return search(0);offset=page;total=data.total;rows=data.rows;shown=0;picked.clear();ranked=!!data.parsed.text;
  $('dcount').textContent=data.counts['1']||0;$('lcount').textContent=data.counts['0']||0;
  $('demo').classList.toggle('active',lib==='demo');$('local').classList.toggle('active',lib==='local');
  $('note').textContent=lib==='demo'?'演示图库 · AI 生成图片与模拟时间':'现场图库 · 仅存储在本机';
  cameraList(data.cams);
  const p=data.parsed;
  $('result').textContent=ranked?'相似候选':'全部图片';
  $('stats').textContent=total.toLocaleString()+' 张'+(ranked?'  ·  '+data.ms+' ms  ·  按相似度排序':'  ·  按时间倒序');
  const tags=[p.text,p.trained?'训练加权 #'+String(p.trained).padStart(2,'0'):'',/手环|手表/.test(p.text)?'仅近景训练，请放大核对':'',data.note,p.hat?"帽型局部复排":"",p.day,p.cam,p.start||p.end?(p.start||'00:00')+' – '+(p.end||'23:59'):''].filter(Boolean);
  $('tags').hidden=!tags.length;$('tags').textContent='当前条件　'+tags.join('　/　');
  $('grid').replaceChildren();
  if(!rows.length){
    let div=document.createElement('div');div.className='empty';div.textContent=lib==='local'&&!data.counts['0']?'现场图库为空，请先导入图片。':'没有符合筛选条件的图片。请检查摄像头、日期和时间范围。';$('grid').append(div)
  }
  more()
 }catch(e){notify(e.message)}
 finally{if(id===seq){$('go').disabled=false;$('go').textContent='检索'}}
}
function flip(n){search(n);$('result').scrollIntoView({block:'start'})}
$('more').onclick=()=>flip(offset+50);$('backPage').onclick=()=>flip(Math.max(0,offset-50));
function reset(target){
 lib=target;cam='';HTMLFormElement.prototype.reset.call($('form'));search()
}
$('demo').onclick=()=>reset('demo');$('local').onclick=()=>reset('local');
$('reset').onclick=()=>reset(lib);
$('clear').onclick=()=>{$('q').value='';search();$('q').focus()};
$('form').onsubmit=e=>{e.preventDefault();search()};
for(let k of ['start','end','day','review','fixed','adapt'])$(k).onchange=search;
document.querySelectorAll('#examples button:not(#openBank)').forEach(b=>b.onclick=()=>{$('q').value=b.textContent;search()});
$('select').onclick=()=>{picked=picked.size===rows.length?new Set():new Set(rows.map(r=>r.id));controls()};
$('help').onclick=()=>$('guide').showModal();
document.querySelectorAll('.close').forEach(b=>b.onclick=()=>b.closest('dialog').close());
function detail(i){
 pos=i;const r=rows[i];
 $('title').textContent='人工复核　'+(i+1)+' / '+rows.length+'　·　'+r.source;
 $('roi').hidden=!r.box;$('delta').hidden=!r.changeBox;
 $('toggleBox').hidden=!r.box&&!r.changeBox;$('toggleBox').textContent='隐藏标框';
 if(r.changeBox){const [x,y,u,v]=r.changeBox;Object.assign($('delta').style,{left:x*100+'%',top:y*100+'%',width:(u-x)*100+'%',height:(v-y)*100+'%'})}
 $('roiInfo').textContent=(r.dark?'暗光增强 · ':'')+(r.box?'局部匹配 · 绿色框仅供复核':'整图匹配')+(r.referenceCount?' · 参考 '+r.referenceCount+' 张同背景图'+(r.changes?' · 橙框为变化区':' · 无明显变化'):'')+(r.hint&&r.hint.includes('车')?' · '+r.hint:'');
 if(r.box){const [x,y,u,v]=r.box;Object.assign($('roi').style,{left:x*100+'%',top:y*100+'%',width:(u-x)*100+'%',height:(v-y)*100+'%'})}
 $('big').src='/image/'+r.id;$('ecam').value=r.cam;$('etime').value=r.stamp;
 $('verdict').value=r.checked;$('prev').disabled=!i;$('next').disabled=i+1===rows.length;
 if(!$('detail').open)$('detail').showModal()
}
$('toggleBox').onclick=()=>{const hide=$('toggleBox').textContent==='隐藏标框';$('roi').hidden=hide||!rows[pos].box;$('delta').hidden=hide||!rows[pos].changeBox;$('toggleBox').textContent=hide?'显示标框':'隐藏标框'};
$('next').onclick=()=>detail(pos+1);$('prev').onclick=()=>detail(pos-1);
$('detail').onkeydown=e=>{if(['INPUT','SELECT'].includes(e.target.tagName))return;if(e.key==='ArrowLeft')$('prev').click();if(e.key==='ArrowRight')$('next').click()};
$('save').onclick=async()=>{
 try{await post('/edit/'+rows[pos].id,{cam:$('ecam').value,stamp:$('etime').value,checked:$('verdict').value});$('detail').close();await search();notify('复核已保存')}catch(e){notify(e.message)}
};
$('single').onclick=()=>{
 const r=rows[pos],a=document.createElement('a');a.href='/image/'+r.id;a.download=(r.demo?'AI生成_':'')+r.cam+'_'+(r.stamp||'时间未知').replaceAll(':','-')+'_'+r.id+'.jpg';a.click()
};
$('export').onclick=async()=>{
 const keys=rows.filter(r=>!picked.size||picked.has(r.id)).map(r=>r.id);
 try{
  const url=URL.createObjectURL(await post('/export',{ids:keys.join(',')},true));
  let a=document.createElement('a');a.href=url;a.download='观澜_检索结果_'+keys.length+'张.zip';a.click();notify('已生成导出包 · '+keys.length+' 张图片及复核清单');setTimeout(()=>URL.revokeObjectURL(url),30000)
 }catch(e){notify(e.message)}
};
$('remove').onclick=async()=>{
 if(!confirm('从现场图库移除所选 '+picked.size+' 张副本？原文件不受影响。'))return;
 try{await post('/delete',{ids:[...picked].join(',')});reset('local')}catch(e){notify(e.message)}
};
let previewId=0;
async function preview(){
 const ticket=++previewId, box=$('preview');
 box.replaceChildren();box.hidden=!files.length;
 if(!files.length)return;
 const names=files.slice(0,5000).map(f=>f.name);
 try{
  const resp=await fetch('/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(names)});
  const items=await resp.json();
  if(ticket!==previewId)return;
  let title=document.createElement('strong');
  title.textContent='文件名预检 · '+items.filter(r=>r[0]).length+' / '+names.length+' 张有时间'+(files.length>5000?'（仅预览前 5000 张）':'')+' · '+items.filter(r=>r[1]).length+' 张有机位';
  box.append(title);
  items.slice(0,4).forEach(([when,c,source],i)=>{
   let line=document.createElement('div');
   line.textContent=names[i]+' → '+(c||'默认 CAM-01')+' · '+(when?when.replace('T',' '):source+'，待读 EXIF / 画面');
   box.append(line)
  });
  if($('itime').value||$('icam').value){let label=document.createElement('div');label.textContent='手填项将覆盖本批次对应字段';box.append(label)}
 }catch{if(ticket===previewId)box.textContent='预检不可用，导入后请核对时间'}
}
$('itime').onchange=$('icam').onchange=preview;
function choose(list){
 if(running)return;
 files=[...list];$('chosen').textContent=files.length?'已选择 '+files.length+' 张图片，点击可更换':'点击选择或拖放多张图片';
 $('send').disabled=!files.length;preview()
}
$('import').onclick=()=>{$('files').value='';$('progressText').textContent='';choose([]);$('upload').showModal()};
$('files').onchange=e=>choose(e.target.files);
$('drop').ondragover=e=>e.preventDefault();
$('drop').ondrop=e=>{e.preventDefault();choose(e.dataTransfer.files)};
$('upload').oncancel=e=>{if(running)e.preventDefault()};
$('send').onclick=async()=>{
 let added=0,dup=0,bad=0,unknown=0,conflict=0;
 running=true;$('send').disabled=true;$('upload').querySelector('.close').disabled=true;
 const bar=$('progress');bar.max=files.length;bar.value=0;bar.hidden=false;
 const c=$('icam').value,t=$('itime').value;
 try{
  for(let i=0;i<files.length;i+=4){
   $('progressText').textContent='建立索引 '+i+' / '+files.length;
   const fd=new FormData();fd.append('cam',c);fd.append('stamp',t);
   for(let f of files.slice(i,i+4))fd.append('files',f);
   const r=await post('/add',fd);added+=r.added;bad+=r.bad;unknown+=r.unknown;conflict+=r.conflict;dup+=r.dup;
   bar.value=Math.min(i+4,files.length)
  }
  $('upload').close();$('icam').value=$('itime').value='';reset('local');
  notify('已导入 '+added+' 张，重复 '+dup+' 张，异常 '+bad+' 张，时间未知 '+unknown+' 张，时间冲突 '+conflict+' 张')
 }catch(e){$('progressText').textContent=e.message}
 finally{running=false;bar.hidden=true;$('send').disabled=false;$('upload').querySelector('.close').disabled=false}
};
async function statusCheck(){
 try{
  const s=await (await fetch('/status')).json();
  $('state').textContent=s.status;
  $('demo').style.display=s.demo?'':'none';
  $('adapt').disabled=!s.ranker;
  if(!s.ranker){$('adapt').checked=false;$('adapt').parentElement.title='源码版未安装排序权重'}
  $('state').parentElement.classList.toggle('ready',s.ready);
  $('gpu').textContent=s.device?s.device.replace('NVIDIA GeForce ','').replace(' Laptop GPU','')+' · Chinese-CLIP':'Chinese-CLIP · ViT-B/16';
  if(s.ready)return
 }catch{$('state').textContent='等待本机服务'}
 setTimeout(statusCheck,2000)
}
$('watch').onclick=async()=>{try{await post('/open-inbox',{});notify('将图片复制到文件夹顶层即可自动入库')}catch(e){notify(e.message)}};
let seen=null;
async function syncInbox(){
 try{
 const a=await (await fetch('/inbox')).json();
 $('queue').textContent=(a.pending?'待处理 '+a.pending+' 张':a.last)+' · 新增 '+a.added+' / 重复 '+a.dup+' / 异常 '+a.bad;
 if(seen!==null&&seen!==a.revision){
  if(document.querySelector('dialog[open]')||picked.size||$('go').disabled)return;
  if(lib==='local')await search(offset);
  else {const data=await post('/search',{lib:'local'});$('lcount').textContent=data.counts['0']||0}
  notify('自动入库完成，可在现场图库查看')
 }
 seen=a.revision;
 }catch{$('queue').textContent='等待本机服务'}
 finally{setTimeout(syncInbox,2500)}
}
statusCheck();search();syncInbox();

let bankItems=[],bankGroup='全部';
function showWords(){
 const term=$('word').value.trim().replace(/^#/,'').toLowerCase();
 const matched=bankItems.filter(x=>(bankGroup==='全部'||bankGroup===x.category||(bankGroup==='已训练'&&x.samples>0))&&
   (!term||(/^\d+$/.test(term)?Number(term)===x.id:[x.text,x.category,...x.aliases].some(s=>s.toLowerCase().includes(term)))));
 $('wordCount').textContent=matched.length+' / '+bankItems.length+' 条';
 $('suggestions').replaceChildren();
 for(const b of $('groups').children)b.setAttribute('aria-pressed',String(b.dataset.category===bankGroup));
 for(const x of matched){
  const b=document.createElement('button');b.type='button';
  let n=document.createElement('small');n.textContent=String(x.id).padStart(2,'0');
  let t=document.createElement('span');t.textContent=x.text;b.append(n,t);
  if(x.samples&&!$('adapt').disabled){const badge=document.createElement('em');badge.textContent='已训练';badge.title=x.samples+' 张正例';b.append(badge)}
  b.onclick=()=>{$('q').value=x.text;$('bank').close();search()};
  $('suggestions').append(b)
 }
 if(!matched.length)$('suggestions').textContent='没有符合条件的词条，换个关键词或切换到全部。';
 $('suggestions').scrollTop=0
}
$('openBank').onclick=async()=>{
 try{
  if(!bankItems.length){
   const r=await fetch('/static/prompts.json');if(!r.ok)throw Error();
   bankItems=await r.json();
   for(const cat of ['全部',...new Set(bankItems.map(x=>x.category)),...($('adapt').disabled?[]:['已训练'])]){
    const b=document.createElement('button');b.type='button';b.textContent=cat;b.dataset.category=cat;
    b.onclick=()=>{bankGroup=cat;showWords()};$('groups').append(b)
   }
  }
  $('word').value='';bankGroup='全部';showWords();$('bank').showModal();$('word').focus()
 }catch{notify('词库加载失败，请检查程序是否仍在运行')}
};
$('word').oninput=showWords;
$('word').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&$('suggestions').childElementCount===1)$('suggestions').firstElementChild.click()};


;(function(){const apply=t=>{document.documentElement.dataset.theme=t;const b=document.getElementById('themeToggle');if(b)b.textContent=t==='dark'?'☀ 浅色':'☾ 深色'};apply(localStorage.getItem('gl09_theme')||'light');const b=document.getElementById('themeToggle');if(b)b.addEventListener('click',()=>{const n=document.documentElement.dataset.theme==='dark'?'light':'dark';localStorage.setItem('gl09_theme',n);apply(n)});})();
