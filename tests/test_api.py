import asyncio
import hashlib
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
    body = response.json()
    assert body['status'] in {'ok', 'degraded'}
    assert body['database'] in {'connected', 'unavailable'}
    assert 'scheduler' in body
    assert body['upstream']['status'] in {'not_checked', 'ok', 'unavailable'}
    assert client.get('/health/live').status_code == 200
    assert client.get('/health/ready').status_code == 200


def test_static_pwa_and_vendor_resources_are_served():
    assert client.get('/manifest.json').status_code == 200
    assert client.get('/service-worker.js').status_code == 200
    assert client.get('/icon.svg').status_code == 200
    assert client.get('/vendor/leaflet/leaflet.js').status_code == 200
    assert client.get('/vendor/chartjs/chart.umd.min.js').status_code == 200
    unsubscribe_page = client.get('/static/unsubscribe.html?token=sample-token')
    assert unsubscribe_page.headers['cache-control'] == 'no-store'
    assert unsubscribe_page.headers['referrer-policy'] == 'no-referrer'


def test_locations_and_forecast_shape():
    locations = client.get('/api/locations').json()
    assert {x['city'] for x in locations} == {'Delhi','Jaipur','Lucknow','Ahmedabad','Nagpur'}
    result = client.get('/api/forecast?city=Delhi&source=demo')
    assert result.status_code == 200
    assert result.json()['source_status'] == 'synthetic demo'
    assert {'temperature_c','humidity_pct','wind_kmh','solar_wm2','heat_index_c','risk'} <= set(result.json()['records'][0])


def test_unknown_city_is_rejected():
    assert client.get('/api/weather?city=Atlantis&source=demo').status_code == 404


def test_custom_location_search_validation_and_provider(monkeypatch):
    assert client.get('/api/location-search?q=x').status_code == 422
    monkeypatch.setattr('backend.main.search_locations', lambda query: [
        {'name': 'Connaught Place', 'latitude': 28.63, 'longitude': 77.22,
         'timezone': 'Asia/Kolkata', 'admin1': 'Delhi'}])
    response = client.get('/api/location-search?q=Connaught%20Place')
    assert response.status_code == 200
    assert response.json()['provider'] == 'Open-Meteo Geocoding API'
    assert response.json()['results'][0]['name'] == 'Connaught Place'
    assert client.get('/api/geocode?q=Delhi').status_code == 200


def test_custom_dashboard_is_live_and_rejects_out_of_scope_coordinates(monkeypatch):
    assert client.get('/api/location-dashboard?name=Outside&latitude=40&longitude=77').status_code == 422
    monkeypatch.setattr('backend.main.get_custom_city_weather', lambda name, lat, lon, zone: {
        'location': {'city': name, 'latitude': lat, 'longitude': lon, 'timezone': zone},
        'source_status': 'live forecast', 'provider': 'Open-Meteo Forecast API',
        'retrieved_at': '2026-01-01T00:00:00+00:00',
        'records': [{'city': name, 'time': '2026-01-01T12:00:00+05:30',
                     'temperature_c': 35, 'humidity_pct': 50, 'wind_kmh': 5,
                     'solar_wm2': 500, 'heat_index_c': 38, 'risk': 'Moderate'}]})
    monkeypatch.setattr('backend.main.get_all_risks', lambda source: [])
    response = client.get('/api/location-dashboard?name=Test%20Place&latitude=28.6&longitude=77.2')
    assert response.status_code == 200
    body = response.json()
    assert body['custom_location'] is True
    assert body['source_status'] == 'live forecast'
    assert body['provider'] == 'Open-Meteo Forecast API'
    assert body['records'][0]['heat_index_c'] == 38
    assert body['risks'][0]['location']['city'] == 'Test Place'


