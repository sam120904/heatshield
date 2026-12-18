from pathlib import Path
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .weather import (CITIES, get_city_weather, get_custom_city_weather,
                      get_all_risks, clear_cache)
from weather import search_locations
from .advisories import get_advisories
from .schemas import Location, WeatherResponse
from .schemas import ScenarioInput, ScenarioOutput
from .schemas import SubscribeInput, UnsubscribeInput, VerifySubscriptionInput
from .database import SessionLocal, init_db, engine
from .models import Subscriber, SubscriberToken, NotificationLog, NotificationJob, WorkerHeartbeat, Alert
from sqlalchemy import select, update, func
from .notifications import notifier_for
from .heat_index import heat_index_c
from .risk_engine import risk_band, illustrative_proxy, estimated_wbgt
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import math
import json
import logging
import os
from sqlalchemy import text
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from .settings import settings
from .weather import UPSTREAM_STATE
from alembic.config import Config
from alembic.script import ScriptDirectory

limiter = Limiter(key_func=get_remote_address, default_limits=[settings.rate_limit])
logger = logging.getLogger("heatshield.http")
logging.basicConfig(level=logging.INFO, format="%(message)s")


@asynccontextmanager
async def lifespan(_app):
    # Vercel may start many function instances concurrently. Schema creation
    # belongs in a one-off Alembic migration step, not each function startup.
    if os.getenv("VERCEL") != "1":
        init_db()
    yield


app = FastAPI(title="HeatShield API", version="1.0.0",
              description="Localized environmental heat-risk demonstration API", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins,
                   allow_methods=["GET", "POST"], allow_headers=["*"])


@app.middleware("http")
async def structured_request_log(request: Request, call_next):
    response = await call_next(request)
    if request.url.path == "/static/unsubscribe.html":
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
    logger.info(json.dumps({"event": "http_request", "method": request.method,
                            "path": request.url.path, "status": response.status_code}))
    return response
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
app.mount("/vendor", StaticFiles(directory=FRONTEND / "vendor"), name="vendor")
CONSENT_POLICY_VERSION = "2026-10"
VERIFICATION_TTL = timedelta(minutes=30)


def _city_or_404(city: str) -> None:
    if city not in CITIES:
        raise HTTPException(status_code=404, detail=f"Unknown city. Choose one of: {', '.join(CITIES)}")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(FRONTEND / "index.html")


@app.get("/style.css", include_in_schema=False)
def frontend_stylesheet():
    return FileResponse(FRONTEND / "style.css", media_type="text/css")


@app.get("/script.js", include_in_schema=False)
def frontend_script():
    return FileResponse(FRONTEND / "script.js", media_type="application/javascript")


@app.get("/manifest.json", include_in_schema=False)
def frontend_manifest():
    return FileResponse(FRONTEND / "manifest.json", media_type="application/manifest+json")


@app.get("/service-worker.js", include_in_schema=False)
def frontend_service_worker():
    return FileResponse(FRONTEND / "service-worker.js", media_type="application/javascript",
                        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})


@app.get("/icon.svg", include_in_schema=False)
def frontend_icon():
    return FileResponse(FRONTEND / "icon.svg", media_type="image/svg+xml")


