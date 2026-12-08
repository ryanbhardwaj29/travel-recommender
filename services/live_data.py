import json
import logging
import math
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from functools import wraps

import requests

import config

log = logging.getLogger("travel_recommender")

IST = timezone(timedelta(hours=5, minutes=30))

REQUEST_TIMEOUT = 8
NOMINATIM_GAP_SECONDS = 1.1

OPENWEATHER_RISK = {
    "thunderstorm": 0.85, "tornado": 0.95, "squall": 0.8,
    "snow": 0.6, "rain": 0.45, "drizzle": 0.35,
    "fog": 0.35, "mist": 0.3, "haze": 0.3, "smoke": 0.35, "dust": 0.4, "sand": 0.4, "ash": 0.6,
    "clouds": 0.1, "clear": 0.0,
}

WMO_CODES = {
    0: ("Clear sky", 0.0), 1: ("Mainly clear", 0.05), 2: ("Partly cloudy", 0.1),
    3: ("Overcast", 0.15), 45: ("Fog", 0.4), 48: ("Rime fog", 0.4),
    51: ("Light drizzle", 0.3), 53: ("Drizzle", 0.35), 55: ("Dense drizzle", 0.4),
    61: ("Light rain", 0.35), 63: ("Rain", 0.45), 65: ("Heavy rain", 0.6),
    66: ("Freezing rain", 0.55), 67: ("Heavy freezing rain", 0.7),
    71: ("Light snow", 0.5), 73: ("Snow", 0.6), 75: ("Heavy snow", 0.75), 77: ("Snow grains", 0.5),
    80: ("Light showers", 0.35), 81: ("Showers", 0.5), 82: ("Violent showers", 0.75),
    85: ("Light snow showers", 0.55), 86: ("Heavy snow showers", 0.7),
    95: ("Thunderstorm", 0.85), 96: ("Thunderstorm with hail", 0.9), 99: ("Severe thunderstorm with hail", 0.95),
}


def ttl_cache(seconds):
    def decorator(func):
        store = {}
        lock = threading.Lock()

        @wraps(func)
        def wrapper(*args):
            with lock:
                hit = store.get(args)
                if hit and time.time() - hit[0] < seconds:
                    return hit[1]
            value = func(*args)
            if isinstance(value, dict) and not value.get("ok", True):
                return value
            with lock:
                store[args] = (time.time(), value)
            return value

        return wrapper
    return decorator


geocode_lock = threading.Lock()
last_geocode_call = [0.0]


