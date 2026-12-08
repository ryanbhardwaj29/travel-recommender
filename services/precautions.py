import config
from services import data_loader


def reading(factor, environment, crime_risk, traffic):
    weather, air = environment["weather"], environment["air"]
    if factor == "air":
        return air.get("aqi_max", air.get("aqi"))
    if factor == "heat":
        return weather.get("temp_max", weather.get("temp"))
    if factor == "cold":
        return weather.get("temp_min", weather.get("temp"))
    if factor == "wind":
        return weather.get("wind")
    if factor == "traffic":
        return traffic["risk"] if traffic["ok"] else None
    if factor == "crime":
        return crime_risk
    return None


def applies(row, environment, crime_risk, traffic):
    if row["factor"] == "weather":
        label = (environment["weather"].get("label") or "").lower()
        return any(word in label for word in row["keywords"].split(";"))
    value = reading(row["factor"], environment, crime_risk, traffic)
    if value is None:
        return False
    if row["factor"] == "cold":
        return value <= row["limit"]
    return value >= row["limit"]


def for_conditions(environment, crime_risk, traffic):
    matched = {}
    for _, row in data_loader.get_precautions().iterrows():
        if not applies(row, environment, crime_risk, traffic):
            continue
        key = row["id"] if row["factor"] == "weather" else row["factor"]
        if key not in matched or row["severity"] > matched[key]["severity"]:
            matched[key] = row
    rows = sorted(matched.values(), key=lambda row: -row["severity"])
    return [row["advice"] for row in rows[:config.MAX_PRECAUTIONS]]
