/* ريحانة — يشتغل من غير نت بعد أول فتح */
var CACHE='rayhana-v7';
var SHELL=['./','index.html','app.webmanifest','icon.svg','privacy.html','assets/audio/welcome-dz.mp3'];
/* أصوات التطبيق بالجزائري — بتتحفظ كلها أول مرة عشان تشتغل من غير نت */
var VOICE=['assets/audio/voice/2-voice-tabs-1.json','assets/audio/voice/3-voice-nums-1.json','assets/audio/voice/4-voice-nums-2.json','assets/audio/voice/5-voice-nums-3.json','assets/audio/voice/6-voice-prayer-1.json','assets/audio/voice/7-voice-prayer-2.json','assets/audio/voice/8-voice-prayer-3.json','assets/audio/voice/9-voice-huruf-toddler.json'];

/* خرطة الأصوات: كل رابط صوت قديم في التطبيق -> المقطع الجزائري اللي يقابله */
var TABIDS={'tab-01':'tab-day','tab-02':'tab-surahs','tab-03':'tab-games','tab-04':'tab-hadith','tab-05':'tab-quiz','tab-06':'tab-parent','tab-07':'tab-adhkar','tab-09':'tab-stories','tab-10':'tab-akhlaq','tab-11':'tab-asma','tab-12':'tab-words','tab-13':'tab-din','tab-14':'tab-duas','tab-15':'tab-prayer'};
function voiceId(u){
  var m;
  if((m=u.match(/\/audio\/tabs\/(tab-[0-9]+)\.mp3$/)))return TABIDS[m[1]]||'';
  if((m=u.match(/\/audio\/nums\/num-([0-9]+)\.mp3$/)))return 'num-'+m[1];
  if(/say-pass\.mp3$/.test(u))return 'result-pass';
  if(/say-fail\.mp3$/.test(u))return 'result-fail';
  if(/qibla-right\.mp3$/.test(u))return 'qibla-right';
  if((m=u.match(/\/audio\/huruf\/huruf-([0-9]+)\.mp3$/)))return 'huruf-'+m[1];
  if((m=u.match(/\/audio\/toddler\/([a-z0-9]+)\.mp3$/)))return 'toddler-'+m[1];
  if((m=u.match(/\/audio\/prayer\/(wudu|salah)-([0-9]+)\.mp3$/)))return 'prayer-'+m[1]+'-'+m[2];
  if(/\/assets\/audio\/welcome-dz\.mp3$/.test(u))return 'welcome';
  return '';
}
var VZ={},VZ_LOADING=null;
function vzBytes(b64){
  var b=atob(b64),n=b.length,u=new Uint8Array(n);
  for(var i=0;i<n;i++)u[i]=b.charCodeAt(i);
  return u;
}
function vzChunk(f){
  return caches.open(CACHE).then(function(c){
    return c.match(f).then(function(r){
      if(r)return r.json();
      return fetch(f).then(function(r2){
        if(r2&&r2.ok){c.put(f,r2.clone());return r2.json();}
        return null;
      }).catch(function(){return null;});
    });
  }).catch(function(){return null;});
}
function vzLoadAll(){
  if(VZ_LOADING)return VZ_LOADING;
  VZ_LOADING=Promise.all(VOICE.map(function(f){
    return vzChunk(f).then(function(j){if(j)for(var k in j)VZ[k]=j[k];});
  }));
  return VZ_LOADING;
}
function vzRespond(id,req){
  return vzLoadAll().then(function(){
    var s=VZ[id];
    if(!s)return fetch(req).catch(function(){return new Response('',{status:404});});
    var u=vzBytes(s);
    return new Response(u,{status:200,headers:{'Content-Type':'audio/mpeg','Content-Length':String(u.length),'Accept-Ranges':'none','Cache-Control':'public,max-age=31536000'}});
  }).catch(function(){return fetch(req).catch(function(){return new Response('',{status:404});});});
}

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
  var vid=voiceId(req.url);
  if(vid){e.respondWith(vzRespond(vid,req));return;}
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
