const CACHE='cadence-shell-v5';
const ASSETS=['/offline','/manifest.webmanifest','/static/css/base.css','/static/js/app.js','/static/js/api.js','/static/js/views.js','/static/js/db.js','/static/js/pwa.js','/static/js/extras.js','/static/fonts/dm-sans-latin.woff2','/static/icons/icon-192.png','/static/icons/icon-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS))));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('message',e=>{if(e.data?.type==='ACTIVATE')self.skipWaiting();});
self.addEventListener('fetch',e=>{
 const url=new URL(e.request.url);if(url.origin!==location.origin||e.request.method!=='GET'||url.pathname.startsWith('/api/'))return;
 if(e.request.mode==='navigate') {e.respondWith(fetch(e.request).catch(()=>caches.match('/offline')));return;}
 if(ASSETS.includes(url.pathname))e.respondWith(caches.match(e.request).then(c=>c||fetch(e.request)));
});
self.addEventListener('push',e=>{let data;try{data=e.data.json();}catch{data={title:'Cadence',body:'A task is due.'};}e.waitUntil(self.registration.showNotification(data.title||'Cadence',{body:data.body||'',tag:data.tag||'cadence',icon:'/static/icons/icon-192.png',data:{url:'/today'}}));});
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(wins=>{const found=wins.find(w=>new URL(w.url).origin===location.origin);return found?found.focus():clients.openWindow('/today');}));});
