# Exdells-Lead-Scraper

Local Streamlit dashboard for researching publicly listed business leads and referral partners for Exdells India Pvt Ltd around Jaipur, Rajasthan.

## Start

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the local URL printed by Streamlit. Data is stored only in `database/leads.sqlite3`; exports are created when downloaded by the browser.

## Collection and privacy

- OpenStreetMap search uses Nominatim to resolve place names and Overpass to retrieve mapped businesses. Search radius is 12 km from each configured place; add separate villages/towns/tehsils for broader coverage.
- Categories are practical OSM tag mappings and coverage varies. E-Mitra, CSC and local trade listings may be incomplete or uncategorized.
- `sources/public_directory.py` is a conservative helper for explicitly configured HTTPS public directory pages. It checks robots.txt, skips if robots cannot be verified, and has no directory URLs enabled by default. Review site terms, robots rules and applicable law before adding a source; never automate login, CAPTCHA or restricted pages.
- No Google Maps scraping, paid API key, private contact discovery or personal data enrichment is included. Owner names are only imported when explicitly present in a public source (the OSM adapter leaves this blank).
- Public listing is not proof of consent or accuracy. Verify through the listed business channel and follow applicable outreach rules.
- OSM data is available under the Open Database License; attribution is provided in the app.

## Features

- Multi-place and multi-category collection, dashboard filters, search and progress/errors.
- Indian mobile phone normalization, duplicate suppression, source URLs and UTC timestamps.
- Record statuses (Phone Available, Phone Missing, Needs Verification, Verified, Duplicate), lead stages, notes and SQLite persistence.
- Filtered CSV and Excel exports.

Places are entered one per line in the sidebar. `config.py` contains default geography, category mappings, Overpass endpoints and request pacing. Searches are cached for one hour; requests use retries supplied by Requests' transport and alternate Overpass endpoints.

## Limitations

OSM is a community map, not a complete directory. Phone numbers are often absent. This initial version imports business records from OSM and provides a guarded foundation for public directory adapters; it does not crawl arbitrary sites automatically.
