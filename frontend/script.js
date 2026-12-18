const API = window.location.port === '5500' ? 'http://127.0.0.1:8000/api' : '/api';
const RISK_COLORS = {Low:'#2c9561',Moderate:'#bf9200',High:'#df792e','Very High':'#cf4948',Extreme:'#852bb0'};
const CITY_COORDS = {Delhi:[28.6139,77.2090],Jaipur:[26.9124,75.7873],Lucknow:[26.8467,80.9462],Ahmedabad:[23.0225,72.5714],Nagpur:[21.1458,79.0882]};
const state = {city:'Delhi',source:'live',dashboard:null,customLocation:null,locations:[],language:'en',translations:null,maps:[],charts:[],scenarioTimer:null,scenarioRequestId:0};
const $ = (selector,root=document) => root.querySelector(selector);
const $$ = (selector,root=document) => [...root.querySelectorAll(selector)];
const text = (id,value) => {const node=document.getElementById(id);if(node)node.textContent=value;};
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const escapeHtml = value => String(value).replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));

async function fetchApi(path,options={}){
  const response=await fetch(`${API}${path}`,{...options,signal:AbortSignal.timeout(15000)});
  let payload;try{payload=await response.json();}catch{throw new Error(`The API returned an unreadable response (${response.status}).`);}
  if(!response.ok)throw new Error(payload.detail||`Request failed (${response.status}).`);
  return payload;
}
function formatDate(value,includeYear=false){const date=new Date(value);return Number.isNaN(date.getTime())?value:date.toLocaleString('en-IN',{weekday:'short',day:'2-digit',month:'short',...(includeYear?{year:'numeric'}:{}),hour:'2-digit',minute:'2-digit'});}
function setTheme(theme){document.documentElement.dataset.theme=theme;const button=$('#theme-toggle'),dark=theme==='dark';button.innerHTML=dark?'<span aria-hidden="true">☀</span><span class="theme-label" data-i18n="light_mode">Light mode</span>':'<span aria-hidden="true">☾</span><span class="theme-label" data-i18n="dark_mode">Dark mode</span>';const label=state.translations?.[dark?'light_mode':'dark_mode']||(dark?'Light mode':'Dark mode');button.querySelector('.theme-label').textContent=label;button.setAttribute('aria-label',`Switch to ${label.toLowerCase()}`);button.title=`Switch to ${label.toLowerCase()}`;try{localStorage.setItem('heatshield-theme',theme);}catch{}if(state.dashboard)renderCharts(state.dashboard);}
function initTheme(){let saved='light';try{saved=localStorage.getItem('heatshield-theme')||'light';}catch{}setTheme(saved==='dark'?'dark':'light');$('#theme-toggle').addEventListener('click',()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark'));}
function navigate(viewId){const view=document.getElementById(viewId);if(!view)return;$$('.page-view').forEach(page=>{const active=page===view;page.hidden=!active;page.classList.toggle('active',active);});$$('.sidebar nav a[data-view]').forEach(link=>{const active=link.dataset.view===viewId;link.classList.toggle('active',active);if(active)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');});if(history.replaceState)history.replaceState(null,'',`#${viewId==='overview'?'overview':viewId}`);requestAnimationFrame(()=>{if(viewId==='map-view')setTimeout(()=>refreshMapLayout(1),150);if(viewId==='overview')setTimeout(()=>refreshMapLayout(0),150);if(viewId==='forecast-view')state.charts.forEach(chart=>chart.resize());});}
function bindNavigation(){
  $$('.sidebar nav a[data-view],.brand[data-view]').forEach(link=>link.addEventListener('click',event=>{event.preventDefault();navigate(link.dataset.view);}));
  $$('[data-open-view]').forEach(button=>button.addEventListener('click',()=>navigate(button.dataset.openView)));
}
function initMaps(){
  if(!window.L){$('.map-preview').textContent='Map library unavailable. City risk table remains available.';$('.map-full').textContent='Map library unavailable. City risk table remains available.';return;}
  for(const id of ['map-preview','map-full']){const map=L.map(id,{scrollWheelZoom:false}).setView([24.5,78.5],4);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'&copy; OpenStreetMap'}).addTo(map);state.maps.push(map);}
  state.maps[0]?.fitBounds(Object.values(CITY_COORDS),{padding:[20,20]});
}
function refreshMapLayout(index){const map=state.maps[index];if(!map)return;map.invalidateSize({pan:false});map.fitBounds(Object.values(CITY_COORDS),{padding:[24,24]});}
function setLoading(loading){$('.kpis').setAttribute('aria-busy',String(loading));$('#city-select').disabled=loading&&!state.dashboard;$('#refresh-btn').disabled=loading;if(loading){text('source-status','Loading forecast…');$('#source-status').className='status-pill';}}
function showApiError(error){
  const box=$('#api-error');box.hidden=false;text('api-error-message',`${error.message} Current weather values are not available; verify the FastAPI backend and try refresh.`);const status=$('#source-status');status.textContent='API unavailable';status.className='status-pill error';
  ['risk-band','temperature','humidity','wind','heat-index','wbgt','heatwave-indicator'].forEach(id=>text(id,'—'));text('risk-subtitle','No current backend response');
  $('#city-table').innerHTML='<tr><td colspan="7" class="empty-state">No city data is available while the backend request is failing.</td></tr>';
  $('#priority-alerts').innerHTML='<p class="empty-state">Alerts unavailable because current backend weather data could not be loaded.</p>';
  $('#alert-list').innerHTML='<p class="empty-state">Alerts unavailable because current backend weather data could not be loaded.</p>';
  $('#advisory-list').innerHTML='<li class="empty-state">Advisories unavailable because current backend weather data could not be loaded.</li>';
  $('#map-source-tag').textContent='NO CURRENT DATA';$('#forecast-source-tag').textContent='NO CURRENT DATA';
  if(window.L)state.maps.forEach(map=>map.eachLayer(layer=>{if(layer instanceof L.CircleMarker)map.removeLayer(layer);}));
  text('forecast-meta','No forecast data is available.');text('advisory-band','Data unavailable');text('advisory-context','Recommendations cannot be updated without backend weather data.');
  state.charts.forEach(chart=>chart.destroy());state.charts=[];console.error(error);
}
let dashboardRequest=0;
function clearDashboard(){
  state.dashboard=null;
  clearTimeout(state.scenarioTimer);
  state.scenarioRequestId++;
  $$('.scenario-grid input').forEach(input=>input.disabled=true);
  for(const id of ['risk-band','temperature','humidity','wind','heat-index','wbgt','heatwave-indicator',
    'risk-subtitle','map-caption','map-full-caption','map-source-tag','forecast-source-tag','forecast-meta',
    'forecast-city-title','advisory-band','advisory-context','advisory-city','advisory-source-tag','alerts-updated',
    'scenario-hi','scenario-band','scenario-wbgt','scenario-assumptions','scenario-temp-value','scenario-humidity-value',
    'scenario-wind-value','scenario-solar-value'])text(id,'—');
  $('#heatwave-indicator').title=$('#source-status').title='';
  $('.risk-kpi').style.borderTopColor=$('#risk-band').style.color='';
  $('#city-table').replaceChildren();
  $('#advisory-list').replaceChildren();
  for(const id of ['priority-alerts','alert-list'])text(id,'Loading alerts…');
  renderCityMap([]);
  state.charts.forEach(chart=>chart.destroy());
  state.charts=[];
}
async function loadDashboard(){
  const request=++dashboardRequest;
  const demo=state.source==='demo';
  const path=state.customLocation
    ? `/dashboard?name=${encodeURIComponent(state.customLocation.name)}&latitude=${state.customLocation.latitude}&longitude=${state.customLocation.longitude}&language=${state.language}`
    : `/dashboard?city=${encodeURIComponent(state.city)}&source=${state.source}&language=${state.language}`;
  const cacheKey='heatshield-last-dashboard-'+state.source;
  clearDashboard();
  setLoading(true);
  $('#api-error').hidden=$('#fallback-notice').hidden=$('#offline-banner').hidden=true;
  try{
    let data;
    try{data=await fetchApi(path);}
    catch(error){
      let cached;
      try{cached=JSON.parse(localStorage.getItem(cacheKey));}catch{}
      if(cached?.path!==path)throw error;
      data={...cached.data,offline_cached:true,offline_saved_at:cached.saved_at};
    }
    if(request!==dashboardRequest)return;
    if(data.risk_distribution_source!==state.source||!data.records?.length||!data.risks?.length)
      throw new Error('No matching forecast records and city risks were returned.');
    state.dashboard=data;
    renderDashboard(data);
    if(data.offline_cached){
      $('#offline-banner').hidden=false;
      text('offline-banner-text',`OFFLINE · Cached ${demo?'demo data':'forecast'} · ${formatDate(data.offline_saved_at,true)}`);
    }else{
      try{localStorage.setItem(cacheKey,JSON.stringify({data,path,saved_at:new Date().toISOString()}));}catch{}
    }
  }catch(error){
    if(request===dashboardRequest){clearDashboard();showApiError(error);}
  }finally{if(request===dashboardRequest)setLoading(false);}
}
function riskMeta(risk){return `risk-${risk.toLowerCase().replaceAll(' ','-')}`;}
function renderDashboard(data){
  const current=data.records[0];text('temperature',`${current.temperature_c.toFixed(1)} °C`);text('humidity',`${current.humidity_pct.toFixed(0)}%`);text('wind',`${current.wind_kmh.toFixed(1)} km/h`);text('heat-index',`${current.heat_index_c.toFixed(1)} °C`);text('wbgt',`${current.wbgt_estimate_c.toFixed(1)} °C`);text('risk-band',current.risk);const hw=current.heatwave_indicator;text('heatwave-indicator',hw.flagged?(state.translations?.criteria_reached||'Criteria reached'):(state.translations?.no_signal||'No signal'));$('#heatwave-indicator').title=`${hw.region} criteria · daily max ${hw.daily_max_temp_c} °C · normal departure ${hw.departure_available?`${hw.departure_c} °C`:'unavailable'} · indicator only, not a declaration`;text('risk-subtitle',`${state.city} · provisional project threshold`);
  const riskCard=$('.risk-kpi');riskCard.style.borderTopColor=RISK_COLORS[current.risk];$('#risk-band').style.color=RISK_COLORS[current.risk];
  initializeScenario(current);
  const fallback=data.fallback_cities||[];const status=$('#source-status');status.className=`status-pill ${data.offline_cached||state.source==='demo'||fallback.length?'demo':''}`;
  const liveCount=data.risks.filter(row=>row.source_status==='live forecast').length;status.textContent=data.offline_cached?(state.source==='demo'?'CACHED DEMO':'CACHED OFFLINE'):state.source==='demo'?'SYNTHETIC DEMO':fallback.length?`LIVE ${liveCount}/${data.risks.length} · ${fallback.length} DEMO`:`LIVE · ${liveCount}/${data.risks.length}`;
  status.title=`${data.provider} · Retrieved ${formatDate(data.retrieved_at,true)}`;
  if(data.offline_cached){$('#fallback-notice').hidden=false;text('fallback-title',state.source==='demo'?'Cached synthetic demo':'Cached offline forecast');text('fallback-message',`Showing the last cached ${data.source_status||'backend'} response from ${formatDate(data.offline_saved_at,true)}. These are not current conditions.`);}else if(state.source==='demo'){$('#fallback-notice').hidden=false;text('fallback-title','Synthetic demo data');text('fallback-message','Weather and alerts are simulated. No notifications are sent. Switch to Live Data for place search and subscriptions.');}else if(fallback.length){$('#fallback-notice').hidden=false;text('fallback-title','Fallback in use');text('fallback-message',`Synthetic fallback records are being used for ${fallback.join(', ')}. They are not live weather.`);}
  text('map-caption',`${state.source==='demo'?'Synthetic demo':'Backend forecast'} · ${data.risks.length} locations`);
  const sourceTag=data.offline_cached?(state.source==='demo'?'CACHED DEMO':'CACHED OFFLINE'):state.source==='demo'?'SYNTHETIC DEMO':fallback.length?'LIVE + DEMO FALLBACK':'OPEN-METEO LIVE';$('#map-source-tag').textContent=sourceTag;$('#map-source-tag').className=`tag ${data.offline_cached||state.source==='demo'||fallback.length?'demo-tag':''}`;
  text('map-full-caption',`${sourceTag} · Retrieved ${formatDate(data.retrieved_at,true)} · Select a marker to inspect returned weather values.`);
  const usingSynthetic=state.source==='demo'||fallback.includes(state.city);const syntheticDateNote=state.language==='hi'?'सिंथेटिक नमूना मान · तिथियाँ आज से पाँच दिन की प्रदर्शन अवधि के लिए बदली गई हैं':'Synthetic sample values · dates shifted to the current India-local five-day demo window';
  text('forecast-city-title',`${state.city} · daily forecast`);text('forecast-meta',`${data.provider}${usingSynthetic?` · ${syntheticDateNote}`:''} · Retrieved ${formatDate(data.retrieved_at,true)} · Forecast timestamps shown in India time`);$('#forecast-source-tag').textContent=data.offline_cached?(state.source==='demo'?'CACHED DEMO':'CACHED OFFLINE'):state.source==='demo'?'SYNTHETIC DEMO':fallback.includes(state.city)?'SYNTHETIC FALLBACK':'OPEN-METEO LIVE';$('#forecast-source-tag').className=`tag ${data.offline_cached||state.source==='demo'||fallback.includes(state.city)?'demo-tag':''}`;
  renderCityMap(data.risks);renderCityTable(data.risks);renderCharts(data);renderAdvisories(data);renderAlerts(data);text('alerts-updated',`UPDATED ${formatDate(data.retrieved_at)}`);text('advisory-city',state.city);text('advisory-source-tag',state.source==='demo'?'SYNTHETIC DEMO':'BACKEND CLASSIFICATION');
}
function renderCityMap(risks){
  if(!window.L)return;
  state.maps.forEach(map=>{map.eachLayer(layer=>{if(layer instanceof L.CircleMarker)map.removeLayer(layer);});});
  risks.forEach(item=>{
    const row=item.current,loc=item.location,synthetic=item.source_status!=='live forecast',selected=loc.city===state.city;
    for(const [index,map] of state.maps.entries()){
      const marker=L.circleMarker([loc.latitude,loc.longitude],{radius:(index===0?7:10)+(selected?3:0),color:selected?'#11243d':'#fff',weight:selected?3:2,fillColor:RISK_COLORS[row.risk],fillOpacity:.95}).addTo(map);
      marker.bindPopup(`<strong>${escapeHtml(loc.city)}</strong><br>Project risk: ${escapeHtml(row.risk)}<br>Air temperature: ${row.temperature_c.toFixed(1)} °C<br>Humidity: ${row.humidity_pct.toFixed(0)}%<br>Wind: ${row.wind_kmh.toFixed(1)} km/h<br>Estimated Heat Index: ${row.heat_index_c.toFixed(1)} °C<br>Estimated WBGT: ${row.wbgt_estimate_c.toFixed(1)} °C<br><small>${state.dashboard?.offline_cached&&synthetic?'Cached synthetic sample':state.dashboard?.offline_cached?'Cached offline':synthetic?'Synthetic demo':'Open-Meteo forecast'} · ${formatDate(item.retrieved_at,true)}</small>`);
      marker.on('click',()=>selectRiskLocation(loc));
    }
  });
  if(state.customLocation)state.maps.forEach(map=>map.setView([state.customLocation.latitude,state.customLocation.longitude],9));
  else state.maps.forEach(map=>map.fitBounds(Object.values(CITY_COORDS),{padding:[24,24]}));
}function renderCityTable(risks){$('#city-table').innerHTML=risks.map((item,index)=>{const row=item.current,synthetic=item.source_status!=='live forecast';const source=state.dashboard?.offline_cached&&synthetic?'Cached synthetic sample':state.dashboard?.offline_cached?'Cached offline':synthetic?'Synthetic demo':'Open-Meteo live forecast';return `<tr><td><button class="table-city" type="button" data-index="${index}">${escapeHtml(item.location.city)}</button></td><td class="risk-text" style="color:${RISK_COLORS[row.risk]}">${escapeHtml(row.risk)}</td><td>${row.temperature_c.toFixed(1)} °C</td><td>${row.humidity_pct.toFixed(0)}%</td><td>${row.wind_kmh.toFixed(1)} km/h</td><td>${row.heat_index_c.toFixed(1)} °C</td><td>${row.wbgt_estimate_c.toFixed(1)} °C</td><td>${source}</td></tr>`;}).join('');$$('.table-city').forEach(button=>button.addEventListener('click',()=>selectRiskLocation(risks[Number(button.dataset.index)].location)));}
function dailyMaxima(records){const days=new Map();for(const row of records){const day=new Date(row.time);const key=day.toLocaleDateString('en-IN',{weekday:'short',day:'2-digit',month:'short'});const group=days.get(key)||{temp:-Infinity,hi:-Infinity,wbgt:-Infinity};group.temp=Math.max(group.temp,row.temperature_c);group.hi=Math.max(group.hi,row.heat_index_c);group.wbgt=Math.max(group.wbgt,row.wbgt_estimate_c);days.set(key,group);}return [...days.entries()].slice(0,Number($('#forecast-days').value));}
function chartOptions(){const fg=css('--muted'),grid=css('--line'),panel=css('--panel');return {responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},plugins:{legend:{position:'bottom',labels:{color:fg}},tooltip:{titleColor:fg,bodyColor:fg,backgroundColor:panel,borderColor:grid,borderWidth:1}},scales:{x:{ticks:{color:fg,maxRotation:35},grid:{color:grid}},y:{beginAtZero:false,ticks:{color:fg},grid:{color:grid},title:{display:true,text:'Temperature (°C)',color:fg}}}};}
function renderCharts(data){state.charts.forEach(chart=>chart.destroy());state.charts=[];if(!window.Chart)return;const daily=dailyMaxima(data.records);for(const canvasId of ['overview-chart','forecast-chart']){const chart=new Chart(document.getElementById(canvasId),{type:'line',data:{labels:daily.map(([label])=>label),datasets:[{label:'Daily maximum air temperature · °C',data:daily.map(([,row])=>row.temp),borderColor:'#3986d3',backgroundColor:'#3986d322',tension:.28,pointRadius:3},{label:'Daily maximum estimated Heat Index · °C',data:daily.map(([,row])=>row.hi),borderColor:'#df792e',backgroundColor:'#df792e22',tension:.28,pointRadius:3},{label:'Daily maximum estimated WBGT · °C',data:daily.map(([,row])=>row.wbgt),borderColor:'#5c8f64',backgroundColor:'#5c8f6422',tension:.28,pointRadius:3}]},options:chartOptions()});state.charts.push(chart);}}
function initializeScenario(row){const values=[row.temperature_c,row.humidity_pct,row.wind_kmh,row.solar_wm2],ids=['scenario-temp','scenario-humidity','scenario-wind','scenario-solar'];ids.forEach((id,index)=>{const input=document.getElementById(id),min=Number(input.min),max=Number(input.max);input.value=Math.min(max,Math.max(min,values[index]));input.disabled=false;});updateScenario();}
function updateScenario(){
  const ids=['scenario-temp','scenario-humidity','scenario-wind','scenario-solar'];const values=ids.map(id=>Number(document.getElementById(id).value));
  text('scenario-temp-value',`${values[0].toFixed(1)} °C`);text('scenario-humidity-value',`${values[1].toFixed(0)}%`);text('scenario-wind-value',`${values[2].toFixed(1)} km/h`);text('scenario-solar-value',`${values[3].toFixed(0)} W/m²`);
  const requestId=++state.scenarioRequestId;text('scenario-hi','Calculating…');text('scenario-band','Calculating…');text('scenario-wbgt','Calculating…');
  clearTimeout(state.scenarioTimer);state.scenarioTimer=setTimeout(async()=>{try{const result=await fetchApi('/scenario',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({temperature_c:values[0],humidity_pct:values[1],wind_kmh:values[2],solar_wm2:values[3]})});if(requestId!==state.scenarioRequestId)return;text('scenario-hi',`${result.heat_index_c.toFixed(1)} °C`);text('scenario-band',result.risk);text('scenario-wbgt',`${result.wbgt_estimate_c.toFixed(1)} °C`);text('scenario-assumptions',result.assumptions);}catch(error){if(requestId!==state.scenarioRequestId)return;text('scenario-hi','Unavailable');text('scenario-band','API error');text('scenario-wbgt','Unavailable');text('scenario-assumptions',error.message);}},180);
}
function renderAdvisories(data){const row=data.records[0];text('advisory-band',row.risk);text('advisory-context',state.language==='hi'?`अनुमानित हीट इंडेक्स ${row.heat_index_c.toFixed(1)} °C · ${state.source==='demo'?'सिंथेटिक डेमो':'बैकएंड पूर्वानुमान'} · ${formatDate(row.time,true)}`:`Estimated Heat Index ${row.heat_index_c.toFixed(1)} °C · ${state.source==='demo'?'synthetic demo':'backend forecast'} · ${formatDate(row.time,true)}`);$('#advisory-list').innerHTML=(data.advisories||[]).map(item=>`<li>${escapeHtml(item)}</li>`).join('')||'<li class="empty-state">The backend returned no recommendations for this band.</li>';}
function alertMarkup(item,mode){const row=item.current,offline=Boolean(state.dashboard?.offline_cached),synthetic=item.source_status!=='live forecast'||state.source==='demo';const elevated=['High','Very High','Extreme'].includes(row.risk);const type=offline&&synthetic?'CACHED SIMULATED DEMO ALERT':offline?'CACHED OFFLINE':synthetic?'SIMULATED DEMO ALERT':'FORECAST-DERIVED';const status=offline?'Saved backend response':synthetic?'Synthetic weather sample':'Open-Meteo backend forecast';return `<article class="alert" data-risk="${escapeHtml(row.risk)}"><div class="alert-copy"><strong>${elevated?`${escapeHtml(row.risk)} project risk · ${escapeHtml(item.location.city)}`:`No elevated project alert · ${escapeHtml(item.location.city)}`}</strong><p>${elevated?`Backend-estimated Heat Index ${row.heat_index_c.toFixed(1)} °C under provisional project rules.`:`Current project band is ${escapeHtml(row.risk)}. Continue following official local guidance.`} This is not an official warning.</p><time>${formatDate(row.time,true)} · ${status}</time></div><span class="tag alert-type ${offline||synthetic?'demo-tag':'api-alert-tag'}">${mode==='priority'&&elevated?'PRIORITY · ':''}${type}</span></article>`;}
function renderAlerts(data){const sorted=[...data.risks].sort((a,b)=>riskRank(b.current.risk)-riskRank(a.current.risk));const elevated=sorted.filter(item=>['High','Very High','Extreme'].includes(item.current.risk));const priority=elevated.length?elevated.slice(0,2):sorted.slice(0,1);$('#priority-alerts').innerHTML=priority.map(item=>alertMarkup(item,'priority')).join('');$('#alert-list').innerHTML=sorted.map(item=>alertMarkup(item,'all')).join('');}
function riskRank(risk){return ['Low','Moderate','High','Very High','Extreme'].indexOf(risk);}
async function refresh(){
  if(state.source==='demo')return loadDashboard();
  const request=dashboardRequest;
  $('#refresh-btn').disabled=true;
  try{
    await fetchApi('/refresh',{method:'POST'});
    if(request===dashboardRequest)await loadDashboard();
  }catch(error){
    if(request!==dashboardRequest)return;
    clearDashboard();
    showApiError(error);
    setLoading(false);
  }
}
function changeMode(){
  const demo=!$('#live-toggle').checked;
  state.source=demo?'demo':'live';
  for(const panel of ['.subscription-panel','.location-search-panel','.alert-key'])
    $(panel).hidden=demo;
  $('#history-refresh').closest('section').hidden=demo;
  $('.overview-alerts .panel-heading p').textContent=demo
    ? 'Demo alerts generated from sample heat risk. No notifications are sent.'
    : 'Forecast-derived project alerts · informational, not official warnings';
  if(state.customLocation){
    text('location-search-status','Select a city or search for a live forecast.');
    selectCity('Delhi');
  }else{
    loadDashboard();
    loadAlertHistory();
  }
}
async function selectCity(city){if(!CITY_COORDS[city])return;state.customLocation=null;state.city=city;state.source=$('#live-toggle').checked?'live':'demo';$('#live-toggle').disabled=false;$('#city-select').value=city;const custom=$('#city-select').querySelector('option[value="__custom"]');custom?.remove();populateSubscribeLocations(state.locations);loadAlertHistory();await loadDashboard();}
async function selectCustomLocation(place){if(state.source==='demo')return;const name=[place.name,place.admin2,place.admin1].filter((part,index,array)=>part&&array.indexOf(part)===index).join(', ');state.customLocation={name,latitude:Number(place.latitude),longitude:Number(place.longitude),timezone:place.timezone||'Asia/Kolkata'};state.city=name;state.source='live';state.dashboard=null;$('#live-toggle').checked=true;const select=$('#city-select');select.querySelector('option[value="__custom"]')?.remove();const option=document.createElement('option');option.value='__custom';option.textContent=name;select.append(option);select.value='__custom';populateSubscribeLocations(state.locations);$('#location-search-results').replaceChildren();loadAlertHistory();text('location-search-status',`Loading live forecast for ${name}…`);await loadDashboard();if(state.dashboard?.custom_location)text('location-search-status',`Live Open-Meteo forecast loaded for ${name}. Search another place or select a supported city above.`);}
function selectRiskLocation(location){if(CITY_COORDS[location.city]){selectCity(location.city);return;}selectCustomLocation({name:location.city,latitude:location.latitude,longitude:location.longitude,timezone:location.timezone||'Asia/Kolkata'});}
function bindLocationSearch(){const form=$('#location-search-form'),input=$('#location-search'),button=$('#location-search-button'),results=$('#location-search-results');let searchTimer;async function searchPlaces(){const query=input.value.trim();if(query.length<2){results.replaceChildren();text('location-search-status','Enter at least two characters to search.');return;}button.disabled=true;results.replaceChildren();text('location-search-status','Searching Open-Meteo Geocoding for Indian places…');try{const result=await fetchApi(`/geocode?q=${encodeURIComponent(query)}`);if(!result.results?.length){text('location-search-status',`No places found in India for “${query}”. Try a nearby city or a longer place name.`);return;}text('location-search-status',`${result.results.length} places found · ${result.provider}. Choose one to request its live forecast.`);for(const place of result.results){const item=document.createElement('button');item.type='button';item.className='search-result';const strong=document.createElement('strong');strong.textContent=[place.name,place.admin2,place.admin1].filter((part,index,array)=>part&&array.indexOf(part)===index).join(', ');const detail=document.createElement('span');detail.textContent=`${place.latitude.toFixed(3)}, ${place.longitude.toFixed(3)} · ${place.timezone||'Asia/Kolkata'}`;item.append(strong,detail);item.addEventListener('click',()=>selectCustomLocation(place));results.append(item);}}catch(error){text('location-search-status',`Place search failed: ${error.message} Check the backend and internet connection.`);}finally{button.disabled=false;}}form.addEventListener('submit',event=>{event.preventDefault();searchPlaces();});input.addEventListener('input',()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{if(input.value.trim().length>=3)searchPlaces();else results.replaceChildren();},350);});$('#geolocation-button').addEventListener('click',()=>{if(!navigator.geolocation){text('location-search-status','This browser does not support location access. Search for a place instead.');return;}text('location-search-status','Requesting browser location permission…');navigator.geolocation.getCurrentPosition(position=>selectCustomLocation({name:'Your current location',latitude:position.coords.latitude,longitude:position.coords.longitude,timezone:'Asia/Kolkata'}),error=>{text('location-search-status',`Location unavailable: ${error.message}. Allow location permission or search for a place.`);},{enableHighAccuracy:false,timeout:10000,maximumAge:300000});});}
function populateSubscribeLocations(locations){if(locations?.length)state.locations=locations;const select=$('#subscribe-location');select.replaceChildren();for(const location of state.locations){const option=document.createElement('option');option.value=location.city;option.textContent=location.city;select.append(option);}if(state.customLocation){const option=document.createElement('option');option.value='__custom';option.textContent=`${state.customLocation.name} · searched place`;select.prepend(option);select.value='__custom';}else select.value=state.city in CITY_COORDS?state.city:state.locations[0]?.city;}
let historyRequest=0;
async function loadAlertHistory(){
  const request=++historyRequest;
  const target=$('#alert-history');target.replaceChildren();if(state.source==='demo')return;target.textContent='Loading alert history…';try{const items=await fetchApi(`/alerts/history?city=${encodeURIComponent(state.city)}`);if(request!==historyRequest)return;target.replaceChildren();if(!items.length){const empty=document.createElement('p');empty.className='empty-state';empty.textContent=`No persisted alerts for ${state.city} yet.`;target.append(empty);return;}for(const item of items){const article=document.createElement('article');article.className='alert';const copy=document.createElement('pre');copy.className='alert-copy';copy.textContent=`${item.band} · ${item.city}\n${formatDate(item.triggered_at,true)}\n\n${item.message}`;article.append(copy);target.append(article);}}catch(error){if(request!==historyRequest)return;target.replaceChildren();const empty=document.createElement('p');empty.className='empty-state';empty.textContent=`Alert history unavailable: ${error.message}`;target.append(empty);}}
