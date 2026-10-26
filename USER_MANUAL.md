# HeatShield User Manual

HeatShield demonstrates a localized heat-risk dashboard using live model forecasts and backend calculations. Use it for software demonstration and learning only. It is not an official warning or medical assessment.

## Start the application

From the project directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
alembic upgrade head
python -m uvicorn backend.main:app --reload
```

Open **http://127.0.0.1:8000**. Keep the terminal open while using the app. API documentation: **http://127.0.0.1:8000/docs**. If venv activation is blocked, use `\.venv\Scripts\python.exe` in place of `python` and `\.venv\Scripts\alembic.exe` for the migration command.

Start alert scheduling in a second terminal with `python -m backend.worker`. The worker needs the same `.env` and database; Docker Compose starts the web and worker services together.

The alternate frontend server is optional. In a second terminal, run `python -m http.server 5500 --directory frontend` and open **http://127.0.0.1:5500**; the `.env.example` CORS configuration allows this local origin.

## Navigation and controls

- **Overview:** selected-location KPIs, project Heat Index risk, estimated WBGT, heatwave criteria indicator, regional map, forecast chart, priority alerts, and the weather scenario sliders.
- **Heat Risk Map:** choose one of Delhi, Jaipur, Lucknow, Ahmedabad, or Nagpur in the top location selector; use the search box for an Indian neighborhood or use browser location. Select a geocoder result to fetch that coordinate's own forecast. Map markers and the table use backend responses.
- **Forecast Analysis:** inspect daily maxima for air temperature, estimated Heat Index, and estimated WBGT. Change the next-three/next-five-days view. Source and retrieval time appear above the chart.
- **Public Health Advisories:** see backend recommendations for the selected location's calculated project band. Select English or Hindi from the top-bar language menu.
- **Alerts Center:** view forecast-derived project alerts, provide explicit consent, verify an email address or Telegram chat ID, select a location and risk threshold, choose notification language, review alert history, unsubscribe, or delete subscriber data.
- **About & Methodology:** read calculation inputs, configured threshold assumptions, sources, and limits.

The light/dark toggle and English/Hindi selection are saved in the browser. The language selector also requests Hindi advisories from the backend; new subscription messages use the language selected on the subscription form.

## Data and source labels

Live mode is selected by default. `OPEN-METEO LIVE` means the UI has a forecast response marked live; it is still a model forecast, not a station observation. `SYNTHETIC DEMO` means the user explicitly switched to bundled example CSV data. `LIVE + DEMO FALLBACK` means a preset city's provider request failed and its fallback values are synthetic. Custom coordinates never use a different city's fallback: an unavailable live request produces a visible API error.

If internet/API access is lost after a dashboard has loaded, the app may display the last saved dashboard with a **CACHED OFFLINE**/offline banner and last-saved time. Those values are stale and must not be treated as current. Leaflet and Chart.js code is bundled locally; OpenStreetMap map tiles and Open-Meteo still require internet.

## Subscribing and cancelling

1. Open **Alerts Center**, enter an email address or Telegram numeric chat ID, and check the consent box.
2. Choose a preset city or the currently selected searched/geolocated place, a minimum risk band, and a notification language.
3. Save the subscription. HeatShield sends a verification code to the selected contact; enter it within 30 minutes to activate alerts. Verification requires configured SMTP or Telegram delivery. The returned unsubscribe token is shown in the page and included in the verification message.
4. Use **Unsubscribe** beside the token or the confirmation link sent with a real alert. Each alert link has a separate random capability; all active links for that subscription stop working after cancellation.

A forecast risk band must be at or above the selected threshold. The same city/band alert is deduplicated for twelve hours. Synthetic fallback forecasts do not trigger scheduled alerts. SMTP and Telegram only send when correctly configured in `.env`; keep secrets out of Git and screenshots.

Use **Delete my data** beside the unsubscribe control to delete the subscriber record and its notification-log rows. Unsubscribe only disables future alerts and retains the record until deletion. Existing subscriptions from before contact verification were deactivated by the migration; users need to subscribe and verify again.

## Reading estimates

- The NWS Heat Index calculation uses air temperature and relative humidity and assumes shade and light wind. It does not use solar radiation or wind.
- Estimated WBGT uses Stull's psychrometric wet-bulb approximation, a simplified black-globe energy balance with forecast solar radiation and wind, and the standard outdoor 70/20/10 combination. This is an estimate, not the full Liljegren model or a WBGT instrument reading. Natural wet-bulb, clouds, long-wave radiation, ground reflection, urban shade, and actual site conditions are not fully represented.
- The heatwave indicator uses the editable region threshold table in `backend/config.py` or `HEATWAVE_THRESHOLDS_JSON`. It can show a configured daily maximum input criterion or departure criterion when normal data is supplied. The dashboard currently lacks local normal departures and regional station-duration data; therefore it cannot declare an IMD heatwave.
- Risk bands are provisional project thresholds, and advisories are general educational precautions.

This project is not a medical assessment, official warning, mortality prediction, or hospitalization forecast. A credible health-outcome model would require appropriate local health data and validation. Follow official local warnings and emergency guidance.

## Troubleshooting

- **API unavailable:** make sure the FastAPI terminal is running at port 8000. Check **http://127.0.0.1:8000/api/health**. A weather/geocoding request also needs internet access.
- **Database migration error:** stop the server, check `DATABASE_URL` in `.env`, then run `alembic upgrade head`. Do not delete a database containing subscriptions or history.
- **Custom place not found:** type at least two characters and select a geocoding result. Search results are India-filtered; try a nearby larger city if needed.
- **Geolocation denied:** browser geolocation needs permission and a secure localhost/HTTPS origin. Use the search box instead.
- **No email/Telegram delivered:** by default notification is console dry-run. Check all SMTP variables or Telegram bot token and `PUBLIC_BASE_URL`; then inspect `notification_log` and app logs.
- **Service worker update:** reload online. To remove an old cached shell during development, clear the site data/service worker in browser developer tools.
- **Map is blank:** map tiles come from OpenStreetMap and need internet even though Leaflet itself is bundled.

## Run tests

```powershell
python -m pytest -q
ruff check backend tests
```

See the project [README](README.md) for environment variables, API contracts, Docker, deployment, and detailed method references.
