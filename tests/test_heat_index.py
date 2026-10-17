import pytest
from heat_index import celsius_to_fahrenheit, fahrenheit_to_celsius, heat_index_c


def test_temperature_conversions():
    assert celsius_to_fahrenheit(0) == 32
    assert fahrenheit_to_celsius(32) == 0


def test_heat_index_uses_simple_estimate_below_regression_range():
    assert 25 < heat_index_c(25, 80) < 27
    assert 30 < heat_index_c(32, 30) < 32


def test_heat_index_hot_humid_is_above_air_temperature():
    assert heat_index_c(40, 60) > 40


@pytest.mark.parametrize("temp,humidity", [(44.5, 50), (61, 50), (20, -1), (20, 101)])
def test_invalid_inputs_raise(temp, humidity):
    with pytest.raises(ValueError):
        heat_index_c(temp, humidity)
