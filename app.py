from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st

from advisories import get_advisories
from heat_index import heat_index_c
from risk_engine import risk_band, illustrative_proxy
from weather import CITIES, fetch_live, load_sample

st.set_page_config(page_title="HeatShield | Heat Risk Monitor", page_icon="☀️", layout="wide")
st.markdown("""
<style>
 .stApp {background:#f4f7fb;color:#17233b}
 [data-testid="stSidebar"] {background:#10213b}
 [data-testid="stSidebar"] * {color:#f4f7fb}
 .risk-card {padding:18px;border-radius:12px;background:white;border:1px solid #dfe6ef}
 .small-note {color:#53627a;font-size:.9rem}
</style>
""", unsafe_allow_html=True)

st.sidebar.title("☀️ HeatShield")
st.sidebar.caption("Localized heat-risk demonstration")
st.sidebar.markdown("**Overview**\n\nHeat risk map\n\nForecast analysis\n\nPublic-health advisories\n\nAbout the project")
st.title("Extreme Heat Early Warning")
st.caption("Environmental heat information for preparedness. This is not a medical assessment or an official warning.")

with st.sidebar:
    st.divider()
    city = st.selectbox("Neighborhood / city", list(CITIES))
    mode = st.radio("Weather source", ["Synthetic demo", "Try live forecast"], index=0)
    st.caption("Synthetic demo values are illustrative and are not observations.")

sample = load_sample()
status = "SYNTHETIC DEMO"
try:
    if mode == "Try live forecast":
        frame = fetch_live(city)
        status = "LIVE FORECAST · Open-Meteo"
    else:
        frame = sample[sample.city == city].copy()
except Exception as exc:
    frame = sample[sample.city == city].copy()
    status = "SYNTHETIC FALLBACK · live request failed"
    st.warning(f"Live forecast unavailable ({type(exc).__name__}). Showing labeled synthetic demo values.")

frame = frame.sort_values("time").reset_index(drop=True)
frame["heat_index_c"] = frame.apply(lambda r: heat_index_c(float(r.temperature_c), float(r.humidity_pct)), axis=1)
frame["risk"] = frame.heat_index_c.map(risk_band)
frame["proxy_c"] = frame.apply(lambda r: illustrative_proxy(r.heat_index_c, r.wind_kmh, r.solar_wm2), axis=1)
frame["time_label"] = frame.time.dt.strftime("%a %d %b %H:%M")
st.markdown(f"**Data status:** `{status}`　·　**Retrieved:** {datetime.now().strftime('%d %b %Y, %H:%M')} local time")

labels = frame.time_label.tolist()
chosen = st.selectbox("Forecast time", labels, index=min(0, len(labels)-1))
row = frame.loc[frame.time_label == chosen].iloc[0]
band = row.risk
colors = {"Low":"#2e8b57", "Moderate":"#c49b00", "High":"#e87922", "Very High":"#d84343", "Extreme":"#7b1fa2"}

cols = st.columns(5)
for col, label, value in zip(cols, ["Air temperature", "Relative humidity", "Wind speed", "NWS Heat Index", "Project risk band"],
                             [f"{row.temperature_c:.1f} °C", f"{row.humidity_pct:.0f}%", f"{row.wind_kmh:.1f} km/h", f"{row.heat_index_c:.1f} °C", band]):
    col.metric(label, value)
st.markdown(f"<div class='risk-card'><b style='color:{colors[band]}'>● {band.upper()} ENVIRONMENTAL HEAT RISK</b><br><span class='small-note'>Project-defined thresholds applied to estimated Heat Index. Not an official warning level.</span></div>", unsafe_allow_html=True)

