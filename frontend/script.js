const API = window.location.port==='5500'?'http://127.0.0.1:8000/api':'/api';
const COLORS = {Low:'#2c9561', Moderate:'#bf9200', High:'#e47b2c', 'Very High':'#d74a48', Extreme:'#852bb0'};
let city='Delhi', source='live', map, forecastChart, riskChart, currentData, scenarioTimer;

function setText(id,value){document.getElementById(id).textContent=value;}
function css(name){return getComputedStyle(document.documentElement).getPropertyValue(name).trim();}
function applyTheme(theme){
  document.documentElement.dataset.theme=theme;
  const dark=theme==='dark',button=document.getElementById('theme-toggle');
  button.innerHTML=dark?'<span aria-hidden="true">☀</span><span class="theme-label">Light mode</span>':'<span aria-hidden="true">☾</span><span class="theme-label">Dark mode</span>';
  button.setAttribute('aria-label',`Switch to ${dark?'light':'dark'} mode`);
  button.title=`Switch to ${dark?'light':'dark'} mode`;
  try{localStorage.setItem('heatshield-theme',theme);}catch(_error){}
  if(currentData){renderForecast(currentData);renderDistribution(currentData.risks);}
}
function initTheme(){
  let saved=null;try{saved=localStorage.getItem('heatshield-theme');}catch(_error){}
  applyTheme(saved==='dark'?'dark':'light');
  document.getElementById('theme-toggle').addEventListener('click',()=>applyTheme(document.documentElement.dataset.theme==='dark'?'light':'dark'));
}
function safeDate(value){const date=new Date(value);return Number.isNaN(date.getTime())?value:date.toLocaleString('en-IN',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});}

