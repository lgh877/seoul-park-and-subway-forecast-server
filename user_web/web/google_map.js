/* Google Maps JS API, loaded once; no unofficial tile URLs. */
(() => {
  let loading, shared;
  window.gm_authFailure = () => { if (shared) { shared.failed = true; fail(shared); } };
  function fail(h) { if (h.lease) { h.el.dataset.mapError = 'true'; h.error(); } }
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
    // Reuse the map and its DOM node except when the color scheme changes.
    const h = shared ??= {el:document.createElement('div'),data:{roads:[],selected:-1},markers:[],raf:0,clock:0,visible:false};
    const lease = {h};
    h.lease=lease; h.tap=tap; h.error=error; h.enabled=true;
    h.el.style.cssText='width:100%;height:100%;';
    el.appendChild(h.el);
    h.visible=false;
    h.intersection?.disconnect();
    h.intersection=new IntersectionObserver(entries=>{
      if(h.lease!==lease)return;
      h.visible=entries[entries.length-1].isIntersecting;
      repaint(h);
    });
    h.intersection.observe(h.el);
    if(h.failed){queueMicrotask(()=>{if(h.lease===lease)fail(h);});return lease;}
    if(h.map){google.maps.event.trigger(h.map,'resize');repaint(h);return lease;}
    load(key).then(() => {
      if(!h.lease||h.map||h.failed)return;
      initMap(h);
    }).catch(e=>{console.error(e);h.failed=true;fail(h);});
    return lease;
  }
  function initMap(h,camera) {
      h.night=!!h.data.night;
      h.map = new google.maps.Map(h.el,{center:camera?.center??{lat:37.52,lng:126.966},zoom:camera?.zoom??11,colorScheme:h.night?'DARK':'LIGHT',mapTypeId:mapType(h),tilt:0,minZoom:9,maxZoom:18,disableDefaultUI:true,gestureHandling:'greedy',clickableIcons:false,keyboardShortcuts:true});
      h.markers = points.map((position,i)=>{
        const m = new google.maps.Marker({map:h.map,position,title:names[i],label:{text:['강남 2','여의도','P1','P3','신분당'][i],color:'#fff',fontWeight:'bold',fontSize:'12px'},icon:{path:google.maps.SymbolPath.CIRCLE,scale:22,fillColor:'#17283e',fillOpacity:1,strokeColor:colors[i],strokeWeight:3}});
        m.addListener('click',()=>h.tap?.(i)); return m;
      });
      const merged = new google.maps.Marker({map:h.map,position:{lat:37.497125,lng:127.028025},title:'강남역',label:{text:'강남역',color:'#fff',fontWeight:'bold',fontSize:'12px'},icon:{path:google.maps.SymbolPath.CIRCLE,scale:22,fillColor:'#17283e',fillOpacity:1,strokeColor:colors[0],strokeWeight:3}});
      merged.addListener('click',()=>h.tap?.(0)); h.markers.push(merged);
      const overlay = new google.maps.OverlayView(); h.overlay=overlay;
      overlay.onAdd = () => { const canvas=document.createElement('canvas'); canvas.style.cssText='position:absolute;pointer-events:none;'; overlay.getPanes().overlayLayer.appendChild(canvas); h.canvas=canvas; };
      overlay.onRemove = () => { h.canvas?.remove(); h.canvas=null; };
      overlay.draw = () => { gangnamVisibility(h); paint(h,h.clock); }; overlay.setMap(h.map);
      const cars = new google.maps.OverlayView();
      h.carOverlay = cars;
      cars.onAdd = () => { h.carNodes = new Map(); };
      cars.onRemove = () => { for (const el of h.carNodes.values()) el.remove(); h.carNodes.clear(); };
      cars.draw = () => drawParkingCars(h);
      cars.setMap(h.map);
      if(!camera)fit(h,[...points,{lat:37.546,lng:126.902},{lat:37.516,lng:127.033}]);
      h.listeners=[h.map.addListener('zoom_changed',()=>{gangnamVisibility(h);paint(h,h.clock); schedule(h);}),h.map.addListener('idle',()=>{gangnamVisibility(h);paint(h,h.clock);schedule(h);})];
      h.resize = new ResizeObserver(()=>paint(h,h.clock)); h.resize.observe(h.el);
      updateMarkers(h); schedule(h);
  }
  function syncScheme(h) {
    if(!h.map || h.night===!!h.data.night)return false;
    const camera={center:h.map.getCenter(),zoom:h.map.getZoom()};
    if(h.raf)cancelAnimationFrame(h.raf);
    h.raf=0;h.lastFrame=null;
    h.resize?.disconnect();
    for(const listener of h.listeners??[])listener.remove();
    for(const badge of Object.values(h.badges??{}))badge.setMap(null);
    h.badges={};
    for(const marker of h.markers){google.maps.event.clearInstanceListeners(marker);marker.setMap(null);}
    h.markers=[];
    h.overlay?.setMap(null);h.carOverlay?.setMap(null);
    google.maps.event.clearInstanceListeners(h.map);
    h.map=null;
    h.el.replaceChildren();
    initMap(h,camera);
    return true;
  }
  function gangnamVisibility(h) {
    if(h.markers.length!==6)return;
    const zoom=h.map.getZoom()??11;
    const projection=h.overlay?.getProjection();
    const a=projection?.fromLatLngToDivPixel(h.markers[0].getPosition());
    const b=projection?.fromLatLngToDivPixel(h.markers[4].getPosition());
    const gap=a&&b?Math.abs(a.y-b.y):0;
    const subway=!!h.data.parkingLabels?.[5];
    h.gangnamSplit=zoom>=15 && gap>=(subway?(h.gangnamSplit?110:126):(h.gangnamSplit?48:64));
    for(const i of [0,4,5]) {
      const visible=i===5?!h.gangnamSplit:h.gangnamSplit;
      h.markers[i].setVisible(visible);
      if(h.badges?.[i]?.el)h.badges[i].el.style.display=visible?'':'none';
    }
  }
  function renderBadge(badge, parking) {
    const el=badge.el;
    if(!el || badge.rendered===badge.text)return;
    badge.rendered=badge.text;
    if(parking){el.textContent=badge.text;return;}
    const sections=badge.text.split('\n\n');
    const hues={'2호선':'#008c40','5호선':'#8653ad','9호선':'#8b7546','신분당선':'#d4003b'};
    el.style.padding='0';el.style.overflow='hidden';el.style.minWidth='132px';
    el.style.font='12px/1.2 sans-serif';
    const signature=sections.slice(1).map(s=>s.split('\n')[0]).join('|');
    if(badge.signature!==signature || !badge.parts){
      badge.signature=signature;el.replaceChildren();
      const header=document.createElement('div');
      header.style.cssText='background:#e8eef6;text-align:center;font-weight:bold;padding:3px 5px;';
      el.appendChild(header);badge.header=header;badge.parts=[];
      for(const section of sections.slice(1)){
        const name=section.split('\n')[0], color=hues[name]||'#17283e';
        const part=document.createElement('div');
        part.style.cssText=`background:${color}0e;border-top:1px solid #cbd5e1;border-left:3px solid ${color};padding:3px 5px;`;
        const title=document.createElement('div');title.style.cssText=`font-weight:bold;color:${color};`;title.textContent=name;
        const body=document.createElement('div');part.append(title,body);el.appendChild(part);badge.parts.push(body);
      }
    }
    badge.header.textContent=sections[0];
    sections.slice(1).forEach((section,i)=>{badge.parts[i].textContent=section.split('\n').slice(1).join('\n');});
  }
  function updateMarkers(h) {
    h.markers.forEach((m,i)=>{
      const parking=i===2||i===3;
      const fill=h.data.selected===i?'#1d4ed8':'#2563eb';
      if(parking) {
        m.setIcon({path:'M 0,-54 C -13,-54 -21,-44 -21,-32 C -21,-19 0,0 0,0 C 0,0 21,-19 21,-32 C 21,-44 13,-54 0,-54 Z',scale:1,anchor:new google.maps.Point(0,0),labelOrigin:new google.maps.Point(0,-33),fillColor:fill,fillOpacity:1,strokeColor:'#ffffff',strokeWeight:2});
      } else {
        m.setIcon({...m.getIcon(),fillColor:(h.data.selected===i||(i===5&&(h.data.selected===0||h.data.selected===4)))?'#2563eb':'#17283e'});
      }
      const text=h.data.parkingLabels?.[i];
      if(!h.badges)h.badges={};
      if(text && !h.badges[i]) {
        const badge=new google.maps.OverlayView();
        badge.onAdd=()=>{const el=document.createElement('div');el.style.cssText='position:absolute;background:white;color:#17283e;border:1px solid #2563eb;border-radius:12px;padding:4px 7px;font:bold 12px sans-serif;white-space:pre;pointer-events:none;';badge.el=el;badge.getPanes().overlayLayer.appendChild(el);};
        badge.draw=()=>{const p=badge.getProjection()?.fromLatLngToDivPixel(m.getPosition());if(p&&badge.el){badge.el.style.left=(p.x+24)+'px';badge.el.style.top=(p.y-(parking?45:22))+'px';renderBadge(badge,parking);badge.el.style.display=m.getVisible()?'':'none';}};
        badge.onRemove=()=>badge.el?.remove();
        badge.text=text;h.badges[i]=badge;badge.setMap(h.map);
      } else if(text) {h.badges[i].text=text;h.badges[i].draw();}
      else if(h.badges[i]) {h.badges[i].setMap(null);delete h.badges[i];}
    });
    gangnamVisibility(h);
  }
  function canPaint(h) { return !!(h.lease && h.visible && !document.hidden && h.el.isConnected); }
  function canAnimate(h) { return canPaint(h) && h.enabled && h.map && h.map.getZoom()>=14 && !h.data.reducedMotion && h.data.roads.some(r=>r.density>0); }
  function schedule(h) {
    if(!canAnimate(h)) { if(h.raf)cancelAnimationFrame(h.raf); h.raf=0; h.lastFrame=null; return; }
    if(h.raf)return;
    h.raf=requestAnimationFrame(t=>{
      h.raf=0;
      if(!canAnimate(h)){h.lastFrame=null;return;}
      if(h.lastFrame!=null)h.clock+=Math.max(0,t-h.lastFrame);
      h.lastFrame=t;paint(h,h.clock);schedule(h);
    });
  }
  function drawParkingCars(h) {
    const overlay=h.carOverlay, nodes=h.carNodes, projection=overlay?.getProjection();
    if(!nodes||!projection)return;
    const zoom=h.map.getZoom()??11;
    const layouts=h.data.parkingCars??[];
    const keep=new Set();
    for(const layout of layouts){
      keep.add(layout.lot);
      let el=nodes.get(layout.lot);
      if(!el){
        el=document.createElement('div');
        el.style.cssText='position:absolute;pointer-events:none;white-space:pre;font-family:monospace;line-height:1;transform:translate(-50%,-50%);text-align:left;';
        overlay.getPanes().overlayLayer.appendChild(el);nodes.set(layout.lot,el);
      }
      if(el.textContent!==layout.text)el.textContent=layout.text;
      const p=projection.fromLatLngToDivPixel(new google.maps.LatLng(layout.lat,layout.lng));
      el.style.display=zoom>=17&&p?'':'none';
      if(p){el.style.left=p.x+'px';el.style.top=p.y+'px';}
      el.style.fontSize=(7*Math.pow(2,zoom-17))+'px';
    }
    for(const [lot,el] of nodes)if(!keep.has(lot)){el.remove();nodes.delete(lot);}
  }
  function repaint(h){drawParkingCars(h);paint(h,h.clock);schedule(h);}
  document.addEventListener('visibilitychange',()=>{if(shared)repaint(shared);});
  function paint(h,t) {
    if(!canPaint(h))return;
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
  function mapType(h){return ['roadmap','satellite','hybrid'].includes(h.data.mapType)?h.data.mapType:'roadmap';}
  function current(lease){return lease.h.lease===lease?lease.h:null;}
  window.seoulGoogle={create,
    update(lease,json){const h=current(lease);if(!h||h.json===json)return;const previous=h.data.selected, previousLabels=JSON.stringify(h.data.parkingLabels);h.json=json;h.data=JSON.parse(json);if(h.map){if(syncScheme(h))return;const type=mapType(h);if(h.map.getMapTypeId()!==type){h.map.setMapTypeId(type);h.map.setTilt(0);}if(previous!==h.data.selected||previousLabels!==JSON.stringify(h.data.parkingLabels))updateMarkers(h);repaint(h);}},
    move(lease,lat,lng,zoom){const h=current(lease);if(h?.map){h.map.panTo({lat,lng});if(h.map.getZoom()!==zoom)h.map.setZoom(zoom);}},
    zoom(lease,d){const h=current(lease);if(h?.map)h.map.setZoom(Math.max(9,Math.min(18,h.map.getZoom()+d)));},
    fit(lease,json){const h=current(lease);if(h)fit(h,JSON.parse(json));},
    interactive(lease,enabled){const h=current(lease);if(h){h.enabled=enabled;h.el.style.pointerEvents=enabled?'auto':'none';repaint(h);}},
    destroy(lease){const h=current(lease);if(!h)return;h.lease=null;h.visible=false;h.tap=null;h.error=null;h.intersection?.disconnect();schedule(h);h.el.remove();}
  };
})();
