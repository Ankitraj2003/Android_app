import time
from datetime import date, timedelta
import requests

URL = "https://api.open-meteo.com/v1/forecast"
CACHE, TTL = {}, 600


def get_daily_forecast(latitude: float, longitude: float, start_date: date, days: int = 7):
    if days != 7:
        raise ValueError("This project currently supports exactly 7 forecast days.")
    end_date = start_date + timedelta(days=days - 1)
    key = (round(latitude, 4), round(longitude, 4), start_date.isoformat())
    cached = CACHE.get(key)
    if cached and time.time() - cached["time"] < TTL:
        return cached["data"]

    try:
        r = requests.get(URL, params={
            "latitude": latitude, "longitude": longitude,
            "daily": (
                "temperature_2m_max,temperature_2m_min,"
                "relative_humidity_2m_mean,"
                "wind_speed_10m_max,precipitation_sum"
            ),
            "temperature_unit": "celsius",
            "wind_speed_unit": "kmh",
            "timezone": "auto",
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        }, timeout=20)
        r.raise_for_status()
    except requests.RequestException as exc:
        raise ValueError(f"Weather forecast service is unavailable: {exc}")

    data = r.json()
    api_elevation = float(data.get("elevation", 0.0) or 0.0)
    api_timezone = data.get("timezone")
    if data.get("error"):
        raise ValueError(data.get("reason", "Weather API returned an error."))
    daily = data.get("daily")
    if not daily:
        raise ValueError("Weather API returned no daily forecast data.")

    fields = [
        "time", "temperature_2m_max", "temperature_2m_min",
        "relative_humidity_2m_mean",
        "wind_speed_10m_max", "precipitation_sum"
    ]
    if not all(k in daily for k in fields):
        raise ValueError("Weather API returned incomplete weather variables.")

    arrays = [daily[k] for k in fields]
    if not all(len(x) == days for x in arrays):
        raise ValueError("Weather API returned an unexpected number of days.")

    rows = []
    for vals in zip(*arrays):
        d, high, low, rhmean, wind, rain = vals
        if any(v is None for v in vals[1:]):
            raise ValueError(f"Missing meteorological data for {d}.")
        dt = date.fromisoformat(d)
        # Open-Meteo Daily Weather Variables provide maximum wind speed at 10 m in km/h.
        # Convert to m/s at 10 m, then to the FAO-56 reference height of 2 m.
        wind_10m_m_s = float(wind) / 3.6
        wind_2m_m_s = wind_10m_m_s * 4.87 / __import__("math").log(67.8 * 10.0 - 5.42)

        rows.append({
            "date": dt,
            "day_of_year": dt.timetuple().tm_yday,
            "tmax": float(high),
            "tmin": float(low),
            "rh_mean": float(rhmean),
            "wind_speed_2m": wind_2m_m_s,
            "rainfall_mm": float(rain),
            "elevation_m": api_elevation,
            "timezone": api_timezone,
        })

    CACHE[key] = {"data": rows, "time": time.time()}
    return rows
