from datetime import timedelta

import pandas as pd

from weather import CITIES, load_sample


def test_synthetic_sample_dates_roll_with_current_india_date():
    frame = load_sample()
    today = pd.Timestamp.now(tz="Asia/Kolkata").date()
    expected_days = {today + timedelta(days=offset) for offset in range(5)}

    assert set(frame["time"].dt.date) == expected_days
    for city in CITIES:
        city_days = set(frame.loc[frame["city"] == city, "time"].dt.date)
        assert city_days == expected_days
