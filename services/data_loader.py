import re
from functools import lru_cache

import numpy as np
import pandas as pd

import config

WEEKDAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}

PLACE_COLUMNS = ["name", "state", "city", "region", "category", "significance", "rating",
                 "reviews_lakh", "fee", "min_cost", "best_time", "hours", "weekly_off"]

TEXT_COLUMNS = ["name", "state", "city", "region", "category", "significance", "best_time", "weekly_off"]


def normalise(series):
    low, high = series.min(), series.max()
    if high == low:
        return series * 0.0
    return (series - low) / (high - low)


def clean_text(series):
    cleaned = series.astype("object").where(series.isna(), series.astype(str).str.strip())
    return cleaned.replace({"": np.nan, "nan": np.nan})


def empty_frame(index):
    frame = pd.DataFrame(np.nan, index=index, columns=PLACE_COLUMNS)
    for col in TEXT_COLUMNS:
        frame[col] = frame[col].astype("object")
    return frame


def load_destinations():
    df = pd.read_csv(config.TRAVEL_FILE)
    df.columns = [c.strip() for c in df.columns]
    out = empty_frame(df.index)
    out["name"] = df["Destination"]
    out["state"] = df["State"]
    out["city"] = df["City"]
    out["region"] = df["Region"]
    out["category"] = df["Category"]
    out["min_cost"] = pd.to_numeric(df["Min_Approx_Cost_INR"], errors="coerce")
    return out


def load_top_places():
    df = pd.read_excel(config.TOP_PLACES_FILE)
    df = df.drop(columns=[c for c in df.columns if str(c).startswith("Unnamed")])
    df.columns = [c.strip() for c in df.columns]
    out = empty_frame(df.index)
    out["name"] = df["Name"]
    out["state"] = df["State"]
    out["city"] = df["City"]
    out["region"] = df["Zone"].map(config.ZONE_TO_REGION).fillna(df["Zone"])
    out["category"] = df["Type"]
    out["significance"] = df["Significance"]
    out["rating"] = pd.to_numeric(df["Google review rating"], errors="coerce")
    out["reviews_lakh"] = pd.to_numeric(df["Number of google review in lakhs"], errors="coerce")
    out["fee"] = pd.to_numeric(df["Entrance Fee in INR"], errors="coerce")
    out["min_cost"] = pd.to_numeric(df["Min Approx Cost in INR"], errors="coerce")
    out["best_time"] = df["Best Time to visit"]
    out["hours"] = pd.to_numeric(df["time needed to visit in hrs"], errors="coerce")
    out["weekly_off"] = df["Weekly Off"]
    return out


def match_key(name, city=None):
    key = re.sub(r"[^a-z0-9 ]", "", str(name).lower())
    if isinstance(city, str):
        city_key = re.sub(r"[^a-z0-9 ]", "", city.lower())
        if key.endswith(" " + city_key):
            key = key[: -len(city_key) - 1]
    return " ".join(key.split())


def fix_category(name):
    words = name.split()
    return " ".join(w if w == "&" else w[0].upper() + w[1:] for w in words)


def tidy(df):
    df = df.copy()
    for col in TEXT_COLUMNS:
        df[col] = clean_text(df[col])
    df = df.dropna(subset=["name", "state", "category"]).copy()
    df["state"] = df["state"].replace(config.STATE_FIXES)
    df["category"] = df["category"].map(fix_category)
    df["best_time"] = df["best_time"].replace({"Anytime": "All"})
    df["weekly_off"] = df["weekly_off"].where(df["weekly_off"].isin(WEEKDAYS))
    df["name_key"] = df["name"].str.lower()
    df["match_key"] = [match_key(n) for n in df["name"]]
    df["short_key"] = [match_key(n, c) for n, c in zip(df["name"], df["city"])]
    return df


def budget_tier(cost):
    if pd.isna(cost):
        return np.nan
    if cost <= config.BUDGET_LIMIT:
        return "Budget"
    if cost <= config.MODERATE_LIMIT:
        return "Moderate"
    return "Premium"


def popularity(df):
    mean_rating = df["rating"].mean()
    median_reviews = df["reviews_lakh"].median()
    votes = df["reviews_lakh"].fillna(0)
    rating = df["rating"].fillna(mean_rating)
    return (votes / (votes + median_reviews)) * rating + (median_reviews / (votes + median_reviews)) * mean_rating


@lru_cache(maxsize=1)
def get_places():
    top = tidy(load_top_places()).drop_duplicates(subset=["name_key", "city"])
    other = tidy(load_destinations()).drop_duplicates(subset=["name_key", "city"])

    known = set(top["match_key"]) | set(top["short_key"])
    known |= {match_key(name) for name in config.SAME_PLACE.values()}
    extra = other[~(other["match_key"].isin(known) | other["short_key"].isin(known))]
    places = pd.concat([top, extra], ignore_index=True)

    repeated = places["name_key"].duplicated(keep=False) & places["city"].notna()
    places["label"] = np.where(repeated, places["name"] + " (" + places["city"].fillna("") + ")", places["name"])
    places["popularity"] = popularity(places)
    places["budget_tier"] = places["min_cost"].map(budget_tier)

    def describe(row):
        parts = [row["category"], row["region"], row["significance"], row["city"], row["state"]]
        return " ".join(str(p) for p in parts if isinstance(p, str)).lower()

    places["search_text"] = places.apply(describe, axis=1)
    return places.reset_index(drop=True)


