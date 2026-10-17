from typing import Literal
from pydantic import BaseModel, Field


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
    provider: str
    retrieved_at: str
    records: list[WeatherRecord]


class ScenarioInput(BaseModel):
    temperature_c: float = Field(ge=-50, le=44.4)
    humidity_pct: float = Field(ge=0, le=100)
    wind_kmh: float = Field(ge=0, le=300)
    solar_wm2: float = Field(ge=0, le=1500)


class ScenarioOutput(BaseModel):
    heat_index_c: float
    risk: Literal["Low", "Moderate", "High", "Very High", "Extreme"]
    illustrative_proxy_c: float
    illustrative_proxy_risk: Literal["Low", "Moderate", "High", "Very High", "Extreme"]
    assumptions: str
