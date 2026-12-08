# Travel Recommender

A web app that recommends travel destinations in India and scores each one for safety, using recorded crime data, live weather and live traffic. Every result also shows the distance from your starting location.

## Run it

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in a browser. Stop the server with Ctrl+C.
Run these commands from inside this folder, the one that contains app.py.

## Data

Two place datasets are merged into one list when the app starts:

- data/Top_Indian_Places_Categorized.xlsx (325 places: city, type, rating, entrance fee, minimum cost, best time to visit, visit time, weekly off)
- data/india_tourist_destinations.csv (1,064 places: city, state, region, category, minimum cost)

The merged list has about 1,130 places in 13 categories (Nature, Heritage, Religious, Beach, Hill Station, Wildlife, Adventure, Lakes & Rivers, Waterfall, Island, Museum, Culture & Experiences, Market & Shopping). A place that is in both files is kept once, using the row from the Excel file because it has more details. Most repeats are found automatically from the name; places listed under different names in the two files (for example "Golden Temple (Harmandir Sahib)" and "Golden Temple") are paired in SAME_PLACE in config.py.

Recommendations are cities and towns, not single spots inside them. They come from data/india_destination_cities.csv, which lists about 130 destinations (Manali, Goa, Varanasi, Jaipur and so on) with their state, region and the categories they fit, separated by semicolons. A city can fit several categories, for example Manali is a Hill Station, Adventure and Nature destination. The Also_Listed_As column gives other names the same area uses in the place datasets (Coorg is listed there as Madikeri and Kodagu). For a city whose name is also its state, such as Goa or Delhi, every place in that state is counted.

For each city the app finds its places in the two place datasets and shows the best known ones under "Places to see", plus "Spots from INR ..." which is the cheapest minimum cost among them. Cities that fit the chosen interest as their main category come first, then cities with more listed places. TF-IDF (scikit-learn) compares the interest with each city's text (its categories and the types, significance and names of its places) to break ties, and no more than two cities from one state appear in the first round. The first 8 are checked and shown; "Show more" checks the next 8, until every matching city has been shown. To add a city, add a row to the CSV.

Typing a city name in the Destination box checks that city. Typing a single place, such as Baga Beach, still checks that place on its own.

Every single place shows the minimum approximate cost of visiting in INR, with a tier: Budget (up to 300), Moderate (up to 1,000) or Premium (above 1,000). The limits are BUDGET_LIMIT and MODERATE_LIMIT in config.py. More places can be added to either file without changing the program. Crime risk comes from data/india_city_crime.csv, and from the state workbook only when a city is not in it (see below).

## How the score works

Crime history 50%, weather and air quality 30%, traffic 20%. The weights are in config.py.

City crime risk comes from data/india_city_crime.csv, which adds the two city crime files together: every row of india_city_crime_rates.csv plus the city incident counts from the old city workbook. It has 487 cities and towns in every state and UT. Six cities that were only in the old file (Ghaziabad, Kalyan, Ludhiana, Rajkot, Thane, Vasai) were added as new rows, and for 23 cities in both files the incident counts were added to the existing row. Three wrong rows were removed or fixed: Porbandar listed under Uttar Pradesh, Chandigarh listed under Punjab, and Amravati under Andhra Pradesh (renamed Amaravati).

A place or city is looked up in this file first, by its city and state (or the names in Also_Listed_As). The state workbook is only used when the city is not in the file. A city's risk starts from its state's serious-crime risk (below) and is then adjusted with the city's own figures:
- NCRB 2023 metro rate (18 cities, e.g. Delhi, Kochi, Kolkata): the metro rate divided by the state's overall rate. Both are counted by the same police force, so differences in how states register cases cancel out. Kochi registers about twice Kerala's rate, so it sits above Kerala; Kolkata registers less than half of West Bengal's, so it sits well below.
- City incident counts only (11 cities, e.g. Agra, Thane): the share of recorded incidents that were violent, against the average share across the file. The counts are not per person, so their size cannot be compared between cities, but the share can.
- State average rows (the rest): the row gives no figures of its own, so the city takes its state's serious-crime risk. These are still shown as "City data (<city>)", because the city has a row in the city file. "State data" is only shown when a place's city is not in the city file at all.

