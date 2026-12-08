import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

if load_dotenv:
    load_dotenv(BASE_DIR / ".env")

TRAVEL_FILE = DATA_DIR / "india_tourist_destinations.csv"
TOP_PLACES_FILE = DATA_DIR / "Top_Indian_Places_Categorized.xlsx"
CITY_FILE = DATA_DIR / "india_destination_cities.csv"
CITY_CRIME_FILE = DATA_DIR / "india_city_crime.csv"
STATE_CRIME_FILE = DATA_DIR / "India_States_Crime_Rates_Wikipedia_2023.xlsx"
PRECAUTIONS_FILE = DATA_DIR / "precautions.csv"
GEOCODE_CACHE_FILE = DATA_DIR / "geocode_cache.json"

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "")
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")

WEATHER_WEIGHT = 0.30
CRIME_WEIGHT = 0.50
TRAFFIC_WEIGHT = 0.20

TOP_N = 8
MAX_PRECAUTIONS = 4
SPOTS_SHOWN = 3

MAX_TRIP_DAYS = 14
WEATHER_FORECAST_DAYS = 16
AIR_FORECAST_DAYS = 5
TRIP_WORST_DAY_SHARE = 0.5
AQI_CLEAN = 50
AQI_SPAN = 250
MAX_PER_STATE = 2
INTEREST_ORDER = ["Nature", "Heritage", "Religious", "Beach", "Hill Station", "Wildlife", "Adventure",
                  "Lakes & Rivers", "Waterfall", "Island", "Museum", "Culture & Experiences", "Market & Shopping"]

BUDGET_LIMIT = 300
MODERATE_LIMIT = 1000

CITY_ADJUST_WEIGHT = 0.15

STATE_CRIME_MEASURES = {
    "Violent Crime Rate (per 100k)": "State Crime Rates & Shares",
    "Murder Rate": "Crime Specific Rates (Per Lakh)",
    "Rape Rate": "Crime Specific Rates (Per Lakh)",
    "Kidnapping Rate": "Crime Specific Rates (Per Lakh)",
    "Robbery & Dacoity": "Crime Specific Rates (Per Lakh)",
}

STATE_FIXES = {
    "Maharastra": "Maharashtra",
}

STATE_ALIASES = {
    "Andaman and Nicobar": "A&N Islands",
    "Andaman and Nicobar Islands": "A&N Islands",
    "Daman and Diu": "D&N Haveli and Daman & Diu",
    "Dadra and Nagar Haveli and Daman and Diu": "D&N Haveli and Daman & Diu",
}

CITY_ALIASES = {
    "Allahabad": "Prayagraj",
}

ZONE_TO_REGION = {
    "Northern": "North",
    "Southern": "South",
    "Eastern": "East",
    "Western": "West",
    "Central": "Central",
    "North Eastern": "North-East",
}

SAME_PLACE = {
    "Akshardham Temple": "Akshardham Temple Delhi",
    "White Desert": "Rann of Kutch White Desert (Dhordo)",
    "Lake Pichola": "Lake Pichola Boat Ride",
    "Golden Temple (Harmandir Sahib)": "Golden Temple",
    "Wagah Border": "Wagah-Attari Border Ceremony",
    "Periyar National Park": "Periyar Tiger Reserve",
    "Halebidu Hoysaleswara Temple": "Hoysaleswara Temple Halebidu",
    "Sai Baba Temple": "Shirdi Sai Baba Temple",
    "Khajuraho Group of Monuments": "Khajuraho Western Group of Temples",
    "Dhuandhar Falls": "Dhuandhar Falls Bhedaghat",
    "Dalai Lama Temple": "Tsuglagkhang (Dalai Lama Temple)",
    "Khajjiar Lake": "Khajjiar",
    "Sangla Valley": "Sangla Valley and Chitkul",
    "Tea Gardens": "Palampur Tea Gardens",
    "Paragliding Site": "Bir Billing Paragliding",
    "Robber's Cave": "Robber's Cave (Guchhupani)",
    "Auli Ski Resort": "Auli",
    "Ram Janmabhoomi": "Ram Janmabhoomi Mandir",
    "Dal Lake": "Dal Lake Shikara Ride",
    "Pangong Tso": "Pangong Lake",
    "Vaishno Devi": "Vaishno Devi Temple",
    "Patnitop Height": "Patnitop",
    "Kargil War Memorial": "Kargil War Memorial (Drass)",
    "Khardung La Pass": "Khardung La",
    "Barsana Mandir": "Barsana Radha Rani Temple",
    "Tiger Hill": "Tiger Hill Sunrise",
    "Sun Temple": "Konark Sun Temple",
    "Chilika Lake": "Chilika Lake Boat Ride",
    "Mallikarjuna Swamy Temple": "Srisailam Mallikarjuna Temple",
    "Papikondalu": "Papikondalu Boat Ride",
    "Lepakshi": "Lepakshi Temple",
    "Gandikota Fort": "Gandikota Fort and Canyon",
    "Prasanthi Nilayam": "Prasanthi Nilayam Puttaparthi",
    "Submarine Museum": "INS Kursura Submarine Museum",
    "Nathula Pass": "Nathu La Pass",
    "Baba Harbhajan Singh Temple": "Baba Harbhajan Singh Mandir",
    "Umananda Island": "Umananda Temple",
    "Sivasagar Sivadol": "Sivadol Temple",
    "Dzükou Valley": "Dzukou Valley Trek",
    "Auroville": "Auroville Matrimandir",
    "Limestone Caves": "Baratang Limestone Caves",
    "Baba Baidyanath Temple": "Baidyanath Dham",
    "Takhat Shri Harimandir Ji Patna Sahib": "Takht Sri Harmandir Patna Sahib",
    "Kedarnath": "Kedarnath Temple",
    "Wonderla Amusement Park": "Wonderla Bengaluru",
    "Rail Museum": "National Rail Museum",
    "Living Root Bridge": "Double Decker Living Root Bridge",
    "Madhya Pradesh Tribal Museum": "Tribal Museum Bhopal",
}

USER_AGENT = "travel-recommender-college-project/1.0"
