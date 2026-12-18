const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

test('demo alerts stay isolated across refresh, late responses and offline switches', async () => {
  const nodes = new Map();
  function element(key) {
    if (!nodes.has(key)) nodes.set(key, {
      style: {}, append() {}, setAttribute() {}, replaceChildren() {}, closest() { return this; }
    });
    return nodes.get(key);
  }
  const storage = new Map();
  const app = vm.createContext({
    window: {location: {}}, clearTimeout, console,
    document: {createElement: element, querySelector: element, querySelectorAll: () => [],
      getElementById: id => element('#'+id), addEventListener() {}},
    localStorage: {setItem: storage.set.bind(storage), getItem: storage.get.bind(storage)}
  });
  vm.runInContext(fs.readFileSync('frontend/script.js','utf8') +
    '\nthis.model=state; initializeScenario=()=>{};', app);
  let finishLive;
  app.fetchApi = () => new Promise(resolve => { finishLive = resolve; });
  const late = app.loadDashboard();
  const requests = [];
  const current = {risk:'High', heat_index_c:41, temperature_c:36, humidity_pct:45,
    wind_kmh:10, wbgt_estimate_c:29, heatwave_indicator:{}, time:new Date()};
  const demo = {risk_distribution_source:'demo', records:[current],
    risks:[{current, location:{city:'Delhi'}, source_status:'synthetic demo'}]};
  app.fetchApi = async path => { requests.push(path); return demo; };
  element('#live-toggle').checked = false;
  app.changeMode();
  await app.refresh();
  finishLive({...demo, risk_distribution_source:'live'});
  await late;
  assert.equal(app.model.dashboard, demo);
  assert.equal(requests.length, 2);
  assert.ok(requests.every(path => path.startsWith('/dashboard?') && path.includes('source=demo')));
  assert.equal(element('.subscription-panel').hidden, true);
  for (const id of ['#priority-alerts','#alert-list'])
    assert.match(element(id).innerHTML,/SIMULATED DEMO ALERT/);
  app.fetchApi = async () => { throw Error('offline'); };
  await app.loadDashboard();
  assert.match(element('#alert-list').innerHTML,/CACHED SIMULATED DEMO ALERT/);
  app.console = {error() {}};
  element('#live-toggle').checked = true;
  app.changeMode();
  await app.loadDashboard();
  assert.equal(app.model.dashboard, null);
  assert.equal(element('.subscription-panel').hidden, false);
  assert.match(element('#alert-list').innerHTML,/Alerts unavailable/);
});
