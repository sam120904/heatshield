import asyncio
import httpx
from backend.main import app
from backend import weather



async def _send(method, path):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
        return await client.request(method, path)


class TestClient:
    def get(self, path):
        return asyncio.run(_send('GET', path))

    def post(self, path):
        return asyncio.run(_send('POST', path))


client = TestClient()


def test_health_endpoint():
    response = client.get('/api/health')
    assert response.status_code == 200
    assert response.json()['status'] == 'ok'


def test_locations_and_forecast_shape():
    locations = client.get('/api/locations').json()
    assert {x['city'] for x in locations} == {'Delhi','Jaipur','Lucknow','Ahmedabad','Nagpur'}
    result = client.get('/api/forecast?city=Delhi&source=demo')
    assert result.status_code == 200
    assert result.json()['source_status'] == 'synthetic demo'
    assert {'temperature_c','humidity_pct','wind_kmh','solar_wm2','heat_index_c','risk'} <= set(result.json()['records'][0])


def test_unknown_city_is_rejected():
    assert client.get('/api/weather?city=Atlantis&source=demo').status_code == 404


def test_invalid_source_is_rejected():
    assert client.get('/api/weather?city=Delhi&source=pretend-live').status_code == 422


def test_live_provider_failure_falls_back_to_synthetic(monkeypatch):
    weather.clear_cache()


def test_unsupported_live_temperature_falls_back_to_synthetic(monkeypatch):
    weather.clear_cache()
    import pandas as pd
    def too_hot(_city):
        return pd.DataFrame([{'city':'Delhi','time':pd.Timestamp.now(),
            'temperature_c':50.0,'humidity_pct':80.0,'wind_kmh':3.0,'solar_wm2':800.0,
            'latitude':28.6139,'longitude':77.2090}])
    monkeypatch.setattr(weather, 'fetch_live', too_hot)
    result = client.get('/api/weather?city=Delhi&source=live')
    assert result.status_code == 200
    assert result.json()['source_status'] == 'synthetic fallback'
    weather.clear_cache()
    def fail(_city):
        raise TimeoutError('test timeout')
    monkeypatch.setattr(weather, 'fetch_live', fail)
    result = client.get('/api/weather?city=Delhi&source=live')
    assert result.status_code == 200
    assert result.json()['source_status'] == 'synthetic fallback'
    assert len(result.json()['records']) > 0
    weather.clear_cache()


def test_advisories_are_informational():
    result = client.get('/api/advisories?city=Delhi&source=demo').json()
    assert result['informational_only'] is True
    assert result['recommendations']


def test_demo_dashboard_contains_five_map_examples():
    result = client.get('/api/dashboard?city=Delhi&source=demo')
    assert result.status_code == 200
    assert len(result.json()['risks']) == 5
    assert {x['source_status'] for x in result.json()['risks']} == {'synthetic demo'}


def test_scenario_is_calculated_by_backend_and_validated():
    result = client.post('/api/scenario')
    assert result.status_code == 422
    result = asyncio.run(_post_scenario({"temperature_c":40,"humidity_pct":60,
        "wind_kmh":10,"solar_wm2":700}))
    assert result.status_code == 200
    body = result.json()
    assert body['heat_index_c'] > 40
    assert body['risk'] in {'Low','Moderate','High','Very High','Extreme'}
    assert body['illustrative_proxy_c'] != body['heat_index_c']


async def _post_scenario(payload):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as api_client:
        return await api_client.post('/api/scenario', json=payload)
