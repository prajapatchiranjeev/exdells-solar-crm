import hashlib
import re
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from config import USER_AGENT
from utils.net import get
from scraper.normalize import normalize_indian_phone


DIRECTORIES = {
    "JIA Jodhpur": {
        "url": "https://www.jiajodhpur.in/ordinary-members/",
        "city": "Jodhpur",
        "kind": "jia",
    },
    "MIA Jodhpur": {
        "url": "https://www.miajodhpur.in/Life-Members",
        "city": "Jodhpur",
        "kind": "mia",
    },
}


def permitted_page(url):
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    response = get(robots_url, timeout=25)
    if response.status_code != 200:
        raise PermissionError("Could not verify robots.txt")

    parser = RobotFileParser()
    parser.parse(response.text.splitlines())

    if not parser.can_fetch(USER_AGENT, url):
        raise PermissionError("robots.txt disallows this page")


def clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def extract_phones(text):
    candidates = re.findall(
        r"(?<!\d)(?:\+?91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\d)",
        text or ""
    )
    found = []
    for candidate in candidates:
        number = normalize_indian_phone(candidate)
        if number and number not in found:
            found.append(number)
    return found


def extract_emails(text):
    found = re.findall(
        r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}",
        text or "",
        flags=re.I
    )
    return list(dict.fromkeys(x.lower() for x in found))


def classify_sector(sector, nature=""):
    value = f"{sector} {nature}".casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()

    groups = [
        ("Electrical shops", [
            "electrical", "electricware", "electronic panel",
            "electrical panel", "cable", "transformer",
            "solar", "battery"
        ]),
        ("Building material suppliers", [
            "cement", "paver block", "stone", "sand stone",
            "marble", "granite", "tile", "tiles", "brick",
            "lime", "sanitary", "building material",
            "refractory", "refractories", "emery stone"
        ]),
        ("Hardware shops", [
            "hardware", "steel", "stainless steel", "iron",
            "pipe fitting", "fabrication", "metal", "foundry",
            "bearing", "machinery", "spare parts"
        ]),
        ("Agriculture equipment shops", [
            "agro", "agriculture", "agricultural",
            "flour mill", "flour mills", "dal mill", "dal mills",
            "food processing", "jeera", "irrigation",
            "farm", "water supplies"
        ]),
        ("Dairy businesses", [
            "dairy", "milk", "chilling plant"
        ]),
        ("Architects and builders", [
            "architect", "builder", "construction",
            "contractor", "real estate", "property developer"
        ]),
        ("Commercial businesses", [
            "hotel", "hospital", "school", "college",
            "educational institute", "restaurant",
            "warehouse", "ware housing", "logistics",
            "in land container depot"
        ]),
    ]

    for category, keywords in groups:
        for keyword in keywords:
            # Whole-word / phrase matching prevents "tile" matching "textile".
            pattern = r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])"
            if re.search(pattern, value):
                return category

    return "Industrial businesses"

def make_record(
    name, sector, address, contact_person, phone_text, email_text,
    city, source, url
):
    name = clean(name)
    if not name or len(name) < 2:
        return None

    phones = extract_phones(
        " ".join([contact_person or "", phone_text or ""])
    )
    emails = extract_emails(email_text or "")

    source_id = "directory:" + hashlib.sha256(
        f"{source}|{name.casefold()}|{clean(address).casefold()}".encode()
    ).hexdigest()[:24]

    return {
        "business_name": name,
        "owner_name": clean(contact_person) or None,
        "contact_person": clean(contact_person) or None,
        "phone": phones[0] if phones else None,
        "phones": ", ".join(phones) if phones else None,
        "emails": ", ".join(emails) if emails else None,
        "website": None,
        "category": classify_sector(sector),
        "address": clean(address) or None,
        "locality": city,
        "district": city,
        "latitude": None,
        "longitude": None,
        "source": source,
        "source_url": url,
        "source_id": source_id,
        "raw_json": None,
    }


def parse_jia(soup, url):
    records = []

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue

        header = [
            clean(cell.get_text(" ", strip=True)).casefold()
            for cell in rows[0].find_all(["th", "td"])
        ]

        if not any("sector" in h for h in header):
            continue

        for row in rows[1:]:
            cells = [
                clean(cell.get_text(" ", strip=True))
                for cell in row.find_all(["td", "th"])
            ]
            if len(cells) < 10:
                continue

            record = make_record(
                name=cells[0],
                sector=cells[1],
                address=cells[2],
                contact_person=" ".join([cells[5], cells[6]]),
                phone_text=cells[5] + " " + cells[6] + " " + cells[7],
                email_text=cells[9],
                city="Jodhpur",
                source="Jodhpur Industries Association",
                url=url,
            )
            if record:
                records.append(record)

    return records


def parse_mia(soup, url):
    records = []

    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = [
                clean(cell.get_text(" ", strip=True))
                for cell in row.find_all(["td", "th"])
            ]

            # Expected columns: Sr. No., Company, Name, Product/Industry, Contact
            if len(cells) < 5 or not cells[0].isdigit():
                continue

            record = make_record(
                name=cells[1],
                sector=cells[3],
                address="Jodhpur, Rajasthan",
                contact_person=cells[2],
                phone_text=cells[4],
                email_text="",
                city="Jodhpur",
                source="Marudhara Industries Association",
                url=url,
            )
            if record:
                records.append(record)

    return records


def search_rajasthan_directories():
    all_records = []
    errors = []

    for source, info in DIRECTORIES.items():
        url = info["url"]

        try:
            permitted_page(url)
            response = get(url, timeout=45)
            soup = BeautifulSoup(response.text, "html.parser")

            if info["kind"] == "jia":
                records = parse_jia(soup, url)
            else:
                records = parse_mia(soup, url)

            all_records.extend(records)

        except Exception as exc:
            errors.append(f"{source}: {str(exc)[:250]}")

    # Keep only records with a business name.
    unique = {}
    for record in all_records:
        unique[record["source_id"]] = record

    return list(unique.values()), errors
