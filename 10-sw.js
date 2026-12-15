/* ريحانة — يشتغل من غير نت بعد أول فتح */
var CACHE='rayhana-v5';
var SHELL=['./','index.html','app.webmanifest','icon.svg','privacy.html','assets/audio/welcome-dz.mp3'];
/* أصوات التطبيق بالجزائري — بتتحفظ كلها أول مرة عشان تشتغل من غير نت */
var VOICE=['assets/audio/voice/voice-tabs-1.json','assets/audio/voice/voice-nums-1.json','assets/audio/voice/voice-nums-2.json','assets/audio/voice/voice-nums-3.json','assets/audio/voice/voice-prayer-1.json','assets/audio/voice/voice-prayer-2.json','assets/audio/voice/voice-prayer-3.json'];
self.addEventListener('install',function(e){
  e.waitUntil(caches.open(CACHE).then(function(c){
    return c.addAll(SHELL).catch(function(){}).then(function(){
      return Promise.all(VOICE.map(function(f){return c.add(f).catch(function(){});}));
    });
  }).then(function(){return self.skipWaiting();}));
});
self.addEventListener('activate',function(e){
  e.waitUntil(caches.keys().then(function(ks){
    return Promise.all(ks.map(function(k){return k===CACHE?null:caches.delete(k);}));
  }).then(function(){return self.clients.claim();}));
});
self.addEventListener('fetch',function(e){
  var req=e.request;
  if(req.method!=='GET')return;
  var url=new URL(req.url);
  if(url.origin!==self.location.origin)return;
  var scope=new URL('./',self.location).pathname;
  if(url.pathname.indexOf(scope)!==0)return;
  if(url.pathname.indexOf('.json')!==-1){
    e.respondWith(fetch(req).then(function(r){
      if(r&&r.ok){var cp=r.clone();caches.open(CACHE).then(function(c){c.put(req,cp);});}
      return r;
    }).catch(function(){return caches.match(req);}));
    return;
  }
  var isDoc=(req.mode==='navigate')||/\.html$/.test(url.pathname)||url.pathname.slice(-1)==='/';
  if(isDoc){
    e.respondWith(fetch(req).then(function(r){
      if(r&&r.ok){var cp=r.clone();caches.open(CACHE).then(function(c){c.put(req,cp);});}
      return r;
    }).catch(function(){return caches.match(req).then(function(h){return h||caches.match('index.html');});}));
    return;
  }
  e.respondWith(caches.match(req).then(function(hit){
    if(hit)return hit;
    return fetch(req).then(function(r){
      if(r&&r.ok&&r.type==='basic'){var cp=r.clone();caches.open(CACHE).then(function(c){c.put(req,cp);});}
      return r;
    }).catch(function(){return caches.match('index.html');});
  }));
});
