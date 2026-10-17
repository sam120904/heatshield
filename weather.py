"""Load clearly labeled synthetic demo data or an Open-Meteo forecast."""
from pathlib import Path
import pandas as pd
import requests

DATA_DIR = Path(__file__).parent / "data"
CITIES = {
    "Delhi": (28.6139, 77.2090), "Jaipur": (26.9124, 75.7873),
    "Lucknow": (26.8467, 80.9462), "Ahmedabad": (23.0225, 72.5714),
    "Nagpur": (21.1458, 79.0882),
}


def load_sample() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "sample_weather.csv", parse_dates=["time"])
    return df


def fetch_live(city: str) -> pd.DataFrame:
    """Get up to five forecast days. Raises on unavailable/malformed API data."""
    lat, lon = CITIES[city]
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={"latitude": lat, "longitude": lon,
                "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,shortwave_radiation",
                "forecast_days": 5, "timezone": "Asia/Kolkata",
                "wind_speed_unit": "kmh"}, timeout=8)
    response.raise_for_status()
    payload = response.json()
    hourly = payload["hourly"]
    required = ["time", "temperature_2m", "relative_humidity_2m",
                "wind_speed_10m", "shortwave_radiation"]
    if any(key not in hourly for key in required):
        raise ValueError("Weather response is missing required hourly fields")
    forecast = pd.DataFrame({
        "city": city, "time": pd.to_datetime(hourly["time"]),
        "temperature_c": hourly["temperature_2m"],
        "humidity_pct": hourly["relative_humidity_2m"],
        "wind_kmh": hourly["wind_speed_10m"],
        "solar_wm2": hourly["shortwave_radiation"],
        "latitude": lat, "longitude": lon,
    })
    # Open-Meteo can include earlier hours from today. Keep the selector focused
    # on the forecast horizon, using the API's local timezone for comparison.
    local_now = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)
    forecast = forecast.loc[forecast.time >= local_now].reset_index(drop=True)
    if forecast.empty:
        raise ValueError("Weather response contains no future forecast hours")
    return forecast
