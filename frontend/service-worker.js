const SHELL_CACHE='heatshield-shell-v1';
const DATA_CACHE='heatshield-data-v1';
const translations=self.location.port==='5500'?'/i18n':'/static/i18n';
const SHELL=['/','/style.css','/script.js','/manifest.json','/icon.svg',`${translations}/en.json`,`${translations}/hi.json`,'/vendor/leaflet/leaflet.css','/vendor/leaflet/leaflet.js','/vendor/leaflet/images/marker-icon.png','/vendor/leaflet/images/marker-icon-2x.png','/vendor/leaflet/images/marker-shadow.png','/vendor/chartjs/chart.umd.min.js'];
self.addEventListener('install',event=>event.waitUntil(caches.open(SHELL_CACHE).then(cache=>cache.addAll(SHELL)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>![SHELL_CACHE,DATA_CACHE].includes(key)).map(key=>caches.delete(key)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{
  const request=event.request;
  if(request.method!=='GET')return;
  const url=new URL(request.url);
  if(url.pathname==='/api/dashboard'){
    event.respondWith(fetch(request).then(response=>{if(response.ok){const copy=response.clone();caches.open(DATA_CACHE).then(cache=>cache.put(request,copy));}return response;}).catch(async()=>{
      const exact=await caches.match(request);if(exact)return exact;
      const candidates=await caches.open(DATA_CACHE);const keys=await candidates.keys();const last=keys.filter(key=>new URL(key.url).pathname==='/api/dashboard').at(-1);if(last)return candidates.match(last);
      throw new Error('No cached dashboard response is available.');
    }));
    return;
  }
  if(url.origin!==self.location.origin)return;
  if(SHELL.includes(url.pathname)||url.pathname.startsWith('/vendor/')){
    event.respondWith(caches.match(request).then(cached=>cached||fetch(request).then(response=>{if(response.ok)caches.open(SHELL_CACHE).then(cache=>cache.put(request,response.clone()));return response;})));
  }
});
