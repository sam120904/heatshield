from typing import Literal
import re
from pydantic import BaseModel, Field, model_validator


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
    wbgt_estimate_c: float
    daily_max_temperature_c: float
    heatwave_indicator: dict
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
    wbgt_estimate_c: float
    risk: Literal["Low", "Moderate", "High", "Very High", "Extreme"]
    illustrative_proxy_c: float
    illustrative_proxy_risk: Literal["Low", "Moderate", "High", "Very High", "Extreme"]
    assumptions: str


class SubscribeInput(BaseModel):
    name: str = Field(default="", max_length=120)
    contact_type: Literal["email", "telegram"]
    contact_value: str = Field(min_length=3, max_length=254)
    city: str = Field(min_length=2, max_length=160)
    latitude: float | None = Field(default=None, ge=5, le=38.5)
    longitude: float | None = Field(default=None, ge=68, le=97.5)
    language: Literal["en", "hi"] = "en"
    threshold_band: Literal["Moderate", "High", "Very High", "Extreme"] = "High"
    consent: bool = False

    @model_validator(mode="after")
    def validate_subscription(self):
        if not self.consent:
            raise ValueError("Consent is required to receive forecast alerts.")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude, or neither.")
        if self.contact_type == "email" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", self.contact_value):
            raise ValueError("Enter a valid email address.")
        if self.contact_type == "telegram" and not re.fullmatch(r"-?\d{4,20}", self.contact_value):
            raise ValueError("Telegram contact must be a numeric chat ID.")
        return self


class UnsubscribeInput(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class VerifySubscriptionInput(BaseModel):
    subscriber_id: int = Field(gt=0)
    code: str = Field(min_length=32, max_length=128)
