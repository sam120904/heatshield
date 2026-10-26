import pytest
from backend.config import HEATWAVE_THRESHOLDS
from backend.risk_engine import (estimated_wbgt, globe_temperature_estimate,
    heatwave_indicator, wbgt_outdoor_from_components, wet_bulb_stull)


def test_stull_wet_bulb_reference_value():
    # Stull (2011) approximation at 25°C and 50% RH is approximately 18.0°C.
    assert wet_bulb_stull(25, 50) == pytest.approx(18.0, abs=0.05)


def test_standard_outdoor_wbgt_weighting_reference_value():
    # NOAA/NWS outdoor expression: 0.7 Tw + 0.2 Tg + 0.1 Ta.
    assert wbgt_outdoor_from_components(25, 35, 30) == 27.5


def test_globe_estimate_responds_to_solar_and_wind():
    calm_sunny = globe_temperature_estimate(30, 1, 800)
    windy_sunny = globe_temperature_estimate(30, 20, 800)
    calm_shade = globe_temperature_estimate(30, 1, 0)
    assert calm_sunny > calm_shade
    assert calm_sunny > windy_sunny
    assert estimated_wbgt(30, 60, 1, 800) > estimated_wbgt(30, 60, 20, 0)


def test_configured_heatwave_threshold_and_departure_indicator():
    plains = HEATWAVE_THRESHOLDS['plains']
    assert heatwave_indicator(plains['minimum_max_temp_c'] - 0.1)['flagged'] is False
    assert heatwave_indicator(plains['minimum_max_temp_c'])['flagged'] is True
    departure_only = heatwave_indicator(35, plains['departure_c'])
    assert departure_only['flagged'] is True
    assert departure_only['official_declaration'] is False
    assert departure_only['departure_available'] is True
