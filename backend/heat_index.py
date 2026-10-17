"""NWS Heat Index calculation from temperature and relative humidity only."""
from heat_index import celsius_to_fahrenheit, fahrenheit_to_celsius


def heat_index_c(temp_c: float, humidity: float) -> float:
    if not -50 <= temp_c <= 44.4:
        raise ValueError("Temperature must be between -50 and 44.4 °C for this demo's Heat Index range")
    if not 0 <= humidity <= 100:
        raise ValueError("Relative humidity must be between 0 and 100%")
    t, rh = celsius_to_fahrenheit(temp_c), float(humidity)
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