function bindSubscriptions(){
  const form=$('#subscribe-form'),channel=$('#subscriber-channel'),contact=$('#subscriber-contact');
  let pendingSubscriberId=null;
  channel.addEventListener('change',()=>{const telegram=channel.value==='telegram';contact.type=telegram?'text':'email';contact.placeholder=telegram?'Numeric Telegram chat ID':'name@example.com';});
  form.addEventListener('submit',async event=>{
    event.preventDefault();
    if(state.source==='demo')return;
    const location=$('#subscribe-location').value,place=location==='__custom'?state.customLocation:null;
    const payload={name:$('#subscriber-name').value.trim(),contact_type:channel.value,contact_value:contact.value.trim(),city:place?.name||location,latitude:place?.latitude??null,longitude:place?.longitude??null,language:$('#subscriber-language').value,threshold_band:$('#subscriber-threshold').value,consent:$('#subscriber-consent').checked};
    text('subscribe-status','Saving subscription…');
    try{
      const saved=await fetchApi('/subscribe',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      pendingSubscriberId=saved.subscriber_id;
      $('#unsubscribe-token').value=saved.unsubscribe_token;
      $('#subscription-token-box').hidden=false;
      $('#verification-box').hidden=false;
      text('subscribe-status',`${saved.message} Keep the token below if you want to cancel before verification.`);
      await loadAlertHistory();
    }catch(error){text('subscribe-status',`Subscription failed: ${error.message}`);}
  });
  $('#verify-subscription-button').addEventListener('click',async()=>{
    if(!pendingSubscriberId)return;
    try{
      await fetchApi('/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({subscriber_id:pendingSubscriberId,code:$('#verification-code').value.trim()})});
      $('#verification-box').hidden=true;
      text('subscribe-status','Contact verified. Forecast alerts are now enabled.');
    }catch(error){text('subscribe-status',`Verification failed: ${error.message}`);}
  });
  $('#unsubscribe-button').addEventListener('click',async()=>{
    const token=$('#unsubscribe-token').value;if(!token)return;text('subscribe-status','Unsubscribing…');
    try{await fetchApi('/unsubscribe',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})});text('subscribe-status','Subscription cancelled.');$('#subscription-token-box').hidden=true;$('#verification-box').hidden=true;}
    catch(error){text('subscribe-status',`Unsubscribing failed: ${error.message}`);}
  });
  $('#delete-subscription-button').addEventListener('click',async()=>{
    const token=$('#unsubscribe-token').value;if(!token)return;
    try{await fetchApi('/delete-subscription',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})});text('subscribe-status','Subscription and personal subscriber data deleted.');$('#subscription-token-box').hidden=true;$('#verification-box').hidden=true;}
    catch(error){text('subscribe-status',`Data deletion failed: ${error.message}`);}
  });
  $('#history-refresh').addEventListener('click',loadAlertHistory);
}
async function applyLanguage(language){state.language=language==='hi'?'hi':'en';$('#language-select').value=state.language;document.documentElement.lang=state.language;const prefix=window.location.port==='5500'?'i18n':'/static/i18n';try{const response=await fetch(`${prefix}/${state.language}.json`,{signal:AbortSignal.timeout(5000)});if(!response.ok)throw new Error('translation file unavailable');state.translations=await response.json();try{localStorage.setItem(`heatshield-i18n-${state.language}`,JSON.stringify(state.translations));}catch{}}catch{try{state.translations=JSON.parse(localStorage.getItem(`heatshield-i18n-${state.language}`)||'{}');}catch{state.translations={};}}document.querySelectorAll('[data-i18n]').forEach(node=>{const value=state.translations[node.dataset.i18n];if(value)node.textContent=value;});document.querySelectorAll('[data-i18n-placeholder]').forEach(node=>{const value=state.translations[node.dataset.i18nPlaceholder];if(value)node.placeholder=value;});const theme=document.documentElement.dataset.theme||'light';setTheme(theme);}
function bindLanguage(){let language='en';try{language=localStorage.getItem('heatshield-language')||'en';}catch{}applyLanguage(language);$('#language-select').addEventListener('change',async event=>{state.language=event.target.value;try{localStorage.setItem('heatshield-language',state.language);}catch{}await applyLanguage(state.language);await loadDashboard();await loadAlertHistory();});}
async function init(){
  initTheme();bindNavigation();initMaps();
  $('#city-select').addEventListener('change',event=>{if(event.target.value!=='__custom')selectCity(event.target.value);});
  const toggle=$('#live-toggle');
  toggle.checked=state.source==='live';
  toggle.addEventListener('change',changeMode);
  // The enclosing label toggles the checkbox by default, even on the active side.
  for(const side of $$('.mode-toggle [data-i18n]')){
    side.addEventListener('click',event=>{
      if(toggle.checked===(side.dataset.i18n==='live_data'))event.preventDefault();
    });
  }
  bindLocationSearch();
  bindSubscriptions();
  bindLanguage();
  $('#refresh-btn').addEventListener('click',refresh);
  $('#forecast-days').addEventListener('change',()=>{if(state.dashboard)renderCharts(state.dashboard);});
  $$('.scenario-grid input').forEach(input=>input.addEventListener('input',updateScenario));
  const locations=await fetchApi('/locations').catch(error=>{showApiError(error);return null;});
  if(locations){$('#city-select').innerHTML=locations.map(item=>`<option value="${item.city}">${item.city}</option>`).join('');$('#city-select').disabled=false;populateSubscribeLocations(locations);}
  text('clock',new Date().toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'}));setInterval(()=>text('clock',new Date().toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'})),30000);
  const initial=location.hash.slice(1);if(document.getElementById(initial)?.classList.contains('page-view'))navigate(initial);
  await loadDashboard();await loadAlertHistory();
  if('serviceWorker'in navigator)navigator.serviceWorker.register('/service-worker.js').catch(error=>console.warn('Offline shell unavailable',error));
  window.addEventListener('offline',()=>{text('offline-banner-text',' Network unavailable. Dashboard may show a saved backend response.');$('#offline-banner').hidden=false;});
  window.addEventListener('online',()=>{if(!state.dashboard?.offline_cached)$('#offline-banner').hidden=true;loadDashboard();});
}
document.addEventListener('DOMContentLoaded',init);
