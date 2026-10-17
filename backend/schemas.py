from typing import Literal
from pydantic import BaseModel


class Location(BaseModel):
    city: str
    latitude: float
    longitude: float


class WeatherRecord(BaseModel):
    city: str
    time: str
    temperature_c: float
    humidity_pct: float
    wind_kmh: float
    solar_wm2: float
    heat_index_c: float
    risk: Literal["Low", "Moderate", "High", "Very High", "Extreme"]
    illustrative_proxy_c: float


class WeatherResponse(BaseModel):
    location: Location
    source_status: str
    retrieved_at: str
    records: list[WeatherRecord]
