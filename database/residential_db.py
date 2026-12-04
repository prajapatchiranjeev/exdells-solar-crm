from datetime import datetime, timezone

from database.db import (
    connect,
    initialize_residential as _initialize,
    save_residential_lead as _save,
    list_residential_leads as _list,
)

STAGES = [
    "New", "Contacted", "Qualified", "Site Survey",
    "Quotation Sent", "Negotiation", "Won", "Lost", "Follow-up"
]

SOURCES = [
    "Meta Lead Ads", "Google Ads", "Website Form", "WhatsApp",
    "Referral", "Phone Call", "Walk-in", "Electrician",
    "E-Mitra / CSC", "Other"
]

KW_OPTIONS = ["3 kW", "5 kW", "6 kW", "8 kW", "10 kW", "Other / Not sure"]


def initialize_residential():
    _initialize()


def add_residential_lead(data):
    lead_id, inserted = _save(data)

    if inserted:
        return lead_id, None

    return None, lead_id


def get_residential_leads(search="", stages=None, localities=None):
    rows = _list(search=search)

    if stages:
        allowed = set(stages)
        rows = [r for r in rows if r.get("stage") in allowed]

    if localities:
        allowed = {str(x).casefold() for x in localities}
        rows = [
            r for r in rows
            if str(r.get("locality") or "").casefold() in allowed
        ]

    return rows


def update_residential_lead(
    lead_id, stage, next_followup, site_survey_date,
    quotation_amount, notes
):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with connect() as con:
        con.execute(
            """UPDATE residential_leads
               SET stage=?, next_followup=?, site_survey_date=?,
                   quotation_amount=?, notes=?, updated_at=?
               WHERE id=?""",
            (
                stage, next_followup or None,
                site_survey_date or None, quotation_amount,
                notes or "", now, lead_id
            )
        )
