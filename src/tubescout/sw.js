const cacheName="tubescout-shell-5", assets=["/creator","/creator.js","/app","/manifest.webmanifest","/192.png","/512.png"];
self.addEventListener("install",e=>e.waitUntil(caches.open(cacheName).then(c=>c.addAll(assets))));
self.addEventListener("fetch",e=>{
 const u=new URL(e.request.url);
 if(u.origin===location.origin && assets.includes(u.pathname) && !u.search && e.request.method==="GET")
 e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));
});