def test_weather_accepts_coordinate_pair_and_validates_partial_pair(monkeypatch):
    payload = {'location': {'city': 'Neighborhood', 'latitude': 28.6, 'longitude': 77.2},
               'source_status': 'live forecast', 'provider': 'Open-Meteo Forecast API',
               'retrieved_at': '2026-01-01T00:00:00+00:00',
               'records': [{'city': 'Neighborhood', 'time': '2026-01-01T12:00:00+05:30',
                            'temperature_c': 35, 'humidity_pct': 50, 'wind_kmh': 5,
                            'solar_wm2': 500, 'heat_index_c': 38, 'risk': 'Moderate',
                            'wbgt_estimate_c': 30, 'daily_max_temperature_c': 35,
                            'heatwave_indicator': {'flagged': False}, 'illustrative_proxy_c': 40}]}
    from backend import main
    original_coordinate_weather = main._coordinate_weather
    monkeypatch.setattr(main, '_coordinate_weather', lambda name, lat, lon: payload)
    response = client.get('/api/weather?name=Neighborhood&latitude=28.6&longitude=77.2')
    assert response.status_code == 200
    assert response.json()['location']['city'] == 'Neighborhood'
    monkeypatch.setattr(main, '_coordinate_weather', original_coordinate_weather)
    assert client.get('/api/weather?latitude=28.6').status_code == 422


def test_forecast_snapshots_are_persisted_and_reused_for_ten_minutes(monkeypatch):
    import pandas as pd
    calls = []
    weather.clear_cache()
    def fetch(city):
        calls.append(city)
        return pd.DataFrame([{'city': city, 'time': pd.Timestamp.now(),
            'temperature_c': 30.0, 'humidity_pct': 50.0, 'wind_kmh': 4.0,
            'solar_wm2': 300.0, 'latitude': 28.6139, 'longitude': 77.2090}])
    monkeypatch.setattr(weather, 'fetch_live', fetch)
    first = weather.get_city_weather('Delhi', 'live')
    second = weather.get_city_weather('Delhi', 'live')
    assert first['records'] == second['records']
    assert calls == ['Delhi']
    weather.clear_cache()


def _clear_subscription_tables():
    from backend.database import SessionLocal
    from backend.models import Alert, NotificationJob, NotificationLog, Subscriber, SubscriberToken
    with SessionLocal() as session:
        session.query(NotificationJob).delete()
        session.query(SubscriberToken).delete()
        session.query(NotificationLog).delete()
        session.query(Alert).delete()
        session.query(Subscriber).delete()
        session.commit()


def test_subscription_flow_and_validation(monkeypatch):
    verification_messages = []
    class VerificationNotifier:
        channel = 'email'
        def send(self, recipient, subject, message):
            verification_messages.append(message)
            return 'sent'
    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: VerificationNotifier())
    _clear_subscription_tables()
    response = asyncio.run(_post_json('/api/subscribe', {
        'name': 'Demo User', 'contact_type': 'email', 'contact_value': 'user@example.com',
        'city': 'Delhi', 'language': 'en', 'threshold_band': 'High', 'consent': True}))
    assert response.status_code == 201
    token = response.json()['unsubscribe_token']
    assert len(token) >= 32
    assert response.json()['active'] is False
    assert response.json()['verification_required'] is True
    from backend.database import SessionLocal
    from backend.models import Subscriber
    with SessionLocal() as session:
        subscriber = session.query(Subscriber).filter_by(id=response.json()['id']).one()
        assert subscriber.unsubscribe_token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert subscriber.unsubscribe_token_hash != token
        assert subscriber.consent_at is not None
        assert subscriber.verified_at is None
        assert subscriber.active is False
    code = verification_messages[0].split('code is ', 1)[1].split('.', 1)[0]
    invalid_code = asyncio.run(_post_json('/api/verify', {
        'subscriber_id': response.json()['id'], 'code': 'wrong-code-that-is-long-enough-to-validate'}))
    assert invalid_code.status_code == 404
    verified = asyncio.run(_post_json('/api/verify', {
        'subscriber_id': response.json()['id'], 'code': code}))
    assert verified.status_code == 200
    assert verified.json()['active'] is True
    replay = asyncio.run(_post_json('/api/verify', {
        'subscriber_id': response.json()['id'], 'code': code}))
    assert replay.status_code == 404
    assert client.post('/api/unsubscribe') .status_code == 422
    result = asyncio.run(_post_json('/api/unsubscribe', {'token': token}))
    assert result.status_code == 200
    assert result.json()['status'] == 'unsubscribed'
    invalid = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'bad-email', 'city': 'Delhi', 'consent': True}))
    assert invalid.status_code == 422
    _clear_subscription_tables()


