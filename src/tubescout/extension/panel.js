(()=>{
 const base='http://127.0.0.1:8787/app';
 let current='',host;
 function el(parent,tag,text){let n=document.createElement(tag);n.textContent=text;parent.append(n);return n}
 function show(){
 const u=new URL(location.href),id=u.pathname==='/watch'?u.searchParams.get('v'):u.pathname.match(/^\/shorts\/([-\w]{11})/)?.[1];
 if(id===current)return;
 current=id;host?.remove();
 if(!/^[-\w]{11}$/.test(id))return;
 host=el(document.body,'div','');host.id='tubescout-companion';
 const root=host.attachShadow({mode:'closed'});
 el(root,'style',':host{all:initial;position:fixed;bottom:24px;right:20px;z-index:2147483000;font:14px/1.6 system-ui;color:white}section{background:#102f33;padding:16px;border-radius:16px;box-shadow:0 6px 28px #0004;width:244px;max-height:65vh;overflow:auto}button{cursor:pointer;border:none;border-radius:9px;background:#b9f487;padding:8px;margin:3px;color:#10372d;font:inherit}p{white-space:pre-wrap}');
 const toggle=el(root,'button','◉ TubeScout'),card=el(root,'section','');
 card.hidden=true;
 toggle.onclick=()=>{card.hidden=!card.hidden};
 const msg=el(card,'p','載入中…');
 const handle=()=>document.querySelector('ytd-watch-metadata #owner a[href^="/@"]')?.getAttribute('href')?.split('/')[1]||'';
 const name=()=>document.title.replace(/ - YouTube$/,'').slice(0,180);
 const metrics=r=>'爆款倍數 '+(r.outlier??'—')+'　每小時 '+(r.hourly??'—')+'\n首日排名 '+(r.score??'—')+'　觀看訂閱比 '+(r.views_per_sub??'—');
 let row;
 chrome.runtime.sendMessage({video:id},r=>{
 if(chrome.runtime.lastError||!r||r.offline){msg.textContent='請在本機啟動 tubescout serve';return}
 row=r.missing?null:r;
 msg.textContent=row?metrics(row):'尚無快照，請加入追蹤並更新。'
 });
 function open(params){window.open(base+'?'+new URLSearchParams(params),'_blank','noopener,noreferrer')}
 el(card,'button','追蹤頻道').onclick=()=>open({follow:row?.channel||handle()});
 el(card,'button','AI 分析').onclick=()=>open({research:id});
 el(card,'button','收藏靈感').onclick=async e=>{
 await chrome.storage.local.set({['idea:'+id]:{id,title:name()}});e.target.textContent='已收藏'};
 const vs=el(card,'p','');
 el(card,'button','影片對戰').onclick=async()=>{
 if(!row){vs.textContent='請先更新快照';return}
 let {opponent}=await chrome.storage.local.get('opponent');
 if(!opponent||opponent.video===id){await chrome.storage.local.set({opponent:{...row,title:name()}});vs.textContent='已選取，請開啟第二支影片';return}
 vs.textContent=opponent.title+'\n'+metrics(opponent)+'\nVS\n'+name()+'\n'+metrics(row);
 await chrome.storage.local.remove('opponent')
 }
 }
 show();document.addEventListener('yt-navigate-finish',show);window.addEventListener('popstate',show)
})();
