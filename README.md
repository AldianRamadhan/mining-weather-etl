# Automated Mining Weather & Operational Status ETL Pipeline

Weather monitoring for three simulated open-pit mine sites in Indonesia, with automatic SAFE / CAUTION / STOP_OP classification, versioned history and a web dashboard.

> Portfolio project. Thresholds are illustrative assumptions and must not be used for real safety decisions.

## Problem
Rain, lightning, wind and poor visibility make haul roads and pit operations hazardous and cause lost production hours. This project turns public weather data into a simple, consistent operational status per site.

## Architecture
```
Open-Meteo API -> Python ETL (GitHub Actions, every 3h) -> data/*.csv -> index.html (GitHub Pages)
                                                                             \-> live API if data is missing or stale
```

## Status rules
| Status | Condition |
|---|---|
| STOP_OP | Thunderstorm (WMO 95, 96, 99) or rain >= 5 mm in the last hour |
| CAUTION | Rain >= 1 mm/h, rain >= 50 mm/24h, wind >= 30 km/h, gust >= 40 km/h, or visibility < 1,000 m |
| SAFE | None of the above |

## Features
- Retries, null checks and atomic CSV writes
- Idempotent loads (deduplicated by site and timestamp)
- Dashboard: KPIs, site cards with stale-data warning, charts, search, CSV upload/export

## Tech stack
Python, pandas, requests, GitHub Actions, HTML, Tailwind CSS, Chart.js, PapaParse, Open-Meteo API

## Run locally
```bash
pip install -r requirements.txt
python src/mining_weather_etl.py
python -m http.server 8000   # open http://localhost:8000
```

## Deploy
1. Push to GitHub.
2. Actions tab: run **Mining Weather ETL** once.
3. Settings > Pages: deploy from the `main` branch, root folder.

The CSV auto-load needs a public repository.

## Data notes
- Timestamps are stored in UTC; the dashboard shows WITA (UTC+8).
- Values are weather-model estimates, not on-site rain gauge readings.
- Rows created before the current version lack 24h rain, gust, visibility and weather code, and their `rain_mm` is a 15-minute, non-convective value.

Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).

Live Dashboard: https://aldianramadhan.github.io/mining-weather-etl/

