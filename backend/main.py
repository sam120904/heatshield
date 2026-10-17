from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .weather import CITIES, get_city_weather, get_all_risks, clear_cache
from .advisories import get_advisories
from .schemas import Location, WeatherResponse
from .schemas import ScenarioInput, ScenarioOutput
from .heat_index import heat_index_c
from .risk_engine import risk_band, illustrative_proxy

app = FastAPI(title="HeatShield API", version="1.0.0",
              description="Localized environmental heat-risk demonstration API")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:8000", "http://localhost:8000",
                   "http://127.0.0.1:5500", "http://localhost:5500"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


def _city_or_404(city: str) -> None:
    if city not in CITIES:
        raise HTTPException(status_code=404, detail=f"Unknown city. Choose one of: {', '.join(CITIES)}")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(FRONTEND / "index.html")


@app.get("/style.css", include_in_schema=False)
def frontend_stylesheet():
    return FileResponse(FRONTEND / "style.css", media_type="text/css")


@app.get("/script.js", include_in_schema=False)
def frontend_script():
    return FileResponse(FRONTEND / "script.js", media_type="application/javascript")


@app.get("/api/health")
def health():
    return {"status": "ok", "version": app.version}


@app.get("/api/locations", response_model=list[Location])
def locations():
    return [{"city": city, "latitude": coordinates[0], "longitude": coordinates[1]}
            for city, coordinates in CITIES.items()]


@app.get("/api/weather", response_model=WeatherResponse)
def weather(city: str = Query("Delhi"), source: str = Query("live", pattern="^(live|demo)$")):
    _city_or_404(city)
    return get_city_weather(city, source)


@app.get("/api/forecast", response_model=WeatherResponse)
def forecast(city: str = Query("Delhi"), source: str = Query("live", pattern="^(live|demo)$")):
    _city_or_404(city)
    return get_city_weather(city, source)


@app.get("/api/risks")
def risks(source: str = Query("live", pattern="^(live|demo)$")):
    return get_all_risks(source)


@app.get("/api/advisories")
def advisories(city: str = Query("Delhi"), source: str = Query("live", pattern="^(live|demo)$")):
    _city_or_404(city)
    data = get_city_weather(city, source)
    current = data["records"][0]
    return {"city": city, "risk": current["risk"], "recommendations": get_advisories(current["risk"]),
            "informational_only": True, "source_status": data["source_status"]}


@app.get("/api/dashboard")
def dashboard(city: str = Query("Delhi"), source: str = Query("live", pattern="^(live|demo)$")):
    _city_or_404(city)
    data = get_city_weather(city, source)
    current = data["records"][0]
    city_risks = get_all_risks(source)
    return {**data, "risks": city_risks, "advisories": get_advisories(current["risk"]),
            "risk_distribution_source": source,
            "fallback_cities": [x["location"]["city"] for x in city_risks
                                if x["source_status"] != "live forecast"]}


@app.post("/api/scenario", response_model=ScenarioOutput)
def scenario(inputs: ScenarioInput):
    hi = heat_index_c(inputs.temperature_c, inputs.humidity_pct)
    proxy = illustrative_proxy(hi, inputs.wind_kmh, inputs.solar_wm2)
    return {"heat_index_c": hi, "risk": risk_band(hi),
            "illustrative_proxy_c": proxy, "illustrative_proxy_risk": risk_band(proxy),
            "assumptions": "NWS Heat Index uses temperature and humidity and assumes shade and light wind. Proxy adds up to 3°C from solar radiation and subtracts up to 1°C for wind above 5 km/h; it is illustrative, unvalidated, and not WBGT."}


@app.post("/api/refresh")
def refresh():
    clear_cache()
    return {"status": "refreshed", "message": "Weather cache cleared; next live request will refresh."}
