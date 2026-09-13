"""
Seeds data/maps.json from the map tables we have.

Run once:  python tools/seed_maps.py
After that, maps.json is the live source of truth and is edited from inside
Discord via the admin map-data editor. Re-running this will NOT clobber data
you added in Discord -- it only fills in game types/regions that are missing.

NOTE: none of this data comes from Conflict of Nations' servers. It is static
reference data about the maps, typed in by hand. The bot never contacts Bytro.
"""

import json
import pathlib

# --- schema ------------------------------------------------------------------
# game_types:
#   <name>:
#     speed:        "1X" | "4X" | "8X" | null   (routes the live-game category)
#     modes:        ["Normal", "Apocalypse", ...]
#     max_players:  int (squad size cap)
#     regions:      { <region>: [ {name, doctrine, cities}, ... ] }
#
# doctrine is one of Eastern / European / Western, or "" if not yet known.

COUNTRY_DATA = {
    "WW3 4X": {
        "modes": ["Normal", "Apocalypse"],
        "regions": {
            "America": [
                {"name": "Argentina",     "doctrine": "Western", "cities": 6},
                {"name": "Bolivia",       "doctrine": "Eastern", "cities": 6},
                {"name": "Brazil",        "doctrine": "European","cities": 8},
                {"name": "Canada",        "doctrine": "European","cities": 6},
                {"name": "Chile",         "doctrine": "European","cities": 5},
                {"name": "Colombia",      "doctrine": "Western", "cities": 6},
                {"name": "Cuba",          "doctrine": "Eastern", "cities": 5},
                {"name": "Mexico",        "doctrine": "European","cities": 5},
                {"name": "Peru",          "doctrine": "Western", "cities": 6},
                {"name": "United States", "doctrine": "Western", "cities": 9},
                {"name": "Venezuela",     "doctrine": "Eastern", "cities": 6},
            ],
            "Nordic Europe": [
                {"name": "Austria",       "doctrine": "European","cities": 5},
                {"name": "Belarus",       "doctrine": "Eastern", "cities": 6},
                {"name": "Finland",       "doctrine": "Western", "cities": 5},
                {"name": "France",        "doctrine": "European","cities": 7},
                {"name": "Germany",       "doctrine": "European","cities": 7},
                {"name": "Sweden",        "doctrine": "European","cities": 6},
                {"name": "Norway",        "doctrine": "Western", "cities": 5},
                {"name": "Poland",        "doctrine": "European","cities": 6},
                {"name": "Russia",        "doctrine": "Eastern", "cities": 9},
                {"name": "Ukraine",       "doctrine": "Eastern", "cities": 6},
                {"name": "United Kingdom","doctrine": "European","cities": 6},
            ],
            "Eastern Europe": [
                {"name": "Belarus",       "doctrine": "Eastern", "cities": 6},
                {"name": "Finland",       "doctrine": "Western", "cities": 5},
                {"name": "Germany",       "doctrine": "European","cities": 7},
                {"name": "Greece",        "doctrine": "European","cities": 5},
                {"name": "Poland",        "doctrine": "European","cities": 6},
                {"name": "Romania",       "doctrine": "Eastern", "cities": 6},
                {"name": "Russia",        "doctrine": "Eastern", "cities": 9},
                {"name": "Serbia",        "doctrine": "Eastern", "cities": 5},
                {"name": "Sweden",        "doctrine": "European","cities": 6},
                {"name": "Turkey",        "doctrine": "Western", "cities": 6},
            ],
            "Mediterranean": [
                {"name": "Algeria",       "doctrine": "Eastern", "cities": 6},
                {"name": "Austria",       "doctrine": "European","cities": 5},
                {"name": "Egypt",         "doctrine": "Western", "cities": 6},
                {"name": "France",        "doctrine": "European","cities": 7},
                {"name": "Greece",        "doctrine": "European","cities": 5},
                {"name": "Italy",         "doctrine": "European","cities": 6},
                {"name": "Libya",         "doctrine": "Eastern", "cities": 5},
                {"name": "Morocco",       "doctrine": "Western", "cities": 5},
                {"name": "Serbia",        "doctrine": "Eastern", "cities": 5},
                {"name": "Spain",         "doctrine": "European","cities": 6},
                {"name": "Turkey",        "doctrine": "Western", "cities": 6},
            ],
            "Middle East": [
                {"name": "Afghanistan",   "doctrine": "Eastern", "cities": 6},
                {"name": "Egypt",         "doctrine": "Western", "cities": 6},
                {"name": "Ethiopia",      "doctrine": "Eastern", "cities": 6},
                {"name": "Iran",          "doctrine": "Eastern", "cities": 7},
                {"name": "Iraq",          "doctrine": "Western", "cities": 6},
                {"name": "Israel",        "doctrine": "Western", "cities": 5},
                {"name": "Kazakhstan",    "doctrine": "Eastern", "cities": 6},
                {"name": "Pakistan",      "doctrine": "Western", "cities": 6},
                {"name": "Saudi Arabia",  "doctrine": "Western", "cities": 6},
                {"name": "Syria",         "doctrine": "Eastern", "cities": 6},
                {"name": "Turkey",        "doctrine": "Western", "cities": 6},
            ],
            "Northern Africa": [
                {"name": "Algeria",       "doctrine": "Eastern", "cities": 6},
                {"name": "Cameroon",      "doctrine": "European","cities": 5},
                {"name": "Chad",          "doctrine": "Eastern", "cities": 6},
                {"name": "DR Congo",      "doctrine": "Eastern", "cities": 5},
                {"name": "Egypt",         "doctrine": "Western", "cities": 6},
                {"name": "Ethiopia",      "doctrine": "Eastern", "cities": 6},
                {"name": "Kenya",         "doctrine": "Western", "cities": 5},
                {"name": "Libya",         "doctrine": "Eastern", "cities": 5},
                {"name": "Mali",          "doctrine": "European","cities": 5},
                {"name": "Morocco",       "doctrine": "Western", "cities": 5},
                {"name": "Nigeria",       "doctrine": "Eastern", "cities": 5},
            ],
            "Southern Africa": [
                {"name": "Angola",        "doctrine": "Eastern", "cities": 5},
                {"name": "Cameroon",      "doctrine": "European","cities": 5},
                {"name": "Chad",          "doctrine": "Eastern", "cities": 6},
                {"name": "DR Congo",      "doctrine": "Eastern", "cities": 5},
                {"name": "Ethiopia",      "doctrine": "Eastern", "cities": 6},
                {"name": "Kenya",         "doctrine": "Western", "cities": 5},
                {"name": "Mali",          "doctrine": "European","cities": 5},
                {"name": "Mozambique",    "doctrine": "Eastern", "cities": 6},
                {"name": "Namibia",       "doctrine": "European","cities": 5},
                {"name": "Nigeria",       "doctrine": "Eastern", "cities": 5},
                {"name": "South Africa",  "doctrine": "European","cities": 5},
            ],
            "Asia": [
                {"name": "Afghanistan",   "doctrine": "Eastern", "cities": 6},
                {"name": "China",         "doctrine": "Eastern", "cities": 9},
                {"name": "India",         "doctrine": "Eastern", "cities": 8},
                {"name": "Japan",         "doctrine": "Western", "cities": 6},
                {"name": "Kazakhstan",    "doctrine": "Eastern", "cities": 6},
                {"name": "Mongolia",      "doctrine": "Eastern", "cities": 5},
                {"name": "Myanmar",       "doctrine": "Eastern", "cities": 6},
                {"name": "Pakistan",      "doctrine": "Western", "cities": 6},
                {"name": "Russia",        "doctrine": "Eastern", "cities": 9},
                {"name": "Thailand",      "doctrine": "Western", "cities": 6},
                {"name": "Vietnam",       "doctrine": "Eastern", "cities": 6},
            ],
            "Oceania": [
                {"name": "Australia",     "doctrine": "Western", "cities": 6},
                {"name": "China",         "doctrine": "Eastern", "cities": 9},
                {"name": "Indonesia",     "doctrine": "European","cities": 6},
                {"name": "Japan",         "doctrine": "Western", "cities": 6},
                {"name": "Myanmar",       "doctrine": "Eastern", "cities": 6},
                {"name": "New Zealand",   "doctrine": "European","cities": 5},
                {"name": "North Korea",   "doctrine": "Eastern", "cities": 4},
                {"name": "South Korea",   "doctrine": "Western", "cities": 4},
                {"name": "Philippines",   "doctrine": "Western", "cities": 5},
                {"name": "Thailand",      "doctrine": "Western", "cities": 6},
                {"name": "Vietnam",       "doctrine": "Eastern", "cities": 6},
            ],
        },
    },
    "WW3 1X": {
        "modes": ["Normal"],
        "regions": {
            "America": [
                {"name": "Argentina",     "doctrine": "Western", "cities": 6},
                {"name": "Bolivia",       "doctrine": "Eastern", "cities": 6},
                {"name": "Brazil",        "doctrine": "European","cities": 9},
                {"name": "Canada",        "doctrine": "European","cities": 6},
                {"name": "Chile",         "doctrine": "European","cities": 6},
                {"name": "Colombia",      "doctrine": "Western", "cities": 7},
                {"name": "Cuba",          "doctrine": "Eastern", "cities": 6},
                {"name": "Mexico",        "doctrine": "European","cities": 6},
                {"name": "Peru",          "doctrine": "Western", "cities": 7},
                {"name": "United States", "doctrine": "Western", "cities": 10},
                {"name": "Venezuela",     "doctrine": "Eastern", "cities": 6},
            ],
            "Nordic Europe": [
                {"name": "Austria",       "doctrine": "European","cities": 6},
                {"name": "Belarus",       "doctrine": "Eastern", "cities": 6},
                {"name": "Finland",       "doctrine": "Western", "cities": 6},
                {"name": "France",        "doctrine": "European","cities": 7},
                {"name": "Germany",       "doctrine": "European","cities": 8},
                {"name": "Norway",        "doctrine": "Western", "cities": 6},
                {"name": "Poland",        "doctrine": "European","cities": 7},
                {"name": "Russia",        "doctrine": "Eastern", "cities": 10},
                {"name": "Sweden",        "doctrine": "European","cities": 7},
                {"name": "Ukraine",       "doctrine": "Eastern", "cities": 6},
                {"name": "United Kingdom","doctrine": "European","cities": 7},
            ],
            "Eastern Europe": [
                {"name": "Belarus",       "doctrine": "Eastern", "cities": 6},
                {"name": "Finland",       "doctrine": "Western", "cities": 6},
                {"name": "Germany",       "doctrine": "European","cities": 8},
                {"name": "Greece",        "doctrine": "European","cities": 6},
                {"name": "Poland",        "doctrine": "European","cities": 7},
                {"name": "Romania",       "doctrine": "Eastern", "cities": 6},
                {"name": "Russia",        "doctrine": "Eastern", "cities": 10},
                {"name": "Serbia",        "doctrine": "Eastern", "cities": 5},
                {"name": "Sweden",        "doctrine": "European","cities": 7},
                {"name": "Turkey",        "doctrine": "Western", "cities": 7},
                {"name": "Ukraine",       "doctrine": "Eastern", "cities": 6},
            ],
            "Mediterranean": [
                {"name": "Algeria",       "doctrine": "Eastern", "cities": 6},
                {"name": "Austria",       "doctrine": "European","cities": 6},
                {"name": "Egypt",         "doctrine": "Western", "cities": 7},
                {"name": "France",        "doctrine": "European","cities": 7},
                {"name": "Greece",        "doctrine": "European","cities": 6},
                {"name": "Italy",         "doctrine": "European","cities": 7},
                {"name": "Libya",         "doctrine": "Eastern", "cities": 6},
                {"name": "Morocco",       "doctrine": "Western", "cities": 6},
                {"name": "Serbia",        "doctrine": "Eastern", "cities": 5},
                {"name": "Spain",         "doctrine": "European","cities": 6},
                {"name": "Turkey",        "doctrine": "Western", "cities": 7},
            ],
            "Middle East": [
                {"name": "Afghanistan",   "doctrine": "Eastern", "cities": 6},
                {"name": "Egypt",         "doctrine": "Western", "cities": 7},
                {"name": "Ethiopia",      "doctrine": "Eastern", "cities": 6},
                {"name": "Iran",          "doctrine": "Eastern", "cities": 7},
                {"name": "Iraq",          "doctrine": "Western", "cities": 6},
                {"name": "Israel",        "doctrine": "Western", "cities": 5},
                {"name": "Kazakhstan",    "doctrine": "Eastern", "cities": 6},
                {"name": "Pakistan",      "doctrine": "Western", "cities": 6},
                {"name": "Saudi Arabia",  "doctrine": "Western", "cities": 7},
                {"name": "Syria",         "doctrine": "Eastern", "cities": 6},
                {"name": "Turkey",        "doctrine": "Western", "cities": 7},
            ],
            "Northern Africa": [
                {"name": "Algeria",       "doctrine": "Eastern", "cities": 6},
                {"name": "Cameroon",      "doctrine": "European","cities": 5},
                {"name": "Chad",          "doctrine": "Eastern", "cities": 6},
                {"name": "DR Congo",      "doctrine": "Eastern", "cities": 5},
                {"name": "Egypt",         "doctrine": "Western", "cities": 7},
                {"name": "Ethiopia",      "doctrine": "Eastern", "cities": 6},
                {"name": "Kenya",         "doctrine": "Western", "cities": 5},
                {"name": "Libya",         "doctrine": "Eastern", "cities": 6},
                {"name": "Mali",          "doctrine": "European","cities": 5},
                {"name": "Morocco",       "doctrine": "Western", "cities": 6},
                {"name": "Nigeria",       "doctrine": "Eastern", "cities": 5},
            ],
            "Southern Africa": [
                {"name": "Angola",        "doctrine": "Eastern", "cities": 5},
                {"name": "Cameroon",      "doctrine": "European","cities": 5},
                {"name": "Chad",          "doctrine": "Eastern", "cities": 6},
                {"name": "DR Congo",      "doctrine": "Eastern", "cities": 5},
                {"name": "Ethiopia",      "doctrine": "Eastern", "cities": 6},
                {"name": "Kenya",         "doctrine": "Western", "cities": 5},
                {"name": "Mali",          "doctrine": "European","cities": 5},
                {"name": "Mozambique",    "doctrine": "Eastern", "cities": 6},
                {"name": "Namibia",       "doctrine": "European","cities": 5},
                {"name": "Nigeria",       "doctrine": "Eastern", "cities": 5},
                {"name": "South Africa",  "doctrine": "European","cities": 5},
            ],
            "Asia": [
                {"name": "Afghanistan",   "doctrine": "Eastern", "cities": 6},
                {"name": "China",         "doctrine": "Eastern", "cities": 9},
                {"name": "India",         "doctrine": "Eastern", "cities": 8},
                {"name": "Japan",         "doctrine": "Western", "cities": 7},
                {"name": "Kazakhstan",    "doctrine": "Eastern", "cities": 6},
                {"name": "Mongolia",      "doctrine": "Eastern", "cities": 5},
                {"name": "Myanmar",       "doctrine": "Eastern", "cities": 6},
                {"name": "Pakistan",      "doctrine": "Western", "cities": 6},
                {"name": "Russia",        "doctrine": "Eastern", "cities": 10},
                {"name": "Thailand",      "doctrine": "Western", "cities": 6},
                {"name": "Vietnam",       "doctrine": "Eastern", "cities": 6},
            ],
            "Oceania": [
                {"name": "Australia",     "doctrine": "Western", "cities": 7},
                {"name": "China",         "doctrine": "Eastern", "cities": 9},
                {"name": "Indonesia",     "doctrine": "European","cities": 7},
                {"name": "Japan",         "doctrine": "Western", "cities": 7},
                {"name": "Myanmar",       "doctrine": "Eastern", "cities": 6},
                {"name": "New Zealand",   "doctrine": "European","cities": 5},
                {"name": "North Korea",   "doctrine": "Eastern", "cities": 4},
                {"name": "South Korea",   "doctrine": "Western", "cities": 4},
                {"name": "Philippines",   "doctrine": "Western", "cities": 6},
                {"name": "Thailand",      "doctrine": "Western", "cities": 6},
                {"name": "Vietnam",       "doctrine": "Eastern", "cities": 6},
            ],
        },
    },
    "Flashpoint": {
        "modes": ["Normal"],
        "regions": {
            "Central Europe": [
                {"name": "Austria",       "doctrine": "European","cities": 5},
                {"name": "Bulgaria",      "doctrine": "Eastern", "cities": 5},
                {"name": "Croatia",       "doctrine": "European","cities": 5},
                {"name": "Czechia",       "doctrine": "European","cities": 5},
                {"name": "Hungary",       "doctrine": "Eastern", "cities": 5},
                {"name": "Romania",       "doctrine": "Eastern", "cities": 6},
            ],
            "The East": [
                {"name": "Belarus",       "doctrine": "Eastern", "cities": 5},
                {"name": "Iran",          "doctrine": "Eastern", "cities": 5},
                {"name": "Russia",        "doctrine": "Eastern", "cities": 7},
                {"name": "Turkey",        "doctrine": "Western", "cities": 7},
                {"name": "Syria",         "doctrine": "Eastern", "cities": 5},
                {"name": "Ukraine",       "doctrine": "Eastern", "cities": 5},
            ],
            "Mediterranean": [
                {"name": "Algeria",       "doctrine": "Eastern", "cities": 5},
                {"name": "France",        "doctrine": "European","cities": 7},
                {"name": "Greece",        "doctrine": "Western", "cities": 6},
                {"name": "Italy",         "doctrine": "European","cities": 7},
                {"name": "Serbia",        "doctrine": "Eastern", "cities": 5},
                {"name": "Spain",         "doctrine": "European","cities": 5},
            ],
            "The North": [
                {"name": "Baltic States", "doctrine": "Western", "cities": 5},
                {"name": "Finland",       "doctrine": "Western", "cities": 5},
                {"name": "Germany",       "doctrine": "European","cities": 7},
                {"name": "Norway",        "doctrine": "Western", "cities": 6},
                {"name": "Poland",        "doctrine": "European","cities": 7},
                {"name": "Sweden",        "doctrine": "European","cities": 6},
            ],
            "The West": [
                {"name": "Canada",        "doctrine": "European","cities": 6},
                {"name": "Cuba",          "doctrine": "Eastern", "cities": 6},
                {"name": "Ireland",       "doctrine": "European","cities": 5},
                {"name": "Portugal",      "doctrine": "European","cities": 5},
                {"name": "United Kingdom","doctrine": "European","cities": 5},
                {"name": "United States", "doctrine": "Western", "cities": 7},
            ],
        },
    },
    "Battleground USA": {
        "modes": ["Normal"],
        "regions": {
            "Atlantic States": [
                {"name": "American Georgia","doctrine": "Western", "cities": 6},
                {"name": "Maine",           "doctrine": "Western", "cities": 5},
                {"name": "New York",        "doctrine": "Western", "cities": 7},
                {"name": "North Carolina",  "doctrine": "Western", "cities": 6},
                {"name": "Pennsylvania",    "doctrine": "Western", "cities": 6},
                {"name": "Virginia",        "doctrine": "Western", "cities": 6},
            ],
            "South America": [
                {"name": "Chihuahua",       "doctrine": "Eastern", "cities": 6},
                {"name": "Cuba",            "doctrine": "Eastern", "cities": 6},
                {"name": "Haiti",           "doctrine": "Eastern", "cities": 5},
                {"name": "Mexico",          "doctrine": "European","cities": 7},
                {"name": "Nicaragua",       "doctrine": "Eastern", "cities": 5},
                {"name": "Nuevo Leon",      "doctrine": "Eastern", "cities": 5},
                {"name": "Yucatan",         "doctrine": "European","cities": 5},
            ],
            "Southern/Central States": [
                {"name": "Arizona",         "doctrine": "Western", "cities": 6},
                {"name": "Florida",         "doctrine": "Western", "cities": 7},
                {"name": "Illinois",        "doctrine": "Western", "cities": 7},
                {"name": "Iowa",            "doctrine": "Western", "cities": 5},
                {"name": "Louisiana",       "doctrine": "Western", "cities": 5},
                {"name": "Ohio",            "doctrine": "Western", "cities": 6},
                {"name": "Texas",           "doctrine": "Western", "cities": 7},
            ],
            "The North": [
                {"name": "British Columbia","doctrine": "European","cities": 5},
                {"name": "Michigan",        "doctrine": "Western", "cities": 5},
                {"name": "Minnesota",       "doctrine": "Western", "cities": 5},
                {"name": "Ontario",         "doctrine": "European","cities": 5},
                {"name": "Quebec",          "doctrine": "European","cities": 5},
                {"name": "Saskatchewan",    "doctrine": "European","cities": 5},
            ],
            "Western States": [
                {"name": "California",      "doctrine": "Western", "cities": 7},
                {"name": "Colorado",        "doctrine": "Western", "cities": 6},
                {"name": "Idaho",           "doctrine": "Western", "cities": 5},
                {"name": "Kansas",          "doctrine": "Western", "cities": 5},
                {"name": "Montana",         "doctrine": "Western", "cities": 5},
                {"name": "Washington",      "doctrine": "Western", "cities": 7},
            ],
        },
    },
    "Overkill": {
        "modes": ["Normal", "Apocalypse"],
        "max_players": 3,
        "regions": {
            "Central Europe": [
                {"name": "Austria",              "doctrine": "European","cities": 6},
                {"name": "Balkan Union",         "doctrine": "Eastern", "cities": 6},
                {"name": "Bulgaria",             "doctrine": "Eastern", "cities": 5},
                {"name": "Czechia",              "doctrine": "European","cities": 5},
                {"name": "Greece",               "doctrine": "European","cities": 6},
                {"name": "Hungary",              "doctrine": "Eastern", "cities": 5},
                {"name": "Italy",                "doctrine": "European","cities": 7},
                {"name": "Romania",              "doctrine": "Eastern", "cities": 6},
            ],
            "West Europe": [
                {"name": "Benelux",              "doctrine": "European","cities": 5},
                {"name": "Ireland",              "doctrine": "European","cities": 5},
                {"name": "Italy",                "doctrine": "European","cities": 7},
                {"name": "France",               "doctrine": "European","cities": 7},
                {"name": "Germany",              "doctrine": "European","cities": 7},
                {"name": "Portugal",             "doctrine": "European","cities": 5},
                {"name": "Spain",                "doctrine": "European","cities": 6},
                {"name": "United Kingdom",       "doctrine": "European","cities": 7},
            ],
            "Nordic Europe": [
                {"name": "Baltic States",        "doctrine": "Western", "cities": 6},
                {"name": "Belarus",              "doctrine": "Eastern", "cities": 6},
                {"name": "Denmark",              "doctrine": "European","cities": 5},
                {"name": "Finland",              "doctrine": "Western", "cities": 5},
                {"name": "Germany",              "doctrine": "European","cities": 7},
                {"name": "Iceland",              "doctrine": "Western", "cities": 5},
                {"name": "Norway",               "doctrine": "Western", "cities": 5},
                {"name": "Poland",               "doctrine": "European","cities": 7},
                {"name": "Sweden",               "doctrine": "European","cities": 6},
            ],
            "Middle East": [
                {"name": "Iraq",                 "doctrine": "Western", "cities": 6},
                {"name": "Iran",                 "doctrine": "Eastern", "cities": 7},
                {"name": "Saudi Arabia",         "doctrine": "Western", "cities": 7},
                {"name": "Syria",                "doctrine": "Eastern", "cities": 5},
                {"name": "Transcaucasia",        "doctrine": "Western", "cities": 5},
                {"name": "Turkey",               "doctrine": "Western", "cities": 7},
                {"name": "Oman",                 "doctrine": "Western", "cities": 5},
                {"name": "Yemen",                "doctrine": "Eastern", "cities": 5},
            ],
            "Mainland Asia": [
                {"name": "Cambodia",             "doctrine": "Eastern", "cities": 5},
                {"name": "China",                "doctrine": "Eastern", "cities": 7},
                {"name": "India",                "doctrine": "Eastern", "cities": 7},
                {"name": "Laos",                 "doctrine": "Eastern", "cities": 5},
                {"name": "Mongolia",             "doctrine": "Eastern", "cities": 5},
                {"name": "Myanmar",              "doctrine": "Eastern", "cities": 6},
                {"name": "Thailand",             "doctrine": "Western", "cities": 6},
                {"name": "Vietnam",              "doctrine": "Eastern", "cities": 6},
            ],
            "Central Asia": [
                {"name": "Afghanistan",          "doctrine": "Eastern", "cities": 6},
                {"name": "Kazakhstan",           "doctrine": "Eastern", "cities": 6},
                {"name": "Kyrgyzstan",           "doctrine": "Eastern", "cities": 5},
                {"name": "Pakistan",             "doctrine": "Western", "cities": 7},
                {"name": "Russia",               "doctrine": "Eastern", "cities": 7},
                {"name": "Turkmenistan",         "doctrine": "Eastern", "cities": 5},
                {"name": "Ukraine",              "doctrine": "Eastern", "cities": 6},
                {"name": "Uzbekistan",           "doctrine": "Eastern", "cities": 5},
            ],
            "North Africa": [
                {"name": "Algeria",              "doctrine": "Eastern", "cities": 6},
                {"name": "Chad",                 "doctrine": "Eastern", "cities": 5},
                {"name": "Egypt",                "doctrine": "Western", "cities": 7},
                {"name": "Libya",                "doctrine": "Eastern", "cities": 6},
                {"name": "Morocco",              "doctrine": "Western", "cities": 5},
                {"name": "Niger",                "doctrine": "Western", "cities": 5},
                {"name": "Sudan",                "doctrine": "Eastern", "cities": 6},
                {"name": "Tunisia",              "doctrine": "European","cities": 5},
            ],
            "Southern Africa": [
                {"name": "South Africa",         "doctrine": "European","cities": 6},
                {"name": "Namibia",              "doctrine": "European","cities": 5},
                {"name": "Mozambique",           "doctrine": "Eastern", "cities": 5},
                {"name": "Angola",               "doctrine": "Eastern", "cities": 5},
                {"name": "Zambia",               "doctrine": "European","cities": 5},
                {"name": "Hungary",              "doctrine": "Eastern", "cities": 5},
                {"name": "Tanzania",             "doctrine": "Eastern", "cities": 7},
                {"name": "Republic of the Congo","doctrine": "Eastern", "cities": 5},
                {"name": "Botswana",             "doctrine": "Eastern", "cities": 5},
                {"name": "Kenya",                "doctrine": "Western", "cities": 5},
                {"name": "DR Congo",             "doctrine": "Eastern", "cities": 6},
                {"name": "Madagascar",           "doctrine": "European","cities": 5},
            ],
            "East Africa": [
                {"name": "Chad",                 "doctrine": "Eastern", "cities": 5},
                {"name": "Egypt",                "doctrine": "Western", "cities": 7},
                {"name": "Ethiopia",             "doctrine": "Eastern", "cities": 5},
                {"name": "Kenya",                "doctrine": "Western", "cities": 5},
                {"name": "Somalia",              "doctrine": "Eastern", "cities": 5},
                {"name": "South Sudan",          "doctrine": "Eastern", "cities": 5},
                {"name": "Sudan",                "doctrine": "Eastern", "cities": 6},
                {"name": "Tanzania",             "doctrine": "Eastern", "cities": 5},
            ],
            "West Africa": [
                {"name": "Cameroon",             "doctrine": "European","cities": 5},
                {"name": "Ghana",                "doctrine": "European","cities": 5},
                {"name": "Guinea",               "doctrine": "Eastern", "cities": 5},
                {"name": "Mali",                 "doctrine": "European","cities": 5},
                {"name": "Mauritania",           "doctrine": "Eastern", "cities": 5},
                {"name": "Nigeria",              "doctrine": "Eastern", "cities": 5},
                {"name": "Republic of the Congo","doctrine": "Eastern", "cities": 5},
                {"name": "Sahrawi Republic",     "doctrine": "Eastern", "cities": 5},
            ],
            "North/Central America": [
                {"name": "Canada",               "doctrine": "European","cities": 6},
                {"name": "Caribbean Coalition",  "doctrine": "Western", "cities": 5},
                {"name": "Colombia",             "doctrine": "Western", "cities": 7},
                {"name": "Cuba",                 "doctrine": "Eastern", "cities": 5},
                {"name": "Mexico",               "doctrine": "European","cities": 6},
                {"name": "PARLACEN",             "doctrine": "Western", "cities": 5},
                {"name": "United States",        "doctrine": "Western", "cities": 7},
                {"name": "Venezuela",            "doctrine": "Eastern", "cities": 6},
            ],
            "South America": [
                {"name": "Brazil",               "doctrine": "European","cities": 7},
                {"name": "Argentina",            "doctrine": "Western", "cities": 7},
                {"name": "Colombia",             "doctrine": "Western", "cities": 7},
                {"name": "Chile",                "doctrine": "European","cities": 7},
                {"name": "Peru",                 "doctrine": "Western", "cities": 6},
                {"name": "Ecuador",              "doctrine": "Western", "cities": 5},
                {"name": "Venezuela",            "doctrine": "Eastern", "cities": 6},
                {"name": "Bolivia",              "doctrine": "Eastern", "cities": 5},
                {"name": "Paraguay",             "doctrine": "European","cities": 5},
                {"name": "Uruguay",              "doctrine": "Western", "cities": 5},
            ],
            "Oceania": [
                {"name": "Australia",            "doctrine": "Western", "cities": 7},
                {"name": "Indonesia",            "doctrine": "European","cities": 7},
                {"name": "Japan",                "doctrine": "Western", "cities": 7},
                {"name": "Korea",                "doctrine": "Western", "cities": 6},
                {"name": "Malaysia",             "doctrine": "Eastern", "cities": 6},
                {"name": "New Zealand",          "doctrine": "European","cities": 5},
                {"name": "Papua New Guinea",     "doctrine": "Eastern", "cities": 5},
                {"name": "Philippines",          "doctrine": "Western", "cities": 6},
            ],
        },
    },
    "Solar Flare 1X": {
        "modes": ["Normal"],
        "regions": {
            "North Africa": [
                {"name": "Algeria",              "doctrine": "Eastern", "cities": 6},
                {"name": "Chad",                 "doctrine": "Eastern", "cities": 5},
                {"name": "Egypt",                "doctrine": "Western", "cities": 7},
                {"name": "Libya",                "doctrine": "Eastern", "cities": 6},
                {"name": "Morocco",              "doctrine": "Western", "cities": 5},
                {"name": "Niger",                "doctrine": "Western", "cities": 5},
                {"name": "Sudan",                "doctrine": "Eastern", "cities": 6},
                {"name": "Tunisia",              "doctrine": "European","cities": 5},
            ],
            "Southern Africa": [
                {"name": "Angola",               "doctrine": "Eastern", "cities": 5},
                {"name": "Botswana",             "doctrine": "Eastern", "cities": 5},
                {"name": "DR Congo",             "doctrine": "Eastern", "cities": 6},
                {"name": "Madagascar",           "doctrine": "European","cities": 5},
                {"name": "Mozambique",           "doctrine": "Eastern", "cities": 5},
                {"name": "Namibia",              "doctrine": "European","cities": 5},
                {"name": "South Africa",         "doctrine": "European","cities": 6},
                {"name": "Zambia",               "doctrine": "European","cities": 5},
            ],
            "East Africa": [
                {"name": "Ethiopia",             "doctrine": "Eastern", "cities": 5},
                {"name": "Kenya",                "doctrine": "Western", "cities": 5},
                {"name": "Somalia",              "doctrine": "Eastern", "cities": 5},
                {"name": "South Sudan",          "doctrine": "Eastern", "cities": 5},
                {"name": "Tanzania",             "doctrine": "Eastern", "cities": 5},
            ],
            "West Africa": [
                {"name": "Cameroon",             "doctrine": "European","cities": 5},
                {"name": "Ghana",                "doctrine": "European","cities": 5},
                {"name": "Guinea",               "doctrine": "Eastern", "cities": 5},
                {"name": "Mali",                 "doctrine": "European","cities": 5},
                {"name": "Mauritania",           "doctrine": "Eastern", "cities": 5},
                {"name": "Nigeria",              "doctrine": "Eastern", "cities": 5},
                {"name": "Republic of the Congo","doctrine": "Eastern", "cities": 5},
                {"name": "Sahrawi Republic",     "doctrine": "Eastern", "cities": 5},
            ],
            "North/Central America": [
                {"name": "Canada",               "doctrine": "European","cities": 6},
                {"name": "Caribbean Coalition",  "doctrine": "Western", "cities": 5},
                {"name": "Cuba",                 "doctrine": "Eastern", "cities": 5},
                {"name": "Mexico",               "doctrine": "European","cities": 6},
                {"name": "PARLACEN",             "doctrine": "Western", "cities": 5},
                {"name": "United States",        "doctrine": "Western", "cities": 7},
            ],
            "South America": [
                {"name": "Argentina",            "doctrine": "Western", "cities": 7},
                {"name": "Bolivia",              "doctrine": "Eastern", "cities": 5},
                {"name": "Brazil",               "doctrine": "European","cities": 7},
                {"name": "Colombia",             "doctrine": "Western", "cities": 7},
                {"name": "Chile",                "doctrine": "European","cities": 7},
                {"name": "Ecuador",              "doctrine": "Western", "cities": 5},
                {"name": "Paraguay",             "doctrine": "European","cities": 5},
                {"name": "Peru",                 "doctrine": "Western", "cities": 6},
                {"name": "Venezuela",            "doctrine": "Eastern", "cities": 6},
                {"name": "Uruguay",              "doctrine": "Western", "cities": 5},
            ],
            "Oceania": [
                {"name": "Australia",            "doctrine": "Western", "cities": 7},
                {"name": "Indonesia",            "doctrine": "European","cities": 7},
                {"name": "Japan",                "doctrine": "Western", "cities": 7},
                {"name": "Korea",                "doctrine": "Western", "cities": 6},
                {"name": "Malaysia",             "doctrine": "Eastern", "cities": 6},
                {"name": "New Zealand",          "doctrine": "European","cities": 5},
                {"name": "Papua New Guinea",     "doctrine": "Eastern", "cities": 5},
                {"name": "Philippines",          "doctrine": "Western", "cities": 6},
            ],
            "Central Europe": [
                {"name": "Austria",              "doctrine": "European","cities": 6},
                {"name": "Balkan Union",         "doctrine": "Eastern", "cities": 6},
                {"name": "Bulgaria",             "doctrine": "Eastern", "cities": 5},
                {"name": "Czechia",              "doctrine": "European","cities": 5},
                {"name": "Greece",               "doctrine": "European","cities": 6},
                {"name": "Hungary",              "doctrine": "Eastern", "cities": 5},
                {"name": "Romania",              "doctrine": "Eastern", "cities": 6},
            ],
            "West Europe": [
                {"name": "Benelux",              "doctrine": "European","cities": 5},
                {"name": "Ireland",              "doctrine": "European","cities": 5},
                {"name": "Italy",                "doctrine": "European","cities": 7},
                {"name": "France",               "doctrine": "European","cities": 7},
                {"name": "Germany",              "doctrine": "European","cities": 7},
                {"name": "Portugal",             "doctrine": "European","cities": 5},
                {"name": "Spain",                "doctrine": "European","cities": 6},
                {"name": "United Kingdom",       "doctrine": "European","cities": 7},
            ],
            "Nordic Europe": [
                {"name": "Baltic States",        "doctrine": "Western", "cities": 6},
                {"name": "Belarus",              "doctrine": "Eastern", "cities": 5},
                {"name": "Denmark",              "doctrine": "European","cities": 5},
                {"name": "Finland",              "doctrine": "Western", "cities": 5},
                {"name": "Iceland",              "doctrine": "Western", "cities": 5},
                {"name": "Norway",               "doctrine": "Western", "cities": 5},
                {"name": "Poland",               "doctrine": "European","cities": 7},
                {"name": "Sweden",               "doctrine": "European","cities": 6},
            ],
            "Middle East": [
                {"name": "Iraq",                 "doctrine": "Western", "cities": 6},
                {"name": "Iran",                 "doctrine": "Eastern", "cities": 7},
                {"name": "Saudi Arabia",         "doctrine": "Western", "cities": 7},
                {"name": "Syria",                "doctrine": "Eastern", "cities": 5},
                {"name": "Transcaucasia",        "doctrine": "Western", "cities": 5},
                {"name": "Turkey",               "doctrine": "Western", "cities": 7},
                {"name": "Oman",                 "doctrine": "Western", "cities": 5},
                {"name": "Yemen",                "doctrine": "Eastern", "cities": 5},
            ],
            "Mainland Asia": [
                {"name": "Cambodia",             "doctrine": "Eastern", "cities": 5},
                {"name": "China",                "doctrine": "Eastern", "cities": 7},
                {"name": "India",                "doctrine": "Eastern", "cities": 7},
                {"name": "Laos",                 "doctrine": "Eastern", "cities": 5},
                {"name": "Mongolia",             "doctrine": "Eastern", "cities": 5},
                {"name": "Myanmar",              "doctrine": "Eastern", "cities": 6},
                {"name": "Thailand",             "doctrine": "Western", "cities": 6},
                {"name": "Vietnam",              "doctrine": "Eastern", "cities": 6},
            ],
            "Central Asia": [
                {"name": "Afghanistan",          "doctrine": "Eastern", "cities": 6},
                {"name": "Kazakhstan",           "doctrine": "Eastern", "cities": 6},
                {"name": "Kyrgyzstan",           "doctrine": "Eastern", "cities": 5},
                {"name": "Pakistan",             "doctrine": "Western", "cities": 6},
                {"name": "Russia",               "doctrine": "Eastern", "cities": 7},
                {"name": "Turkmenistan",         "doctrine": "Eastern", "cities": 5},
                {"name": "Ukraine",              "doctrine": "Eastern", "cities": 6},
                {"name": "Uzbekistan",           "doctrine": "Eastern", "cities": 5},
            ],
        },
    },
}