The adjustment is 0.15 x log2(comparison): twice the state's rate adds 0.15, half of it takes 0.15 away, and the result stays between 0 and 1. The 0.15 is CITY_ADJUST_WEIGHT in config.py. The file's State_Crime_Rate_2023, Crime_Rate_Used and Crime_Safety_Score columns are kept for reference but not used for the score, because they are built from the overall crime rate, which mainly measures how many cases a state registers.

State crime risk uses the serious crimes that matter to a visitor, from the NCRB 2023 figures in the state workbook: the violent crime rate and the murder, rape, kidnapping, and robbery and dacoity rates, all per 1 lakh people. Each rate is log-scaled and put on a 0 to 1 scale, the five are averaged, and the result is scaled so the safest state is 0 and the least safe is 1. The log step stops one extreme value (Manipur's violent crime rate in 2023) from squashing every other state together. The list of measures is STATE_CRIME_MEASURES in config.py.

The workbook's overall crime rate (all IPC and SLL cases) is not used, because it mostly reflects how many cases a state's police register, including traffic and other minor offences, rather than how safe it is. Kerala has the highest overall rate in India for this reason while its murder and kidnapping rates are among the lowest.

## Travel dates and air quality

Users can enter a start and end date (up to 14 days). Weather and air quality then come from the forecast for those days (Open-Meteo, no key needed). Without dates, current weather and current air quality are used.

- Weather forecasts reach about 16 days ahead and air quality forecasts about 5 days. Dates beyond a limit are handled honestly: the forecast covers the days it can, and the result says so. If the dates are entirely beyond the weather forecast, current conditions are shown with a notice.
- Air quality uses the US AQI scale (a regional model estimate, not a local station reading). It is folded into the weather factor: each day's risk is the worse of the weather risk and the air quality risk (AQI 50 or below adds no risk, rising to full risk at AQI 300 and above), so clean air never changes the score. For a trip, the factor is half the average daily risk and half the worst day (TRIP_WORST_DAY_SHARE in config.py).
- Traffic is always as of now, whatever the travel dates.

## Which places are recommended

For the chosen interests, places are ranked by a weighted Google rating (a rating backed by many reviews counts for more than the same rating from few reviews), at most two places per state are shown, and several interests are mixed fairly. The eight selected places are then checked live and sorted by safety score.

## Pictures

Each result shows a drawn picture for its category. No photos are downloaded from the internet.

## Precautions

`data/precautions.csv` holds 15 short safety tips. Each row has a factor (air, weather, heat, cold, wind, traffic or crime), the limit at which it applies, and the advice. After a place is scored, `services/precautions.py` checks the live conditions against these rows and shows up to 4 matching tips on the card. For example, an AQI of 150 or more shows the advice to wear an N95 mask.

## API keys

Keys live in the .env file (not for sharing or committing):

    OPENWEATHER_API_KEY=...
    GOOGLE_MAPS_API_KEY=...

Live traffic and road distance use Google. The app tries the Routes API first and the older Directions API second, so enable at least one of them for your key in the Google Cloud console. If neither works, the terminal prints the reason and the result shows a marked neutral estimate with a straight-line distance.

## If live data shows as unavailable

Run this from the project folder:

    python check_services.py

It tests each service with your keys (place lookup, both weather sources, the forecast, air quality, and both Google traffic APIs) and says which one fails and how to fix it. While the app runs, the terminal also prints a short warning explaining each failed lookup. Weather needs a successful place lookup first, but if the lookup fails the app falls back to OpenWeatherMap's city-name search.

## Project layout

    app.py                 Flask app: page route and JSON API
    config.py              Settings, file paths, score weights, aliases
    check_services.py      Tests every live service and explains failures
    services/
      data_loader.py       Loads, cleans and merges the datasets
      crime.py             City-first, state-fallback crime scoring
      live_data.py         Geocoding, weather, traffic and distance, with caching
      recommender.py       Place selection and the final safety score
    templates/index.html   Page markup
    static/css/style.css   Styling
    static/img/logo.svg    Logo and browser tab icon
    static/js/main.js      Form handling and result rendering
    data/                  The datasets
    .env                   API keys

## API

POST /api/recommend with JSON: origin, interests (list), destination (optional)
GET  /api/destinations returns the names of the places in the dataset
