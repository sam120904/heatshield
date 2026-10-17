"""Weather source adapter with an explicit synthetic-data fallback."""
from datetime import datetime, timezone
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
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
    if source == "demo":
        frame = load_sample().query("city == @city").copy()
        if frame.empty:
            raise RuntimeError("Synthetic demo dataset has no records for this city")
        status = "synthetic demo"
        records = _decorate(frame)
    else:
        try:
            frame = _live_cached(city, int(datetime.now().timestamp() // 600))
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


def get_all_risks(source: str = "demo") -> list[dict]:
    def load_city(city: str) -> dict:
        data = get_city_weather(city, source)
        return {"location": data["location"], "source_status": data["source_status"],
                "provider": data["provider"], "retrieved_at": data["retrieved_at"],
                "current": data["records"][0]}
    with ThreadPoolExecutor(max_workers=len(CITIES)) as pool:
        return list(pool.map(load_city, CITIES))


def clear_cache() -> None:
    _live_cached.cache_clear()