@app.get("/api/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database_status = "connected"
    except Exception:
        database_status = "unavailable"
    try:
        with SessionLocal() as session:
            heartbeat = session.get(WorkerHeartbeat, "alert-worker") if database_status == "connected" else None
    except Exception:
        heartbeat = None
        database_status = "unavailable"
    worker_status = "missing"
    if heartbeat is not None:
        last_seen = heartbeat.last_seen_at
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        worker_status = "running" if (datetime.now(timezone.utc) - last_seen).total_seconds() <= 120 else "stale"
    return {"status": "ok" if database_status == "connected" else "degraded", "version": app.version,
            "database": database_status,
            "scheduler": worker_status,
            "upstream": dict(UPSTREAM_STATE)}


@app.get("/health/live", include_in_schema=False)
def liveness():
    return {"status": "alive"}


@app.get("/health/ready", include_in_schema=False)
def readiness():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            current_revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        migration_config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        migration_config.set_main_option(
            "script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
        if current_revision != ScriptDirectory.from_config(migration_config).get_current_head():
            raise RuntimeError("Database schema is not at the current revision")
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable or migrations are not current") from None
    return {"status": "ready"}


@app.get("/api/locations", response_model=list[Location])
def locations():
    return [{"city": city, "latitude": coordinates[0], "longitude": coordinates[1]}
            for city, coordinates in CITIES.items()]


@app.get("/api/location-search")
@limiter.limit(settings.rate_limit)
def location_search(request: Request, q: str = Query(..., min_length=2, max_length=80)):
    query = q.strip()
    if len(query) < 2:
        raise HTTPException(status_code=422, detail="Enter at least two characters to search.")
    try:
        return {"provider": "Open-Meteo Geocoding API", "results": search_locations(query)}
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Location search is unavailable: {error}") from error


@app.get("/api/geocode")
@limiter.limit(settings.rate_limit)
def geocode(request: Request, q: str = Query(..., min_length=2, max_length=80)):
    """India-biased alias for place lookup, backed by Open-Meteo Geocoding."""
    return location_search(request, q)


@app.get("/api/location-dashboard")
@limiter.limit(settings.rate_limit)
def location_dashboard(request: Request, name: str = Query(..., min_length=2, max_length=100),
                       latitude: float = Query(..., ge=-90, le=90),
                       longitude: float = Query(..., ge=-180, le=180),
                       timezone_name: str = Query("Asia/Kolkata", alias="timezone", min_length=1, max_length=64),
                       language: str = Query("en", pattern="^(en|hi)$")):
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        raise HTTPException(status_code=422, detail="Coordinates must be finite numbers.")
    if not (5 <= latitude <= 38.5 and 68 <= longitude <= 97.5):
        raise HTTPException(status_code=422, detail="Custom places must be within the supported India map area.")
    try:
        ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as error:
        raise HTTPException(status_code=422, detail="The selected place has an unsupported timezone.") from error
    try:
        data = get_custom_city_weather(name.strip(), latitude, longitude, timezone_name)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=f"Heat Index is unavailable for this forecast: {error}") from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Live forecast is unavailable for {name}: {error}") from error
    current = data["records"][0]
    city_risks = get_all_risks("live")
    city_risks.append({"location": data["location"], "source_status": data["source_status"],
                       "provider": data["provider"], "retrieved_at": data["retrieved_at"],
                       "current": current})
    return {**data, "risks": city_risks,
            "advisories": get_advisories(current["risk"], language),
            "risk_distribution_source": "live",
            "fallback_cities": [item["location"]["city"] for item in city_risks
                                if item["source_status"] != "live forecast"],
            "custom_location": True}


@app.get("/api/weather", response_model=WeatherResponse)
@limiter.limit(settings.rate_limit)
def weather(request: Request, city: str = Query("Delhi"), source: str = Query("live", pattern="^(live|demo)$"),
            latitude: float | None = Query(None, ge=-90, le=90),
            longitude: float | None = Query(None, ge=-180, le=180),
            name: str = Query("Selected location", min_length=2, max_length=100)):
    if latitude is not None or longitude is not None:
        return _coordinate_weather(name, latitude, longitude)
    _city_or_404(city)
    return get_city_weather(city, source)


@app.get("/api/forecast", response_model=WeatherResponse)
@limiter.limit(settings.rate_limit)
def forecast(request: Request, city: str = Query("Delhi"), source: str = Query("live", pattern="^(live|demo)$"),
             latitude: float | None = Query(None, ge=-90, le=90),
             longitude: float | None = Query(None, ge=-180, le=180),
             name: str = Query("Selected location", min_length=2, max_length=100)):
    if latitude is not None or longitude is not None:
        return _coordinate_weather(name, latitude, longitude)
    _city_or_404(city)
    return get_city_weather(city, source)


@app.get("/api/risks")
@limiter.limit(settings.rate_limit)
def risks(request: Request, source: str = Query("live", pattern="^(live|demo)$")):
    return get_all_risks(source)


@app.get("/api/advisories")
@limiter.limit(settings.rate_limit)
def advisories(request: Request, city: str = Query("Delhi"), source: str = Query("live", pattern="^(live|demo)$"),
               language: str = Query("en", pattern="^(en|hi)$")):
    _city_or_404(city)
    data = get_city_weather(city, source)
    current = data["records"][0]
    return {"city": city, "risk": current["risk"], "recommendations": get_advisories(current["risk"], language),
            "informational_only": True, "source_status": data["source_status"]}


@app.get("/api/dashboard")
@limiter.limit(settings.rate_limit)
def dashboard(request: Request, city: str = Query("Delhi"), source: str = Query("live", pattern="^(live|demo)$"),
              latitude: float | None = Query(None, ge=-90, le=90),
              longitude: float | None = Query(None, ge=-180, le=180),
              name: str = Query("Selected location", min_length=2, max_length=100),
              language: str = Query("en", pattern="^(en|hi)$")):
    if latitude is not None or longitude is not None:
        data = _coordinate_weather(name, latitude, longitude)
        current = data["records"][0]
        city_risks = get_all_risks("live")
        city_risks.append({"location": data["location"], "source_status": data["source_status"],
                           "provider": data["provider"], "retrieved_at": data["retrieved_at"], "current": current})
        return {**data, "risks": city_risks, "advisories": get_advisories(current["risk"], language),
                "risk_distribution_source": "live", "fallback_cities": [], "custom_location": True}
    _city_or_404(city)
    data = get_city_weather(city, source)
    current = data["records"][0]
    city_risks = get_all_risks(source)
    return {**data, "risks": city_risks, "advisories": get_advisories(current["risk"], language),
            "risk_distribution_source": source,
            "fallback_cities": [x["location"]["city"] for x in city_risks
                                if x["source_status"] != "live forecast"]}


def _coordinate_weather(name: str, latitude: float | None, longitude: float | None):
    if latitude is None or longitude is None:
        raise HTTPException(status_code=422, detail="Provide both latitude and longitude.")
    if not (5 <= latitude <= 38.5 and 68 <= longitude <= 97.5):
        raise HTTPException(status_code=422, detail="Coordinates must be within the supported India map area.")
    try:
        return get_custom_city_weather(name.strip(), latitude, longitude, "Asia/Kolkata")
    except ValueError as error:
        raise HTTPException(status_code=422, detail=f"Weather calculation unavailable: {error}") from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Live forecast unavailable for {name}: {error}") from error


@app.post("/api/scenario", response_model=ScenarioOutput)
@limiter.limit(settings.rate_limit)
def scenario(request: Request, inputs: ScenarioInput):
    hi = heat_index_c(inputs.temperature_c, inputs.humidity_pct)
    proxy = illustrative_proxy(hi, inputs.wind_kmh, inputs.solar_wm2)
    return {"heat_index_c": hi, "risk": risk_band(hi),
            "wbgt_estimate_c": estimated_wbgt(inputs.temperature_c, inputs.humidity_pct,
                                               inputs.wind_kmh, inputs.solar_wm2),
            "illustrative_proxy_c": proxy, "illustrative_proxy_risk": risk_band(proxy),
            "assumptions": "Estimated WBGT uses the Stull psychrometric wet-bulb approximation, a simplified steady-state 150 mm black-sphere energy balance driven by shortwave radiation and wind, then 0.7 Tw + 0.2 Tg + 0.1 Ta. This is not the full Liljegren model, a measured WBGT, or a validated health assessment. NWS Heat Index remains temperature/humidity only and assumes shade and light wind. Legacy illustrative_proxy fields are retained for old clients only."}


@app.post("/api/refresh")
@limiter.limit(settings.rate_limit)
def refresh(request: Request):
    _require_admin(request)
    clear_cache()
    return {"status": "refreshed", "message": "Weather cache cleared; next live request will refresh."}


def _require_admin(request: Request) -> None:
    supplied = request.headers.get("X-Admin-Token", "")
    if not settings.admin_api_token or not hmac.compare_digest(supplied, settings.admin_api_token):
        raise HTTPException(status_code=404, detail="Not found")


@app.get("/api/notifications/status")
@limiter.limit(settings.rate_limit)
def notification_status(request: Request):
    _require_admin(request)
    with SessionLocal() as session:
        counts = dict(session.query(NotificationJob.status, func.count(NotificationJob.id))
                      .group_by(NotificationJob.status).all())
        oldest = session.scalar(select(func.min(NotificationJob.created_at)).where(
            NotificationJob.status == "queued"))
        heartbeat = session.get(WorkerHeartbeat, "alert-worker")
    age_seconds = None
    if oldest is not None:
        if oldest.tzinfo is None:
            oldest = oldest.replace(tzinfo=timezone.utc)
        age_seconds = max(0, int((datetime.now(timezone.utc) - oldest).total_seconds()))
    worker_age = None
    if heartbeat is not None:
        last_seen = heartbeat.last_seen_at
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        worker_age = max(0, int((datetime.now(timezone.utc) - last_seen).total_seconds()))
    return {"jobs_by_status": counts, "oldest_queued_age_seconds": age_seconds,
            "worker_heartbeat_age_seconds": worker_age}


@app.post("/api/notifications/retry-failed")
@limiter.limit(settings.rate_limit)
def retry_failed_notifications(request: Request):
    _require_admin(request)
    now = datetime.now(timezone.utc)
    with SessionLocal() as session:
        result = session.execute(update(NotificationJob).where(
            NotificationJob.status == "failed").values(
                status="queued", attempt_count=0, available_at=now,
                lease_expires_at=None, claimed_by=None, last_error=None,
                updated_at=now))
        session.commit()
    return {"requeued": result.rowcount or 0}


@app.post("/api/subscribe", status_code=201)
@limiter.limit(settings.rate_limit)
def subscribe(request: Request, payload: SubscribeInput):
    if payload.latitude is None and payload.city not in CITIES:
        raise HTTPException(status_code=422, detail="Choose a supported city or include coordinates for a searched place.")
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    verification_code = secrets.token_urlsafe(32)
    verification_hash = hashlib.sha256(verification_code.encode("utf-8")).hexdigest()
    subscriber_data = payload.model_dump(exclude={"consent"})
    subscriber_data["contact_value"] = payload.contact_value.strip().lower() if payload.contact_type == "email" else payload.contact_value.strip()
    subscriber = Subscriber(**subscriber_data, active=False, unsubscribe_token_hash=token_hash,
                            consent_at=datetime.now(timezone.utc),
                            consent_policy_version=CONSENT_POLICY_VERSION,
                            verification_token_hash=verification_hash,
                            verification_expires_at=datetime.now(timezone.utc) + VERIFICATION_TTL)
    with SessionLocal() as session:
        session.add(subscriber)
        session.commit()
        session.refresh(subscriber)
        subscriber_id = subscriber.id
    notifier = notifier_for(payload.contact_type)
    if notifier.channel == "console":
        with SessionLocal() as session:
            session.delete(session.get(Subscriber, subscriber_id))
            session.commit()
        raise HTTPException(status_code=503, detail="Contact verification delivery is not configured.")
    try:
        notifier.send(subscriber_data["contact_value"], "Verify your HeatShield alert subscription",
                      f"Your verification code is {verification_code}. It expires in 30 minutes. "
                      "If you did not request alerts, ignore this message. To cancel the pending "
                      f"subscription, open {settings.public_base_url.rstrip('/')}/static/unsubscribe.html?token={token}.")
    except Exception as error:
        with SessionLocal() as session:
            session.delete(session.get(Subscriber, subscriber_id))
            session.commit()
        logger.warning(json.dumps({"event": "subscription_verification_delivery_failed",
                                  "subscriber_id": subscriber_id, "error": type(error).__name__}))
        raise HTTPException(status_code=502, detail="Verification message could not be delivered.") from error
    return {"id": subscriber_id, "active": False, "unsubscribe_token": token,
            "verification_required": True, "subscriber_id": subscriber_id,
            "unsubscribe_endpoint": "/api/unsubscribe",
            "message": "Check your contact method for a verification code. The subscription is inactive until verified."}


@app.post("/api/verify")
@limiter.limit(settings.rate_limit)
def verify_subscription(request: Request, payload: VerifySubscriptionInput):
    code_hash = hashlib.sha256(payload.code.encode("utf-8")).hexdigest()
    with SessionLocal() as session:
        subscriber = session.get(Subscriber, payload.subscriber_id)
        if (subscriber is None or subscriber.active or subscriber.verified_at is not None
                or subscriber.verification_token_hash is None
                or not hmac.compare_digest(subscriber.verification_token_hash, code_hash)):
            raise HTTPException(status_code=404, detail="Verification request was not found.")
        expires = subscriber.verification_expires_at
        if expires is None:
            raise HTTPException(status_code=404, detail="Verification request was not found.")
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="Verification code expired. Subscribe again to request a new one.")
        subscriber.active = True
        subscriber.verified_at = datetime.now(timezone.utc)
        subscriber.verification_token_hash = None
        subscriber.verification_expires_at = None
        session.commit()
    return {"status": "verified", "active": True}


