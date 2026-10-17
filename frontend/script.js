const API = window.location.port === '5500' ? 'http://127.0.0.1:8000/api' : '/api';
const RISK_COLORS = {Low:'#2c9561',Moderate:'#bf9200',High:'#df792e','Very High':'#cf4948',Extreme:'#852bb0'};
const CITY_COORDS = {Delhi:[28.6139,77.2090],Jaipur:[26.9124,75.7873],Lucknow:[26.8467,80.9462],Ahmedabad:[23.0225,72.5714],Nagpur:[21.1458,79.0882]};
const state = {city:'Delhi',source:'live',dashboard:null,maps:[],charts:[],scenarioTimer:null,scenarioRequestId:0};
const $ = (selector,root=document) => root.querySelector(selector);
const $$ = (selector,root=document) => [...root.querySelectorAll(selector)];
const text = (id,value) => {const node=document.getElementById(id);if(node)node.textContent=value;};
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

async function fetchApi(path,options={}){
  const response=await fetch(`${API}${path}`,{...options,signal:AbortSignal.timeout(15000)});
  let payload;try{payload=await response.json();}catch{throw new Error(`The API returned an unreadable response (${response.status}).`);}
  if(!response.ok)throw new Error(payload.detail||`Request failed (${response.status}).`);
  return payload;
}
function formatDate(value,includeYear=false){const date=new Date(value);return Number.isNaN(date.getTime())?value:date.toLocaleString('en-IN',{weekday:'short',day:'2-digit',month:'short',...(includeYear?{year:'numeric'}:{}),hour:'2-digit',minute:'2-digit'});}
function setTheme(theme){document.documentElement.dataset.theme=theme;const button=$('#theme-toggle'),dark=theme==='dark';button.innerHTML=dark?'<span aria-hidden="true">☀</span><span class="theme-label">Light mode</span>':'<span aria-hidden="true">☾</span><span class="theme-label">Dark mode</span>';button.setAttribute('aria-label',`Switch to ${dark?'light':'dark'} mode`);button.title=`Switch to ${dark?'light':'dark'} mode`;try{localStorage.setItem('heatshield-theme',theme);}catch{}if(state.dashboard)renderCharts(state.dashboard);}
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
  ['risk-band','temperature','humidity','wind','heat-index'].forEach(id=>text(id,'—'));text('risk-subtitle','No current backend response');
  $('#city-table').innerHTML='<tr><td colspan="7" class="empty-state">No city data is available while the backend request is failing.</td></tr>';
  $('#priority-alerts').innerHTML='<p class="empty-state">Alerts unavailable because current backend weather data could not be loaded.</p>';
  $('#alert-list').innerHTML='<p class="empty-state">Alerts unavailable because current backend weather data could not be loaded.</p>';
  $('#advisory-list').innerHTML='<li class="empty-state">Advisories unavailable because current backend weather data could not be loaded.</li>';
  $('#map-source-tag').textContent='NO CURRENT DATA';$('#forecast-source-tag').textContent='NO CURRENT DATA';
  if(window.L)state.maps.forEach(map=>map.eachLayer(layer=>{if(layer instanceof L.CircleMarker)map.removeLayer(layer);}));
  text('forecast-meta','No forecast data is available.');text('advisory-band','Data unavailable');text('advisory-context','Recommendations cannot be updated without backend weather data.');
  state.charts.forEach(chart=>chart.destroy());state.charts=[];console.error(error);
}
async function loadDashboard(){
  setLoading(true);$('#api-error').hidden=true;$('#fallback-notice').hidden=true;
  try{const data=await fetchApi(`/dashboard?city=${encodeURIComponent(state.city)}&source=${state.source}`);if(!data.records?.length||!data.risks?.length)throw new Error('The backend response did not contain forecast records and city risks.');state.dashboard=data;renderDashboard(data);}
  catch(error){showApiError(error);}
  finally{setLoading(false);}
}
function riskMeta(risk){return `risk-${risk.toLowerCase().replaceAll(' ','-')}`;}
function renderDashboard(data){
  const current=data.records[0];text('temperature',`${current.temperature_c.toFixed(1)} °C`);text('humidity',`${current.humidity_pct.toFixed(0)}%`);text('wind',`${current.wind_kmh.toFixed(1)} km/h`);text('heat-index',`${current.heat_index_c.toFixed(1)} °C`);text('risk-band',current.risk);text('risk-subtitle',`${state.city} · provisional project threshold`);
  const riskCard=$('.risk-kpi');riskCard.style.borderTopColor=RISK_COLORS[current.risk];$('#risk-band').style.color=RISK_COLORS[current.risk];
  initializeScenario(current);
  const fallback=data.fallback_cities||[];const status=$('#source-status');status.className=`status-pill ${state.source==='demo'||fallback.length?'demo':''}`;
  const liveCount=data.risks.filter(row=>row.source_status==='live forecast').length;status.textContent=state.source==='demo'?'SYNTHETIC DEMO':fallback.length?`LIVE ${liveCount}/5 · ${fallback.length} DEMO`:`LIVE · ${liveCount}/5`;
  status.title=`${data.provider} · Retrieved ${formatDate(data.retrieved_at,true)}`;
  if(state.source==='demo'){$('#fallback-notice').hidden=false;text('fallback-title','Synthetic demo data');text('fallback-message','Demo mode was selected. All displayed weather values are bundled synthetic examples, not a live forecast.');}else if(fallback.length){$('#fallback-notice').hidden=false;text('fallback-title','Fallback in use');text('fallback-message',`Synthetic fallback records are being used for ${fallback.join(', ')}. They are not live weather.`);}
  text('map-caption',`${state.source==='demo'?'Synthetic demo':'Backend forecast'} · ${data.risks.length} city-centre locations`);
  const sourceTag=state.source==='demo'?'SYNTHETIC DEMO':fallback.length?'LIVE + DEMO FALLBACK':'OPEN-METEO LIVE';$('#map-source-tag').textContent=sourceTag;$('#map-source-tag').className=`tag ${state.source==='demo'||fallback.length?'demo-tag':''}`;
  text('map-full-caption',`${sourceTag} · Retrieved ${formatDate(data.retrieved_at,true)} · Select a marker to inspect returned weather values.`);
  text('forecast-city-title',`${state.city} · daily forecast`);text('forecast-meta',`${data.provider} · Retrieved ${formatDate(data.retrieved_at,true)} · Forecast timestamps shown in India time`);$('#forecast-source-tag').textContent=state.source==='demo'?'SYNTHETIC DEMO':fallback.includes(state.city)?'SYNTHETIC FALLBACK':'OPEN-METEO LIVE';$('#forecast-source-tag').className=`tag ${state.source==='demo'||fallback.includes(state.city)?'demo-tag':''}`;
  renderCityMap(data.risks);renderCityTable(data.risks);renderCharts(data);renderAdvisories(data);renderAlerts(data);text('alerts-updated',`UPDATED ${formatDate(data.retrieved_at)}`);text('advisory-city',state.city);text('advisory-source-tag',state.source==='demo'?'SYNTHETIC DEMO':'BACKEND CLASSIFICATION');
}
function renderCityMap(risks){
  if(!window.L)return;
  state.maps.forEach(map=>{map.eachLayer(layer=>{if(layer instanceof L.CircleMarker)map.removeLayer(layer);});});
  risks.forEach(item=>{const row=item.current,loc=item.location,synthetic=item.source_status!=='live forecast',selected=loc.city===state.city;for(const [index,map] of state.maps.entries()){const marker=L.circleMarker([loc.latitude,loc.longitude],{radius:(index===0?7:10)+(selected?3:0),color:selected?'#11243d':'#fff',weight:selected?3:2,fillColor:RISK_COLORS[row.risk],fillOpacity:.95}).addTo(map);marker.bindPopup(`<strong>${loc.city}</strong><br>Project risk: ${row.risk}<br>Air temperature: ${row.temperature_c.toFixed(1)} °C<br>Humidity: ${row.humidity_pct.toFixed(0)}%<br>Wind: ${row.wind_kmh.toFixed(1)} km/h<br>Estimated Heat Index: ${row.heat_index_c.toFixed(1)} °C<br><small>${synthetic?'Synthetic demo':'Open-Meteo forecast'} · ${formatDate(item.retrieved_at,true)}</small>`);marker.on('click',()=>{state.city=loc.city;$('#city-select').value=loc.city;loadDashboard();});}});
}
function renderCityTable(risks){$('#city-table').innerHTML=risks.map(item=>{const row=item.current,synthetic=item.source_status!=='live forecast';return `<tr><td><button class="table-city" type="button" data-city="${item.location.city}">${item.location.city}</button></td><td class="risk-text" style="color:${RISK_COLORS[row.risk]}">${row.risk}</td><td>${row.temperature_c.toFixed(1)} °C</td><td>${row.humidity_pct.toFixed(0)}%</td><td>${row.wind_kmh.toFixed(1)} km/h</td><td>${row.heat_index_c.toFixed(1)} °C</td><td>${synthetic?'Synthetic demo':'Open-Meteo live forecast'}</td></tr>`;}).join('');$$('.table-city').forEach(button=>button.addEventListener('click',()=>selectCity(button.dataset.city)));}
function dailyMaxima(records){const days=new Map();for(const row of records){const day=new Date(row.time);const key=day.toLocaleDateString('en-IN',{weekday:'short',day:'2-digit',month:'short'});const group=days.get(key)||{temp:-Infinity,hi:-Infinity};group.temp=Math.max(group.temp,row.temperature_c);group.hi=Math.max(group.hi,row.heat_index_c);days.set(key,group);}return [...days.entries()].slice(0,Number($('#forecast-days').value));}
function chartOptions(){const fg=css('--muted'),grid=css('--line'),panel=css('--panel');return {responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},plugins:{legend:{position:'bottom',labels:{color:fg}},tooltip:{titleColor:fg,bodyColor:fg,backgroundColor:panel,borderColor:grid,borderWidth:1}},scales:{x:{ticks:{color:fg,maxRotation:35},grid:{color:grid}},y:{beginAtZero:false,ticks:{color:fg},grid:{color:grid},title:{display:true,text:'Temperature (°C)',color:fg}}}};}
function renderCharts(data){state.charts.forEach(chart=>chart.destroy());state.charts=[];if(!window.Chart)return;const daily=dailyMaxima(data.records);for(const canvasId of ['overview-chart','forecast-chart']){const chart=new Chart(document.getElementById(canvasId),{type:'line',data:{labels:daily.map(([label])=>label),datasets:[{label:'Daily maximum air temperature · °C',data:daily.map(([,row])=>row.temp),borderColor:'#3986d3',backgroundColor:'#3986d322',tension:.28,pointRadius:3},{label:'Daily maximum estimated Heat Index · °C',data:daily.map(([,row])=>row.hi),borderColor:'#df792e',backgroundColor:'#df792e22',tension:.28,pointRadius:3}]},options:chartOptions()});state.charts.push(chart);}}
function initializeScenario(row){const values=[row.temperature_c,row.humidity_pct,row.wind_kmh,row.solar_wm2],ids=['scenario-temp','scenario-humidity','scenario-wind','scenario-solar'];ids.forEach((id,index)=>{const input=document.getElementById(id),min=Number(input.min),max=Number(input.max);input.value=Math.min(max,Math.max(min,values[index]));input.disabled=false;});updateScenario();}
function updateScenario(){
  const ids=['scenario-temp','scenario-humidity','scenario-wind','scenario-solar'];const values=ids.map(id=>Number(document.getElementById(id).value));
  text('scenario-temp-value',`${values[0].toFixed(1)} °C`);text('scenario-humidity-value',`${values[1].toFixed(0)}%`);text('scenario-wind-value',`${values[2].toFixed(1)} km/h`);text('scenario-solar-value',`${values[3].toFixed(0)} W/m²`);
  const requestId=++state.scenarioRequestId;text('scenario-hi','Calculating…');text('scenario-band','Calculating…');text('scenario-proxy','Calculating…');
  clearTimeout(state.scenarioTimer);state.scenarioTimer=setTimeout(async()=>{try{const result=await fetchApi('/scenario',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({temperature_c:values[0],humidity_pct:values[1],wind_kmh:values[2],solar_wm2:values[3]})});if(requestId!==state.scenarioRequestId)return;text('scenario-hi',`${result.heat_index_c.toFixed(1)} °C`);text('scenario-band',result.risk);text('scenario-proxy',`${result.illustrative_proxy_c.toFixed(1)} °C · ${result.illustrative_proxy_risk}`);text('scenario-assumptions',result.assumptions);}catch(error){if(requestId!==state.scenarioRequestId)return;text('scenario-hi','Unavailable');text('scenario-band','API error');text('scenario-proxy','Unavailable');text('scenario-assumptions',error.message);}},180);
}
function renderAdvisories(data){const row=data.records[0];text('advisory-band',row.risk);text('advisory-context',`Estimated Heat Index ${row.heat_index_c.toFixed(1)} °C · ${state.source==='demo'?'synthetic demo':'backend forecast'} · ${formatDate(row.time,true)}`);$('#advisory-list').innerHTML=(data.advisories||[]).map(item=>`<li>${item}</li>`).join('')||'<li class="empty-state">The backend returned no recommendations for this band.</li>';}
function alertMarkup(item,mode){const row=item.current,synthetic=item.source_status!=='live forecast'||state.source==='demo';const elevated=['High','Very High','Extreme'].includes(row.risk);const type=synthetic?'SIMULATED DEMO ALERT':'FORECAST-DERIVED';const status=synthetic?'Synthetic weather sample':'Open-Meteo backend forecast';return `<article class="alert" data-risk="${row.risk}"><div class="alert-copy"><strong>${elevated?`${row.risk} project risk · ${item.location.city}`:`No elevated project alert · ${item.location.city}`}</strong><p>${elevated?`Backend-estimated Heat Index ${row.heat_index_c.toFixed(1)} °C under provisional project rules.`:`Current project band is ${row.risk}. Continue following official local guidance.`} This is not an official warning.</p><time>${formatDate(row.time,true)} · ${status}</time></div><span class="tag alert-type ${synthetic?'demo-tag':'api-alert-tag'}">${mode==='priority'&&elevated?'PRIORITY · ':''}${type}</span></article>`;}
function renderAlerts(data){const sorted=[...data.risks].sort((a,b)=>riskRank(b.current.risk)-riskRank(a.current.risk));const elevated=sorted.filter(item=>['High','Very High','Extreme'].includes(item.current.risk));const priority=elevated.length?elevated.slice(0,2):sorted.slice(0,1);$('#priority-alerts').innerHTML=priority.map(item=>alertMarkup(item,'priority')).join('');$('#alert-list').innerHTML=sorted.map(item=>alertMarkup(item,'all')).join('');}
function riskRank(risk){return ['Low','Moderate','High','Very High','Extreme'].indexOf(risk);}
async function refresh(){const button=$('#refresh-btn');button.disabled=true;try{await fetchApi('/refresh',{method:'POST'});await loadDashboard();}catch(error){showApiError(error);}finally{button.disabled=false;}}
async function selectCity(city){if(!CITY_COORDS[city])return;state.city=city;$('#city-select').value=city;await loadDashboard();}
async function init(){
  initTheme();bindNavigation();initMaps();
  $('#city-select').addEventListener('change',event=>selectCity(event.target.value));
  $('#live-toggle').addEventListener('change',event=>{state.source=event.target.checked?'live':'demo';loadDashboard();});
  $('#refresh-btn').addEventListener('click',refresh);
  $('#forecast-days').addEventListener('change',()=>{if(state.dashboard)renderCharts(state.dashboard);});
  $$('.scenario-grid input').forEach(input=>input.addEventListener('input',updateScenario));
  const locations=await fetchApi('/locations').catch(error=>{showApiError(error);return null;});
  if(locations){$('#city-select').innerHTML=locations.map(item=>`<option value="${item.city}">${item.city}</option>`).join('');$('#city-select').disabled=false;}
  text('clock',new Date().toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'}));setInterval(()=>text('clock',new Date().toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'})),30000);
  const initial=location.hash.slice(1);if(document.getElementById(initial)?.classList.contains('page-view'))navigate(initial);
  await loadDashboard();
}
document.addEventListener('DOMContentLoaded',init);
