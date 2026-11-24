"""Load clearly labeled synthetic demo data or an Open-Meteo forecast."""
from pathlib import Path
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DATA_DIR = Path(__file__).parent / "data"
OPEN_METEO_TIMEOUT = (5, 20)


def _open_meteo_session() -> requests.Session:
    """Retry transient upstream throttling and server failures for GET requests."""
    session = requests.Session()
    retry = Retry(
        total=2,
        connect=2,
        read=1,
        status=2,
        backoff_factor=0.4,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    return session


_OPEN_METEO = _open_meteo_session()
CITIES = {
    "Delhi": (28.6139, 77.2090), "Jaipur": (26.9124, 75.7873),
    "Lucknow": (26.8467, 80.9462), "Ahmedabad": (23.0225, 72.5714),
    "Nagpur": (21.1458, 79.0882),
}


def load_sample() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "sample_weather.csv", parse_dates=["time"])
    # CSV weather values are illustrative. Move their fixed demonstration dates
    # into the current India-local five-day window so a fallback chart never
    # looks like a stale historical forecast.
    now_local = pd.Timestamp.now(tz="Asia/Kolkata")
    today = now_local.date()
    first_sample_day = df["time"].min().date()
    day_shift = (today - first_sample_day).days
    display_hour = now_local.ceil("h").tz_localize(None)
    df["time"] = df["time"].map(
        lambda value: (value + pd.Timedelta(days=day_shift)).replace(
            hour=display_hour.hour, minute=display_hour.minute, second=0, microsecond=0))
    return df


def fetch_live_coordinates(latitude: float, longitude: float, timezone: str = "Asia/Kolkata",
                          location_name: str = "Custom location") -> pd.DataFrame:
    """Get up to five forecast days for WGS84 coordinates."""
    response = _OPEN_METEO.get(
        "https://api.open-meteo.com/v1/forecast",
        params={"latitude": latitude, "longitude": longitude,
                "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,shortwave_radiation",
                "forecast_days": 5, "timezone": timezone,
                "wind_speed_unit": "kmh"}, timeout=OPEN_METEO_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    hourly = payload["hourly"]
    required = ["time", "temperature_2m", "relative_humidity_2m",
                "wind_speed_10m", "shortwave_radiation"]
    if any(key not in hourly for key in required):
        raise ValueError("Weather response is missing required hourly fields")
    forecast = pd.DataFrame({
        "city": location_name, "time": pd.to_datetime(hourly["time"]),
        "temperature_c": hourly["temperature_2m"],
        "humidity_pct": hourly["relative_humidity_2m"],
        "wind_kmh": hourly["wind_speed_10m"],
        "solar_wm2": hourly["shortwave_radiation"],
        "latitude": latitude, "longitude": longitude,
    })
    # Open-Meteo can include earlier hours from today. Keep the selector focused
    # on the forecast horizon, using the API's local timezone for comparison.
    local_now = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)
    forecast = forecast.loc[forecast.time >= local_now].reset_index(drop=True)
    if forecast.empty:
        raise ValueError("Weather response contains no future forecast hours")
    return forecast


def fetch_live(city: str) -> pd.DataFrame:
    """Get up to five forecast days for one of the bundled city locations."""
    latitude, longitude = CITIES[city]
    return fetch_live_coordinates(latitude, longitude, "Asia/Kolkata", city)


def search_locations(query: str) -> list[dict]:
    """Resolve Indian place names to WGS84 coordinates using Open-Meteo."""
    response = _OPEN_METEO.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": query, "count": 6, "language": "en", "countryCode": "IN"},
        timeout=OPEN_METEO_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    results = payload.get("results", [])
    return [{key: row[key] for key in ("name", "latitude", "longitude", "timezone", "country", "admin1", "admin2") if key in row}
            for row in results if row.get("country_code") == "IN"]
