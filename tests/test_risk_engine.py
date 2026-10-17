import pytest
from risk_engine import illustrative_proxy, risk_band
from advisories import get_advisories


@pytest.mark.parametrize("value,expected", [
    (26.9, "Low"), (27, "Moderate"), (32, "High"),
    (41, "Very High"), (54, "Extreme")])
def test_risk_thresholds(value, expected):
    assert risk_band(value) == expected


def test_proxy_adjustments_are_labeled_calculation():
    assert illustrative_proxy(35, 5, 0) == 35
    assert illustrative_proxy(35, 5, 400) > 35


def test_advisories_exist_for_every_band():
    for band in ["Low", "Moderate", "High", "Very High", "Extreme"]:
        assert get_advisories(band)