def test_subscription_requires_explicit_consent():
    response = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'user@example.com', 'city': 'Delhi'}))
    assert response.status_code == 422


def test_subscription_requires_configured_verification_delivery(monkeypatch):
    class DryRunNotifier:
        channel = 'console'
    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: DryRunNotifier())
    _clear_subscription_tables()
    response = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'user@example.com', 'city': 'Delhi', 'consent': True}))
    assert response.status_code == 503
    from backend.database import SessionLocal
    from backend.models import Subscriber
    with SessionLocal() as session:
        assert session.query(Subscriber).count() == 0


def test_verified_subscription_can_be_deleted_with_capability(monkeypatch):
    class VerificationNotifier:
        channel = 'email'
        def send(self, recipient, subject, message):
            return 'sent'
    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: VerificationNotifier())
    _clear_subscription_tables()
    created = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'delete@example.com', 'city': 'Delhi', 'consent': True}))
    assert created.status_code == 201
    removed = asyncio.run(_post_json('/api/delete-subscription', {'token': created.json()['unsubscribe_token']}))
    assert removed.status_code == 200
    assert removed.json()['status'] == 'deleted'
    from backend.database import SessionLocal
    from backend.models import Subscriber
    with SessionLocal() as session:
        assert session.query(Subscriber).count() == 0


def test_expired_contact_verification_is_rejected(monkeypatch):
    from datetime import datetime, timedelta, timezone
    messages = []
    class VerificationNotifier:
        channel = 'email'
        def send(self, recipient, subject, message):
            messages.append(message)
            return 'sent'
    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: VerificationNotifier())
    _clear_subscription_tables()
    created = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'expired@example.com', 'city': 'Delhi', 'consent': True}))
    from backend.database import SessionLocal
    from backend.models import Subscriber
    with SessionLocal() as session:
        row = session.get(Subscriber, created.json()['subscriber_id'])
        row.verification_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.commit()
    code = messages[0].split('code is ', 1)[1].split('.', 1)[0]
    response = asyncio.run(_post_json('/api/verify', {
        'subscriber_id': created.json()['subscriber_id'], 'code': code}))
    assert response.status_code == 410


def test_cache_refresh_requires_admin_token(monkeypatch):
    from backend.settings import settings
    monkeypatch.setattr(settings, 'admin_api_token', 'test-admin-secret')
    assert client.post('/api/refresh').status_code == 404

    async def authorized_refresh():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url='http://test') as api_client:
            return await api_client.post('/api/refresh', headers={'X-Admin-Token': 'test-admin-secret'})

    response = asyncio.run(authorized_refresh())
    assert response.status_code == 200


