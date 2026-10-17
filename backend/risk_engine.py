"""Transparent provisional project thresholds; not official warning levels."""

def risk_band(heat_index_c: float) -> str:
    if heat_index_c < 27: return "Low"
    if heat_index_c < 32: return "Moderate"
    if heat_index_c < 41: return "High"
    if heat_index_c < 54: return "Very High"
    return "Extreme"


def illustrative_proxy(heat_index: float, wind_kmh: float, solar_wm2: float) -> float:
    solar_adjust = min(max(solar_wm2, 0) * 0.01, 3)
    wind_adjust = min(max(wind_kmh - 5, 0) * 0.05, 1)
    return round(heat_index + solar_adjust - wind_adjust, 1)