async function api(path){const response=await fetch(`${API}${path}`,{signal:AbortSignal.timeout(15000)});if(!response.ok)throw new Error((await response.json()).detail||`Request failed (${response.status})`);return response.json();}
async function init(){
  initTheme();
  try{
    const locations=await api('/locations');
    const select=document.getElementById('city-select');
    select.innerHTML=locations.map(x=>`<option value="${x.city}">${x.city}</option>`).join('');
    select.value=city;
    document.getElementById('live-toggle').checked=true;
    if(window.L){map=L.map('map').setView([24.5,78.5],4);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'&copy; OpenStreetMap'}).addTo(map);}
    document.getElementById('city-select').addEventListener('change',e=>{city=e.target.value;load();});
    document.getElementById('live-toggle').addEventListener('change',e=>{source=e.target.checked?'live':'demo';load();});
    document.getElementById('refresh-btn').addEventListener('click',refresh);
    document.getElementById('forecast-days').addEventListener('change',()=>renderForecast(currentData));
    ['scenario-temp','scenario-humidity','scenario-wind','scenario-solar'].forEach(id=>document.getElementById(id).addEventListener('input',renderScenario));
    document.querySelectorAll('.sidebar nav a').forEach(a=>a.addEventListener('click',()=>{document.querySelectorAll('.sidebar nav a').forEach(n=>n.classList.remove('active'));a.classList.add('active');}));
    tick();setInterval(tick,30000);await load();
  }catch(error){showError(error);}
}
function tick(){setText('clock',new Date().toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'}));}
function showError(error){
  const status=document.getElementById('source-status');status.textContent='API unavailable · no current data';status.className='status-pill error';
  const notice=document.getElementById('fallback-notice');notice.hidden=false;setText('fallback-message',`Dashboard API request failed: ${error.message}. No current weather values are being shown; check that the FastAPI backend is running.`);
  ['temperature','humidity','wind','heat-index','risk-band'].forEach(id=>setText(id,'—'));
  document.getElementById('advisory-list').replaceChildren();document.getElementById('alert-list').textContent='No current alert data is available.';
  if(map)map.eachLayer(layer=>{if(layer instanceof L.CircleMarker)map.removeLayer(layer);});
  if(forecastChart){forecastChart.destroy();forecastChart=null;}if(riskChart){riskChart.destroy();riskChart=null;}
  console.error(error);
}
async function load(){
  const status=document.getElementById('source-status');status.textContent='Loading…';status.className='status-pill';
  try{
    const data=await api(`/dashboard?city=${encodeURIComponent(city)}&source=${source}`);
    currentData=data;renderCurrent(data);renderForecast(data);renderAdvisories(data);
    renderMap(data.risks);renderDistribution(data.risks);renderAlerts(data);
    const liveCities=data.risks.filter(x=>x.source_status==='live forecast').length;
    const fallbackCities=data.fallback_cities||[];
    status.textContent=source==='demo'
      ? `SYNTHETIC DEMO · ${safeDate(data.retrieved_at)}`
      : `${data.provider} · ${liveCities}/5 LIVE${fallbackCities.length?` · ${fallbackCities.length} SYNTHETIC FALLBACK`:''} · ${safeDate(data.retrieved_at)}`;
    status.className=`status-pill ${source==='demo'||fallbackCities.length?'demo':''}`;
    const notice=document.getElementById('fallback-notice');notice.hidden=!fallbackCities.length;
    if(fallbackCities.length)setText('fallback-message',`Live weather unavailable or outside the configured Heat Index range for: ${fallbackCities.join(', ')}. The map clearly marks those locations as synthetic demo data.`);
    const mapTag=document.getElementById('map-source-tag');
    mapTag.textContent=source==='demo'?'SYNTHETIC DEMO':fallbackCities.length?'LIVE + SYNTHETIC FALLBACK':'LIVE FORECAST';
    mapTag.className=`tag ${source==='demo'||fallbackCities.length?'demo-tag':''}`;
    setText('map-caption',`${source==='demo'?'Synthetic demo':'Backend forecast'} data · city-centre locations · ${safeDate(data.retrieved_at)}`);
    setText('distribution-caption',`${source==='demo'?'Synthetic demo':'Backend forecast'} city counts · calculated from returned risk bands`);
  }catch(error){showError(error);}
}
async function refresh(){
  const button=document.getElementById('refresh-btn');button.disabled=true;
  try{await fetch(`${API}/refresh`,{method:'POST'});await load();}catch(error){showError(error);}finally{button.disabled=false;}
}
function renderCurrent(data){
  const row=data.records[0];if(!row)return;
  setText('temperature',`${row.temperature_c.toFixed(1)} °C`);setText('humidity',`${row.humidity_pct.toFixed(0)}%`);
  setText('wind',`${row.wind_kmh.toFixed(1)} km/h`);setText('heat-index',`${row.heat_index_c.toFixed(1)} °C`);
  setText('risk-band',row.risk);document.getElementById('risk-band').style.color=COLORS[row.risk];
  document.querySelector('.risk-kpi').style.borderTopColor=COLORS[row.risk];
  ['scenario-temp','scenario-humidity','scenario-wind','scenario-solar'].forEach((id,i)=>{const input=document.getElementById(id);input.value=[row.temperature_c,row.humidity_pct,row.wind_kmh,row.solar_wm2][i];input.disabled=false;});
  renderScenario();
}
function renderMap(risks){
  if(!map)return;map.eachLayer(layer=>{if(layer instanceof L.CircleMarker)map.removeLayer(layer);});
  risks.forEach(item=>{const row=item.current,loc=item.location;
    const marker=L.circleMarker([loc.latitude,loc.longitude],{radius:9,color:'#fff',weight:2,fillColor:COLORS[row.risk],fillOpacity:.95}).addTo(map);
    marker.bindPopup(`<b>${loc.city}</b><br>Risk: ${row.risk}<br>Air temperature: ${row.temperature_c.toFixed(1)} °C<br>Humidity: ${row.humidity_pct.toFixed(0)}%<br>Wind speed: ${row.wind_kmh.toFixed(1)} km/h<br>Solar radiation: ${row.solar_wm2.toFixed(0)} W/m²<br>Estimated Heat Index: ${row.heat_index_c.toFixed(1)} °C<br><small>${item.source_status} · ${safeDate(item.retrieved_at)}</small>`);
  });
}
function dailyMaxima(records){
  const days=new Map();records.forEach(r=>{const key=new Date(r.time).toLocaleDateString('en-IN',{weekday:'short',day:'2-digit',month:'short'});const old=days.get(key)||{temp:-Infinity,hi:-Infinity};old.temp=Math.max(old.temp,r.temperature_c);old.hi=Math.max(old.hi,r.heat_index_c);days.set(key,old);});
  return [...days.entries()].slice(0,Number(document.getElementById('forecast-days').value));
}
function renderForecast(data){if(!data)return;const daily=dailyMaxima(data.records);const ctx=document.getElementById('forecast-chart');if(forecastChart)forecastChart.destroy();const textColor=css('--muted'),gridColor=css('--line');
  forecastChart=new Chart(ctx,{type:'line',data:{labels:daily.map(d=>d[0]),datasets:[{label:'Max air temperature (°C)',data:daily.map(d=>d[1].temp),borderColor:'#3986d3',backgroundColor:'#3986d333',tension:.3},{label:'Max estimated Heat Index (°C)',data:daily.map(d=>d[1].hi),borderColor:'#e47b2c',backgroundColor:'#e47b2c22',tension:.3}]},options:{responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},plugins:{legend:{position:'bottom',labels:{color:textColor}},tooltip:{titleColor:textColor,bodyColor:textColor,backgroundColor:css('--panel'),borderColor:gridColor,borderWidth:1}},scales:{x:{ticks:{color:textColor},grid:{color:gridColor}},y:{ticks:{color:textColor},grid:{color:gridColor},title:{display:true,text:'Temperature (°C)',color:textColor}}}}});
}
function renderDistribution(risks){const order=['Low','Moderate','High','Very High','Extreme'];const counts=order.map(x=>risks.filter(r=>r.current.risk===x).length);if(riskChart)riskChart.destroy();const textColor=css('--muted'),gridColor=css('--line');riskChart=new Chart(document.getElementById('risk-chart'),{type:'bar',data:{labels:order,datasets:[{label:`${source==='demo'?'Synthetic':'Backend'} city count`,data:counts,backgroundColor:order.map(x=>COLORS[x]),borderRadius:5}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false},tooltip:{titleColor:textColor,bodyColor:textColor,backgroundColor:css('--panel'),borderColor:gridColor,borderWidth:1}},scales:{x:{ticks:{color:textColor},grid:{color:gridColor}},y:{beginAtZero:true,ticks:{stepSize:1,color:textColor},grid:{color:gridColor},title:{display:true,text:'Number of cities',color:textColor}}}}});}
function renderAdvisories(data){const row=data.records[0];setText('advisory-band',`${row.risk} band · backend-generated informational recommendations`);const list=document.getElementById('advisory-list');list.innerHTML=(data.advisories||[]).map(x=>`<li>${x}</li>`).join('');}
function renderAlerts(data){const row=data.records[0],box=document.getElementById('alert-list');if(['High','Very High','Extreme'].includes(row.risk)){box.innerHTML=`<article class="alert"><strong>${row.risk} project risk band · ${city}</strong><p>Estimated Heat Index is ${row.heat_index_c.toFixed(1)} °C. This is an informational demo alert, not an official warning.</p><time>${safeDate(row.time)} · ${data.source_status}</time></article>`;}else{box.innerHTML=`<article class="alert"><strong>No elevated project alert for ${city}</strong><p>Current project band: ${row.risk}. Always follow official local guidance.</p><time>${safeDate(row.time)} · ${data.source_status}</time></article>`;}}
function renderScenario(){
  const temp=Number(document.getElementById('scenario-temp').value),humidity=Number(document.getElementById('scenario-humidity').value),wind=Number(document.getElementById('scenario-wind').value),solar=Number(document.getElementById('scenario-solar').value);
  setText('scenario-temp-value',`${temp}°C`);setText('scenario-humidity-value',`${humidity}%`);setText('scenario-wind-value',`${wind} km/h`);setText('scenario-solar-value',`${solar} W/m²`);
  clearTimeout(scenarioTimer);scenarioTimer=setTimeout(async()=>{
    try{const result=await fetch(`${API}/scenario`,{method:'POST',headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(15000),body:JSON.stringify({temperature_c:temp,humidity_pct:humidity,wind_kmh:wind,solar_wm2:solar})});if(!result.ok)throw new Error(`Scenario request failed (${result.status})`);const output=await result.json();setText('scenario-hi',`${output.heat_index_c.toFixed(1)} °C`);setText('scenario-band',output.risk);setText('scenario-proxy',`${output.illustrative_proxy_c.toFixed(1)} °C · ${output.illustrative_proxy_risk}`);setText('scenario-assumptions',output.assumptions);}catch(error){setText('scenario-hi','Unavailable');setText('scenario-band','API error');setText('scenario-proxy','Unavailable');console.error(error);}
  },180);
}
document.addEventListener('DOMContentLoaded',init);