def test_scheduler_creates_one_alert_and_notifies_each_subscriber_once(monkeypatch):
    from backend import scheduler
    from backend.database import SessionLocal
    from backend.models import Alert, NotificationLog
    _clear_subscription_tables()
    verification_messages = []

    class VerificationNotifier:
        channel = 'email'
        def send(self, recipient, subject, message):
            verification_messages.append(message)
            return 'sent'

    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: VerificationNotifier())
    created = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'alerts@example.com', 'city': 'Delhi',
        'language': 'en', 'threshold_band': 'High', 'consent': True}))
    assert created.status_code == 201
    code = verification_messages[0].split('code is ', 1)[1].split('.', 1)[0]
    verified = asyncio.run(_post_json('/api/verify', {
        'subscriber_id': created.json()['id'], 'code': code}))
    assert verified.status_code == 200
    peak = {'time': '2026-01-01T15:00:00+05:30', 'temperature_c': 41.0,
            'humidity_pct': 60.0, 'wind_kmh': 5.0, 'wbgt_estimate_c': 35.2}
    forecast_data = {'source_status': 'live forecast', 'records': [
        {'heat_index_c': 42.0, **peak}, {'heat_index_c': 40.0, **peak}]}
    monkeypatch.setattr(scheduler, 'get_city_weather', lambda city, source: forecast_data)
    sent = []

    class TestNotifier:
        channel = 'test'
        def send(self, recipient, subject, message):
            sent.append((recipient, subject, message))
            return 'sent'

    monkeypatch.setattr(scheduler, 'notifier_for', lambda _kind: TestNotifier())
    first = scheduler.run_alert_check()
    second = scheduler.run_alert_check()
    assert first['alerts_created'] == 1
    assert first['notifications_queued'] == 1
    assert second['alerts_created'] == 0
    assert second['notifications_queued'] == 0
    delivery = scheduler.process_notification_jobs(worker_id='test-worker')
    assert delivery['notifications_sent'] == 1
    assert scheduler.process_notification_jobs(worker_id='test-worker')['jobs_processed'] == 0
    assert len(sent) == 1
    assert 'Peak forecast time' in sent[0][2]
    assert '3. Check on children' in sent[0][2]
    assert 'This is not an official warning' in sent[0][2]
    delivered_unsubscribe_token = sent[0][2].rsplit('token=', 1)[1]
    assert len(delivered_unsubscribe_token) >= 32
    cancelled = asyncio.run(_post_json('/api/unsubscribe', {'token': delivered_unsubscribe_token}))
    assert cancelled.status_code == 200
    with SessionLocal() as session:
        assert session.query(Alert).count() == 1
        assert session.query(NotificationLog).count() == 1
    history = client.get('/api/alerts/history?city=Delhi')
    assert history.status_code == 200
    assert history.json()[0]['band'] == 'Very High'
    _clear_subscription_tables()


def test_notification_job_retries_transient_failure_then_succeeds(monkeypatch):
    from datetime import datetime, timezone
    import requests
    from backend import scheduler
    from backend.database import SessionLocal
    from backend.models import Alert, NotificationJob, NotificationLog, Subscriber
    verification_messages = []

    class VerificationNotifier:
        channel = 'email'
        def send(self, recipient, subject, message):
            verification_messages.append(message)
            return 'sent'

    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: VerificationNotifier())
    _clear_subscription_tables()
    created = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'retry@example.com', 'city': 'Delhi', 'consent': True}))
    code = verification_messages[0].split('code is ', 1)[1].split('.', 1)[0]
    assert asyncio.run(_post_json('/api/verify', {
        'subscriber_id': created.json()['id'], 'code': code})).status_code == 200
    with SessionLocal() as session:
        subscriber = session.query(Subscriber).filter_by(id=created.json()['id']).one()
        alert = Alert(city='Delhi', band='High', message='Test alert', dedupe_key='retry-test')
        session.add(alert)
        session.flush()
        session.add(NotificationJob(subscriber_id=subscriber.id, alert_id=alert.id,
                                    status='queued', available_at=datetime.now(timezone.utc)))
        session.commit()
    attempts = []

    class FlakyNotifier:
        channel = 'test'
        def send(self, recipient, subject, message):
            attempts.append(message)
            if len(attempts) == 1:
                raise requests.Timeout('simulated timeout')
            return 'sent'

    monkeypatch.setattr(scheduler, 'notifier_for', lambda _kind: FlakyNotifier())
    first = scheduler.process_notification_jobs(worker_id='retry-test-worker')
    assert first['jobs_retried'] == 1
    with SessionLocal() as session:
        job = session.query(NotificationJob).one()
        assert job.status == 'queued'
        job.available_at = datetime.now(timezone.utc)
        session.commit()
    second = scheduler.process_notification_jobs(worker_id='retry-test-worker')
    assert second['notifications_sent'] == 1
    assert len(attempts) == 2
    with SessionLocal() as session:
        job = session.query(NotificationJob).one()
        assert job.status == 'sent'
        assert job.attempt_count == 2
        assert session.query(NotificationLog).count() == 2
    _clear_subscription_tables()


