"""Validation and calls to Open-Meteo."""
import json
import re
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from urllib.parse import urlencode
from urllib.request import urlopen

GEOCODER = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
TEMPERATURES = "temperature_2m_min,temperature_2m_max"
INCOMPLETE = "The weather service returned an incomplete forecast."


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def coordinates(lat, lon):
    def parse(value, limit):
        if isinstance(value, str) and re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", value.strip()):
            value = float(value)
        if type(value) not in (int, float) or not -limit <= value <= limit:
            raise RequestError(400, "Enter a latitude from -90 to 90 and a longitude from -180 to 180.")
        return float(value)

    return {"latitude": parse(lat, 90), "longitude": parse(lon, 180)}


def date_range(start, end, today=None):
    message = "Choose a valid start date and an end date on or after it."
    if not all(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) for value in (start, end)):
        raise RequestError(400, message)
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError as error:
        raise RequestError(400, message) from error
    today = today or datetime.now(timezone.utc).date()
    span = (last - first).days
    if span < 0:
        raise RequestError(400, message)
    if (today - first).days > 90 or (last - today).days > 14 or span > 30:
        raise RequestError(400, "Choose up to 31 days within the last 90 days and next 14 days (UTC).")
    return [(first + timedelta(days=index)).isoformat() for index in range(span + 1)]


def fetch_json(url):
    with urlopen(url, timeout=8) as response:
        return json.loads(response.read())


def finite(value):
    return type(value) in (int, float) and isfinite(value)


def daily_rows(data):
    daily = data.get("daily")
    if not isinstance(daily, dict) or not isinstance(daily.get("time"), list):
        raise RequestError(502, INCOMPLETE)

    def at(key, index):
        values = daily.get(key)
        if isinstance(values, list) and index < len(values) and finite(values[index]):
            return values[index]
        return None

    return [
        {
            "date": day,
            "low": at("temperature_2m_min", index),
            "high": at("temperature_2m_max", index),
            "code": at("weather_code", index),
            "rain": at("precipitation_probability_max", index),
        }
        for index, day in enumerate(daily["time"])
    ]


def get_json(url, params, fetch):
    try:
        data = fetch(f"{url}?{urlencode(params)}")
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
    except (OSError, ValueError) as error:
        raise RequestError(502, "The weather service is temporarily unavailable. Try again shortly.") from error
    return data


def search_locations(query, fetch=fetch_json):
    data = get_json(GEOCODER, {"name": query, "count": 6, "language": "en"}, fetch)
    return [
        {
            "id": place["id"],
            "name": ", ".join(dict.fromkeys(part for key in ("name", "admin1", "country") if (part := place.get(key)))),
            "latitude": place["latitude"],
            "longitude": place["longitude"],
        }
        for place in data.get("results") or []
    ]


def get_forecast(point, fetch=fetch_json):
    data = get_json(FORECAST, {
        **point,
        "timezone": "auto",
        "forecast_days": 5,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code,is_day",
        "daily": TEMPERATURES + ",weather_code,precipitation_probability_max",
    }, fetch)
    days = daily_rows(data)
    current = data.get("current")
    if not isinstance(current, dict) or not finite(current.get("temperature_2m")) or len(days) != 5:
        raise RequestError(502, INCOMPLETE)
    return {"current": current, "days": days, "timezone": data.get("timezone")}


def get_daily_temperatures(point, dates, fetch=fetch_json):
    data = get_json(FORECAST, {
        **point, "timezone": "auto", "start_date": dates[0], "end_date": dates[-1], "daily": TEMPERATURES,
    }, fetch)
    rows = daily_rows(data)
    if [row["date"] for row in rows] != dates or any(row["low"] is None or row["high"] is None for row in rows):
        raise RequestError(502, "The weather service has missing temperatures for this range.")
    return [(row["date"], row["low"], row["high"]) for row in rows]