def split_list(text):
    return [part.strip() for part in str(text).split(";") if part.strip()]


@lru_cache(maxsize=1)
def get_cities():
    df = pd.read_csv(config.CITY_FILE).fillna("")
    df.columns = [c.strip() for c in df.columns]
    places = get_places()
    place_city = places["city"].fillna("").str.lower()
    place_state = places["state"].fillna("").str.lower()

    rows = []
    for _, row in df.iterrows():
        city, state = row["City"].strip(), row["State"].strip()
        names = {city.lower()} | {name.lower() for name in split_list(row["Also_Listed_As"])}
        in_city = place_city.isin(names)
        if city.lower() == state.lower():
            in_city |= place_state == state.lower()
        spots = places[in_city].sort_values("popularity", ascending=False)
        categories = [fix_category(c) for c in split_list(row["Categories"])]
        words = categories + list(spots["category"]) + list(spots["significance"].dropna()) + list(spots["name"])
        rows.append({
            "name": city,
            "state": state,
            "city": city,
            "region": row["Region"].strip(),
            "categories": categories,
            "category": categories[0],
            "aliases": split_list(row["Also_Listed_As"]),
            "min_cost": spots["min_cost"].min() if not spots.empty else np.nan,
            "popularity": spots["popularity"].max() if not spots.empty else np.nan,
            "spots": list(spots.index),
            "search_text": " ".join(words).lower(),
        })

    cities = pd.DataFrame(rows)
    cities["popularity"] = cities["popularity"].fillna(places["popularity"].mean())
    cities["name_key"] = cities["name"].str.lower()
    return cities


def get_interest_options():
    found = set(get_places()["category"].unique())
    ordered = [c for c in config.INTEREST_ORDER if c in found]
    return ordered + sorted(found - set(ordered))


def state_crime_risk(state):
    if not isinstance(state, str) or not state.strip():
        return None, None
    state_risk = get_state_crime()
    name = config.STATE_ALIASES.get(state.strip(), state.strip())
    if name in state_risk:
        return state_risk[name], name
    for known in state_risk:
        if known.lower() in name.lower() or name.lower() in known.lower():
            return state_risk[known], known
    return None, None


@lru_cache(maxsize=1)
def get_city_crime():
    df = pd.read_csv(config.CITY_CRIME_FILE)
    df["City"] = df["City"].str.strip()
    df["State"] = df["State"].str.strip()
    violent_share = df["Violent_Incidents"] / df["Recorded_Incidents"]
    average_share = violent_share.mean()

    cities = {}
    for i, row in df.iterrows():
        base, state = state_crime_risk(row["State"])
        if base is None:
            continue
        if pd.notna(row["Metro_Crime_Rate_2023"]):
            change = np.log2(row["Metro_Crime_Rate_2023"] / row["State_Crime_Rate_2023"])
            note = "NCRB 2023 city rate"
        elif pd.notna(violent_share[i]):
            change = np.log2(violent_share[i] / average_share)
            note = "share of violent crime"
        else:
            change = 0.0
            note = "state average"
        risk = min(max(base + config.CITY_ADJUST_WEIGHT * change, 0.0), 1.0)
        cities[(row["City"].lower(), row["State"].lower())] = {
            "city": row["City"], "state": row["State"], "risk": float(risk), "note": note,
        }
    return cities


def read_state_sheet(sheet, header):
    df = pd.read_excel(config.STATE_CRIME_FILE, sheet_name=sheet, header=header)
    df = df[df["State / UT"].notna()].copy()
    df["State / UT"] = df["State / UT"].astype(str).str.strip()
    df = df[~df["State / UT"].str.startswith("All India")]
    return df.set_index("State / UT")


@lru_cache(maxsize=1)
def get_state_crime_table():
    sheets = {
        "State Crime Rates & Shares": read_state_sheet("State Crime Rates & Shares", 3),
        "Crime Specific Rates (Per Lakh)": read_state_sheet("Crime Specific Rates (Per Lakh)", 2),
    }
    table = pd.DataFrame({col: pd.to_numeric(sheets[sheet][col], errors="coerce")
                          for col, sheet in config.STATE_CRIME_MEASURES.items()})
    scaled = np.log1p(table)
    scaled = (scaled - scaled.min()) / (scaled.max() - scaled.min())
    table["crime_risk"] = normalise(scaled.mean(axis=1))
    return table


@lru_cache(maxsize=1)
def get_state_crime():
    return get_state_crime_table()["crime_risk"].to_dict()


@lru_cache(maxsize=1)
def get_precautions():
    df = pd.read_csv(config.PRECAUTIONS_FILE)
    df["keywords"] = df["keywords"].fillna("")
    return df
