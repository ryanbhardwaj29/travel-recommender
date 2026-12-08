import math
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

import config
from services import crime, data_loader, live_data, precautions


class PlaceNotFound(Exception):
    pass


def interleave(table, lists, top_n, per_state):
    picked, counts, pos = [], {}, [0] * len(lists)
    progress = True
    while len(picked) < top_n and progress:
        progress = False
        for k, ordered in enumerate(lists):
            while pos[k] < len(ordered):
                idx = ordered[pos[k]]
                pos[k] += 1
                state = table.at[idx, "state"]
                if idx in picked or counts.get(state, 0) >= per_state:
                    continue
                picked.append(idx)
                counts[state] = counts.get(state, 0) + 1
                progress = True
                break
            if len(picked) == top_n:
                break

    for ordered in lists:
        for idx in ordered:
            if len(picked) == top_n:
                return picked
            if idx not in picked:
                picked.append(idx)
    return picked


def rank_cities(interests):
    cities = data_loader.get_cities()
    vectorizer = TfidfVectorizer(ngram_range=(1, 2))
    matrix = vectorizer.fit_transform(cities["search_text"])

    lists = []
    for interest in interests:
        similarity = cosine_similarity(vectorizer.transform([interest.lower()]), matrix).flatten()
        scored = cities.assign(
            similarity=similarity,
            main=cities["categories"].apply(lambda cats: cats[0] == interest),
            spot_count=cities["spots"].apply(len),
        )
        fits = scored[scored["categories"].apply(lambda cats: interest in cats)]
        order = ["main", "spot_count", "similarity", "popularity"]
        lists.append(list(fits.sort_values(order, ascending=False).index))
    return cities, lists


def find_cities(interests, offset=0, page_size=config.TOP_N):
    if not interests:
        interests = data_loader.get_interest_options()
    cities, lists = rank_cities(interests)
    total = len(set().union(*lists)) if lists else 0
    picked = interleave(cities, lists, offset + page_size, config.MAX_PER_STATE)
    return cities.loc[picked[offset:]], total


def safety_verdict(score):
    if score >= 75:
        return "Safe"
    if score >= 55:
        return "Moderate"
    return "Caution"


def build_distance(traffic, origin, destination_location):
    if traffic.get("distance_km") is not None:
        return {"km": round(traffic["distance_km"]), "text": traffic["distance_text"], "method": "road"}

    origin_location = live_data.geocode(origin)
    if origin_location and destination_location:
        km = live_data.straight_line_km(origin_location["lat"], origin_location["lon"],
                                        destination_location["lat"], destination_location["lon"])
        return {"km": round(km), "text": f"{round(km):,} km", "method": "straight_line"}
    return None


