from datetime import datetime, timezone

from database.pg_compat import connect
from scraper.normalize import normalize_indian_phone

FIELDS = [
    "business_name", "owner_name", "phone", "phones", "emails",
    "contact_person", "website", "category", "address", "locality",
    "district", "latitude", "longitude", "source", "source_url",
    "source_id", "raw_json"
]


def initialize():
    # Supabase schema already migrated. Do not run SQLite DDL here.
    return None


def initialize_residential():
    # Supabase schema already migrated.
    return None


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
            item["phone"] = normalize_indian_phone(
                item.get("phone") or item.get("phones")
            )

            if not item["phone"]:
                continue

            if not item.get("phones"):
                item["phones"] = item["phone"]

            item["status"] = "Phone Available"
            item["collected_at"] = now

            existing = None

            if item.get("source_id"):
                existing = con.execute(
                    "SELECT id FROM leads WHERE source_id=?",
                    (item["source_id"],)
                ).fetchone()

            if not existing:
                existing = con.execute(
                    """
                    SELECT id FROM leads
                    WHERE LOWER(business_name)=LOWER(?)
                    AND LOWER(COALESCE(locality,''))=LOWER(?)
                    LIMIT 1
                    """,
                    (name, str(item.get("locality") or "").strip())
                ).fetchone()

            if existing:
                con.execute(
                    """
                    UPDATE leads SET
                        phone=COALESCE(phone, ?),
                        phones=COALESCE(phones, ?),
                        emails=COALESCE(emails, ?),
                        website=COALESCE(website, ?),
                        contact_person=COALESCE(contact_person, ?),
                        address=COALESCE(address, ?),
                        source_url=COALESCE(source_url, ?),
                        collected_at=?
                    WHERE id=?
                    """,
                    (
                        item["phone"], item["phones"],
                        item["emails"], item["website"],
                        item["contact_person"], item["address"],
                        item["source_url"], now, existing["id"]
                    )
                )
                continue

            columns = list(item.keys()) + ["collected_at", "status"]
            values = [item[key] for key in item] + [now, item["status"]]
            placeholders = ",".join("?" for _ in columns)

            row = con.execute(
                f"""
                INSERT INTO leads ({','.join(columns)})
                VALUES ({placeholders})
                ON CONFLICT DO NOTHING
                RETURNING id
                """,
                values
            ).fetchone()

            if row:
                added += 1

    return added


def list_leads(categories=None, localities=None, statuses=None,
               stages=None, search=""):
    sql = "SELECT * FROM leads"
    args = []
    clauses = []

    for col, values in (
        ("category", categories),
        ("locality", localities),
        ("status", statuses),
        ("lead_stage", stages)
    ):
        if values:
            clauses.append(
                f"{col} IN ({','.join('?' for _ in values)})"
            )
            args.extend(values)

    if search:
        clauses.append(
            """
            (business_name ILIKE ? OR phone ILIKE ? OR phones ILIKE ?
             OR emails ILIKE ? OR address ILIKE ?)
            """
        )
        args.extend([f"%{search}%"] * 5)

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    sql += " ORDER BY collected_at DESC, LOWER(business_name)"

    with connect() as con:
        return [
            dict(row) for row in con.execute(sql, args).fetchall()
        ]


def localities():
    with connect() as con:
        return [
            row[0] for row in con.execute(
                """
                SELECT DISTINCT locality FROM leads
                WHERE locality IS NOT NULL AND locality!=''
                ORDER BY locality
                """
            ).fetchall()
        ]


def update_lead(lead_id, status, stage, notes):
    with connect() as con:
        con.execute(
            """
            UPDATE leads
            SET status=?, lead_stage=?, notes=?
            WHERE id=?
            """,
            (status, stage, notes, lead_id)
        )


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
    elif roof in (
        "needs verification", "not checked",
        "shared roof / permission needed"
    ):
        score += 10

    prop = str(property_type or "").strip().casefold()
    if prop in (
        "independent house", "villa", "owned", "family-owned"
    ):
        score += 25
    elif prop == "owned floor":
        score += 15

    priority = (
        "High" if score >= 70
        else "Medium" if score >= 40
        else "Low"
    )
    return score, priority


def save_residential_lead(record):
    name = str(record.get("customer_name") or "").strip()
    phone = normalize_indian_phone(record.get("phone"))
    locality = record.get("locality") or ""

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
        locality, record.get("district", ""), record.get("pincode", ""),
        bill, float(record.get("monthly_units") or 0),
        str(record.get("required_kw") or ""), property_type, roof,
        record.get("electricity_consumer_name", ""),
        record.get("source", "Website Enquiry"),
        record.get("source_campaign", ""), 1,
        record.get("consent_note", ""), record.get("stage", "New"),
        record.get("next_followup", ""),
        record.get("site_survey_date", ""),
        float(record.get("quotation_amount") or 0),
        score, priority, record.get("notes", ""), now, now
    ]

    with connect() as con:
        existing = con.execute(
            """
            SELECT id FROM residential_leads
            WHERE phone=? AND locality=?
            ORDER BY id LIMIT 1
            """,
            (phone, locality)
        ).fetchone()

        if existing:
            return existing["id"], False

        placeholders = ",".join("?" for _ in fields)
        row = con.execute(
            f"""
            INSERT INTO residential_leads ({','.join(fields)})
            VALUES ({placeholders})
            RETURNING id
            """,
            values
        ).fetchone()

        if not row:
            existing = con.execute(
                """
                SELECT id FROM residential_leads
                WHERE phone=? AND locality=?
                ORDER BY id LIMIT 1
                """,
                (phone, locality)
            ).fetchone()
            if existing:
                return existing["id"], False
            raise RuntimeError("Residential lead insert failed.")

        return row["id"], True


def list_residential_leads(district=None, priority=None,
                           stage=None, search=""):
    sql = "SELECT * FROM residential_leads"
    clauses = []
    args = []

    for column, value in (
        ("district", district),
        ("priority", priority),
        ("stage", stage)
    ):
        if value:
            clauses.append(f"{column}=?")
            args.append(value)

    if search:
        clauses.append(
            "(customer_name ILIKE ? OR phone ILIKE ? OR locality ILIKE ?)"
        )
        args.extend([f"%{search}%"] * 3)

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    sql += " ORDER BY priority_score DESC, created_at DESC"

    with connect() as con:
        return [
            dict(row) for row in con.execute(sql, args).fetchall()
        ]