def load_geocode_cache():
    try:
        with open(config.GEOCODE_CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


geocode_cache = load_geocode_cache()


def save_geocode_cache():
    try:
        with open(config.GEOCODE_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(geocode_cache, f)
    except OSError:
        pass


NOT_FOUND = {}
not_found = set()


def fetch_geocode(query):
    try:
        response = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": f"{query}, India", "format": "json", "limit": 1, "addressdetails": 1},
            headers={"User-Agent": config.USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        results = response.json()
        if not results:
            return NOT_FOUND
        top = results[0]
        return {
            "lat": float(top["lat"]),
            "lon": float(top["lon"]),
            "state": top.get("address", {}).get("state"),
        }
    except requests.HTTPError as error:
        log.warning("Place lookup (Nominatim) failed with HTTP %s; the free service may be rate-limiting or blocking this connection",
                    getattr(error.response, "status_code", "unknown"))
        return None
    except (requests.RequestException, KeyError, ValueError, IndexError) as error:
        log.warning("Place lookup (Nominatim) failed: %s (no internet, or the service is unreachable)", type(error).__name__)
        return None


def geocode(query):
    key = query.strip().lower()
    with geocode_lock:
        if key in geocode_cache:
            return geocode_cache[key]
        if key in not_found:
            return None
        wait = NOMINATIM_GAP_SECONDS - (time.time() - last_geocode_call[0])
        if wait > 0:
            time.sleep(wait)
        info = fetch_geocode(query)
        last_geocode_call[0] = time.time()
        if info is None:
            return None
        if info == NOT_FOUND:
            not_found.add(key)
            return None
        geocode_cache[key] = info
        save_geocode_cache()
        return info


def locate(name, city=None, state=None):
    def text(value):
        return value if isinstance(value, str) and value.strip() else None

    name, city, state = text(name), text(city), text(state)
    attempts = [(name, city, state), (name, state)]
    if city:
        attempts.append((city, state))
    queries = []
    for parts in attempts:
        query = ", ".join(p for p in parts if p)
        if query and query not in queries:
            queries.append(query)
    for query in queries:
        info = geocode(query)
        if info:
            return info
    return None


def weather_from_openweather(lat=None, lon=None, query=None):
    where = {"q": f"{query},IN"} if query else {"lat": lat, "lon": lon}
    try:
        response = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={**where, "appid": config.OPENWEATHER_API_KEY, "units": "metric"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        condition = data["weather"][0]["main"]
        temp = data.get("main", {}).get("temp")
        wind = data.get("wind", {}).get("speed", 0)
        risk = OPENWEATHER_RISK.get(condition.lower(), 0.2)
        if wind > 11:
            risk = max(risk, 0.6)
        text = f"{condition}, {round(temp)}°C" if temp is not None else condition
        return {"text": text, "risk": min(risk, 1.0), "ok": True, "label": condition,
                "temp": temp, "wind": wind * 3.6}
    except requests.HTTPError as error:
        status = getattr(error.response, "status_code", "unknown")
        hint = " (the API key is invalid or not activated yet)" if status == 401 else ""
        log.warning("OpenWeatherMap failed with HTTP %s%s", status, hint)
        return None
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError) as error:
        log.warning("OpenWeatherMap request failed: %s", type(error).__name__)
        return None


def weather_from_open_meteo(lat, lon):
    try:
        response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current_weather": "true"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        current = response.json()["current_weather"]
        label, risk = WMO_CODES.get(current.get("weathercode"), ("Unknown conditions", 0.2))
        if current.get("windspeed", 0) > 40:
            risk = max(risk, 0.6)
        temp = current.get("temperature")
        text = f"{label}, {round(temp)}°C" if temp is not None else label
        return {"text": text, "risk": min(risk, 1.0), "ok": True, "label": label,
                "temp": temp, "wind": current.get("windspeed", 0)}
    except requests.HTTPError as error:
        log.warning("Open-Meteo failed with HTTP %s", getattr(error.response, "status_code", "unknown"))
        return None
    except (requests.RequestException, KeyError, ValueError, TypeError) as error:
        log.warning("Open-Meteo request failed: %s", type(error).__name__)
        return None


@ttl_cache(1800)
def get_weather(lat, lon):
    result = None
    if config.OPENWEATHER_API_KEY:
        result = weather_from_openweather(lat, lon)
    if result is None:
        result = weather_from_open_meteo(lat, lon)
    if result is None:
        log.warning("Weather unavailable: no weather service answered for this location")
        return {"text": "Weather unavailable", "risk": 0.3, "ok": False}
    return result


def unavailable_weather():
    return {"text": "Weather unavailable", "risk": 0.3, "ok": False}


@ttl_cache(1800)
def get_weather_by_name(query):
    result = weather_from_openweather(query=query) if config.OPENWEATHER_API_KEY else None
    return result or unavailable_weather()


def today_in_india():
    return datetime.now(IST).date()


def aqi_risk(aqi):
    return min(1.0, max(0.0, (aqi - config.AQI_CLEAN) / config.AQI_SPAN))


def aqi_label(aqi):
    for limit, label in ((50, "good"), (100, "moderate"), (150, "unhealthy for sensitive groups"),
                         (200, "unhealthy"), (300, "very unhealthy")):
        if aqi <= limit:
            return label
    return "hazardous"


def air_unavailable(text="Air quality unavailable"):
    return {"text": text, "risk": 0.0, "ok": False, "aqi": None}


def day_name(day):
    d = date.fromisoformat(day) if isinstance(day, str) else day
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def range_text(start, end):
    if start == end:
        return f"{start.day} {start.strftime('%b')}"
    if start.month == end.month:
        return f"{start.day} to {end.day} {end.strftime('%b')}"
    return f"{start.day} {start.strftime('%b')} to {end.day} {end.strftime('%b')}"


AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def log_failure(service, error):
    if isinstance(error, requests.HTTPError):
        log.warning("%s failed with HTTP %s", service, getattr(error.response, "status_code", "unknown"))
    else:
        log.warning("%s request failed: %s", service, type(error).__name__)


@ttl_cache(1800)
def get_air_now(lat, lon):
    try:
        response = requests.get(AIR_URL, params={"latitude": lat, "longitude": lon, "current": "us_aqi"},
                                timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        aqi = response.json()["current"]["us_aqi"]
        if aqi is None:
            raise ValueError("no value")
        return {"text": f"Air quality {round(aqi)} (US AQI), {aqi_label(aqi)}", "risk": aqi_risk(aqi), "ok": True, "aqi": aqi}
    except (requests.RequestException, KeyError, ValueError, TypeError) as error:
        log_failure("Air quality (Open-Meteo)", error)
        return air_unavailable()


@ttl_cache(1800)
def get_weather_forecast(lat, lon, start, end):
    try:
        response = requests.get(
            FORECAST_URL,
            params={"latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
                    "daily": "weather_code,wind_speed_10m_max,temperature_2m_max,temperature_2m_min",
                    "timezone": "Asia/Kolkata"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        daily = response.json()["daily"]
        days = []
        for i, day in enumerate(daily["time"]):
            code = daily["weather_code"][i]
            if code is None:
                continue
            label, risk = WMO_CODES.get(code, ("Unknown conditions", 0.2))
            wind = daily["wind_speed_10m_max"][i]
            if wind and wind > 40:
                risk = max(risk, 0.6)
            days.append({"date": day, "label": label, "risk": min(risk, 1.0), "wind": wind or 0,
                         "tmin": daily["temperature_2m_min"][i], "tmax": daily["temperature_2m_max"][i]})
        return {"days": days, "ok": bool(days)}
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError) as error:
        log_failure("Weather forecast (Open-Meteo)", error)
        return {"days": [], "ok": False}


@ttl_cache(1800)
def get_air_forecast(lat, lon, start, end):
    try:
        response = requests.get(
            AIR_URL,
            params={"latitude": lat, "longitude": lon, "hourly": "us_aqi", "start_date": start, "end_date": end,
                    "timezone": "Asia/Kolkata"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        hourly = response.json()["hourly"]
        grouped = {}
        for stamp, value in zip(hourly["time"], hourly["us_aqi"]):
            if value is not None:
                grouped.setdefault(stamp[:10], []).append(value)
        days = {d: sum(v) / len(v) for d, v in grouped.items()}
        return {"days": days, "ok": bool(days)}
    except (requests.RequestException, KeyError, ValueError, TypeError) as error:
        log_failure("Air quality forecast (Open-Meteo)", error)
        return {"days": {}, "ok": False}


def forecast_windows(start, end):
    today = today_in_india()

    def clamp(days):
        last = today + timedelta(days=days - 1)
        first, final = max(start, today), min(end, last)
        return (first, final) if first <= final else None

    return clamp(config.WEATHER_FORECAST_DAYS), clamp(config.AIR_FORECAST_DAYS)


def current_environment(lat, lon):
    weather = get_weather(lat, lon)
    air = get_air_now(lat, lon)
    risk = max(weather["risk"], air["risk"] if air["ok"] else 0.0)
    return {"risk": risk, "weather": {**weather, "kind": "current"}, "air": air}


def environment_by_name(query, trip=None):
    if trip and forecast_windows(trip["start"], trip["end"])[0] is not None:
        weather = {"text": "Weather forecast unavailable", "risk": 0.3, "ok": False, "kind": "forecast"}
    else:
        weather = {**get_weather_by_name(query), "kind": "current"}
    return {"risk": weather["risk"], "weather": weather, "air": air_unavailable()}


def forecast_summary(days, trip_days, start, end):
    worst = max(days, key=lambda d: d["risk"])
    if worst["risk"] <= 0.15:
        text = f"Forecast {range_text(start, end)}: no severe weather expected"
    else:
        text = f"Forecast {range_text(start, end)}: worst day {worst['label']} ({day_name(worst['date'])})"
    lows = [d["tmin"] for d in days if d["tmin"] is not None]
    highs = [d["tmax"] for d in days if d["tmax"] is not None]
    if lows and highs:
        text += f", {round(min(lows))} to {round(max(highs))}°C"
    if len(days) < trip_days:
        text += f"; forecast covers the first {len(days)} of {trip_days} days"
    return text


def air_summary(values, trip_days, failed):
    if values:
        average, worst = round(sum(values) / len(values)), round(max(values))
        if worst - average <= 1:
            text = f"Air quality about {worst} (US AQI), {aqi_label(worst)}"
        else:
            text = f"Air quality averages {average} (US AQI), worst day {worst}, {aqi_label(worst)}"
        if len(values) < trip_days:
            text += f"; forecast covers the first {len(values)} of {trip_days} days"
        return text
    if failed:
        return "Air quality forecast unavailable"
    return "Air quality forecast is not available for these dates"


def get_environment(lat, lon, trip=None):
    if not trip:
        return current_environment(lat, lon)
    start, end = trip["start"], trip["end"]
    weather_window, air_window = forecast_windows(start, end)
    if weather_window is None:
        return current_environment(lat, lon)

    trip_days = (end - start).days + 1
    forecast = get_weather_forecast(lat, lon, weather_window[0].isoformat(), weather_window[1].isoformat())
    days = forecast["days"] if forecast["ok"] else []

    air_days, air_failed = {}, False
    if air_window:
        air_result = get_air_forecast(lat, lon, air_window[0].isoformat(), air_window[1].isoformat())
        air_days, air_failed = (air_result["days"], not air_result["ok"])

    trip_dates = {(start + timedelta(days=i)).isoformat() for i in range(trip_days)}
    air_values = [v for d, v in air_days.items() if d in trip_dates]

    if days:
        daily = [max(d["risk"], aqi_risk(air_days[d["date"]]) if d["date"] in air_days else 0.0) for d in days]
        share = config.TRIP_WORST_DAY_SHARE
        risk = (1 - share) * (sum(daily) / len(daily)) + share * max(daily)
        worst = max(days, key=lambda d: d["risk"])
        lows = [d["tmin"] for d in days if d["tmin"] is not None]
        highs = [d["tmax"] for d in days if d["tmax"] is not None]
        weather = {"text": forecast_summary(days, trip_days, start, end), "risk": risk, "ok": True, "kind": "forecast",
                   "label": worst["label"], "temp_min": min(lows) if lows else None,
                   "temp_max": max(highs) if highs else None, "wind": max(d["wind"] for d in days)}
    else:
        air_risk_avg = sum(aqi_risk(v) for v in air_values) / len(air_values) if air_values else 0.0
        risk = max(0.3, air_risk_avg)
        weather = {"text": "Weather forecast unavailable", "risk": 0.3, "ok": False, "kind": "forecast"}

    air = {"text": air_summary(air_values, trip_days, air_failed), "risk": 0.0, "ok": bool(air_values),
           "aqi": sum(air_values) / len(air_values) if air_values else None,
           "aqi_max": max(air_values) if air_values else None}
    return {"risk": risk, "weather": weather, "air": air}


def straight_line_km(lat1, lon1, lat2, lon2):
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    d_lat = p2 - p1
    d_lon = math.radians(lon2 - lon1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lon / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def traffic_result(normal_seconds, live_seconds, distance_km):
    ratio = live_seconds / normal_seconds if normal_seconds else 1.0
    if ratio >= 1.5:
        risk = 0.8
    elif ratio >= 1.2:
        risk = 0.5
    elif ratio >= 1.05:
        risk = 0.3
    else:
        risk = 0.15
    return {
        "text": f"About {format_duration(live_seconds)} in current traffic",
        "risk": risk,
        "ok": True,
        "distance_km": distance_km,
        "distance_text": f"{round(distance_km):,} km",
    }


def format_duration(seconds):
    minutes = int(round(seconds / 60))
    hours, minutes = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hour" + ("s" if hours != 1 else ""))
    if minutes or not hours:
        parts.append(f"{minutes} min" + ("s" if minutes != 1 else ""))
    return " ".join(parts)


COORDINATES = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def waypoint(value):
    match = COORDINATES.match(value)
    if match:
        return {"location": {"latLng": {"latitude": float(match.group(1)), "longitude": float(match.group(2))}}}
    return {"address": value}


def traffic_from_routes(origin, destination):
    try:
        response = requests.post(
            "https://routes.googleapis.com/directions/v2:computeRoutes",
            json={
                "origin": waypoint(f"{origin}, India"),
                "destination": waypoint(destination),
                "travelMode": "DRIVE",
                "routingPreference": "TRAFFIC_AWARE",
            },
            headers={
                "X-Goog-Api-Key": config.GOOGLE_MAPS_API_KEY,
                "X-Goog-FieldMask": "routes.duration,routes.staticDuration,routes.distanceMeters",
            },
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code != 200:
            try:
                message = response.json().get("error", {}).get("message", "")
            except ValueError:
                message = ""
            log.warning("Google Routes API returned %s: %s", response.status_code, message[:200])
            return None
        routes = response.json().get("routes")
        if not routes:
            log.warning("Google Routes API found no route between the two places")
            return None
        route = routes[0]
        live = float(str(route["duration"]).rstrip("s"))
        normal = float(str(route.get("staticDuration", route["duration"])).rstrip("s"))
        return traffic_result(normal, live, route["distanceMeters"] / 1000)
    except (requests.RequestException, KeyError, ValueError, TypeError) as error:
        log.warning("Google Routes API request failed: %s", type(error).__name__)
        return None


def traffic_from_directions(origin, destination):
    try:
        response = requests.get(
            "https://maps.googleapis.com/maps/api/directions/json",
            params={
                "origin": f"{origin}, India",
                "destination": destination,
                "departure_time": "now",
                "key": config.GOOGLE_MAPS_API_KEY,
            },
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        if data.get("status") != "OK" or not data.get("routes"):
            log.warning("Google Directions API returned %s: %s", data.get("status"), str(data.get("error_message", ""))[:200])
            return None
        leg = data["routes"][0]["legs"][0]
        normal = leg["duration"]["value"]
        live = leg.get("duration_in_traffic", leg["duration"])["value"]
        return traffic_result(normal, live, leg["distance"]["value"] / 1000)
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError) as error:
        log.warning("Google Directions API request failed: %s", type(error).__name__)
        return None


@ttl_cache(900)
def get_traffic(origin, destination):
    fallback = {"text": "Live traffic unavailable", "risk": 0.3, "ok": False,
                "distance_km": None, "distance_text": None}
    if not config.GOOGLE_MAPS_API_KEY:
        return fallback
    return traffic_from_routes(origin, destination) or traffic_from_directions(origin, destination) or fallback
