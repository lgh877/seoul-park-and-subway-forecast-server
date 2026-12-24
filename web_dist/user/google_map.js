/* Google Maps JS API, loaded once; no unofficial tile URLs. */
(() => {
  let loading, active = new Set();
  window.gm_authFailure = () => { for (const h of active) fail(h); };
  function fail(h) { if (!h.dead) { h.el.dataset.mapError = 'true'; h.error(); } }
  function load(key) {
    if (!key) return Promise.reject(new Error('Missing Google Maps API key'));
    if (!loading) loading = new Promise((resolve,reject) => {
      const script = document.createElement('script');
      const callback = '__seoulGoogleReady';
      const timeout = setTimeout(() => reject(new Error('Google Maps timeout')), 25000);
      window[callback] = () => { clearTimeout(timeout); resolve(); };
      script.src = 'https://maps.googleapis.com/maps/api/js?' + new URLSearchParams({key,callback,loading:'async',v:'quarterly',language:'ko',region:'KR'});
      script.async = true; script.onerror = () => {clearTimeout(timeout); reject(new Error('Google Maps load failed'));};
      document.head.appendChild(script);
    });
    return loading;
  }
  const points = [{lat:37.49795,lng:127.0276},{lat:37.5216,lng:126.9242},{lat:37.522752,lng:126.9395997},{lat:37.532383,lng:126.9236764},{lat:37.4963,lng:127.02845}];
  const names = ['강남역 2호선','여의도역 5·9호선','여의도 1주차장','여의도 3주차장','강남역 신분당선'];
  const colors = ['#00a84d','#996cac','#2563eb','#2563eb','#d4003b'];
  function fit(h, pts) { if(!h.map) return; const bounds = new google.maps.LatLngBounds(); pts.forEach(p=>bounds.extend(p)); h.map.fitBounds(bounds,{top:100,bottom:110,left:40,right:40}); }
  function create(el,key,tap,error) {
    const h = {el,tap,error,data:{roads:[],selected:-1},dead:false,markers:[],raf:0}; active.add(h);
    load(key).then(() => {
      if(h.dead) return;
      h.map = new google.maps.Map(el,{center:{lat:37.52,lng:126.966},zoom:11,minZoom:9,maxZoom:18,disableDefaultUI:true,gestureHandling:'greedy',clickableIcons:false,keyboardShortcuts:true});
      h.markers = points.map((position,i)=>{
        const m = new google.maps.Marker({map:h.map,position,title:names[i],label:{text:['강남 2','여의도','P1','P3','신분당'][i],color:'#fff',fontWeight:'bold',fontSize:'12px'},icon:{path:google.maps.SymbolPath.CIRCLE,scale:22,fillColor:'#17283e',fillOpacity:1,strokeColor:colors[i],strokeWeight:3}});
        m.addListener('click',()=>tap(i)); return m;
      });
      const overlay = new google.maps.OverlayView(); h.overlay=overlay;
      overlay.onAdd = () => { const canvas=document.createElement('canvas'); canvas.style.cssText='position:absolute;pointer-events:none;'; overlay.getPanes().overlayLayer.appendChild(canvas); h.canvas=canvas; };
      overlay.onRemove = () => { h.canvas?.remove(); h.canvas=null; };
      overlay.draw = () => paint(h,performance.now()); overlay.setMap(h.map);
      fit(h,[...points,{lat:37.546,lng:126.902},{lat:37.516,lng:127.033}]);
      h.listeners=[h.map.addListener('zoom_changed',()=>{paint(h,performance.now()); schedule(h);}),h.map.addListener('idle',()=>{paint(h,performance.now());schedule(h);})];
      h.resize = new ResizeObserver(()=>paint(h,performance.now())); h.resize.observe(el);
      updateMarkers(h); schedule(h);
    }).catch(e=>{console.error(e);fail(h);});
    return h;
  }
  function updateMarkers(h) { h.markers.forEach((m,i)=>m.setIcon({...m.getIcon(),fillColor:h.data.selected===i?'#2563eb':'#17283e'})); }
  function schedule(h) { if(h.dead||h.raf||!h.map||h.map.getZoom()<14||h.data.reducedMotion||!h.data.roads.some(r=>r.density>0)) return; h.raf=requestAnimationFrame(t=>{h.raf=0;paint(h,t);schedule(h);}); }
  function paint(h,t) {
    const c=h.canvas, p=h.overlay?.getProjection(); if(!c||!p||!h.map) return;
    const w=h.el.clientWidth, ht=h.el.clientHeight; if(!w||!ht) return;
    const center=h.map.getCenter(); if(!center)return;
    const mid=p.fromLatLngToDivPixel(center); if(!mid)return;
    const x=mid.x-w/2,y=mid.y-ht/2, dpr=Math.min(devicePixelRatio||1,2);
    c.style.left=x+'px';c.style.top=y+'px';c.style.width=w+'px';c.style.height=ht+'px';
    if(c.width!==Math.round(w*dpr)||c.height!==Math.round(ht*dpr)){c.width=Math.round(w*dpr);c.height=Math.round(ht*dpr);}
    const ctx=c.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,ht);
    const large=h.map.getZoom()>=14;
    for(const r of h.data.roads){
      const a=p.fromLatLngToDivPixel(new google.maps.LatLng(r.path[0])), b=p.fromLatLngToDivPixel(new google.maps.LatLng(r.path[r.path.length-1])); if(!a||!b)continue;
      const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy);if(len<1)continue;
      const gap=large?10:3.4, ax=a.x-x-dy/len*gap,ay=a.y-y+dx/len*gap;
      const width=(large?5:2.6)+r.density*(large?.35:.18), color=r.value==null?'#94a3b8':r.value<1000?'#00a67c':r.value<2500?'#f59e0b':'#e73350';
      ctx.save();ctx.translate(ax,ay);ctx.rotate(Math.atan2(dy,dx));ctx.lineCap='round';
      for(const [col,sw] of [['white',width+4],[r.stroke,width+2],[color,width]]){ctx.strokeStyle=col;ctx.lineWidth=sw;ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(len,0);ctx.stroke();}
      if(large&&!h.data.reducedMotion&&r.density>0){const n=Math.min(r.density,Math.floor(len/24));ctx.font='19px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';for(let i=0;i<n;i++){ctx.save();ctx.translate(len*((t/10000+i/n)%1),0);ctx.scale(-1,1);ctx.fillText('🚗',0,0);ctx.restore();}}
      else if(len>32){ctx.strokeStyle='white';ctx.lineWidth=1.8;ctx.beginPath();ctx.moveTo(len*.58-3,-3);ctx.lineTo(len*.58+3,0);ctx.lineTo(len*.58-3,3);ctx.stroke();}ctx.restore();
    }
  }
  window.seoulGoogle={create,update(h,json){h.data=JSON.parse(json);if(h.map){updateMarkers(h);paint(h,performance.now());schedule(h);}},move(h,lat,lng,zoom){if(h.map){h.map.setCenter({lat,lng});h.map.setZoom(zoom);}},zoom(h,d){if(h.map)h.map.setZoom(Math.max(9,Math.min(18,h.map.getZoom()+d)));},fit(h,json){fit(h,JSON.parse(json));},interactive(h,enabled){h.el.style.pointerEvents=enabled?'auto':'none';},destroy(h){h.dead=true;active.delete(h);cancelAnimationFrame(h.raf);h.resize?.disconnect();h.listeners?.forEach(l=>l.remove());h.overlay?.setMap(null);h.markers.forEach(m=>{google.maps.event.clearInstanceListeners(m);m.setMap(null);});h.el.replaceChildren();}};
})();
