"""Mining weather ETL: Open-Meteo -> operational status -> deduplicated CSV."""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

SITES = [
    {"site_name": "Site_Kaltim_Pit_A", "lat": -0.5022, "lon": 117.1536},
    {"site_name": "Site_Sulawesi_Pit_B", "lat": -2.5333, "lon": 121.3500},
    {"site_name": "Site_Kalsel_Pit_C", "lat": -1.8919, "lon": 115.8917},
]
API_URL = "https://api.open-meteo.com/v1/forecast"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "mining_weather_history.csv"
KEY = ["site_name", "timestamp_utc"]
COLUMNS = [
    "timestamp_utc", "ingested_at", "site_name", "temperature_c", "humidity_pct",
    "rain_mm", "wind_speed_kmh", "operational_status",
    "rain_24h_mm", "wind_gust_kmh", "visibility_m", "weather_code",
]
THUNDERSTORM_CODES = {95, 96, 99}


def classify(rain_1h, rain_24h, wind, gust=None, visibility=None, code=None):
    """Demo thresholds, not an industry standard. Keep in sync with index.html."""
    if code in THUNDERSTORM_CODES:
        return "STOP_OP - Thunderstorm / Lightning Risk"
    if rain_1h >= 5.0:
        return "STOP_OP - Heavy Rain / Slippery"
    if rain_1h >= 1.0:
        return "CAUTION - Light Rain / Wet Road"
    if rain_24h >= 50.0:
        return "CAUTION - Saturated Ground"
    if wind >= 30.0 or (gust is not None and gust >= 40.0):
        return "CAUTION - High Wind Alert"
    if visibility is not None and visibility < 1000:
        return "CAUTION - Low Visibility"
    return "SAFE - Normal Operation"


def build_session():
    retry = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def transform(site, data, ingested_at):
    current = data["current"]
    hourly = data["hourly"]
    # Hourly precipitation = sum of the preceding hour. Drop future hours.
    past = [(t, p) for t, p in zip(hourly["time"], hourly["precipitation"]) if t <= current["time"]][-24:]
    # Missing rain or wind must never be read as "safe".
    if len(past) < 24 or any(p is None for _, p in past):
        raise ValueError("incomplete 24h precipitation")
    required = ("temperature_2m", "relative_humidity_2m", "wind_speed_10m")
    if any(current.get(k) is None for k in required):
        raise ValueError("null value in current weather")

    rain_1h = round(past[-1][1], 2)
    rain_24h = round(sum(p for _, p in past), 2)
    wind = current["wind_speed_10m"]
    gust, visibility, code = (current.get(k) for k in ("wind_gusts_10m", "visibility", "weather_code"))
    return {
        "timestamp_utc": current["time"],
        "ingested_at": ingested_at,
        "site_name": site["site_name"],
        "temperature_c": current["temperature_2m"],
        "humidity_pct": current["relative_humidity_2m"],
        "rain_mm": rain_1h,
        "wind_speed_kmh": wind,
        "operational_status": classify(rain_1h, rain_24h, wind, gust, visibility, code),
        "rain_24h_mm": rain_24h,
        "wind_gust_kmh": gust,
        "visibility_m": visibility,
        "weather_code": code,
    }


def extract(session, site):
    params = {
        "latitude": site["lat"],
        "longitude": site["lon"],
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_gusts_10m,visibility,weather_code",
        "hourly": "precipitation",
        "past_hours": 24,
        "forecast_hours": 1,
        "timezone": "GMT",
    }
    response = session.get(API_URL, params=params, timeout=15)
    response.raise_for_status()
    return response.json()


def load(records, path=OUTPUT):
    df = pd.DataFrame(records)
    if path.exists():
        df = pd.concat([pd.read_csv(path), df], ignore_index=True)
    df = (df.reindex(columns=COLUMNS)
            .drop_duplicates(subset=KEY, keep="last")
            .sort_values(["timestamp_utc", "site_name"]))
    df["weather_code"] = df["weather_code"].astype("Int64")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)  # atomic: never leaves a half-written CSV
    return len(df)


def main():
    ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    session = build_session()
    records = []
    for site in SITES:
        try:
            record = transform(site, extract(session, site), ingested_at)
            records.append(record)
            print(f"[OK] {site['site_name']} -> {record['operational_status']}")
        except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
            # "::warning::" shows up as an annotation in GitHub Actions
            print(f"::warning::{site['site_name']} failed: {exc}")
    if not records:
        print("::error::All sites failed")
        return 1
    print(f"Saved. Total rows: {load(records)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
