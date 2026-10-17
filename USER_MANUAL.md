# HeatShield User Manual

HeatShield is a learning dashboard for exploring forecast weather and an illustrative environmental heat-risk estimate for five example Indian city-centre locations. It is not an official warning or a medical tool.

## 1. Start HeatShield on Windows

Open PowerShell in the project folder, `C:\Users\Samarth\Downloads\heatshield`.

In **Terminal 1**, create and activate a virtual environment, install dependencies, and start the FastAPI backend:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

Keep that terminal open. Open a **second PowerShell window** in the same project folder and start the frontend server:

```powershell
python -m http.server 5500 --directory frontend
```

Open [http://127.0.0.1:5500](http://127.0.0.1:5500) in a browser. The backend dashboard is also available at [http://127.0.0.1:8000](http://127.0.0.1:8000), and interactive API documentation is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

To stop either server, focus its terminal and press **Ctrl+C**. Start the backend before the frontend so the page can retrieve API data.

If PowerShell prevents virtual-environment activation, use the environment's Python executable directly:

```powershell
\.venv\Scripts\python.exe -m pip install -r requirements.txt
\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Run the frontend server from the second terminal with:

```powershell
\.venv\Scripts\python.exe -m http.server 5500 --directory frontend
```

## 2. Use the dashboard

1. **Overview.** Starts with the selected city's project risk and weather KPIs, then shows a localized map preview, five-day chart, priority alerts, and scenario explorer.
2. **Choose a city.** Use the top location selector to choose Delhi, Jaipur, Lucknow, Ahmedabad, or Nagpur. The dashboard retrieves the selected location's backend response and updates its KPIs, forecast chart, selected map marker, risk-based advisories, alerts, and scenario defaults. The city table and map markers also let you select a city.
3. **Heat Risk Map.** Use the navigation to open the full Leaflet/OpenStreetMap view. Markers are colored from backend risk classifications and popups show backend weather values and their data status. Map tiles require an internet connection.
4. **Forecast Analysis.** Open the forecast page and choose the next three or five days. The chart shows daily maximum air temperature and estimated Heat Index, with units, forecast date labels, provider, and retrieval timestamp.
5. **Public Health Advisories.** The advisory page displays general backend-generated recommendations for the selected city and risk band. These are not personalized health advice.
6. **Alerts Center.** Forecast-derived project alerts use backend weather and provisional project rules. If synthetic data is selected or used as a fallback, alerts are marked as simulated demo alerts.
7. **Source and demo mode.** Live Open-Meteo model forecast mode is the default. Source status and forecast retrieval time are displayed. If live data cannot be used, the dashboard shows a fallback state. Turn off **Live forecast** to deliberately choose synthetic examples. Synthetic values are never live observations.
8. **Scenario explorer.** Change temperature, humidity, wind, and solar sliders. The frontend sends these inputs to the backend; the response updates Heat Index, risk band, and illustrative thermal-stress proxy. The proxy is not WBGT.
9. **Change appearance.** Use the **Dark mode** button in the top bar to switch between light and dark themes. HeatShield remembers your choice in this browser; choose **Light mode** to switch back.

## 3. Units and interpretation

- Air temperature and Heat Index: degrees Celsius (°C)
- Relative humidity: percent (%)
- Wind speed: kilometres per hour (km/h)
- Solar radiation: watts per square metre (W/m²)
- Risk bands: provisional categories defined for this student project

The National Weather Service Heat Index combines air temperature and relative humidity and assumes shade and light wind. It does not include solar radiation or measured wind. The separate solar/wind adjustment is an **illustrative thermal-stress proxy** based on simple, unvalidated assumptions; it is not WBGT. Sample CSV records are synthetic.

This project is not a medical assessment, official warning, mortality prediction, or hospitalization forecast. A credible health-outcome model would require appropriate local health data and validation. Follow official local warnings and emergency guidance.

## 4. Troubleshooting

- **The page says the API is unavailable:** confirm Terminal 1 is still running and that you opened the page from `http://127.0.0.1:5500` or `http://127.0.0.1:8000`.
- **Live data fails:** check internet access. The application should identify a fallback or show an error; do not interpret synthetic fallback records as live observations.
- **Map tiles or charts are blank:** Leaflet/OpenStreetMap tiles and Chart.js are loaded from public CDNs and need internet access. Backend weather and risk data are provided separately.
- **Port 8000 or 5500 is already in use:** stop the other process using that port, then rerun the corresponding server command.
- **Dependencies are missing:** activate `.venv` in the project folder and run `python -m pip install -r requirements.txt` again.

## 5. Useful API checks

With the backend running, open `/docs` as above, or use these endpoints in a browser:

- `/api/health` — backend status
- `/api/locations` — supported locations and coordinates
- `/api/dashboard?city=Delhi` — consolidated dashboard response
- `/api/weather?city=Delhi&source=live` — weather records and calculated results
- `/api/forecast?city=Delhi` — forecast records
- `/api/risks` — risk summary for the supported locations
- `/api/advisories?city=Delhi` — recommendations for the selected city

For the full setup, test commands, and project details, see [README.md](README.md).