# WW3 Apocalypse 4X shares WW3 4X's country tables.
COUNTRY_DATA["WW3 Apocalypse 4X"] = {
    "modes": ["Apocalypse"],
    "regions": COUNTRY_DATA["WW3 4X"]["regions"],
}

# Every game type the Create Match dropdown offers. Ones without country data
# are created as empty shells -- they stay hidden from the wizard until an admin
# fills in at least one region via the in-Discord map editor.
ALL_GAME_TYPES = [
    "WW3 4X",
    "WW3 Apocalypse 4X",
    "WW3 1X",
    "Flashpoint",
    "Battleground USA",
    "Overkill",
    "Rising Tides",
    "Civil War America",
    "Pacific Theater 4X",
    "Pacific Theater 1X",
    "Rising Sun Apocalypse",
    "Nuclear Winter",
    "Blood and Oil",
    "Middle East Conflict",
    "Solar Flare 4X",
    "Solar Flare 1X",
    "WW3 Underworld Protocol 1X",
]

DEFAULT_MAX_PLAYERS = 5


def infer_speed(name: str):
    """
    Speed drives which live-game category the channel lands in.

    Game types with no speed in their name (Flashpoint, Overkill, ...) are 1X.
    8X exists as a category but no 8X game type has surfaced yet -- an admin can
    set one in the map editor if one turns up.
    """
    for tag in ("1X", "4X", "8X"):
        if name.endswith(tag) or f" {tag} " in name:
            return tag
    return "1X"