left, right = st.columns([1.25, 1])
with left:
    st.subheader("Localized view")
    latest = frame.sort_values("time").groupby("city", as_index=False).first()
    demo_latest = sample.sort_values("time").groupby("city", as_index=False).first()
    demo_latest["heat_index_c"] = demo_latest.apply(lambda r: heat_index_c(r.temperature_c, r.humidity_pct), axis=1)
    demo_latest["risk"] = demo_latest.heat_index_c.map(risk_band)
    map_frame = demo_latest
    map_frame["color"] = map_frame.risk.map(colors)
    figmap = px.scatter_map(map_frame, lat="latitude", lon="longitude", color="risk",
        color_discrete_map=colors, hover_name="city", hover_data={"temperature_c":":.1f", "humidity_pct":":.0f", "heat_index_c":":.1f"},
        zoom=3.3, center={"lat":24.5,"lon":78.5}, height=410)
    figmap.update_layout(map_style="open-street-map", margin={"r":0,"t":0,"l":0,"b":0}, legend_title="Risk band")
    st.plotly_chart(figmap, width="stretch")
    st.caption("Synthetic city-centre examples in all modes; locations are not ward-level observations or live map readings.")
with right:
    st.subheader("Forecast analysis")
    chart = px.line(frame, x="time", y="heat_index_c", markers=True,
                    labels={"time":"Forecast time", "heat_index_c":"NWS Heat Index (°C)"},
                    title="Estimated Heat Index")
    chart.add_hline(y=32, line_dash="dash", line_color="#e87922", annotation_text="Project High threshold")
    st.plotly_chart(chart, width="stretch")
    st.caption("Heat Index uses temperature and humidity; NWS method assumes shade and light wind. It does not include solar radiation or wind.")

st.subheader("Example risk distribution")
distribution = map_frame.groupby("risk", as_index=False).size().rename(columns={"size":"City count"})
dist_fig = px.bar(distribution, x="risk", y="City count", color="risk", color_discrete_map=colors,
                  category_orders={"risk":["Low", "Moderate", "High", "Very High", "Extreme"]},
                  labels={"risk":"Project risk band"})
st.plotly_chart(dist_fig, width="stretch")
st.caption("Counts are derived from the synthetic city examples displayed in the map.")

st.subheader("Scenario panel")
st.caption("Change inputs to explore the project rules. Solar/wind adjustment is an illustrative thermal-stress proxy, not WBGT.")
with st.expander("Adjust weather inputs"):
    a, b, c, d = st.columns(4)
    temp = a.slider("Temperature (°C)", 20.0, 44.4, min(float(row.temperature_c), 44.4), .5)
    humidity = b.slider("Relative humidity (%)", 0, 100, int(row.humidity_pct))
    wind = c.slider("Wind speed (km/h)", 0.0, 60.0, float(row.wind_kmh), .5)
    solar = d.slider("Solar radiation (W/m²)", 0, 1200, int(row.solar_wm2), 10)
    scenario_hi = heat_index_c(temp, humidity)
    scenario_proxy = illustrative_proxy(scenario_hi, wind, solar)
    s1, s2, s3 = st.columns(3)
    s1.metric("NWS Heat Index", f"{scenario_hi:.1f} °C")
    s2.metric("Heat Index band", risk_band(scenario_hi))
    s3.metric("Illustrative proxy", f"{scenario_proxy:.1f} °C · {risk_band(scenario_proxy)}")

st.subheader(f"Public-health information · {band}")
for advice in get_advisories(band):
    st.write(f"• {advice}")
st.info("These are informational recommendations, not an official warning or medical assessment. For emergencies, follow local authorities. A credible health-outcome model would require appropriate local health data, validation, and evaluation.")

st.subheader("Method and limitations")
st.markdown("""
- **NWS Heat Index:** calculated from air temperature and relative humidity. The standard method assumes shade and light wind; solar radiation and measured wind are not inputs.
- **Illustrative thermal-stress proxy:** demo-only adjustment: up to +3°C from solar radiation (0.01°C per W/m²) and up to −1°C from wind above 5 km/h (0.05°C per km/h). These are unvalidated project assumptions, not WBGT.
- **Risk bands:** provisional project thresholds (Low <27°C, Moderate 27–<32°C, High 32–<41°C, Very High 41–<54°C, Extreme ≥54°C); they are not official Indian government warning thresholds.
- Synthetic sample weather is not a forecast or observation. Live mode uses Open-Meteo model forecasts when reachable.
- This demo does not predict mortality, hospitalization, or individual health outcomes.
""")
