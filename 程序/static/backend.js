const el = id => document.getElementById(id);
el('origin').textContent = location.origin + '　·　FastAPI / SQLite';
async function read(path, title, data) {
  const start = performance.now();
  const method = data ? 'POST' : 'GET';
  const response = await fetch(path, {method, cache:'no-store',body:data ? new URLSearchParams(data) : undefined});
  const value = await response.json();
  const row = document.createElement('div');row.className='api';
  const values = [method+' '+path,title,'HTTP '+response.status,(performance.now()-start).toFixed(1)+' ms'];
  ['code','span','b','span'].forEach((tag,i)=>{
    const cell=document.createElement(tag);cell.textContent=values[i];
    if(i===2)cell.className=response.ok?'teal':'bad';row.append(cell);
  });
  el('apis').append(row);
  if(!response.ok)throw Error();
  return value;
}
async function update(){
  if(el('refresh').disabled)return;
  el('refresh').disabled=true;el('apis').replaceChildren();
  try{
    const s=await read('/status','模型状态');
    const a=await read('/inbox','自动入库');
    const r=await read('/search','图库统计',{lib:'local',q:''});
    el('status').textContent=s.status;el('status').className=s.ready?'badge':'badge bad';
    el('device').textContent='计算设备　'+(s.device||'加载中');
    el('demo').textContent=r.counts['1']||0;el('local').textContent=r.counts['0']||0;
    el('pending').textContent=a.pending;el('added').textContent=a.added;
    el('counts').textContent='重复 '+a.dup+'　异常 '+a.bad;
    el('time').textContent='上次刷新　'+new Date().toLocaleTimeString('zh-CN',{hour12:false});
  }catch{
    el('status').textContent='连接异常，请检查启动窗口';el('status').className='badge bad';
    for(const key of ['demo','local','pending','added','device','counts','time'])el(key).textContent='—';
  }finally{el('refresh').disabled=false}
}
el('refresh').onclick=update;update();setInterval(update,10000);

;(function(){const apply=t=>{document.documentElement.dataset.theme=t;const b=document.getElementById('themeToggle');if(b)b.textContent=t==='dark'?'☀ 浅色':'☾ 深色'};apply(localStorage.getItem('gl09_theme')||'light');const b=document.getElementById('themeToggle');if(b)b.addEventListener('click',()=>{const n=document.documentElement.dataset.theme==='dark'?'light':'dark';localStorage.setItem('gl09_theme',n);apply(n)});})();