def build():
    out = {"game_types": {}}
    for name in ALL_GAME_TYPES:
        src = COUNTRY_DATA.get(name, {})
        out["game_types"][name] = {
            "speed": infer_speed(name),
            "modes": src.get("modes", ["Normal"]),
            "max_players": src.get("max_players", DEFAULT_MAX_PLAYERS),
            "regions": src.get("regions", {}),
        }
    return out


def main():
    root = pathlib.Path(__file__).resolve().parent.parent
    target = root / "data" / "maps.json"
    target.parent.mkdir(parents=True, exist_ok=True)

    new = build()

    if target.exists():
        # Merge, never clobber: anything an admin added in Discord wins.
        live = json.loads(target.read_text())
        for gt, payload in new["game_types"].items():
            if gt not in live["game_types"]:
                live["game_types"][gt] = payload
            else:
                existing = live["game_types"][gt]
                for region, countries in payload["regions"].items():
                    existing["regions"].setdefault(region, countries)
        new = live

    target.write_text(json.dumps(new, indent=2, ensure_ascii=False))

    total_gt = len(new["game_types"])
    with_data = sum(1 for g in new["game_types"].values() if g["regions"])
    countries = sum(
        len(c) for g in new["game_types"].values() for c in g["regions"].values()
    )
    print(f"wrote {target}")
    print(f"  game types : {total_gt} ({with_data} with country data)")
    print(f"  regions    : {sum(len(g['regions']) for g in new['game_types'].values())}")
    print(f"  country rows: {countries}")
    for gt, g in new["game_types"].items():
        if not g["regions"]:
            print(f"  [empty] {gt}")


if __name__ == "__main__":
    main()
