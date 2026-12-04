import re
import json
import hashlib
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
from config import USER_AGENT
from utils.net import get
from scraper.normalize import normalize_indian_phone

SIA_PAGES = {
    "Building Material": (
        "https://www.siajaipur.com/advertise.php?cname=Building+Material&uid=2472332",
        "Building material suppliers",
    ),
    "Electronic / Electrical": (
        "https://www.siajaipur.com/advertise.php?cname=Electronic+%2F+Electrical&uid=7731174",
        "Electrical shops",
    ),
    "Engineering / Glass / Hardware": (
        "https://www.siajaipur.com/advertise.php?cname=Engineering+%2F+Glass+%2F+Hardware&uid=5422622",
        "Hardware shops",
    ),
}

def _allowed(url):
    from urllib.parse import urlparse
    p = urlparse(url)
    robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
    response = get(robots_url)
    if response.status_code != 200:
        raise PermissionError("Could not confirm robots.txt permission")

    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    return parser.can_fetch(USER_AGENT, url)

def _first_phone(text):
    candidates = re.findall(
        r'(?<!\d)(?:\+91[\s-]*)?(?:0[\s-]*)?[6-9](?:[\s-]*\d){9}(?!\d)',
        text
    )
    for candidate in candidates:
        number = normalize_indian_phone(candidate)
        if number:
            return number
    return None

def search_sia():
    records = []
    errors = []

    for label, (url, category) in SIA_PAGES.items():
        try:
            if not _allowed(url):
                raise PermissionError("robots.txt disallows this directory page")

            response = get(url)
            soup = BeautifulSoup(response.text, "html.parser")

            for table in soup.find_all("table"):
                for tr in table.find_all("tr"):
                    cells = tr.find_all("td", recursive=False)
                    if len(cells) < 3:
                        continue

                    company_cell = cells[1] if len(cells) > 1 else None
                    contact_cell = cells[2] if len(cells) > 2 else None
                    address_cell = cells[3] if len(cells) > 3 else None

                    if not company_cell or not contact_cell:
                        continue

                    name_tag = company_cell.find(["h1", "h2", "h3", "h4", "h5", "strong"])
                    name = name_tag.get_text(" ", strip=True) if name_tag else ""
                    if not name:
                        name = company_cell.get_text(" ", strip=True).split(" Our Product")[0].strip()

                    contact_text = contact_cell.get_text(" ", strip=True)
                    address_text = address_cell.get_text(" ", strip=True) if address_cell else ""

                    if not name or len(name) < 2:
                        continue

                    # Keep Jaipur/Sitapura member listings; exclude unrelated foreign rows.
                    if not re.search(r'jaipur|sitapura|rajasthan|3020\d{2}', address_text, re.I):
                        continue

                    phone = _first_phone(contact_text)
                    person_match = re.search(r'Person\s*:\s*(.*?)(?=Mobile\s*:|Email\s*:|Website\s*:|$)', contact_text, re.I)
                    owner = person_match.group(1).strip(" ,") if person_match else None

                    source_id = "sia:" + hashlib.sha256(
                        f"{name.casefold()}|{category}|{address_text.casefold()}".encode("utf-8")
                    ).hexdigest()[:24]

                    records.append({
                        "business_name": name,
                        "owner_name": owner,
                        "phone": phone,
                        "category": category,
                        "address": address_text or None,
                        "locality": "Sitapura, Jaipur",
                        "district": "Jaipur",
                        "source": "Sitapura Industries Association",
                        "source_url": url,
                        "source_id": source_id,
                        "raw_json": json.dumps({
                            "directory_category": label,
                            "contact_details": contact_text,
                            "address_details": address_text,
                        }, ensure_ascii=False),
                    })

        except Exception as exc:
            errors.append(f"{label}: {str(exc)[:200]}")

    return records, errors