def test_two_workers_do_not_claim_the_same_notification_job(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timezone
    from threading import Event
    from backend import scheduler
    from backend.database import SessionLocal
    from backend.models import Alert, NotificationJob, Subscriber
    verification_messages = []

    class VerificationNotifier:
        channel = 'email'
        def send(self, recipient, subject, message):
            verification_messages.append(message)
            return 'sent'

    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: VerificationNotifier())
    _clear_subscription_tables()
    created = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'parallel@example.com', 'city': 'Delhi', 'consent': True}))
    code = verification_messages[0].split('code is ', 1)[1].split('.', 1)[0]
    assert asyncio.run(_post_json('/api/verify', {
        'subscriber_id': created.json()['id'], 'code': code})).status_code == 200
    with SessionLocal() as session:
        subscriber = session.query(Subscriber).filter_by(id=created.json()['id']).one()
        alert = Alert(city='Delhi', band='High', message='Concurrency alert', dedupe_key='concurrency-test')
        session.add(alert)
        session.flush()
        session.add(NotificationJob(subscriber_id=subscriber.id, alert_id=alert.id,
                                    status='queued', available_at=datetime.now(timezone.utc)))
        session.commit()
    entered = Event()
    release = Event()
    sends = []

    class BlockingNotifier:
        channel = 'test'
        def send(self, recipient, subject, message):
            sends.append(message)
            entered.set()
            assert release.wait(timeout=5)
            return 'sent'

    monkeypatch.setattr(scheduler, 'notifier_for', lambda _kind: BlockingNotifier())
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(scheduler.process_notification_jobs, 'worker-a')
        assert entered.wait(timeout=5)
        second = pool.submit(scheduler.process_notification_jobs, 'worker-b')
        assert second.result(timeout=5)['jobs_processed'] == 0
        release.set()
        assert first.result(timeout=5)['notifications_sent'] == 1
    assert len(sends) == 1
    _clear_subscription_tables()


def test_expired_worker_lease_is_recovered(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from backend import scheduler
    from backend.database import SessionLocal
    from backend.models import Alert, NotificationJob, Subscriber
    verification_messages = []

    class VerificationNotifier:
        channel = 'email'
        def send(self, recipient, subject, message):
            verification_messages.append(message)
            return 'sent'

    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: VerificationNotifier())
    _clear_subscription_tables()
    created = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'lease@example.com', 'city': 'Delhi', 'consent': True}))
    code = verification_messages[0].split('code is ', 1)[1].split('.', 1)[0]
    assert asyncio.run(_post_json('/api/verify', {
        'subscriber_id': created.json()['id'], 'code': code})).status_code == 200
    with SessionLocal() as session:
        subscriber = session.query(Subscriber).filter_by(id=created.json()['id']).one()
        alert = Alert(city='Delhi', band='High', message='Lease recovery', dedupe_key='lease-test')
        session.add(alert)
        session.flush()
        session.add(NotificationJob(subscriber_id=subscriber.id, alert_id=alert.id,
                                    status='processing', attempt_count=1,
                                    available_at=datetime.now(timezone.utc),
                                    lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
                                    claimed_by='crashed-worker'))
        session.commit()
    sends = []

    class TestNotifier:
        channel = 'test'
        def send(self, recipient, subject, message):
            sends.append(message)
            return 'sent'

    monkeypatch.setattr(scheduler, 'notifier_for', lambda _kind: TestNotifier())
    result = scheduler.process_notification_jobs(worker_id='recovery-worker')
    assert result['notifications_sent'] == 1
    assert len(sends) == 1
    with SessionLocal() as session:
        job = session.query(NotificationJob).one()
        assert job.status == 'sent'
        assert job.attempt_count == 2
    _clear_subscription_tables()


