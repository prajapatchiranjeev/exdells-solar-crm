import json
import streamlit as st

from config import CATEGORIES, OVERPASS_URLS, SEARCH_RADIUS_METERS
from scraper.normalize import category_for_tags, extract_public_phone
from utils.net import post


def _query(place: str, categories: list[str]) -> str:
    from utils.net import get

    geo = get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": place, "format": "jsonv2", "limit": 1}
    ).json()

    if not geo:
        raise ValueError(f"Could not locate: {place}")

    lat, lon = float(geo[0]["lat"]), float(geo[0]["lon"])
    radius = 15000 if place.casefold().startswith("jaipur") else SEARCH_RADIUS_METERS
    selectors = []

    for category in categories:
        for key, values in CATEGORIES[category].items():
            vals = "|".join(values)
            selectors.append(
                f'nwr(around:{radius},{lat},{lon})["{key}"~"({vals})",i];'
            )

    return "[out:json][timeout:55];(" + "".join(selectors) + ");out center tags;"


@st.cache_data(ttl=3600, show_spinner=False)
def search_osm(place: str, categories: tuple[str, ...]):
    query = _query(place, list(categories))
    errors = []

    for endpoint in OVERPASS_URLS:
        try:
            data = post(
                endpoint,
                data={"data": query},
                timeout=65
            ).json()

            records = []

            for element in data.get("elements", []):
                tags = element.get("tags", {})
                category = category_for_tags(tags, CATEGORIES)

                if not category or category not in categories:
                    continue

                address = ", ".join(filter(None, [
                    tags.get("addr:housenumber"),
                    tags.get("addr:street"),
                    tags.get("addr:suburb"),
                    tags.get("addr:city"),
                    tags.get("addr:postcode")
                ]))

                records.append({
                    "business_name": tags.get("name"),
                    "owner_name": None,
                    "phone": extract_public_phone(tags),
                    "category": category,
                    "address": address or None,
                    "locality": (
                        tags.get("addr:city")
                        or tags.get("addr:village")
                        or tags.get("addr:town")
                        or place
                    ),
                    "district": tags.get("addr:district") or "Jaipur",
                    "source": "OpenStreetMap",
                    "source_url": (
                        f"https://www.openstreetmap.org/"
                        f"{element['type']}/{element['id']}"
                    ),
                    "source_id": f"osm:{element['type']}:{element['id']}",
                    "raw_json": json.dumps(tags, ensure_ascii=False)
                })

            return records

        except Exception as exc:
            errors.append(f"{endpoint}: {exc}")

    raise RuntimeError("All Overpass endpoints failed: " + " | ".join(errors))
