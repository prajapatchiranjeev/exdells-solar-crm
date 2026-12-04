import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

SOURCES = [
    "https://foundation.rajasthan.gov.in/TradeDirectory.aspx",
    "https://forti.in/contact/",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ExdellsLeadResearch/1.0)"
}

def extract_mobiles(text):
    pattern = r"(?<!\d)(?:\+?91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\d)"
    found = set()

    for value in re.findall(pattern, text or ""):
        digits = re.sub(r"\D", "", value)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if len(digits) == 10 and digits[0] in "6789":
            found.add(digits)

    return sorted(found)

def extract_emails(text):
    return sorted(set(re.findall(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        text or ""
    )))

def fetch_page(url):
    response = requests.get(url, headers=HEADERS, timeout=25)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")

def collect_trade_associations():
    records = []
    errors = []

    for url in SOURCES:
        try:
            soup = fetch_page(url)
            page_text = soup.get_text(" ", strip=True)

            mobiles = extract_mobiles(page_text)
            emails = extract_emails(page_text)

            title = soup.title.get_text(" ", strip=True) if soup.title else url

            if mobiles or emails:
                records.append({
                    "business_name": title[:180],
                    "owner_name": "",
                    "phone": mobiles[0] if mobiles else "",
                    "phones": ", ".join(mobiles),
                    "emails": ", ".join(emails),
                    "category": "Trade Association Contact",
                    "address": "",
                    "locality": "",
                    "district": "",
                    "source": "Public Trade Association Directory",
                    "source_url": url,
                    "website": url,
                    "status": "pending",
                    "notes": "Public association contact; not an industrial customer lead."
                })

            for link in soup.find_all("a", href=True):
                href = link["href"].strip()
                if href.startswith("mailto:"):
                    email = href.replace("mailto:", "").split("?")[0]
                    if "@" in email and email not in emails:
                        emails.append(email)

        except Exception as exc:
            errors.append(f"{url}: {exc}")

    return records, errors