def test_failed_notification_jobs_are_admin_retriable(monkeypatch):
    from datetime import datetime, timezone
    from backend.database import SessionLocal
    from backend.models import Alert, NotificationJob, Subscriber
    from backend.settings import settings
    verification_messages = []

    class VerificationNotifier:
        channel = 'email'
        def send(self, recipient, subject, message):
            verification_messages.append(message)
            return 'sent'

    monkeypatch.setattr('backend.main.notifier_for', lambda _kind: VerificationNotifier())
    _clear_subscription_tables()
    created = asyncio.run(_post_json('/api/subscribe', {
        'contact_type': 'email', 'contact_value': 'admin-retry@example.com', 'city': 'Delhi', 'consent': True}))
    code = verification_messages[0].split('code is ', 1)[1].split('.', 1)[0]
    assert asyncio.run(_post_json('/api/verify', {
        'subscriber_id': created.json()['id'], 'code': code})).status_code == 200
    with SessionLocal() as session:
        subscriber = session.query(Subscriber).filter_by(id=created.json()['id']).one()
        alert = Alert(city='Delhi', band='High', message='Admin retry', dedupe_key='admin-retry-test')
        session.add(alert)
        session.flush()
        session.add(NotificationJob(subscriber_id=subscriber.id, alert_id=alert.id,
                                    status='failed', attempt_count=5,
                                    available_at=datetime.now(timezone.utc), last_error='ValueError'))
        session.commit()
    monkeypatch.setattr(settings, 'admin_api_token', 'test-admin-secret')

    async def admin_request(method, path, authorized):
        transport = httpx.ASGITransport(app=app)
        headers = {'X-Admin-Token': 'test-admin-secret'} if authorized else {}
        async with httpx.AsyncClient(transport=transport, base_url='http://test') as api_client:
            return await api_client.request(method, path, headers=headers)

    assert asyncio.run(admin_request('GET', '/api/notifications/status', False)).status_code == 404
    status = asyncio.run(admin_request('GET', '/api/notifications/status', True))
    assert status.status_code == 200
    assert status.json()['jobs_by_status']['failed'] == 1
    retry = asyncio.run(admin_request('POST', '/api/notifications/retry-failed', True))
    assert retry.status_code == 200
    assert retry.json()['requeued'] == 1
    _clear_subscription_tables()


def test_console_dry_run_redacts_recipient(capsys):
    from backend.notifications import ConsoleNotifier
    ConsoleNotifier().send('person@example.com', 'Forecast alert', 'Body')
    output = capsys.readouterr().out
    assert 'person@example.com' not in output
    assert '[HEATSHIELD DRY RUN]' in output

async def _post_json(path, payload):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as api_client:
        return await api_client.post(path, json=payload)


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
    assert weather.UPSTREAM_STATE['status'] == 'unavailable'
    assert weather.UPSTREAM_STATE['error'] == 'TimeoutError: test timeout'
    weather.clear_cache()


def test_advisories_are_informational():
    result = client.get('/api/advisories?city=Delhi&source=demo').json()
    assert result['informational_only'] is True
    assert result['recommendations']


def test_hindi_advisories_endpoint_returns_localized_precautions():
    result = client.get('/api/advisories?city=Delhi&source=demo&language=hi').json()
    assert result['recommendations']
    assert any('पानी' in line or 'छाया' in line for line in result['recommendations'])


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
    assert isinstance(body['wbgt_estimate_c'], float)


async def _post_scenario(payload):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as api_client:
        return await api_client.post('/api/scenario', json=payload)
