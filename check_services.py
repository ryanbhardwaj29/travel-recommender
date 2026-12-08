import sys

import requests

import config

KEYS = [k for k in (config.OPENWEATHER_API_KEY, config.GOOGLE_MAPS_API_KEY) if k]
TIMEOUT = 12
results = []


def scrub(text):
    text = str(text)
    for key in KEYS:
        text = text.replace(key, "***")
    return text


def report(name, ok, detail, hint=""):
    results.append(ok)
    print(f"[{'OK  ' if ok else 'FAIL'}] {name}")
    print(f"       {scrub(detail)}")
    if hint and not ok:
        print(f"       Fix: {hint}")


def attempt(name, func, hints):
    try:
        response = func()
    except requests.RequestException as error:
        report(name, False, f"Could not connect ({type(error).__name__}). Check the internet connection, VPN, proxy or firewall.")
        return
    ok, detail = interpret(name, response)
    hint = hints.get(response.status_code, "") if not ok else ""
    report(name, ok, detail, hint)


def interpret(name, response):
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code != 200:
        message = ""
        if isinstance(body, dict):
            err = body.get("error")
            message = err.get("message", "") if isinstance(err, dict) else (body.get("message") or "")
        return False, f"HTTP {response.status_code}. {message[:200]}"
    if name.startswith("Nominatim"):
        return (True, "found Jaipur") if body else (False, "reached the service but got no result")
    if name.startswith("OpenWeatherMap"):
        return True, f"current weather: {body['weather'][0]['main']}, {body['main']['temp']} C"
    if name.startswith("Open-Meteo forecast"):
        return True, f"{len(body['daily']['time'])} days of forecast received"
    if name.startswith("Open-Meteo air"):
        return True, f"US AQI right now: {body['current']['us_aqi']}"
    if name.startswith("Open-Meteo"):
        return True, f"current temperature: {body['current_weather']['temperature']} C"
    if name.startswith("Google Routes"):
        routes = body.get("routes")
        return (True, f"route found, {routes[0]['distanceMeters'] / 1000:.0f} km") if routes else (False, "reached the service but it returned no route")
    if name.startswith("Google Directions"):
        if body.get("status") == "OK":
            return True, f"route found, {body['routes'][0]['legs'][0]['distance']['text']}"
        return False, f"status {body.get('status')}. {str(body.get('error_message', ''))[:200]}"
    return True, "ok"


print("Checking each service the app uses (this takes a few seconds)...\n")

attempt("Nominatim (finds a place's coordinates)",
        lambda: requests.get("https://nominatim.openstreetmap.org/search",
                             params={"q": "Jaipur, India", "format": "json", "limit": 1},
                             headers={"User-Agent": config.USER_AGENT}, timeout=TIMEOUT),
        {403: "The free service is blocking this connection or user agent. Try another network, or wait and retry.",
         429: "Too many requests were sent. Wait a few minutes and retry."})

if config.OPENWEATHER_API_KEY:
    attempt("OpenWeatherMap (weather, main source)",
            lambda: requests.get("https://api.openweathermap.org/data/2.5/weather",
                                 params={"lat": 26.91, "lon": 75.79, "appid": config.OPENWEATHER_API_KEY, "units": "metric"},
                                 timeout=TIMEOUT),
            {401: "The key is wrong or not activated yet. New keys can take up to a couple of hours to start working."})
else:
    print("[SKIP] OpenWeatherMap: OPENWEATHER_API_KEY is not set in the .env file\n")

attempt("Open-Meteo (weather, backup source)",
        lambda: requests.get("https://api.open-meteo.com/v1/forecast",
                             params={"latitude": 26.91, "longitude": 75.79, "current_weather": "true"}, timeout=TIMEOUT),
        {})

attempt("Open-Meteo forecast (weather for travel dates)",
        lambda: requests.get("https://api.open-meteo.com/v1/forecast",
                             params={"latitude": 26.91, "longitude": 75.79, "forecast_days": 3, "timezone": "Asia/Kolkata",
                                     "daily": "weather_code,wind_speed_10m_max,temperature_2m_max,temperature_2m_min"},
                             timeout=TIMEOUT),
        {})

attempt("Open-Meteo air quality (US AQI)",
        lambda: requests.get("https://air-quality-api.open-meteo.com/v1/air-quality",
                             params={"latitude": 26.91, "longitude": 75.79, "current": "us_aqi"}, timeout=TIMEOUT),
        {})

if config.GOOGLE_MAPS_API_KEY:
    attempt("Google Routes API (traffic and distance, tried first)",
            lambda: requests.post("https://routes.googleapis.com/directions/v2:computeRoutes",
                                  json={"origin": {"address": "Delhi, India"},
                                        "destination": {"location": {"latLng": {"latitude": 26.91, "longitude": 75.79}}},
                                        "travelMode": "DRIVE", "routingPreference": "TRAFFIC_AWARE"},
                                  headers={"X-Goog-Api-Key": config.GOOGLE_MAPS_API_KEY,
                                           "X-Goog-FieldMask": "routes.duration,routes.staticDuration,routes.distanceMeters"},
                                  timeout=TIMEOUT),
            {400: "The request was rejected; the key may be restricted to other APIs.",
             403: "Enable 'Routes API' for this key's project in the Google Cloud console, turn on billing, and check the key's API restrictions."})
    attempt("Google Directions API (traffic and distance, tried second)",
            lambda: requests.get("https://maps.googleapis.com/maps/api/directions/json",
                                 params={"origin": "Delhi, India", "destination": "26.91,75.79",
                                         "departure_time": "now", "key": config.GOOGLE_MAPS_API_KEY}, timeout=TIMEOUT),
            {})
    print("       (Traffic works if at least one of the two Google checks passes.)\n")
else:
    print("[SKIP] Google: GOOGLE_MAPS_API_KEY is not set in the .env file\n")

print(f"\n{sum(results)} of {len(results)} checks passed.")
sys.exit(0 if all(results) else 1)
