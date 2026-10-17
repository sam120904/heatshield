"""National Weather Service Heat Index calculation and input validation.

The NWS heat index combines air temperature and relative humidity. It assumes
shade and light wind; it does not include solar radiation or measured wind.
"""

def celsius_to_fahrenheit(temp_c: float) -> float:
    return temp_c * 9 / 5 + 32


def fahrenheit_to_celsius(temp_f: float) -> float:
    return (temp_f - 32) * 5 / 9


def heat_index_c(temp_c: float, humidity: float) -> float:
    """Return estimated NWS Heat Index in °C using its simple and regression formulas.

    NWS first computes a simple estimate and averages it with air temperature.
    When that result is at least 80°F, it applies Rothfusz regression and
    humidity adjustments. Inputs are bounded to physical ranges.
    """
    if not -50 <= temp_c <= 44.4:
        raise ValueError("Temperature must be between -50 and 44.4 °C for this demo's Heat Index range")
    if not 0 <= humidity <= 100:
        raise ValueError("Relative humidity must be between 0 and 100%")
    t = celsius_to_fahrenheit(temp_c)
    rh = float(humidity)
    simple = 0.5 * (t + 61 + (t - 68) * 1.2 + rh * 0.094)
    estimate = (simple + t) / 2
    if estimate < 80:
        return round(fahrenheit_to_celsius(estimate), 1)
    hi = (-42.379 + 2.04901523*t + 10.14333127*rh - .22475541*t*rh
          - .00683783*t*t - .05481717*rh*rh + .00122874*t*t*rh
          + .00085282*t*rh*rh - .00000199*t*t*rh*rh)
    if rh < 13 and 80 <= t <= 112:
        hi -= ((13-rh)/4) * ((17-abs(t-95))/17)**0.5
    elif rh > 85 and 80 <= t <= 87:
        hi += ((rh-85)/10) * ((87-t)/5)
    return round(fahrenheit_to_celsius(hi), 1)
