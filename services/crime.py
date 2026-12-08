import re

import config
from services import data_loader


def label_risk(risk):
    if risk < 0.33:
        return "Low"
    if risk < 0.66:
        return "Medium"
    return "High"


def city_names():
    return sorted(data_loader.get_city_crime().values(), key=lambda info: -len(info["city"]))


def same_state(info, state):
    if not isinstance(state, str) or not state.strip():
        return True
    return data_loader.state_crime_risk(info["state"])[1] == data_loader.state_crime_risk(state)[1]


def find_city(text, state=None):
    for info in city_names():
        if same_state(info, state) and re.search(r"\b" + re.escape(info["city"].lower()) + r"\b", text.lower()):
            return info
    return None


def resolve_city(city, state=None):
    if not isinstance(city, str) or not city.strip():
        return None
    name = config.CITY_ALIASES.get(city.strip(), city.strip()).lower()
    matches = [info for (key, _), info in data_loader.get_city_crime().items() if key == name]
    in_state = [info for info in matches if same_state(info, state)]
    if in_state:
        return in_state[0]
    return matches[0] if len(matches) == 1 and not isinstance(state, str) else None


def city_score(info):
    if info["note"] == "state average":
        return info["risk"], f"City data ({info['city']})"
    return info["risk"], f"City data ({info['city']}, {info['note']})"


def lookup_state(state):
    return data_loader.state_crime_risk(state)[0]


def score_for_place(row):
    city = resolve_city(row["city"], row["state"])
    for alias in row.get("aliases", None) or []:
        if city is None:
            city = resolve_city(alias, row["state"])
    if city is None:
        city = find_city(row["name"], row["state"])
    if city:
        return city_score(city)

    risk = lookup_state(row["state"])
    if risk is not None:
        return risk, f"State data ({row['state']})"
    return 0.5, "No crime data found"


def score_for_custom(destination, state):
    city = find_city(destination, state)
    if city:
        return city_score(city)

    if state:
        risk = lookup_state(state)
        if risk is not None:
            return risk, f"State data ({state})"
    return 0.5, "No crime data found"
