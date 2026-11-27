(() => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';
  const post = async (url, body={}) => {
    const res = await fetch(url, {method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:JSON.stringify(body)});
    const data = await res.json().catch(()=>({}));
    if (!res.ok) throw new Error(data.error || 'Request failed');
    return data;
  };
  const setText = (id, value) => { const el=document.getElementById(id); if(el) el.textContent=value; };

  // Driver side: acquire GPS only after the driver explicitly starts the trip.
  if (window.DRIVER_TRACKING) {
    const start=document.getElementById('startTracking'), stop=document.getElementById('stopTracking');
    const msg=document.getElementById('gpsMessage');
    let timer=null, lastPosition=null, map=null, marker=null;
    if (window.L && document.getElementById('driverMap')) {
      map=L.map('driverMap').setView([11.0,78.0],7);
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap'}).addTo(map);
    }
    const sendPosition = async () => {
      if (!lastPosition) return;
      try { await post('/api/driver/location',{latitude:lastPosition.coords.latitude,longitude:lastPosition.coords.longitude,accuracy:lastPosition.coords.accuracy});
        msg.textContent='GPS updated at '+new Date().toLocaleTimeString();
      } catch(e) { msg.textContent=e.message; }
    };
    start?.addEventListener('click', async () => {
      if (!navigator.geolocation) { msg.textContent='This browser does not support GPS.'; return; }
      try { await post('/api/driver/tracking/start'); } catch(e) { msg.textContent=e.message; return; }
      start.disabled=true; stop.disabled=false; setText('trackingStatus','Live sharing active');
      navigator.geolocation.getCurrentPosition(async pos => {
        lastPosition=pos;
        if(map){const pt=[pos.coords.latitude,pos.coords.longitude];map.setView(pt,16);marker=L.marker(pt).addTo(map).bindPopup('Your bus location');}
        await sendPosition();
        timer=setInterval(() => navigator.geolocation.getCurrentPosition(async p=>{lastPosition=p; if(map){const pt=[p.coords.latitude,p.coords.longitude];marker?.setLatLng(pt);map.panTo(pt);} await sendPosition();}, err=>{msg.textContent='GPS error: '+err.message;},{enableHighAccuracy:true,maximumAge:0,timeout:15000}),5000);
      }, err=>{msg.textContent='Location permission/GPS error: '+err.message;post('/api/driver/tracking/stop').catch(()=>{});start.disabled=false;stop.disabled=true;setText('trackingStatus','Not sharing');},{enableHighAccuracy:true,maximumAge:0,timeout:20000});
    });
    stop?.addEventListener('click', async () => {
      if(timer) clearInterval(timer); timer=null; lastPosition=null;
      try { await post('/api/driver/tracking/stop'); msg.textContent='Live location sharing stopped.'; }
      catch(e){msg.textContent=e.message;}
      start.disabled=false;stop.disabled=true;setText('trackingStatus','Not sharing');
    });
  }

  // Admin, faculty and student map: refresh current active bus positions every 5 sec.
  const mapEl=document.getElementById('liveBusMap');
  if (mapEl && window.L) {
    const map=L.map('liveBusMap').setView([11.0,78.0],7);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap'}).addTo(map);
    const markers=new Map(), lines=new Map(), pathPins=new Map();
    async function refresh(){
      try {
        const res=await fetch('/api/bus/live-locations'); if(!res.ok) throw new Error('Could not load live locations');
        const data=await res.json(); const active=new Set();
        data.buses.forEach(bus=>{
          const key=String(bus.route_id), point=[bus.latitude,bus.longitude]; active.add(key);
          const popup=`<b>Bus ${bus.bus_number}</b><br>${bus.route_name}<br>Driver: ${bus.driver_name}<br>Updated: ${bus.recorded_at}`;
          if(markers.has(key)){markers.get(key).setLatLng(point).setPopupContent(popup);} else {markers.set(key,L.marker(point).addTo(map).bindPopup(popup));}
          const path=bus.path||[];
          if(lines.has(key)){lines.get(key).setLatLngs(path);} else if(path.length>1){lines.set(key,L.polyline(path,{weight:4,opacity:.75}).addTo(map));}
          // Mark each recorded GPS point so the travelled places are visible as pins.
          if(pathPins.has(key)){pathPins.get(key).forEach(pin=>map.removeLayer(pin));}
          pathPins.set(key,path.map((pt,i)=>L.circleMarker(pt,{radius: i===path.length-1 ? 5 : 3,weight:1,fillOpacity:.65}).addTo(map)));
        });
        for(const [key,m] of markers){if(!active.has(key)){map.removeLayer(m);markers.delete(key);}}
        for(const [key,l] of lines){if(!active.has(key)){map.removeLayer(l);lines.delete(key);}}
        for(const [key,pins] of pathPins){if(!active.has(key)){pins.forEach(pin=>map.removeLayer(pin));pathPins.delete(key);}}
        const list=document.getElementById('liveBusList');
        if(list) list.textContent=data.buses.length ? data.buses.map(b=>`Bus ${b.bus_number} · ${b.route_name} · ${b.driver_name} · ${b.recorded_at}`).join(' | ') : 'No drivers are sharing live locations right now.';
        if(data.buses.length && !window._busMapCentered){map.fitBounds(data.buses.map(b=>[b.latitude,b.longitude]),{padding:[30,30],maxZoom:14});window._busMapCentered=true;}
      } catch(e){setText('liveBusList',e.message);}
    }
    refresh(); setInterval(refresh,5000);
  }
})();
