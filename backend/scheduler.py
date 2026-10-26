"""Scheduled live-forecast alert evaluation."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import random
import secrets
import smtplib
import socket
import uuid
from email.utils import parsedate_to_datetime
import requests
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from .database import SessionLocal, init_db
from .models import Alert, NotificationJob, NotificationLog, Subscriber, SubscriberToken
from .notifications import notifier_for
from .settings import settings
from .risk_engine import risk_band
from .weather import get_city_weather, get_custom_city_weather

BANDS = ["Low", "Moderate", "High", "Very High", "Extreme"]
logger = logging.getLogger("heatshield.scheduler")
PRECAUTIONS = {
    "en": ["Avoid strenuous outdoor activity during peak heat.",
           "Drink water regularly and take shade breaks.",
           "Check on children, older adults, and people at risk."],
    "hi": ["तेज़ गर्मी के समय भारी बाहरी गतिविधि से बचें।",
           "नियमित रूप से पानी पिएँ और छाया में विराम लें।",
           "बच्चों, बुज़ुर्गों और जोखिम वाले लोगों का हाल पूछें।"],
}


def format_alert_message(city: str, band: str, peak: dict, language: str = "en") -> str:
    if language == "hi":
        lines = [f"स्थान: {city}", f"पूर्वानुमान जोखिम श्रेणी: {band}",
                 f"सबसे गर्म पूर्वानुमान समय: {peak['time']}",
                 f"तापमान: {peak['temperature_c']:.1f}°C · आर्द्रता: {peak['humidity_pct']:.0f}% · हवा: {peak['wind_kmh']:.1f} km/h · अनुमानित WBGT: {peak['wbgt_estimate_c']:.1f}°C",
                 "सावधानियाँ:"]
        lines.extend(f"{index}. {item}" for index, item in enumerate(PRECAUTIONS["hi"], 1))
        lines.append("यह आधिकारिक चेतावनी नहीं है। स्थानीय आधिकारिक निर्देशों का पालन करें।")
        return "\n".join(lines)
    lines = [f"Location: {city}", f"Forecast risk band: {band}",
             f"Peak forecast time: {peak['time']}",
             f"Air temperature: {peak['temperature_c']:.1f}°C · Relative humidity: {peak['humidity_pct']:.0f}% · Wind: {peak['wind_kmh']:.1f} km/h · Estimated WBGT: {peak['wbgt_estimate_c']:.1f}°C",
             "Precautions:"]
    lines.extend(f"{index}. {item}" for index, item in enumerate(PRECAUTIONS["en"], 1))
    lines.append("This is not an official warning. Follow official local guidance.")
    return "\n".join(lines)


def _subscriber_weather(subscriber: dict):
    if subscriber["latitude"] is not None:
        return get_custom_city_weather(subscriber["city"], subscriber["latitude"],
                                       subscriber["longitude"], "Asia/Kolkata")
    return get_city_weather(subscriber["city"], "live")


def run_alert_check() -> dict:
    """Evaluate forecasts and durably enqueue notifications; never sends inline."""
    init_db()
    with SessionLocal() as session:
        subscribers = [dict(id=s.id, name=s.name, contact_type=s.contact_type,
                            contact_value=s.contact_value, city=s.city, latitude=s.latitude,
                            longitude=s.longitude, language=s.language,
                            threshold_band=s.threshold_band)
                       for s in session.scalars(select(Subscriber).where(
                           Subscriber.active.is_(True), Subscriber.verified_at.is_not(None))).all()]
    stats = {"subscribers_checked": len(subscribers), "alerts_created": 0,
             "notifications_queued": 0, "live_forecasts_skipped": 0}
    for subscriber in subscribers:
        try:
            data = _subscriber_weather(subscriber)
            if data["source_status"] != "live forecast":
                stats["live_forecasts_skipped"] += 1
                continue
            records = data["records"]
            current_band = risk_band(float(records[0]["heat_index_c"]))
            if BANDS.index(current_band) < BANDS.index(subscriber["threshold_band"]):
                continue
            peak = max(records, key=lambda row: row["wbgt_estimate_c"])
            now = datetime.now(timezone.utc)
            bucket = int(now.timestamp() // (12 * 60 * 60))
            dedupe_key = f"{subscriber['city']}:{current_band}:{bucket}"
            message = format_alert_message(subscriber["city"], current_band, peak,
                                           subscriber["language"])
            with SessionLocal() as session:
                alert = session.scalar(select(Alert).where(Alert.dedupe_key == dedupe_key))
                if alert is None:
                    alert = Alert(city=subscriber["city"], band=current_band,
                                  triggered_at=now, message=message, dedupe_key=dedupe_key)
                    session.add(alert)
                    try:
                        session.commit()
                        stats["alerts_created"] += 1
                    except IntegrityError:
                        session.rollback()
                        alert = session.scalar(select(Alert).where(Alert.dedupe_key == dedupe_key))
                if alert is None:
                    continue
                job = session.scalar(select(NotificationJob).where(
                    NotificationJob.subscriber_id == subscriber["id"],
                    NotificationJob.alert_id == alert.id))
                if job is None:
                    session.add(NotificationJob(subscriber_id=subscriber["id"], alert_id=alert.id,
                                                status="queued", available_at=now))
                    try:
                        session.commit()
                        stats["notifications_queued"] += 1
                    except IntegrityError:
                        session.rollback()
        except Exception as error:
            logger.warning(json.dumps({"event": "subscriber_check_failed",
                                      "subscriber_id": subscriber["id"],
                                      "error": type(error).__name__}))
    return stats


def _is_retryable(error: Exception) -> bool:
    if isinstance(error, (requests.Timeout, requests.ConnectionError, socket.timeout,
                          TimeoutError, smtplib.SMTPServerDisconnected)):
        return True
    if isinstance(error, requests.HTTPError):
        status = error.response.status_code if error.response is not None else 0
        return status in {408, 425, 429} or status >= 500
    if isinstance(error, smtplib.SMTPResponseException):
        return 400 <= error.smtp_code < 500
    return False


def _retry_delay(error: Exception, attempt: int, now: datetime) -> float:
    if isinstance(error, requests.HTTPError) and error.response is not None:
        value = error.response.headers.get("Retry-After")
        if value:
            try:
                return max(0.0, float(value))
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(value)
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    return max(0.0, (retry_at - now).total_seconds())
                except (TypeError, ValueError, OverflowError):
                    pass
    return min(60 * (2 ** (attempt - 1)), 3600) * random.uniform(0.8, 1.2)


def process_notification_jobs(worker_id: str | None = None, limit: int = 100,
                              max_attempts: int = 5, lease_seconds: int = 300) -> dict:
    """Claim due jobs atomically and retry transient failures with bounded backoff."""
    worker_id = worker_id or f"worker-{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    processed = sent = retried = failed = cancelled = 0
    with SessionLocal() as session:
        session.execute(update(NotificationJob).where(
            NotificationJob.status == "processing",
            NotificationJob.lease_expires_at <= now,
            NotificationJob.attempt_count < max_attempts).values(
                status="queued", claimed_by=None, lease_expires_at=None,
                last_error="lease_expired"))
        session.execute(update(NotificationJob).where(
            NotificationJob.status == "processing",
            NotificationJob.lease_expires_at <= now,
            NotificationJob.attempt_count >= max_attempts).values(
                status="failed", claimed_by=None, lease_expires_at=None,
                last_error="lease_expired_max_attempts"))
        session.commit()

    for _ in range(limit):
        with SessionLocal() as session:
            candidate_id = session.scalar(select(NotificationJob.id).where(
                NotificationJob.status == "queued",
                NotificationJob.available_at <= now,
                NotificationJob.attempt_count < max_attempts).order_by(NotificationJob.id).limit(1))
            if candidate_id is None:
                break
            claim = session.execute(update(NotificationJob).where(
                NotificationJob.id == candidate_id,
                NotificationJob.status == "queued").values(
                    status="processing", claimed_by=worker_id,
                    lease_expires_at=now + timedelta(seconds=lease_seconds),
                    attempt_count=NotificationJob.attempt_count + 1,
                    updated_at=now).returning(NotificationJob.id, NotificationJob.subscriber_id,
                                              NotificationJob.alert_id,
                                              NotificationJob.attempt_count)).mappings().first()
            session.commit()
        if claim is None:
            continue
        processed += 1
        attempt = claim["attempt_count"]
        with SessionLocal() as session:
            subscriber = session.get(Subscriber, claim["subscriber_id"])
            alert = session.get(Alert, claim["alert_id"])
            if subscriber is None or not subscriber.active or subscriber.verified_at is None or alert is None:
                job = session.get(NotificationJob, claim["id"])
                job.status = "cancelled"
                job.claimed_by = None
                job.lease_expires_at = None
                session.commit()
                cancelled += 1
                continue
            recipient = subscriber.contact_value
            contact_type = subscriber.contact_type
            language = subscriber.language
            city = subscriber.city
            band = alert.band
            message = alert.message
            subscriber_id = subscriber.id
            alert_id = alert.id

        notifier = notifier_for(contact_type)
        if notifier.channel == "console":
            delivery_message = message + "\n\nDry-run only; no unsubscribe capability was issued."
        else:
            unsubscribe_token = secrets.token_urlsafe(32)
            with SessionLocal() as session:
                session.add(SubscriberToken(
                    subscriber_id=subscriber_id,
                    token_hash=hashlib.sha256(unsubscribe_token.encode("utf-8")).hexdigest()))
                session.commit()
            base_url = settings.public_base_url.rstrip("/")
            link = f"{base_url}/static/unsubscribe.html?token={unsubscribe_token}"
            delivery_message = (message + "\n\nUnsubscribe: " if language == "en"
                                else message + "\n\nसदस्यता समाप्त करें: ") + link
        error = None
        try:
            status = notifier.send(recipient,
                                  f"HeatShield forecast alert: {band} · {city}", delivery_message)
        except Exception as caught:
            error = caught
            status = f"failed:{type(caught).__name__}"

        completed_at = datetime.now(timezone.utc)
        with SessionLocal() as session:
            job = session.get(NotificationJob, claim["id"])
            job.claimed_by = None
            job.lease_expires_at = None
            job.updated_at = completed_at
            if error is None:
                job.status = "sent"
                job.last_error = None
                sent += 1
            elif _is_retryable(error) and attempt < max_attempts:
                delay = _retry_delay(error, attempt, completed_at)
                job.status = "queued"
                job.available_at = completed_at + timedelta(seconds=delay)
                job.last_error = type(error).__name__
                retried += 1
            else:
                job.status = "failed"
                job.last_error = type(error).__name__
                failed += 1
            session.add(NotificationLog(subscriber_id=subscriber_id, alert_id=alert_id,
                                        channel=notifier.channel, status=status))
            session.commit()
        if error is not None:
            logger.warning(json.dumps({"event": "notification_delivery_failed",
                                      "job_id": claim["id"], "attempt": attempt,
                                      "retryable": _is_retryable(error),
                                      "error": type(error).__name__}))
    return {"jobs_processed": processed, "notifications_sent": sent,
            "jobs_retried": retried, "jobs_failed": failed, "jobs_cancelled": cancelled}
