chrome.storage.local.get(null).then(data=>{
 const main=document.querySelector('main');
 for(let [key,item] of Object.entries(data)){
 if(!key.startsWith('idea:'))continue;
 const line=document.createElement('p'),link=document.createElement('a'),remove=document.createElement('button');
 link.href='https://www.youtube.com/watch?v='+encodeURIComponent(item.id);link.target='_blank';link.textContent=item.title;
 remove.textContent='×';remove.onclick=async()=>{await chrome.storage.local.remove(key);line.remove()};
 line.append(remove,link);main.append(line)
 }
 if(!main.children.length)main.textContent='尚無收藏'
})
