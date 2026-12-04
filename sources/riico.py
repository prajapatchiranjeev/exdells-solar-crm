import re
import json
import hashlib
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from config import USER_AGENT
from utils.net import get


RIICO_URL = "https://riico.rajasthan.gov.in/Directory.aspx"


def _allowed(url):
    parts = urlparse(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    response = get(robots_url)

    if response.status_code != 200:
        raise PermissionError("RIICO robots.txt permission could not be confirmed")

    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    return parser.can_fetch(USER_AGENT, url)


def _clean_email(value):
    value = value.strip()
    value = re.sub(r"\s*\[at\]\s*", "@", value, flags=re.I)
    value = re.sub(r"\s*\[dot\]\s*", ".", value, flags=re.I)
    return value if "@" in value and "." in value.split("@")[-1] else None


def _clean_phone(value):
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 10 and digits[0] in "6789":
        return "+91" + digits
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits
    return None


def search_riico():
    if not _allowed(RIICO_URL):
        raise PermissionError("RIICO directory is disallowed by robots.txt")

    response = get(RIICO_URL)
    soup = BeautifulSoup(response.text, "html.parser")
    tables = soup.find_all("table")

    records = []
    errors = []

    # Locate the regional Unit Offices table by its column headers.
    target_table = None
    for table in tables:
        headers = [
            cell.get_text(" ", strip=True).casefold()
            for cell in table.find_all("th")
        ]
        if "name of unit" in headers and "mobile no." in headers:
            target_table = table
            break

    if target_table is None:
        raise ValueError("RIICO Unit Offices table was not found; page structure may have changed")

    for row in target_table.find_all("tr"):
        cells = row.find_all(["td", "th"], recursive=False)
        if len(cells) < 6:
            continue

        values = [cell.get_text(" ", strip=True) for cell in cells]
        unit, officer, designation, mobile, email_text = (
            values[1], values[2], values[3], values[4], values[5]
        )

        if not unit or unit.casefold() == "name of unit":
            continue

        phone = _clean_phone(mobile)
        email = _clean_email(email_text)

        source_id = "riico-unit:" + hashlib.sha256(
            f"{unit.casefold()}|{officer.casefold()}|{mobile}".encode("utf-8")
        ).hexdigest()[:24]

        records.append({
            "business_name": f"RIICO Unit Office - {unit}",
            "owner_name": None,
            "contact_person": officer or None,
            "phone": phone,
            "phones": phone,
            "emails": email,
            "category": "RIICO Industrial Office Contacts",
            "address": f"RIICO regional unit office: {unit}",
            "locality": unit,
            "district": None,
            "source": "RIICO Official Directory",
            "source_url": RIICO_URL,
            "source_id": source_id,
            "raw_json": json.dumps({
                "unit": unit,
                "officer": officer,
                "designation": designation,
                "public_mobile": mobile,
                "public_email": email_text,
                "record_type": "official regional office contact"
            }, ensure_ascii=False)
        })

    return records, errors
