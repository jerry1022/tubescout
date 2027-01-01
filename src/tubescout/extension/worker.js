chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(!sender.tab||!sender.url?.startsWith('https://www.youtube.com/')||!/^[-\w]{11}$/.test(msg.video))return false;
 fetch('http://127.0.0.1:8787/api/v1/companion?video='+encodeURIComponent(msg.video),{redirect:'error',credentials:'omit',signal:AbortSignal.timeout(8000)})
 .then(r=>r.ok?r.json():{missing:true}).then(reply).catch(()=>reply({offline:true}));
 return true
});