@app.post("/api/unsubscribe")
@limiter.limit(settings.rate_limit)
def unsubscribe(request: Request, payload: UnsubscribeInput):
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    with SessionLocal() as session:
        subscriber = session.scalar(select(Subscriber).where(
            Subscriber.unsubscribe_token_hash == token_hash))
        # Compatibility for databases not yet migrated by Alembic: accept and immediately
        # replace a pre-migration plaintext token so its existing unsubscribe link still works.
        if subscriber is None:
            subscriber = session.scalar(select(Subscriber).where(
                Subscriber.unsubscribe_token_hash == payload.token))
            if subscriber is not None:
                subscriber.unsubscribe_token_hash = token_hash
                session.flush()
        if subscriber is None:
            issued = session.scalar(select(SubscriberToken).where(SubscriberToken.token_hash == token_hash))
            if issued is not None:
                subscriber = session.get(Subscriber, issued.subscriber_id)
        if not subscriber:
            raise HTTPException(status_code=404, detail="Subscription token was not found.")
        subscriber.active = False
        session.execute(update(NotificationJob).where(
            NotificationJob.subscriber_id == subscriber.id,
            NotificationJob.status == "queued").values(
                status="cancelled", last_error="subscriber_unsubscribed",
                claimed_by=None, lease_expires_at=None,
                updated_at=datetime.now(timezone.utc)))
        session.commit()
    return {"status": "unsubscribed"}


