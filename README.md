# HeatShield — Extreme Heat Early Warning Demo

A beginner-friendly Streamlit dashboard that shows weather inputs, estimated National Weather Service (NWS) Heat Index, transparent project risk bands, practical informational advisories, and a scenario panel.

## Run on Windows

From PowerShell in this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501. Choose **Synthetic demo** for bundled demo values. Choose **Try live forecast** to request a five-day Open-Meteo forecast; if the request fails, the app labels the synthetic fallback.

## Project files

- `app.py`: Streamlit dashboard, map, chart, selectors, scenario panel, and advisories.
- `weather.py`: sample CSV loader and Open-Meteo fetch function.
- `heat_index.py`: NWS Heat Index calculation and unit conversion helpers.
- `risk_engine.py`: provisional project bands and the explicitly illustrative thermal-stress proxy.
- `advisories.py`: informational recommendations by project band.
- `data/sample_weather.csv`: synthetic example data for five Indian city centres.

## Method and limitations

The NWS Heat Index combines air temperature and relative humidity and assumes shade and light wind. It does not include solar radiation or measured wind. The scenario's solar/wind adjustment is an **illustrative thermal-stress proxy** with simple unvalidated assumptions; it is not WBGT.

Risk thresholds are provisional project choices, not official Indian government warning thresholds. Sample values are synthetic and are not observations. The application is not a medical assessment or official warning and does not predict mortality or hospitalization. A credible health-outcome model would require appropriate local health data and validation.

Live mode uses the Open-Meteo forecast API and may be unavailable due to network or service conditions. The app falls back to clearly labeled synthetic values. Live values are model forecasts, not ground observations.
