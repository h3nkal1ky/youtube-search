'use strict';
const $ = id => document.getElementById(id);
let lastState = null;
let previousResultsKey = null;
const txt = (tag, className, text) => {
  const node = document.createElement(tag);
  if(className) node.className = className;
  node.textContent = text == null ? '' : String(text);
  return node;
};
const thumb = id => `https://i.ytimg.com/vi/${encodeURIComponent(id)}/mqdefault.jpg`;

function renderRows(videos){
  const body = $('rows');
  body.replaceChildren();
  const frag = document.createDocumentFragment();
  for(const v of videos){
    const tr=txt('tr');
    tr.append(txt('td','number',v.selected_rank));
    tr.append(txt('td','muted','#'+v.search_rank));
    const td=txt('td'); const video=txt('div','video');
    const img=document.createElement('img'); img.src=thumb(v.video_id); img.alt=''; img.loading='lazy';
    const link=txt('a','video-name',v.title || 'Видео'); link.href=v.url; link.target='_blank'; link.rel='noopener noreferrer';
    video.append(img,link);td.append(video);tr.append(td);
    tr.append(txt('td','muted',v.views_text || '—'));
    frag.append(tr);
  }
  body.append(frag);
}
function showStatus(data){
  lastState=data;
  const running=data.status==='running';
  $('search').disabled=running;
  $('stop').hidden=!running;
  $('status-dot').className='status-dot '+data.status;
  $('status-text').textContent=({idle:'Готов к поиску',running:'Идёт поиск…',done:'Поиск завершён',error:'Ошибка',cancelled:'Остановлено'})[data.status] || data.status;
  $('progress').hidden=!running;
  $('progress-text').textContent=data.message || '';
  $('progress-number').textContent=`${data.current}/${data.total}`;
  $('progress-bar').style.width=`${Math.min(100,100*data.current/Math.max(1,data.total))}%`;
  $('error').hidden=!['error','cancelled'].includes(data.status);
  $('error').textContent=data.error || (data.status==='cancelled'?'Поиск остановлен':'');
  $('stat-found').textContent=String(data.results.length);
  $('stat-raw').textContent=String(data.raw_count || data.results.length);
  $('warnings').replaceChildren(...(data.warnings||[]).map(x=>txt('p','warning',x)));
  $('empty').hidden=!!data.results.length;
  $('found').hidden=!data.results.length;
  const key=data.results.map(v=>v.video_id).join(',');
  if(previousResultsKey!==key){renderRows(data.results);previousResultsKey=key;}
}
async function refresh(){
  try{
    const r=await fetch('/api/status',{cache:'no-store'});
    if(!r.ok) throw Error('Сервер недоступен');
    showStatus(await r.json());
  }catch(e){$('status-text').textContent='Нет соединения с сервером';}
}
async function search(){
  const topic=$('topic').value.trim();
  if(!topic){$('topic').focus();alert('Введите поисковый запрос.');return;}
  const payload={topic, count:Number($('count').value),region:$('region').value,
    exclude_cyrillic:$('exclude').checked,max_scrolls:Number($('scrolls').value),browser_visible:$('visible').checked};
  try{
    const r=await fetch('/api/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const output=await r.json();
    if(!r.ok) throw Error(output.error||'Поиск не запустился');
    previousResultsKey=null;await refresh();
  }catch(e){alert(e.message);}
}
async function copy(){
  if(!lastState?.results.length)return;
  const links=lastState.results.map(v=>v.url).join('\n')+'\n';
  try{
    await navigator.clipboard.writeText(links);
    $('copy').textContent='Скопировано';
    setTimeout(()=>$('copy').textContent='Копировать все ссылки',1700);
  }catch(e){alert('Копирование не сработало. Используйте кнопку «Скачать links.txt».');}
}
$('search').addEventListener('click',search);
$('stop').addEventListener('click',async()=>{await fetch('/api/cancel',{method:'POST'});await refresh();});
$('copy').addEventListener('click',copy);
$('download').addEventListener('click',()=>{window.location.href='/api/export/links.txt';});
$('topic').addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey))search();});
refresh();setInterval(refresh,1400);
