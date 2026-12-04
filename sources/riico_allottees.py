import re
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://riicoerp.industries.rajasthan.gov.in/AllottedPlots/AllottedPlotDetail"

def search_riico_allottees(unit_id=11):
    url = f"{BASE_URL}?unitId={unit_id}"

    response = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=40
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    table = soup.find("table")

    if table is None:
        return [], ["RIICO allottee table was not found."]

    rows = table.find_all("tr")
    records = []
    seen = set()
    skipped_people = 0

    for row in rows[1:]:
        cells = [
            cell.get_text(" ", strip=True)
            for cell in row.find_all(["td", "th"])
        ]

        if len(cells) < 5:
            continue

        serial, unit_name, industrial_area, plot_number, entrepreneur = cells[:5]

        if not entrepreneur:
            continue

        name = re.sub(r"\s+", " ", entrepreneur).strip()
        name_lower = name.lower()

        # Exclude entries that appear to be individual names, not businesses.
        if re.match(r"^(mr\.?|mrs\.?|ms\.?|shri|smt\.?|dr\.?)\s", name_lower):
            skipped_people += 1
            continue

        if name_lower in seen:
            continue

        seen.add(name_lower)

        address_parts = [
            part for part in [plot_number, industrial_area, unit_name]
            if part
        ]

        records.append({
            "business_name": name,
            "owner_name": "",
            "phone": "",
            "phones": "",
            "emails": "",
            "category": "Industrial Unit Prospect - Verify",
            "address": ", ".join(address_parts),
            "locality": industrial_area,
            "district": "",
            "source": "RIICO Allotted Plots Directory",
            "source_url": url,
            "website": "",
            "status": "pending",
            "notes": f"RIICO allottee listing. Unit: {unit_name}. Plot: {plot_number}. Public mobile not listed. Name classification: {classify_riico_name(name)}."
        })

    errors = [
        f"Skipped {skipped_people} entries appearing to be individual names."
    ]

    return records, errors


def discover_riico_units():
    from urllib.parse import urljoin, urlparse, parse_qs

    url = "https://riicoerp.industries.rajasthan.gov.in/AllottedPlots"
    response = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    units = {}

    for link in soup.find_all("a", href=True):
        full_url = urljoin(url, link["href"])
        parsed = urlparse(full_url)

        if "AllottedPlotDetail" not in parsed.path:
            continue

        ids = parse_qs(parsed.query).get("unitId", [])
        if not ids:
            continue

        unit_id = ids[0]
        row = link.find_parent("tr")

        if row:
            cells = [
                cell.get_text(" ", strip=True)
                for cell in row.find_all(["td", "th"])
            ]
            name = cells[1] if len(cells) > 1 else link.get_text(" ", strip=True)
        else:
            name = link.get_text(" ", strip=True)

        units[unit_id] = name.strip()

    return units


def search_multiple_riico_units(unit_ids):
    all_records = []
    errors = []
    seen = set()

    units = discover_riico_units()

    for unit_id in unit_ids:
        unit_id = str(unit_id)

        if unit_id not in units:
            errors.append(f"Unknown RIICO unit ID: {unit_id}")
            continue

        try:
            records, unit_errors = search_riico_allottees(unit_id)

            for record in records:
                key = (
                    record["business_name"].strip().lower(),
                    record["locality"].strip().lower()
                )

                if key in seen:
                    continue

                seen.add(key)
                all_records.append(record)

            errors.extend(
                f"{units[unit_id]}: {error}" for error in unit_errors
            )

        except Exception as exc:
            errors.append(f"{units[unit_id]}: {str(exc)[:200]}")

    return all_records, errors


COMPANY_MARKERS = (
    "pvt", "private limited", "limited", "ltd", "industries",
    "industry", "manufacturing", "manufacturers", "engineering",
    "automotive", "automotives", "steel", "steels", "mills",
    "products", "polymers", "plastics", "chemicals", "textiles",
    "exports", "foods", "packaging", "industries", "corporation",
    "company", "enterprises", "works", "fabricators", "alloys",
    "castings", "foundry", "paper", "cement", "pharma"
)

def classify_riico_name(name):
    value = (name or "").lower().strip()
    if any(marker in value for marker in COMPANY_MARKERS):
        return "Company-like"
    return "Needs identity verification"
