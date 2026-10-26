"""Scheduled live-forecast alert evaluation."""
from datetime import datetime, timedelta, timezone
import json
import logging
from sqlalchemy import select
from .database import SessionLocal, init_db
from .models import Alert, NotificationLog, Subscriber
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
    """Evaluate active subscriptions; ignore synthetic fallback forecasts."""
    init_db()
    with SessionLocal() as session:
        subscribers = [dict(id=s.id, name=s.name, contact_type=s.contact_type,
                            contact_value=s.contact_value, city=s.city, latitude=s.latitude,
                            longitude=s.longitude, language=s.language,
                            threshold_band=s.threshold_band,
                            unsubscribe_token=s.unsubscribe_token)
                       for s in session.scalars(select(Subscriber).where(Subscriber.active.is_(True))).all()]
    stats = {"subscribers_checked": len(subscribers), "alerts_created": 0,
             "notifications_sent": 0, "live_forecasts_skipped": 0}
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
            with SessionLocal() as session:
                recent = session.scalar(select(Alert).where(
                    Alert.city == subscriber["city"], Alert.band == current_band,
                    Alert.triggered_at >= now - timedelta(hours=12)).order_by(Alert.triggered_at.desc()).limit(1))
                message = format_alert_message(subscriber["city"], current_band, peak, subscriber["language"])
                if recent:
                    already_notified = session.scalar(select(NotificationLog.id).where(
                        NotificationLog.alert_id == recent.id,
                        NotificationLog.subscriber_id == subscriber["id"]).limit(1))
                    if already_notified:
                        continue
                    alert_id = recent.id
                    message = recent.message
                else:
                    alert = Alert(city=subscriber["city"], band=current_band,
                                  triggered_at=now, message=message)
                    session.add(alert)
                    session.commit()
                    session.refresh(alert)
                    alert_id = alert.id
                    stats["alerts_created"] += 1
            notifier = notifier_for(subscriber["contact_type"])
            base_url = settings.public_base_url.rstrip("/")
            delivery_message = (message + "\n\nUnsubscribe: " if subscriber["language"] == "en"
                                else message + "\n\nसदस्यता समाप्त करें: ") + \
                f"{base_url}/static/unsubscribe.html?token={subscriber['unsubscribe_token']}"
            status = "failed"
            try:
                status = notifier.send(subscriber["contact_value"],
                                       f"HeatShield forecast alert: {current_band} · {subscriber['city']}", delivery_message)
                stats["notifications_sent"] += 1
            except Exception as error:
                status = f"failed:{type(error).__name__}"
            with SessionLocal() as session:
                session.add(NotificationLog(subscriber_id=subscriber["id"], alert_id=alert_id,
                                            channel=notifier.channel, status=status))
                session.commit()
        except Exception as error:
            logger.warning(json.dumps({"event": "subscriber_check_failed",
                                      "subscriber_id": subscriber["id"],
                                      "error": type(error).__name__}))
    return stats