def number_or_none(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return float(value)


def text_or_none(value):
    return value if isinstance(value, str) and value else None


def build_details(row):
    fee = number_or_none(row["fee"])
    return {
        "rating": number_or_none(row["rating"]),
        "reviews_lakh": number_or_none(row["reviews_lakh"]),
        "fee": None if fee is None else int(fee),
        "min_cost": None if number_or_none(row["min_cost"]) is None else int(row["min_cost"]),
        "budget_tier": text_or_none(row["budget_tier"]),
        "hours": number_or_none(row["hours"]),
        "best_time": text_or_none(row["best_time"]),
        "weekly_off": text_or_none(row["weekly_off"]),
    }


def location_text(city, state):
    if city and state and city.lower() != state.lower():
        return f"{city}, {state}"
    return state or "State not identified"


def build_result(name, location, category, environment, crime_risk, crime_source, traffic, distance, details=None):
    weather, air = environment["weather"], environment["air"]
    total_risk = (
        config.WEATHER_WEIGHT * environment["risk"]
        + config.CRIME_WEIGHT * crime_risk
        + config.TRAFFIC_WEIGHT * traffic["risk"]
    )
    score = round((1 - total_risk) * 100, 1)
    return {
        "destination": name,
        "location": location,
        "category": category,
        "score": score,
        "verdict": safety_verdict(score),
        "distance": distance,
        "details": details,
        "precautions": precautions.for_conditions(environment, crime_risk, traffic),
        "weather": {
            "text": weather["text"],
            "level": crime.label_risk(environment["risk"]),
            "risk": round(environment["risk"], 3),
            "live": weather["ok"],
            "kind": weather.get("kind", "current"),
            "air": {"text": air["text"], "live": air["ok"]},
        },
        "crime": {
            "source": crime_source,
            "level": crime.label_risk(crime_risk),
            "risk": round(crime_risk, 3),
        },
        "traffic": {
            "text": traffic["text"],
            "level": crime.label_risk(traffic["risk"]),
            "risk": round(traffic["risk"], 3),
            "live": traffic["ok"],
        },
    }


def check_place(row, origin, trip=None):
    city, state = text_or_none(row["city"]), row["state"]
    location = live_data.locate(row["name"], city, state)
    if location:
        environment = live_data.get_environment(location["lat"], location["lon"], trip)
        route_target = f"{location['lat']},{location['lon']}"
    else:
        environment = live_data.environment_by_name(city or row["name"], trip)
        route_target = ", ".join(p for p in (row["name"], city, state, "India") if p)

    traffic = live_data.get_traffic(origin, route_target)
    distance = build_distance(traffic, origin, location)
    crime_risk, crime_source = crime.score_for_place(row)
    return build_result(row["name"], location_text(city, state), row["category"], environment,
                        crime_risk, crime_source, traffic, distance, build_details(row))


def city_details(row, interests):
    places = data_loader.get_places()
    spots = places.loc[row["spots"]]
    if interests:
        preferred = spots["category"].isin(interests)
        spots = pd.concat([spots[preferred], spots[~preferred]])
    cost = number_or_none(row["min_cost"])
    return {
        "min_cost": None if cost is None else int(cost),
        "spots": list(spots["label"].head(config.SPOTS_SHOWN)),
        "spot_count": len(row["spots"]),
    }


def check_city(row, origin, interests=None, trip=None):
    location = live_data.locate(row["name"], None, row["state"])
    if location:
        environment = live_data.get_environment(location["lat"], location["lon"], trip)
        route_target = f"{location['lat']},{location['lon']}"
    else:
        environment = live_data.environment_by_name(row["name"], trip)
        route_target = f"{row['name']}, {row['state']}, India"

    traffic = live_data.get_traffic(origin, route_target)
    distance = build_distance(traffic, origin, location)
    crime_risk, crime_source = crime.score_for_place(row)
    matching = [c for c in row["categories"] if c in (interests or [])]
    category = " and ".join(matching[:2]) if matching else ", ".join(row["categories"][:2])
    result = build_result(row["name"], row["state"], category, environment, crime_risk, crime_source,
                          traffic, distance, city_details(row, interests))
    result["kind"] = "city"
    result["art"] = matching[0] if matching else row["categories"][0]
    return result


def check_custom_place(destination, origin, trip=None):
    location = live_data.geocode(destination)
    if not location:
        raise PlaceNotFound(destination)

    environment = live_data.get_environment(location["lat"], location["lon"], trip)
    traffic = live_data.get_traffic(origin, f"{location['lat']},{location['lon']}")
    distance = build_distance(traffic, origin, location)
    crime_risk, crime_source = crime.score_for_custom(destination, location["state"])
    return build_result(destination.strip().title(), location_text(None, location["state"]), "Your destination",
                        environment, crime_risk, crime_source, traffic, distance)


def match_destination(places, destination):
    key = destination.strip().lower()
    exact = places[places["label"].str.lower() == key]
    if not exact.empty:
        return exact.head(1)
    by_name = places[places["name_key"] == key]
    if by_name.empty:
        merged_names = {other.lower(): kept.lower() for kept, other in config.SAME_PLACE.items()}
        if key in merged_names:
            by_name = places[places["name_key"] == merged_names[key]]
        else:
            typed = data_loader.match_key(destination)
            with_city = places["match_key"] + " " + places["city"].fillna("").map(data_loader.match_key)
            by_name = places[(places["match_key"] == typed) | (places["short_key"] == typed) | (with_city == typed)]
    return by_name.sort_values("popularity", ascending=False).head(4)


def run(origin, interests, destination, trip=None, offset=0):
    if destination:
        cities = data_loader.get_cities()
        city = cities[cities["name_key"] == destination.strip().lower()]
        if not city.empty:
            return [check_city(city.iloc[0], origin, None, trip)], 1

        match = match_destination(data_loader.get_places(), destination)
        if not match.empty:
            return [check_place(row, origin, trip) for _, row in match.iterrows()], len(match)
        return [check_custom_place(destination, origin, trip)], 1

    picked, total = find_cities(interests, offset)
    rows = [row for _, row in picked.iterrows()]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda row: check_city(row, origin, interests, trip), rows))
    return sorted(results, key=lambda r: r["score"], reverse=True), total
