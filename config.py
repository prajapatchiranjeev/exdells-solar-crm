import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = BASE_DIR / "database"
DB_PATH = Path(
    os.environ.get("EXDELLS_DB_PATH", str(DEFAULT_DATA_DIR / "leads.sqlite3"))
).expanduser()
DATA_DIR = DB_PATH.parent
EXPORT_DIR = BASE_DIR / "exports"

CATEGORIES = {
    "E-Mitra shops": {"shop": ["e-mitra"]},
    "CSC centres": {},
    "Electrical shops": {"shop": ["electrical", "electronics"]},
    "Hardware shops": {"shop": ["hardware"]},
    "Building material suppliers": {"shop": ["building_materials"]},
    "Property dealers": {"office": ["estate_agent"]},
    "Architects and builders": {"office": ["architect", "builder", "construction"]},
    "Agriculture equipment shops": {"shop": ["agrarian", "farm"]},
    "Dairy businesses": {"shop": ["dairy"]},
}

AREA_CLUSTERS = {
    "01 - Jaipur City": [
        "Jaipur, Rajasthan, India",
        "Mansarovar, Jaipur, Rajasthan, India",
        "Vaishali Nagar, Jaipur, Rajasthan, India",
        "Malviya Nagar, Jaipur, Rajasthan, India",
        "Tonk Road, Jaipur, Rajasthan, India",
        "Ajmer Road, Jaipur, Rajasthan, India",
        "Sanganer, Jaipur, Rajasthan, India",
    ],

    "02 - VKI Jhotwara Industrial Belt": [
        "VKI Industrial Area, Jaipur, Rajasthan, India",
        "Jhotwara Industrial Area, Jaipur, Rajasthan, India",
        "Vishwakarma Industrial Area, Jaipur, Rajasthan, India",
        "Murlipura, Jaipur, Rajasthan, India",
        "Harmada, Jaipur, Rajasthan, India",
    ],

    "03 - Sitapura Sanganer Industrial Belt": [
        "Sitapura Industrial Area, Jaipur, Rajasthan, India",
        "Malviya Industrial Area, Jaipur, Rajasthan, India",
        "Sanganer, Jaipur, Rajasthan, India",
        "Pratap Nagar, Jaipur, Rajasthan, India",
        "Bagru Industrial Area, Rajasthan, India",
    ],

    "04 - Bassi Rural Belt": [
        "Bassi, Jaipur, Rajasthan, India",
        "Toonga, Jaipur, Rajasthan, India",
        "Tunga, Jaipur, Rajasthan, India",
        "Jamwa Ramgarh, Jaipur, Rajasthan, India",
        "Aandhi, Jaipur, Rajasthan, India",
        "Kanota, Jaipur, Rajasthan, India",
        "Bagarana, Jaipur, Rajasthan, India",
    ],

    "05 - Chaksu Phagi Rural Belt": [
        "Chaksu, Rajasthan, India",
        "Kotkhawda, Rajasthan, India",
        "Phagi, Rajasthan, India",
        "Madhorajpura, Rajasthan, India",
    ],

    "06 - Shahpura Viratnagar Belt": [
        "Shahpura, Jaipur region, Rajasthan, India",
        "Viratnagar, Rajasthan, India",
        "Manoharpur, Rajasthan, India",
        "Paota, Rajasthan, India",
    ],

    "07 - Chomu Kalwar Belt": [
        "Chomu, Rajasthan, India",
        "Kalwar, Jaipur, Rajasthan, India",
        "Govindgarh, Jaipur region, Rajasthan, India",
        "Samod, Rajasthan, India",
        "Rampura Dabri, Rajasthan, India",
    ],

    "08 - Bagru Dudu Belt": [
        "Bagru, Jaipur region, Rajasthan, India",
        "Dudu, Rajasthan, India",
        "Mauzamabad, Rajasthan, India",
        "Naraina, Rajasthan, India",
    ],

    "09 - Phulera Jobner Belt": [
        "Phulera, Rajasthan, India",
        "Jobner, Rajasthan, India",
        "Kishangarh Renwal, Rajasthan, India",
        "Sambhar Lake, Rajasthan, India",
    ],

    "10 - Amer Kukas Achrol Belt": [
        "Amer, Jaipur, Rajasthan, India",
        "Kukas, Jaipur, Rajasthan, India",
        "Achrol, Jaipur, Rajasthan, India",
        "Chandwaji, Jaipur, Rajasthan, India",
        "Kant Kalwar, Jaipur, Rajasthan, India",
    ],
}

DEFAULT_PLACES = list(dict.fromkeys(
    place
    for cluster_places in AREA_CLUSTERS.values()
    for place in cluster_places
))

# Business segments are separate from OSM tags.
# These will power the future customer / referral partner filters.
LEAD_SEGMENTS = {
    "Direct Solar Customers": [
        "Factories and manufacturing units",
        "Warehouses and cold storage",
        "Hotels and resorts",
        "Hospitals and nursing homes",
        "Schools and colleges",
        "Commercial showrooms",
        "Shopping complexes",
        "Dairy and food processing units",
        "Petrol pumps",
        "Farms and irrigation businesses",
    ],
    "Referral and Earning Partners": [
        "E-Mitra shops",
        "CSC centres",
        "Electrical shops",
        "Hardware shops",
        "Building material suppliers",
        "Property dealers",
        "Builders and contractors",
        "RO and water suppliers",
        "Computer and internet centres",
        "Agriculture equipment dealers",
        "Dairy collection centres",
        "Business consultants",
    ],
}

SEARCH_RADIUS_METERS = 8000

LEAD_STAGES = [
    "New", "Contacted", "Interested", "Site Visit",
    "Converted", "Not Interested"
]

RECORD_STATUSES = [
    "Phone Available", "Phone Missing", "Needs Verification",
    "Verified", "Duplicate"
]

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

REQUEST_TIMEOUT = 45
MIN_REQUEST_INTERVAL_SECONDS = 2.0
USER_AGENT = "ExdellsLeadResearch/1.0 (public business directory research)"
