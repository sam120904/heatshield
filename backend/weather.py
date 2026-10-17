"""Weather source adapter with an explicit synthetic-data fallback."""
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
import pandas as pd
from weather import CITIES, fetch_live, load_sample
from .heat_index import heat_index_c
from .risk_engine import risk_band, illustrative_proxy

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "data" / "sample_weather.csv"


def _decorate(frame: pd.DataFrame) -> list[dict]:
    rows = []
    for row in frame.to_dict(orient="records"):
        hi = heat_index_c(float(row["temperature_c"]), float(row["humidity_pct"]))
        rows.append({
            "city": row["city"], "time": pd.Timestamp(row["time"]).isoformat(),
            "temperature_c": float(row["temperature_c"]),
            "humidity_pct": float(row["humidity_pct"]), "wind_kmh": float(row["wind_kmh"]),
            "solar_wm2": float(row["solar_wm2"]), "heat_index_c": hi,
            "risk": risk_band(hi),
            "illustrative_proxy_c": illustrative_proxy(hi, float(row["wind_kmh"]), float(row["solar_wm2"])),
        })
    return rows


@lru_cache(maxsize=5)
def _live_cached(city: str, cache_minute: int) -> pd.DataFrame:
    return fetch_live(city)


def get_city_weather(city: str, source: str = "live") -> dict:
    if city not in CITIES:
        raise KeyError(city)
    retrieved = datetime.now(timezone.utc).isoformat()
    try:
        if source == "demo":
            raise RuntimeError("demo requested")
        frame = _live_cached(city, int(datetime.now().timestamp() // 600))
        status = "live forecast"
    except Exception:
        frame = load_sample().query("city == @city").copy()
        if frame.empty:
            raise RuntimeError("Synthetic demo dataset has no records for this city")
        status = "synthetic demo" if source == "demo" else "synthetic fallback"
    lat, lon = CITIES[city]
    return {"location": {"city": city, "latitude": lat, "longitude": lon},
            "source_status": status, "retrieved_at": retrieved,
            "records": _decorate(frame)}


def get_all_risks(source: str = "demo") -> list[dict]:
    results = []
    for city in CITIES:
        data = get_city_weather(city, source)
        results.append({"location": data["location"], "source_status": data["source_status"],
                        "current": data["records"][0]})
    return results


def clear_cache() -> None:
    _live_cached.cache_clear()
