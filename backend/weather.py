"""Weather source adapter with an explicit synthetic-data fallback."""
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import logging
import pandas as pd
from weather import CITIES, fetch_live, fetch_live_coordinates, load_sample
from .heat_index import heat_index_c
from .risk_engine import risk_band, illustrative_proxy, estimated_wbgt, heatwave_indicator
from .database import SessionLocal, init_db
from .models import ForecastSnapshot

UPSTREAM_STATE = {"status": "not_checked", "checked_at": None, "error": None}
logger = logging.getLogger("heatshield.upstream")


def _decorate(frame: pd.DataFrame) -> list[dict]:
    rows = []
    source_rows = frame.to_dict(orient="records")
    daily_maxima = {}
    for source in source_rows:
        day = pd.Timestamp(source["time"]).date().isoformat()
        daily_maxima[day] = max(daily_maxima.get(day, float("-inf")), float(source["temperature_c"]))
    for row in source_rows:
        hi = heat_index_c(float(row["temperature_c"]), float(row["humidity_pct"]))
        day = pd.Timestamp(row["time"]).date().isoformat()
        daily_max = daily_maxima[day]
        rows.append({
            "city": row["city"], "time": pd.Timestamp(row["time"]).isoformat(),
            "temperature_c": float(row["temperature_c"]),
            "humidity_pct": float(row["humidity_pct"]), "wind_kmh": float(row["wind_kmh"]),
            "solar_wm2": float(row["solar_wm2"]), "heat_index_c": hi,
            "risk": risk_band(hi),
            "wbgt_estimate_c": estimated_wbgt(float(row["temperature_c"]), float(row["humidity_pct"]),
                                               float(row["wind_kmh"]), float(row["solar_wm2"])),
            "daily_max_temperature_c": round(daily_max, 1),
            "heatwave_indicator": heatwave_indicator(daily_max),
            # Retained for clients of the first version; UI uses wbgt_estimate_c.
            "illustrative_proxy_c": illustrative_proxy(hi, float(row["wind_kmh"]), float(row["solar_wm2"])),
        })
    return rows


def _snapshot_frame(key: str, fetcher) -> pd.DataFrame:
    """Read/write a persistent ten-minute forecast snapshot for this location."""
    init_db()
    with SessionLocal() as session:
        snapshot = (session.query(ForecastSnapshot).filter_by(city=key)
                    .order_by(ForecastSnapshot.retrieved_at.desc()).first())
        now = datetime.now(timezone.utc)
        if snapshot:
            retrieved = snapshot.retrieved_at
            if retrieved.tzinfo is None:
                retrieved = retrieved.replace(tzinfo=timezone.utc)
            if now - retrieved < timedelta(minutes=10):
                return pd.DataFrame(json.loads(snapshot.payload))
    try:
        frame = fetcher()
        UPSTREAM_STATE.update(status="ok", checked_at=datetime.now(timezone.utc).isoformat(), error=None)
    except Exception as error:
        detail = f"{type(error).__name__}: {error}"[:240]
        UPSTREAM_STATE.update(status="unavailable", checked_at=datetime.now(timezone.utc).isoformat(),
                              error=detail)
        logger.warning("Open-Meteo fetch failed for %s (%s)", key, detail)
        raise
    payload = frame.copy()
    payload["time"] = payload["time"].astype(str)
    serialized = payload.to_json(orient="records", date_format="iso")
    with SessionLocal() as session:
        session.add(ForecastSnapshot(city=key, retrieved_at=datetime.now(timezone.utc), payload=serialized))
        session.commit()
    return frame


def get_city_weather(city: str, source: str = "live") -> dict:
    if city not in CITIES:
        raise KeyError(city)
    retrieved = datetime.now(timezone.utc).isoformat()
    if source == "demo":
        frame = load_sample().query("city == @city").copy()
        if frame.empty:
            raise RuntimeError("Synthetic demo dataset has no records for this city")
        status = "synthetic demo"
        records = _decorate(frame)
    else:
        try:
            frame = _snapshot_frame(f"city:{city}", lambda: fetch_live(city))
            records = _decorate(frame)
            status = "live forecast"
        except Exception:
            frame = load_sample().query("city == @city").copy()
            if frame.empty:
                raise RuntimeError("Synthetic demo dataset has no records for this city")
            records = _decorate(frame)
            status = "synthetic fallback"
    lat, lon = CITIES[city]
    provider = "Open-Meteo Forecast API" if status == "live forecast" else "Bundled synthetic sample CSV"
    return {"location": {"city": city, "latitude": lat, "longitude": lon},
            "source_status": status, "provider": provider, "retrieved_at": retrieved,
            "records": records}


def get_custom_city_weather(name: str, latitude: float, longitude: float,
                            timezone_name: str = "Asia/Kolkata") -> dict:
    """Get live weather for a geocoded place. Never substitutes another place's sample."""
    frame = _snapshot_frame(f"coords:{latitude:.5f},{longitude:.5f}:{timezone_name}",
                            lambda: fetch_live_coordinates(latitude, longitude, timezone_name, name))
    records = _decorate(frame)
    return {"location": {"city": name, "latitude": latitude, "longitude": longitude,
                         "timezone": timezone_name},
            "source_status": "live forecast", "provider": "Open-Meteo Forecast API",
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "records": records}


def get_all_risks(source: str = "demo") -> list[dict]:
    def load_city(city: str) -> dict:
        data = get_city_weather(city, source)
        return {"location": data["location"], "source_status": data["source_status"],
                "provider": data["provider"], "retrieved_at": data["retrieved_at"],
                "current": data["records"][0]}
    with ThreadPoolExecutor(max_workers=len(CITIES)) as pool:
        return list(pool.map(load_city, CITIES))


def clear_cache() -> None:
    init_db()
    with SessionLocal() as session:
        session.query(ForecastSnapshot).delete()
        session.commit()
