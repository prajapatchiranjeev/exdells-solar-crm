import io
import pandas as pd
import streamlit as st

from database.residential_db import (
    STAGES, SOURCES, KW_OPTIONS, initialize_residential,
    add_residential_lead, get_residential_leads, update_residential_lead,
)

st.set_page_config(page_title="Residential Solar CRM | Exdells", page_icon="☀️", layout="wide")

from utils.auth import require_auth
require_auth("2_Residential_Solar_CRM.py")


from utils.ui import apply_branding
apply_branding()
initialize_residential()

st.title("☀️ Residential Solar CRM")
st.caption("Interested homeowners | Jaipur & Rajasthan | 3–10 kW rooftop solar")

rows = get_residential_leads()
qualified = sum(r["stage"] in ("Qualified", "Site Survey", "Quotation Sent", "Negotiation") for r in rows)
won = sum(r["stage"] == "Won" for r in rows)
consented = sum(bool(r["consent_to_contact"]) for r in rows)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Residential enquiries", len(rows))
m2.metric("Contact consent recorded", consented)
m3.metric("Qualified / active", qualified)
m4.metric("Won", won)

st.divider()
left, right = st.columns([1.05, 1.4], gap="large")
with left:
    st.subheader("Add homeowner enquiry")
    with st.form("add_residential_lead", clear_on_submit=True):
        customer_name = st.text_input("Customer name *")
        phone = st.text_input("Mobile number *", placeholder="10-digit mobile number")
        alternate_phone = st.text_input("Alternate mobile (optional)")
        locality = st.text_input("Area / locality *", placeholder="e.g. Mansarovar, Jaipur")
        c1, c2 = st.columns(2)
        district = c1.text_input("District", value="Jaipur")
        pincode = c2.text_input("PIN code")
        monthly_bill = st.number_input("Average monthly electricity bill (₹)", min_value=0, max_value=1000000, step=500, value=0)
        required_kw = st.selectbox("Solar capacity required", KW_OPTIONS)
        property_type = st.selectbox("Property ownership", ["Owned", "Family-owned", "Rented", "Society / common area", "Not confirmed"])
        roof_status = st.selectbox("Roof availability", ["Own usable roof", "Shared roof / permission needed", "No roof", "Not checked"])
        electricity_consumer_name = st.text_input("Name on electricity bill (optional)")
        source = st.selectbox("Lead source", SOURCES)
        source_campaign = st.text_input("Campaign / referral partner (optional)")
        consent = st.checkbox("Customer has agreed to be contacted by Exdells about solar enquiry *")
        consent_note = st.text_input("Consent proof / date / form reference (optional)")
        notes = st.text_area("Initial requirement / notes")
        submitted = st.form_submit_button("Save residential enquiry", type="primary", use_container_width=True)
        if submitted:
            digits = "".join(ch for ch in phone if ch.isdigit())
            if not customer_name.strip() or not locality.strip() or len(digits[-10:]) != 10 or not consent:
                st.error("Customer name, locality, valid 10-digit mobile and contact consent are required.")
            else:
                data = {
                    "customer_name": customer_name.strip(), "phone": digits[-10:],
                    "alternate_phone": alternate_phone.strip() or None,
                    "locality": locality.strip(), "district": district.strip() or "Jaipur",
                    "pincode": pincode.strip() or None, "monthly_bill": monthly_bill or None,
                    "required_kw": required_kw, "property_type": property_type,
                    "roof_status": roof_status, "electricity_consumer_name": electricity_consumer_name.strip() or None,
                    "source": source, "source_campaign": source_campaign.strip() or None,
                    "consent_to_contact": 1, "consent_note": consent_note.strip() or None,
                    "stage": "New", "next_followup": None, "site_survey_date": None,
                    "quotation_amount": None, "notes": notes.strip(),
                }
                new_id, duplicate_id = add_residential_lead(data)
                if duplicate_id:
                    st.warning(f"Possible duplicate: same phone and locality already exists as lead #{duplicate_id}. Existing record was not changed.")
                else:
                    st.success(f"Residential enquiry saved. Lead ID: #{new_id}")
                    st.rerun()

with right:
    st.subheader("Residential lead pipeline")
    search = st.text_input("Search customer, mobile, locality or campaign")
    selected_stages = st.multiselect("Filter stages", STAGES, default=STAGES)
    filtered = get_residential_leads(search=search, stages=selected_stages)
    if filtered:
        display = pd.DataFrame(filtered)
        cols = ["id", "customer_name", "phone", "locality", "monthly_bill", "required_kw", "source", "stage", "consent_to_contact"]
        display = display[cols].rename(columns={"id":"ID", "customer_name":"Customer", "phone":"Mobile", "locality":"Area", "monthly_bill":"Monthly bill ₹", "required_kw":"kW", "source":"Source", "stage":"Stage", "consent_to_contact":"Consent"})
        st.dataframe(display, use_container_width=True, hide_index=True)
        csv_bytes = display.to_csv(index=False).encode("utf-8-sig")
        st.download_button("Export residential leads CSV", csv_bytes, "exdells_residential_leads.csv", "text/csv")
    else:
        st.info("No residential enquiries yet. Add a consented homeowner enquiry to start the pipeline.")

st.divider()
st.subheader("Update follow-up / sales progress")
all_rows = get_residential_leads()
if all_rows:
    labels = {f"#{r['id']} | {r['customer_name']} | {r['phone']} | {r['locality']}": r for r in all_rows}
    chosen = st.selectbox("Select residential lead", list(labels))
    rec = labels[chosen]
    with st.form("update_residential_lead"):
        a, b = st.columns(2)
        stage = a.selectbox("Sales stage", STAGES, index=STAGES.index(rec["stage"]) if rec["stage"] in STAGES else 0)
        next_followup = b.text_input("Next follow-up date (YYYY-MM-DD)", value=rec["next_followup"] or "")
        survey = st.text_input("Site survey date (YYYY-MM-DD)", value=rec["site_survey_date"] or "")
        quotation = st.number_input("Quotation amount (₹)", min_value=0, step=1000, value=int(rec["quotation_amount"] or 0))
        notes = st.text_area("Notes", value=rec["notes"] or "")
        if st.form_submit_button("Update sales progress", type="primary"):
            update_residential_lead(rec["id"], stage, next_followup, survey, quotation or None, notes)
            st.success("Residential lead updated.")
            st.rerun()
else:
    st.caption("Follow-up controls will appear after the first residential enquiry is saved.")

st.caption("Use only customer enquiries and referrals where the homeowner has agreed to be contacted. Public map data is for area research, not proof of purchase interest or permission to contact.")
