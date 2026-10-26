"""Editable example thresholds. These parameters do not declare official warnings."""
import json
import math
from .settings import settings

HEATWAVE_THRESHOLDS = {
    "plains": {"minimum_max_temp_c": 40.0, "departure_c": 4.5},
    "coastal": {"minimum_max_temp_c": 37.0, "departure_c": 4.5},
    "hilly": {"minimum_max_temp_c": 30.0, "departure_c": 4.5},
}
if settings.heatwave_thresholds_json:
    try:
        custom_thresholds = json.loads(settings.heatwave_thresholds_json)
        valid = isinstance(custom_thresholds, dict) and set(custom_thresholds) == set(HEATWAVE_THRESHOLDS)
        valid = valid and all(isinstance(custom_thresholds[key], dict) and
            all(isinstance(custom_thresholds[key].get(field), (int, float)) and
                math.isfinite(custom_thresholds[key][field]) for field in
                ("minimum_max_temp_c", "departure_c")) for key in HEATWAVE_THRESHOLDS)
        if valid:
            HEATWAVE_THRESHOLDS = custom_thresholds
    except (TypeError, ValueError):
        pass
DEFAULT_REGION = "plains"
