import sqlite3
from datetime import datetime, timezone

from config import DB_PATH, DATA_DIR
from scraper.normalize import normalize_indian_phone

FIELDS = [
    "business_name", "owner_name", "phone", "phones", "emails",
    "contact_person", "website", "category", "address", "locality",
    "district", "latitude", "longitude", "source", "source_url",
    "source_id", "raw_json"
]

NEW_COLUMNS = {
    "phones": "TEXT",
    "emails": "TEXT",
    "contact_person": "TEXT",
    "website": "TEXT",
    "latitude": "REAL",
    "longitude": "REAL",
}


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def initialize():
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS leads (
          id INTEGER PRIMARY KEY,
          business_name TEXT,
          owner_name TEXT,
          phone TEXT,
          category TEXT NOT NULL,
          address TEXT,
          locality TEXT,
          district TEXT,
          source TEXT NOT NULL,
          source_url TEXT,
          source_id TEXT UNIQUE,
          raw_json TEXT,
          collected_at TEXT NOT NULL,
          status TEXT NOT NULL,
          lead_stage TEXT NOT NULL DEFAULT 'New',
          notes TEXT NOT NULL DEFAULT '',
          duplicate_of INTEGER REFERENCES leads(id),
          UNIQUE(phone, business_name, locality)
        );
        """)

        existing = {
            row["name"]
            for row in con.execute("PRAGMA table_info(leads)")
        }

        for column, definition in NEW_COLUMNS.items():
            if column not in existing:
                con.execute(
                    f"ALTER TABLE leads ADD COLUMN {column} {definition}"
                )

        con.executescript("""
        CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads(phone);
        CREATE INDEX IF NOT EXISTS idx_leads_category ON leads(category);
        CREATE INDEX IF NOT EXISTS idx_leads_locality ON leads(locality);
        CREATE INDEX IF NOT EXISTS idx_leads_source ON leads(source);
        """)

    initialize_residential()


def upsert_records(records):
    added = 0
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with connect() as con:
        for record in records:
            item = {key: record.get(key) for key in FIELDS}

            name = str(item.get("business_name") or "").strip()
            if not name:
                continue

            item["business_name"] = name
            # Accept only records with a valid Indian mobile number.
            # Fall back to the phones field when the primary phone is empty.
            item["phone"] = normalize_indian_phone(
                item.get("phone") or item.get("phones")
            )

            # Skip invalid/missing numbers BEFORE duplicate lookup or update.
            if not item["phone"]:
                continue

            if not item.get("phones"):
                item["phones"] = item["phone"]

            item["status"] = (
                "Phone Available" if item["phone"] else "Phone Missing"
            )
            item["collected_at"] = now

            existing = None

            if item.get("source_id"):
                existing = con.execute(
                    "SELECT id FROM leads WHERE source_id=?",
                    (item["source_id"],)
                ).fetchone()

            if not existing:
                existing = con.execute(
                    """SELECT id FROM leads
                       WHERE business_name=? COLLATE NOCASE
                       AND COALESCE(locality, '')=? COLLATE NOCASE
                       LIMIT 1""",
                    (
                        name,
                        str(item.get("locality") or "").strip()
                    )
                ).fetchone()

            if existing:
                con.execute(
                    """UPDATE leads SET
                       phone=COALESCE(phone, ?),
                       phones=COALESCE(phones, ?),
                       emails=COALESCE(emails, ?),
                       website=COALESCE(website, ?),
                       contact_person=COALESCE(contact_person, ?),
                       address=COALESCE(address, ?),
                       source_url=COALESCE(source_url, ?),
                       collected_at=?
                       WHERE id=?""",
                    (
                        item.get("phone"), item.get("phones"),
                        item.get("emails"), item.get("website"),
                        item.get("contact_person"), item.get("address"),
                        item.get("source_url"), now, existing["id"]
                    )
                )
                continue

            columns = list(item.keys()) + ["collected_at", "status"]
            values = [item[key] for key in item] + [now, item["status"]]

            try:
                con.execute(
                    f"""INSERT INTO leads ({','.join(columns)})
                    VALUES ({','.join('?' for _ in columns)})""",
                    values
                )
                added += 1
            except sqlite3.IntegrityError:
                continue

    return added


def list_leads(categories=None, localities=None, statuses=None, stages=None, search=""):
    sql, args, clauses = "SELECT * FROM leads", [], []

    for col, values in (
        ("category", categories), ("locality", localities),
        ("status", statuses), ("lead_stage", stages)
    ):
        if values:
            clauses.append(f"{col} IN ({','.join('?' for _ in values)})")
            args.extend(values)

    if search:
        clauses.append(
            "(business_name LIKE ? OR phone LIKE ? OR phones LIKE ? "
            "OR emails LIKE ? OR address LIKE ?)"
        )
        args.extend([f"%{search}%"] * 5)

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    sql += " ORDER BY collected_at DESC, business_name COLLATE NOCASE"

    with connect() as con:
        return [dict(row) for row in con.execute(sql, args).fetchall()]


def localities():
    with connect() as con:
        return [
            row[0] for row in con.execute(
                "SELECT DISTINCT locality FROM leads "
                "WHERE locality IS NOT NULL AND locality!='' ORDER BY locality"
            )
        ]


def update_lead(lead_id, status, stage, notes):
    with connect() as con:
        con.execute(
            "UPDATE leads SET status=?, lead_stage=?, notes=? WHERE id=?",
            (status, stage, notes, lead_id)
        )


# ---------------- RESIDENTIAL SOLAR LEADS ----------------

def initialize_residential():
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS residential_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                alternate_phone TEXT DEFAULT '',
                locality TEXT DEFAULT '',
                district TEXT DEFAULT '',
                pincode TEXT DEFAULT '',
                monthly_bill REAL DEFAULT 0,
                monthly_units REAL DEFAULT 0,
                required_kw TEXT DEFAULT '',
                property_type TEXT DEFAULT '',
                roof_status TEXT DEFAULT '',
                electricity_consumer_name TEXT DEFAULT '',
                source TEXT DEFAULT '',
                source_campaign TEXT DEFAULT '',
                consent_to_contact INTEGER NOT NULL DEFAULT 0,
                consent_note TEXT DEFAULT '',
                stage TEXT NOT NULL DEFAULT 'New',
                next_followup TEXT DEFAULT '',
                site_survey_date TEXT DEFAULT '',
                quotation_amount REAL DEFAULT 0,
                priority_score INTEGER DEFAULT 0,
                priority TEXT DEFAULT 'Low',
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(phone, locality)
            )
        """)

        existing = {
            row["name"]
            for row in con.execute("PRAGMA table_info(residential_leads)")
        }

        missing_columns = {
            "monthly_units": "REAL DEFAULT 0",
            "priority_score": "INTEGER DEFAULT 0",
            "priority": "TEXT DEFAULT 'Low'",
        }

        for column, definition in missing_columns.items():
            if column not in existing:
                con.execute(
                    f"ALTER TABLE residential_leads ADD COLUMN {column} {definition}"
                )

        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_residential_phone
            ON residential_leads(phone)
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_residential_district
            ON residential_leads(district)
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_residential_priority
            ON residential_leads(priority)
        """)


def calculate_residential_priority(monthly_bill, roof_status, property_type):
    bill = float(monthly_bill or 0)
    score = 0

    if bill >= 8000:
        score += 50
    elif bill >= 5000:
        score += 40
    elif bill >= 3000:
        score += 30
    elif bill >= 1500:
        score += 15

    roof = str(roof_status or "").strip().casefold()
    if roof in ("available", "own usable roof"):
        score += 25
    elif roof in ("needs verification", "not checked",
                  "shared roof / permission needed"):
        score += 10

    prop = str(property_type or "").strip().casefold()
    if prop in ("independent house", "villa", "owned", "family-owned"):
        score += 25
    elif prop in ("owned floor",):
        score += 15

    priority = "High" if score >= 70 else "Medium" if score >= 40 else "Low"
    return score, priority


def save_residential_lead(record):
    from scraper.normalize import normalize_indian_phone

    name = str(record.get("customer_name") or "").strip()
    phone = normalize_indian_phone(record.get("phone"))

    if not name:
        raise ValueError("Customer name is required.")

    if not phone:
        raise ValueError("A valid Indian mobile number is required.")

    if not record.get("consent_to_contact"):
        raise ValueError("Customer consent to contact is required.")

    bill = max(0, float(record.get("monthly_bill") or 0))
    roof = record.get("roof_status") or ""
    property_type = record.get("property_type") or ""

    score, priority = calculate_residential_priority(
        bill, roof, property_type
    )

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    fields = [
        "customer_name", "phone", "alternate_phone", "locality",
        "district", "pincode", "monthly_bill", "monthly_units",
        "required_kw", "property_type", "roof_status",
        "electricity_consumer_name", "source", "source_campaign",
        "consent_to_contact", "consent_note", "stage",
        "next_followup", "site_survey_date", "quotation_amount",
        "priority_score", "priority", "notes", "created_at", "updated_at"
    ]

    values = [
        name, phone, record.get("alternate_phone", ""),
        record.get("locality", ""), record.get("district", ""),
        record.get("pincode", ""), bill,
        float(record.get("monthly_units") or 0),
        str(record.get("required_kw") or ""),
        property_type, roof,
        record.get("electricity_consumer_name", ""),
        record.get("source", "Website Enquiry"),
        record.get("source_campaign", ""),
        1, record.get("consent_note", ""),
        record.get("stage", "New"),
        record.get("next_followup", ""),
        record.get("site_survey_date", ""),
        float(record.get("quotation_amount") or 0),
        score, priority, record.get("notes", ""), now, now
    ]

    with connect() as con:
        existing = con.execute(
            "SELECT id FROM residential_leads WHERE phone=? AND locality=?",
            (phone, record.get("locality", ""))
        ).fetchone()

        if existing:
            return existing["id"], False

        cur = con.execute(
            f"INSERT INTO residential_leads ({','.join(fields)}) "
            f"VALUES ({','.join('?' for _ in fields)})",
            values
        )
        return cur.lastrowid, True


def list_residential_leads(district=None, priority=None, stage=None, search=""):
    sql = "SELECT * FROM residential_leads"
    clauses = []
    args = []

    for column, value in (
        ("district", district), ("priority", priority), ("stage", stage)
    ):
        if value:
            clauses.append(f"{column}=?")
            args.append(value)

    if search:
        clauses.append("(customer_name LIKE ? OR phone LIKE ? OR locality LIKE ?)")
        args.extend([f"%{search}%"] * 3)

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    sql += " ORDER BY priority_score DESC, created_at DESC"

    with connect() as con:
        return [dict(row) for row in con.execute(sql, args).fetchall()]