@app.post("/api/delete-subscription")
@limiter.limit(settings.rate_limit)
def delete_subscription(request: Request, payload: UnsubscribeInput):
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    with SessionLocal() as session:
        subscriber = session.scalar(select(Subscriber).where(
            Subscriber.unsubscribe_token_hash == token_hash))
        issued = None
        if subscriber is None:
            issued = session.scalar(select(SubscriberToken).where(SubscriberToken.token_hash == token_hash))
            if issued is not None:
                subscriber = session.get(Subscriber, issued.subscriber_id)
        if subscriber is None:
            raise HTTPException(status_code=404, detail="Subscription token was not found.")
        session.query(SubscriberToken).filter_by(subscriber_id=subscriber.id).delete()
        session.query(NotificationJob).filter_by(subscriber_id=subscriber.id).delete()
        session.query(NotificationLog).filter_by(subscriber_id=subscriber.id).delete()
        session.delete(subscriber)
        session.commit()
    return {"status": "deleted"}


@app.get("/api/alerts/history")
@limiter.limit(settings.rate_limit)
def alert_history(request: Request, city: str | None = Query(None, min_length=2, max_length=160), limit: int = Query(30, ge=1, le=100)):
    with SessionLocal() as session:
        statement = select(Alert).order_by(Alert.triggered_at.desc()).limit(limit)
        if city:
            statement = select(Alert).where(Alert.city == city).order_by(Alert.triggered_at.desc()).limit(limit)
        rows = session.scalars(statement).all()
        return [{"id": row.id, "city": row.city, "band": row.band,
                 "triggered_at": row.triggered_at.replace(tzinfo=timezone.utc).isoformat()
                 if row.triggered_at.tzinfo is None else row.triggered_at.isoformat(),
                 "message": row.message} for row in rows]
