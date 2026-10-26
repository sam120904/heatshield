"""Transparent provisional project thresholds; not official warning levels."""
import math
from .config import DEFAULT_REGION, HEATWAVE_THRESHOLDS

def risk_band(heat_index_c: float) -> str:
    if heat_index_c < 27:
        return "Low"
    if heat_index_c < 32:
        return "Moderate"
    if heat_index_c < 41:
        return "High"
    if heat_index_c < 54:
        return "Very High"
    return "Extreme"


def illustrative_proxy(heat_index: float, wind_kmh: float, solar_wm2: float) -> float:
    solar_adjust = min(max(solar_wm2, 0) * 0.01, 3)
    wind_adjust = min(max(wind_kmh - 5, 0) * 0.05, 1)
    return round(heat_index + solar_adjust - wind_adjust, 1)


def wet_bulb_stull(temp_c: float, humidity_pct: float) -> float:
    """Stull (2011) psychrometric wet-bulb approximation; RH is clamped to its fit."""
    t = min(50.0, max(-20.0, float(temp_c)))
    rh = min(99.0, max(5.0, float(humidity_pct)))
    tw = (t * math.atan(0.151977 * math.sqrt(rh + 8.313659)
          ) + math.atan(t + rh) - math.atan(rh - 1.676331)
          + 0.00391838 * rh ** 1.5 * math.atan(0.023101 * rh) - 4.686035)
    return tw


def globe_temperature_estimate(temp_c: float, wind_kmh: float, solar_wm2: float) -> float:
    """Simple steady-state black-sphere energy-balance estimate, not a measured Tg."""
    sigma = 5.670374419e-8
    diameter_m, emissivity, absorptivity = 0.15, 0.95, 0.95
    wind_ms = max(float(wind_kmh) / 3.6, 0.1)
    ta_k = float(temp_c) + 273.15
    h_conv = 6.3 * wind_ms ** 0.6 / diameter_m ** 0.4
    h_rad = 4 * emissivity * sigma * ta_k ** 3
    absorbed_solar = absorptivity * max(float(solar_wm2), 0.0) / 4
    return float(temp_c) + absorbed_solar / (h_conv + h_rad)


def estimated_wbgt(temp_c: float, humidity_pct: float, wind_kmh: float, solar_wm2: float) -> float:
    """Outdoor WBGT-style estimate from Stull Tw and an estimated black-globe Tg."""
    tw = wet_bulb_stull(temp_c, humidity_pct)
    tg = globe_temperature_estimate(temp_c, wind_kmh, solar_wm2)
    return wbgt_outdoor_from_components(tw, tg, temp_c)


def wbgt_outdoor_from_components(wet_bulb_c: float, globe_c: float, air_c: float) -> float:
    """Standard outdoor WBGT weighted combination, rounded to 0.1°C."""
    return round(0.7 * wet_bulb_c + 0.2 * globe_c + 0.1 * air_c, 1)


def heatwave_indicator(max_temp_c: float, departure_c: float | None = None,
                       region: str = DEFAULT_REGION) -> dict:
    """Return an IMD-criteria input indicator, never an official declaration."""
    if region not in HEATWAVE_THRESHOLDS:
        raise ValueError(f"Unknown region threshold group: {region}")
    thresholds = HEATWAVE_THRESHOLDS[region]
    has_temp = max_temp_c >= thresholds["minimum_max_temp_c"]
    has_departure = departure_c is not None and departure_c >= thresholds["departure_c"]
    flagged = has_temp or has_departure
    return {"flagged": flagged, "label": "Criteria input reached" if flagged else "No configured criterion reached",
            "region": region, "daily_max_temp_c": round(float(max_temp_c), 1),
            "departure_c": departure_c, "departure_available": departure_c is not None,
            "minimum_max_temp_c": thresholds["minimum_max_temp_c"],
            "departure_threshold_c": thresholds["departure_c"],
            "official_declaration": False}
