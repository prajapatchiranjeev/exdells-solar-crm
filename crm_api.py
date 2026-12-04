import os
import hmac
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from database.db import connect, initialize, calculate_residential_priority

load_dotenv(".env.crm")

app = FastAPI(title="Exdells Existing CRM Integration API", version="1.0.0")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_integration_schema():
    # Supabase schema and integration_events table are already migrated.
    initialize()


@app.on_event("startup")
def startup():
    ensure_integration_schema()


class WebsiteLead(BaseModel):
    external_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(pattern=r"^[6-9]\d{9}$")
    email: str = ""
    city: str = Field(min_length=1, max_length=120)
    state: str = "Rajasthan"
    customer_type: Literal[
        "Residential", "Commercial", "Housing Society"
    ]
    monthly_bill: float | None = Field(default=None, ge=0)
    capacity: str = ""
    message: str = ""
    source: str = "Website Form"
    utm_source: str = ""
    utm_campaign: str = ""
    contact_consent: bool
    property_type: str = "Not confirmed"
    roof_status: str = "Not checked"


def authorize(authorization: str | None):
    expected = os.environ.get("EXDELLS_CRM_API_TOKEN", "")
    if not expected:
        raise HTTPException(503, "CRM API token is not configured")

    supplied = ""
    if authorization and authorization.startswith("Bearer "):
        supplied = authorization[7:].strip()

    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(401, "Invalid API token")


@app.get("/health")
def health():
    with connect() as con:
        con.execute("SELECT 1").fetchone()
    return {"ok": True, "service": "exdells-crm-api"}


@app.post("/api/integrations/website-leads")
def receive_website_lead(
    lead: WebsiteLead,
    authorization: str | None = Header(default=None),
):
    authorize(authorization)

    if not lead.contact_consent:
        raise HTTPException(400, "Customer contact consent is required")

    ensure_integration_schema()

    with connect() as con:
        # Idempotency: the same website submission must never be inserted twice.
        target = (
            "residential_leads"
            if lead.customer_type == "Residential"
            else "leads"
        )

        existing = con.execute(
            f"SELECT id FROM {target} WHERE external_id=?",
            (lead.external_id,),
        ).fetchone()

        if existing:
            return {
                "ok": True,
                "duplicate": True,
                "crm_table": target,
                "crm_lead_id": existing["id"],
            }

        if lead.customer_type == "Residential":
            # Preserve the CRM's existing phone + locality duplicate rule.
            existing = con.execute(
                """SELECT id FROM residential_leads
                   WHERE phone=? AND locality=? LIMIT 1""",
                (lead.phone, lead.city),
            ).fetchone()

            if existing:
                return {
                    "ok": True,
                    "duplicate": True,
                    "crm_table": target,
                    "crm_lead_id": existing["id"],
                }

            now = utc_now()
            priority_score, priority = calculate_residential_priority(
                lead.monthly_bill or 0, lead.roof_status, lead.property_type
            )
            cur = con.execute("""
                INSERT INTO residential_leads (
                    customer_name, phone, locality, district,
                    monthly_bill, required_kw, property_type, roof_status,
                    source, source_campaign, consent_to_contact,
                    consent_note, stage, priority_score, priority, notes, created_at, updated_at,
                    external_id, email
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, 'New', ?, ?, ?, ?, ?, ?, ?)
            """ + " RETURNING id", (
                lead.name, lead.phone, lead.city, lead.city,
                lead.monthly_bill or 0, lead.capacity,
                lead.property_type, lead.roof_status,
                "Website Form",
                lead.utm_campaign or lead.utm_source,
                "Website contact consent recorded",
                priority_score, priority, lead.message, now, now,
                lead.external_id, lead.email or None,
            ))

        else:
            # Website customer leads are separate from scraped business records.
            cur = con.execute("""
                INSERT INTO leads (
                    business_name, owner_name, phone, category,
                    address, locality, district, source, source_id,
                    collected_at, status, lead_stage, notes,
                    contact_person, lead_segment, external_id, email,
                    contact_consent, consent_note
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, 'Website Form', ?,
                    ?, 'Phone Available', 'New', ?, ?, 'Direct Solar Customers',
                    ?, ?, 1, 'Website contact consent recorded'
                )
            """ + " RETURNING id", (
                lead.name,
                lead.name,
                lead.phone,
                "Housing Society Solar" if lead.customer_type == "Housing Society"
                else "Commercial Solar Customer",
                f"{lead.city}, {lead.state}",
                lead.city,
                lead.city,
                "website:" + lead.external_id,
                utc_now(),
                lead.message,
                lead.name,
                lead.external_id,
                lead.email or None,
            ))

        return {
            "ok": True,
            "duplicate": False,
            "crm_table": target,
            "crm_lead_id": cur.fetchone()["id"],
        }

class IntegrationEvent(BaseModel):
    status: Literal["Success", "Failed", "Rejected"]
    external_id: str = ""
    crm_response: str = ""
    error_message: str = ""
    reason: str = ""
    crm_lead_id: int | None = None
    crm_table: str = ""
    processed_at: str = ""
    failed_at: str = ""
    rejected_at: str = ""


@app.post("/api/integrations/events")
def log_integration_event(
    event: IntegrationEvent,
    authorization: str | None = Header(default=None),
):
    authorize(authorization)

    with connect() as con:
        cur = con.execute("""
            INSERT INTO integration_events (
                status, external_id, crm_response, error_message,
                reason, crm_lead_id, crm_table, processed_at,
                failed_at, rejected_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """ + " RETURNING id", (
            event.status,
            event.external_id or None,
            event.crm_response or None,
            event.error_message or None,
            event.reason or None,
            event.crm_lead_id,
            event.crm_table or None,
            event.processed_at or None,
            event.failed_at or None,
            event.rejected_at or None,
            utc_now(),
        ))

        return {
            "ok": True,
            "event_id": cur.fetchone()["id"],
            "status": event.status,
        }

