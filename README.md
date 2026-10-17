# HeatShield — Extreme Heatwave Early Warning Demo

HeatShield is a college mini-project dashboard that combines weather inputs with a transparent environmental heat-risk estimate. The main application is a static HTML/CSS/JavaScript dashboard served by FastAPI. A small Streamlit prototype remains available in `app.py` as a separate learning view.

## Features

- Five example Indian city-centre locations: Delhi, Jaipur, Lucknow, Ahmedabad, and Nagpur.
- Five-day Open-Meteo forecasts for all five cities by default, with explicit synthetic demo mode and per-city fallback labels.
- Estimated NWS Heat Index, project-defined risk categories, map, charts, advisories, demo alerts, and scenario explorer.
- Solar and wind scenario adjustment shown only as an **illustrative thermal-stress proxy**, not WBGT.

## Run on Windows

Open two PowerShell windows in the project directory.

**Terminal 1 — FastAPI backend:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

**Terminal 2 — frontend static server:**

```powershell
python -m http.server 5500 --directory frontend
```

Open the frontend at http://127.0.0.1:5500. It calls the API at http://127.0.0.1:8000. The backend also serves the dashboard at http://127.0.0.1:8000 when run by itself. API documentation is at http://127.0.0.1:8000/docs.

Live Open-Meteo mode is enabled by default. Turn off **Live forecast** to choose synthetic demo data explicitly. If an individual city's external request fails or its data is outside the configured Heat Index range, the backend returns synthetic records and the UI displays a fallback banner and per-city source label. Live forecasts are model output, not ground observations.

If PowerShell blocks virtual-environment activation, use `\.venv\Scripts\python.exe -m pip install -r requirements.txt`, then `\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload`. In Terminal 2, run `\.venv\Scripts\python.exe -m http.server 5500 --directory frontend`.

## Project structure

```text
backend/       FastAPI API, weather adapter, schemas, risk and advisory modules
frontend/      HTML, CSS, and JavaScript dashboard
data/          Synthetic sample weather CSV
tests/         Heat-index, risk-engine, and API tests
app.py         Optional Streamlit prototype from the original beginner workflow
```

## API endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Service status and version |
| `GET /api/locations` | Supported city-centre coordinates |
| `GET /api/weather?city=Delhi&source=demo` | Weather records, source status, Heat Index, risk, and proxy |
| `GET /api/forecast?city=Delhi&source=demo` | Up to five days of records for a location |
| `GET /api/risks?source=demo` | Risk summary for all five example cities |
| `GET /api/advisories?city=Delhi&source=demo` | Informational recommendations for the current band |
| `GET /api/dashboard?city=Delhi&source=demo` | Consolidated dashboard response |
| `POST /api/scenario` | Backend Heat Index, risk band, and illustrative proxy for slider inputs |
| `POST /api/refresh` | Clear the in-memory live-forecast cache |

`source=live` is the API default. The API validates city, source, and scenario input ranges. Live forecasts are cached for ten minutes; refresh clears that cache. Weather responses include `temperature_c`, `humidity_pct`, `wind_kmh`, `solar_wm2`, `heat_index_c`, risk category, provider, retrieval timestamp, and source status.

## Testing

```powershell
python -m pytest -q
```

The automated tests exercise unit conversions and Heat Index, risk thresholds, advisories, API health, forecast structure, city validation, scenario validation, external API failure fallback, unsupported weather fallback, and the five-location dashboard response. External API failure is mocked in the fallback tests.

For a live HTTP check of each supported city while the backend is running:

```powershell
@('Delhi','Jaipur','Lucknow','Ahmedabad','Nagpur') | ForEach-Object {
  Invoke-RestMethod "http://127.0.0.1:8000/api/weather?city=$_&source=live" |
    Select-Object @{n='City';e={$_.location.city}}, source_status, provider, retrieved_at,
      @{n='ForecastRecords';e={$_.records.Count}}, @{n='FirstAirTempC';e={$_.records[0].temperature_c}},
      @{n='FirstHeatIndexC';e={$_.records[0].heat_index_c}}
}
```

## Method and limitations

The [National Weather Service Heat Index method](https://www.weather.gov/ctp/heat) combines air temperature and relative humidity and assumes shade and light wind. It does not incorporate solar radiation or measured wind. This demo caps scenario inputs at 44.4°C to avoid extrapolating its empirical calculation beyond the configured range. Sample values in `data/sample_weather.csv` are synthetic; they are not observations or forecasts. The map uses backend city forecast records and explicitly labels any fallback locations as synthetic.

Risk bands are provisional project thresholds, not official Indian government warning thresholds. The solar/wind scenario adjustment uses simple unvalidated assumptions: up to +3°C from solar radiation (0.01°C per W/m²), and up to −1°C from wind above 5 km/h (0.05°C per km/h). It is an illustrative thermal-stress proxy and is not WBGT.

This demo is not a medical assessment or official warning, and does not predict mortality, hospitalization, or individual health outcomes. A credible health-outcome model would require appropriate local health data, validation, and evaluation. Follow official local warnings and emergency guidance.

Live weather comes from the [Open-Meteo Forecast API](https://open-meteo.com/en/docs) and represents model forecast output, not ground truth. The browser loads Leaflet/OpenStreetMap tiles and Chart.js from their public CDNs, so an internet connection is needed for the map tiles and charts. The API and synthetic demo data work locally without a weather API credential.
