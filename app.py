from datetime import date, timedelta

from flask import Flask, jsonify, render_template, request

import config
from services import data_loader, live_data, recommender

app = Flask(__name__)


def warn_about_keys():
    if not config.OPENWEATHER_API_KEY:
        app.logger.warning("OPENWEATHER_API_KEY is not set; weather will come from Open-Meteo only")
    if not config.GOOGLE_MAPS_API_KEY:
        app.logger.warning("GOOGLE_MAPS_API_KEY is not set; traffic and road distance will be unavailable")


warn_about_keys()


def parse_trip(payload):
    start_text = str(payload.get("start_date") or "").strip()
    end_text = str(payload.get("end_date") or "").strip()
    if not start_text and not end_text:
        return None, None, None
    if end_text and not start_text:
        return None, None, "Enter a start date as well, or clear the end date."
    try:
        start = date.fromisoformat(start_text)
        end = date.fromisoformat(end_text) if end_text else start
    except ValueError:
        return None, None, "Enter the travel dates as valid calendar dates."

    today = live_data.today_in_india()
    if start < today:
        return None, None, "The start date can't be in the past."
    if end < start:
        return None, None, "The end date must be on or after the start date."
    days = (end - start).days + 1
    if days > config.MAX_TRIP_DAYS:
        return None, None, f"Trips longer than {config.MAX_TRIP_DAYS} days can't be checked. Shorten the date range."

    notice = None
    if start > today + timedelta(days=config.WEATHER_FORECAST_DAYS - 1):
        notice = "Weather forecasts reach only about two weeks ahead, so current conditions are shown for these dates."
    return {"start": start, "end": end, "days": days}, notice, None


@app.route("/")
def home():
    interests = data_loader.get_interest_options()
    return render_template(
        "index.html",
        interests=interests,
        today=live_data.today_in_india().isoformat(),
        weights={
            "crime": int(config.CRIME_WEIGHT * 100),
            "weather": int(config.WEATHER_WEIGHT * 100),
            "traffic": int(config.TRAFFIC_WEIGHT * 100),
        },
    )


@app.route("/api/destinations")
def destinations():
    names = set(data_loader.get_places()["label"]) | set(data_loader.get_cities()["name"])
    labels = sorted(names, key=str.lower)
    return jsonify(labels)


@app.route("/api/recommend", methods=["POST"])
def recommend():
    payload = request.get_json(silent=True) or {}
    origin = str(payload.get("origin", "")).strip()
    destination = str(payload.get("destination", "")).strip()
    interests = payload.get("interests", [])

    allowed = data_loader.get_interest_options()
    if not isinstance(interests, list):
        interests = []
    interests = [i for i in interests if i in allowed]

    if not origin:
        return jsonify({"error": "Enter a starting location so we can check the route."}), 400
    if not destination and not interests:
        return jsonify({"error": "Pick at least one interest, or type a destination."}), 400
    if len(destination) > 100 or len(origin) > 100:
        return jsonify({"error": "Place names must be under 100 characters."}), 400

    try:
        offset = max(0, int(payload.get("offset", 0)))
    except (TypeError, ValueError):
        offset = 0

    trip, notice, trip_error = parse_trip(payload)
    if trip_error:
        return jsonify({"error": trip_error}), 400

    try:
        results, total = recommender.run(origin, interests, destination, trip, offset)
    except recommender.PlaceNotFound:
        return jsonify({"error": f"We couldn't find \"{destination}\" in India. Check the spelling or try a nearby city."}), 404
    except Exception:
        app.logger.exception("recommendation failed")
        return jsonify({"error": "Something went wrong while checking that trip. Try again in a moment."}), 500

    return jsonify({
        "results": results,
        "mode": "single" if destination else "ranked",
        "offset": offset,
        "total": total,
        "has_more": not destination and offset + len(results) < total,
        "trip": None if not trip else {"start": trip["start"].isoformat(), "end": trip["end"].isoformat(), "days": trip["days"]},
        "notice": notice,
    })


if __name__ == "__main__":
    app.run(debug=True)
