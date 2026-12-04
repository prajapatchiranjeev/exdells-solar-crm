import io
import json
import hashlib
import pandas as pd
from scraper.normalize import normalize_indian_phone
import streamlit as st


from config import CATEGORIES, DEFAULT_PLACES, AREA_CLUSTERS, LEAD_SEGMENTS, LEAD_STAGES, RECORD_STATUSES
from pathlib import Path
from database.db import (
    initialize, list_leads, localities, update_lead, upsert_records,
    save_residential_lead, list_residential_leads
)
from sources.osm import search_osm
from sources.sia import search_sia
from sources.riico import search_riico
from sources.riico_allottees import discover_riico_units, search_multiple_riico_units
from sources.trade_associations import collect_trade_associations
from sources.cgst_associations import search_cgst_associations

st.set_page_config(
    page_title="Exdells Lead Generator",
    page_icon="☀️",
    layout="wide"
)

from utils.auth import require_auth
require_auth("app.py")


from utils.ui import apply_branding
apply_branding()

initialize()

if "pending_records" not in st.session_state:
    st.session_state.pending_records = []

st.title("☀️ Exdells Lead Generator")
st.caption("Public business discovery and solar referral research | Rajasthan")

# ---------------- CSV IMPORT ----------------

def prepare_csv_records(uploaded_file):
    df = pd.read_csv(uploaded_file, dtype=str).fillna("")
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    aliases = {
        "business_name": ["business_name", "business", "name", "company_name", "kiosk_name"],
        "phone": ["phone", "mobile", "contact", "contact_number", "telephone"],
        "category": ["category", "business_category", "type"],
        "address": ["address", "full_address"],
        "locality": ["locality", "area", "village", "town", "city"],
        "district": ["district"],
        "source_url": ["source_url", "url", "website", "listing_url"],
        "owner_name": ["owner_name", "owner"],
    }

    def get_value(row, field):
        for alias in aliases[field]:
            if alias in row.index and str(row[alias]).strip():
                return str(row[alias]).strip()
        return None

    records = []
    skipped = 0

    for _, row in df.iterrows():
        name = get_value(row, "business_name")
        category = get_value(row, "category")

        if not name or not category:
            skipped += 1
            continue

        matched_category = next(
            (c for c in CATEGORIES if c.casefold() == category.casefold()),
            None
        )

        if not matched_category:
            skipped += 1
            continue

        phone = get_value(row, "phone")
        address = get_value(row, "address")
        locality = get_value(row, "locality") or "Not specified"
        district = get_value(row, "district") or "Not specified"
        source_url = get_value(row, "source_url")
        owner = get_value(row, "owner_name")

        unique_text = "|".join([
            name.casefold(), matched_category.casefold(),
            locality.casefold(), phone or ""
        ])
        source_id = "csv:" + hashlib.sha256(
            unique_text.encode("utf-8")
        ).hexdigest()[:24]

        records.append({
            "business_name": name,
            "owner_name": owner,
            "phone": phone,
            "category": matched_category,
            "address": address,
            "locality": locality,
            "district": district,
            "source": "Public CSV Import",
            "source_url": source_url,
            "source_id": source_id,
            "raw_json": json.dumps(row.to_dict(), ensure_ascii=False)
        })

    return records, skipped


# ---------------- SIDEBAR ----------------

with st.sidebar:
    st.header("Lead discovery")

    # ---------------- RAJASTHAN LGD GEOGRAPHY SELECTOR ----------------
    st.markdown("### Rajasthan Area Selection")

    @st.cache_data
    def load_lgd_csv(filename):
        path = Path(__file__).resolve().parent / "data" / "lgd" / filename
        return pd.read_csv(path, dtype=str).fillna("")

    district_df = load_lgd_csv("rajasthan_district_master.csv")
    tehsil_df = load_lgd_csv("rajasthan_tehsil_master.csv")
    block_df = load_lgd_csv("rajasthan_block_master.csv")
    village_df = load_lgd_csv("rajasthan_villages_unique.csv")

    district_options = district_df.sort_values("district_name")["district_name"].tolist()
    default_district = district_options.index("Jaipur") if "Jaipur" in district_options else 0

    selected_district = st.selectbox(
        "District",
        district_options,
        index=default_district,
        key="lgd_district"
    )

    district_row = district_df[district_df["district_name"] == selected_district].iloc[0]
    selected_district_code = district_row["district_code"]

    tehsil_options_df = tehsil_df[
        tehsil_df["district_code"] == selected_district_code
    ].sort_values("subdistrict_name")

    tehsil_options = ["All tehsils"] + tehsil_options_df["subdistrict_name"].tolist()

    selected_tehsil = st.selectbox(
        "Tehsil",
        tehsil_options,
        key="lgd_tehsil"
    )

    block_options_df = block_df[
        block_df["district_code"] == selected_district_code
    ].sort_values("block_name")

    block_options = ["All blocks"] + block_options_df["block_name"].tolist()

    selected_block = st.selectbox(
        "Block (separate administrative unit)",
        block_options,
        key="lgd_block"
    )

    selected_village = "All villages"
    selected_tehsil_code = None

    if selected_tehsil != "All tehsils":
        tehsil_row = tehsil_options_df[
            tehsil_options_df["subdistrict_name"] == selected_tehsil
        ].iloc[0]
        selected_tehsil_code = tehsil_row["subdistrict_code"]

        village_options_df = village_df[
            (village_df["district_code"] == selected_district_code) &
            (village_df["subdistrict_code"] == selected_tehsil_code)
        ].sort_values("village_name")

        village_options = ["All villages"] + village_options_df["village_name"].tolist()

        selected_village = st.selectbox(
            "Village",
            village_options,
            key="lgd_village"
        )
    else:
        st.caption("Village selection ke liye pehle tehsil select karein.")

    selected_geo_place = None

    if selected_village != "All villages":
        selected_geo_place = (
            f"{selected_village}, {selected_tehsil}, "
            f"{selected_district}, Rajasthan, India"
        )
    elif selected_block != "All blocks":
        selected_geo_place = (
            f"{selected_block}, {selected_district}, Rajasthan, India"
        )
    elif selected_tehsil != "All tehsils":
        selected_geo_place = (
            f"{selected_tehsil}, {selected_district}, Rajasthan, India"
        )
    else:
        selected_geo_place = f"{selected_district}, Rajasthan, India"

    include_lgd_area = st.checkbox(
        "Include selected LGD area in OSM search",
        value=False,
        help="Selected area ko OSM location search mein add karega. Ye full village-boundary coverage nahi hai."
    )

    st.caption(
        f"LGD snapshot: 26 November 2026 | "
        f"{len(district_df)} districts | "
        f"{len(tehsil_df)} tehsils | "
        f"{len(block_df)} blocks"
    )

    source_mode = st.radio(
    "Select data source",
    [
        "OpenStreetMap",
        "SIA Industrial Contacts",
        "RIICO Industrial Directory",
        "RIICO Industrial Allottees",
        "FORTI / Rajasthan Trade Associations",
        "CGST Jaipur Trade Associations",
        "Import public CSV"
    ]
)

    if source_mode == "OpenStreetMap":
        st.subheader("Area-wise cluster selection")

        cluster_names = list(AREA_CLUSTERS.keys())

        selected_clusters = st.multiselect(
            "Select target clusters",
            cluster_names,
            default=cluster_names[:3],
            help="Select one or more Jaipur area clusters."
        )

        cluster_places = list(dict.fromkeys(
            place
            for cluster in selected_clusters
            for place in AREA_CLUSTERS[cluster]
        ))

        places_text = st.text_area(
            "Selected locations (one per line)",
            "\n".join(cluster_places),
            height=180,
            help="You can also add or remove locations manually."
        )

        st.caption(
            f"{len(selected_clusters)} clusters selected | "
            f"{len(cluster_places)} locations loaded"
        )

        with st.expander("Business opportunity segments"):
            for segment, items in LEAD_SEGMENTS.items():
                st.markdown(f"**{segment}**")
                st.write(", ".join(items))



        categories = st.multiselect(
            "Business categories",
            list(CATEGORIES),
            default=list(CATEGORIES)
        )

        if st.button(
            "Search public listings",
            type="primary",
            disabled=not categories
        ):
            places = [
                x.strip() for x in places_text.splitlines()
                if x.strip()
            ]

            if include_lgd_area and selected_geo_place:
                if selected_geo_place not in places:
                    places.append(selected_geo_place)

            results = []
            errors = []
            total_tasks = max(1, len(places) * len(categories))
            completed = 0
            progress = st.progress(0)

            for place in places:
                for category in categories:
                    try:
                        batch = search_osm(place, (category,))
                        results.extend(batch)
                    except Exception as exc:
                        errors.append(
                            f"{place} | {category}: {str(exc)[:250]}"
                        )

                    completed += 1
                    progress.progress(completed / total_tasks)

            st.session_state.pending_records = results
            st.session_state.pending_source = "OpenStreetMap"
            st.session_state.pending_errors = errors
            st.rerun()

    elif source_mode == "Import public CSV":
        uploaded_file = st.file_uploader(
            "Upload public business directory CSV",
            type=["csv"]
        )

        st.caption(
            "CSV must contain Business Name and Category columns. "
            "Optional columns: Phone, Address, Locality, District, Source URL."
        )

        if st.button(
            "Prepare CSV preview",
            type="primary",
            disabled=uploaded_file is None
        ):
            try:
                records, skipped = prepare_csv_records(uploaded_file)
                st.session_state.pending_records = records
                st.session_state.pending_source = "Public CSV Import"
                st.session_state.pending_errors = [
                    f"{skipped} rows skipped because name/category was missing or category did not match."
                ] if skipped else []
                st.rerun()
            except Exception as exc:
                st.error(f"CSV import error: {exc}")
    elif source_mode == "CGST Jaipur Trade Associations":
        st.subheader("CGST Jaipur Trade Associations")
        st.caption("Published association representative contacts. Verify details before outreach; these are not factory customer leads.")

        if st.button("Prepare CGST Association Contacts", type="primary"):
            try:
                records, errors = search_cgst_associations()
                st.session_state.pending_records = records
                st.session_state.pending_source = "CGST Jaipur Trade Association List"
                st.session_state.pending_errors = errors
                st.rerun()
            except Exception as exc:
                st.error(f"CGST contact preparation error: {exc}")
    elif source_mode == "FORTI / Rajasthan Trade Associations":
        st.subheader("FORTI / Rajasthan Trade Associations")
        st.caption(
            "Public association contacts for referral-network research. "
            "These are not verified solar customer leads. Only valid mobile numbers are retained."
        )

        if st.button("Fetch Trade Association Contacts", type="primary"):
            try:
                with st.spinner("Fetching public association directories..."):
                    records, errors = collect_trade_associations()

                st.session_state.pending_records = records
                st.session_state.pending_source = "Public Trade Association Directory"
                st.session_state.pending_errors = errors
                st.rerun()
            except Exception as exc:
                st.error(f"Trade association directory error: {exc}")
    elif source_mode == "RIICO Industrial Allottees":
        st.subheader("RIICO Industrial Allottees")
        st.caption("Public industrial allottee records. Mobile numbers are not supplied by this directory. Verify business activity before sales outreach.")

        try:
            with st.spinner("Loading RIICO industrial area directory..."):
                riico_units = discover_riico_units()

            unit_labels = {
                f"{name} (ID {uid})": uid
                for uid, name in riico_units.items()
                if uid not in ("3",)
            }
            priority_ids = {"11", "12", "24", "18", "15", "16", "17"}
            defaults = [label for label, uid in unit_labels.items() if uid in priority_ids]

            selected_labels = st.multiselect(
                "Select RIICO industrial areas",
                options=list(unit_labels.keys()),
                default=defaults
            )

            st.caption(f"{len(riico_units)} RIICO units discovered | {len(selected_labels)} selected")

            if st.button("Fetch Industrial Prospects", type="primary", disabled=not selected_labels):
                selected_ids = [unit_labels[label] for label in selected_labels]
                with st.spinner("Fetching industrial allottee records. Please wait..."):
                    records, errors = search_multiple_riico_units(selected_ids)
                st.session_state.pending_records = records
                st.session_state.pending_source = "RIICO Industrial Allottees"
                st.session_state.pending_errors = errors
                st.rerun()

        except Exception as exc:
            st.error(f"RIICO allottee directory error: {exc}")
    elif source_mode == "RIICO Industrial Directory":
        st.subheader("RIICO Official Industrial Unit Offices")
        st.caption(
            "Official public regional office contacts. These are RIICO office contacts, "
            "not industrial customer-company leads."
        )

        if st.button("Fetch RIICO Unit Office Contacts", type="primary"):
            try:
                with st.spinner("Fetching RIICO public directory..."):
                    records, errors = search_riico()

                st.session_state.pending_records = records
                st.session_state.pending_source = "RIICO Official Directory"
                st.session_state.pending_errors = errors
                st.rerun()
            except Exception as exc:
                st.error(f"RIICO directory error: {exc}")

    else:
        st.subheader("Sitapura Industrial Association")

        st.caption(
            "Public industrial business listings from SIA Jaipur."
        )

        if st.button(
            "Fetch SIA Industrial Contacts",
            type="primary"
        ):
            try:
                with st.spinner("Fetching public SIA listings..."):
                    records, errors = search_sia()

                st.session_state.pending_records = records
                st.session_state.pending_source = "SIA Jaipur"
                st.session_state.pending_errors = errors
                st.rerun()

            except Exception as exc:
                st.error(f"SIA source error: {exc}")

    st.divider()
    st.caption(
        "Sources: OpenStreetMap and permitted public directory exports. "
        "Respect source terms, privacy and robots.txt."
    )


# ---------------- PENDING PREVIEW ----------------

if st.session_state.pending_records:
    st.subheader("Review search results")

    pending = st.session_state.pending_records
    preview_df = pd.DataFrame(pending)

    st.info(
        f"{len(pending)} records ready for review. "
        "These records are not saved yet."
    )

    preview_cols = [
        "business_name", "phone", "category", "address",
        "locality", "district", "source", "source_url"
    ]
    visible_cols = [c for c in preview_cols if c in preview_df.columns]

    st.dataframe(
        preview_df[visible_cols],
        use_container_width=True,
        hide_index=True
    )

    named_count = sum(bool(r.get("business_name")) for r in pending)
    valid_phone_count = sum(
        bool(normalize_indian_phone(r.get("phone") or r.get("phones")))
        for r in pending
    )
    skipped_phone_count = len(pending) - valid_phone_count

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Extracted listings", len(pending))
    m2.metric("Named businesses", named_count)
    m3.metric("Valid mobile leads", valid_phone_count)
    m4.metric("Will be skipped", skipped_phone_count)

    save_col, clear_col = st.columns(2)

    if save_col.button("Approve and save leads", type="primary"):
        added = upsert_records(pending)
        st.session_state.pending_records = []
        st.session_state.pending_errors = []
        st.success(f"{added} new records saved. Existing matches were skipped.")
        st.rerun()

    if clear_col.button("Discard preview"):
        st.session_state.pending_records = []
        st.session_state.pending_errors = []
        st.rerun()

    for error in st.session_state.get("pending_errors", []):
        st.warning(error)

elif st.session_state.get("pending_errors"):
    for error in st.session_state.pending_errors:
        st.warning(error)



# ---------------- RESIDENTIAL SOLAR LEADS UI ----------------

st.divider()
st.header("Residential Solar Leads")
st.caption(
    "Homeowner enquiries | High electricity bill targeting | "
    "Customer-provided details with consent"
)

res_tab_form, res_tab_dashboard = st.tabs([
    "Add Homeowner Enquiry",
    "Residential Lead Dashboard"
])

with res_tab_form:
    st.subheader("New homeowner enquiry")
    st.info(
        "PRIORITY GUIDE | INR 8,000+ = Premium | "
        "INR 5,000-7,999 = Very High | "
        "INR 3,000-4,999 = High. "
        "Final solar suitability requires electricity bill and site assessment."
    )

    with st.form("residential_lead_form", clear_on_submit=True):
        st.markdown("**Customer details**")
        a1, a2 = st.columns(2)
        customer_name = a1.text_input("Customer name *")
        phone = a2.text_input("Mobile number *", max_chars=15)
        alternate_phone = a1.text_input("Alternate mobile (optional)", max_chars=15)

        st.markdown("**Location**")
        b1, b2, b3 = st.columns(3)
        locality = b1.text_input("Area / Locality *")
        district = b2.selectbox(
            "District",
            ["Jaipur", "Alwar", "Khairthal-Tijara", "Bharatpur",
             "Dausa", "Sikar", "Jhunjhunu", "Jodhpur", "Other"]
        )
        pincode = b3.text_input("PIN code", max_chars=6)

        st.markdown("**Electricity and property details**")
        c1, c2 = st.columns(2)
        monthly_bill = c1.number_input(
            "Average monthly electricity bill (?)",
            min_value=0.0, max_value=1000000.0,
            value=0.0, step=500.0
        )
        monthly_units = c2.number_input(
            "Monthly electricity units (optional)",
            min_value=0.0, max_value=100000.0,
            value=0.0, step=50.0
        )

        d1, d2 = st.columns(2)
        property_type = d1.selectbox(
            "Property type",
            ["Independent House", "Villa", "Owned Floor",
             "Apartment", "Commercial", "Other"]
        )
        roof_status = d2.selectbox(
            "Rooftop availability",
            ["Available", "Needs verification", "Not available"]
        )

        required_kw = st.text_input(
            "Interested system size (kW, optional)"
        )

        st.markdown("**Lead source and follow-up**")
        e1, e2 = st.columns(2)
        source = e1.selectbox(
            "Enquiry source",
            ["Website Enquiry", "Meta Ads", "Google Ads",
             "WhatsApp Inbound", "Referral", "Electrician",
             "E-Mitra / CSC", "Walk-in", "Other"]
        )
        source_campaign = e2.text_input("Campaign / referral name")
        next_followup = st.text_input(
            "Next follow-up date (YYYY-MM-DD)"
        )
        consent_note = st.text_input(
            "Consent note (how/when customer agreed to be contacted) *"
        )
        consent = st.checkbox(
            "Customer has agreed to be contacted by Exdells about solar. *"
        )

        submitted = st.form_submit_button(
            "Save Homeowner Enquiry",
            type="primary",
            use_container_width=True
        )

        if submitted:
            if not customer_name.strip() or not phone.strip() or not locality.strip():
                st.error("Customer name, mobile number and locality are required.")
            elif not consent or not consent_note.strip():
                st.error("Customer contact consent and its note are required.")
            else:
                try:
                    record = {
                        "customer_name": customer_name.strip(),
                        "phone": phone.strip(),
                        "alternate_phone": alternate_phone.strip(),
                        "locality": locality.strip(),
                        "district": district,
                        "pincode": pincode.strip(),
                        "monthly_bill": monthly_bill,
                        "monthly_units": monthly_units,
                        "required_kw": required_kw.strip(),
                        "property_type": property_type,
                        "roof_status": roof_status,
                        "source": source,
                        "source_campaign": source_campaign.strip(),
                        "consent_to_contact": True,
                        "consent_note": consent_note.strip(),
                        "next_followup": next_followup.strip()
                    }

                    lead_id, inserted = save_residential_lead(record)

                    if inserted:
                        st.success(f"Homeowner enquiry saved successfully. Lead ID: {lead_id}")
                    else:
                        st.warning(
                            f"This mobile number and locality already exist. "
                            f"Existing Lead ID: {lead_id}. No duplicate was created."
                        )
                except Exception as exc:
                    st.error(f"Could not save enquiry: {exc}")

with res_tab_dashboard:
    st.subheader("Homeowner lead pipeline")

    residential_rows = list_residential_leads()

    total_res = len(residential_rows)
    high_res = sum(r.get("priority") == "High" for r in residential_rows)
    medium_res = sum(r.get("priority") == "Medium" for r in residential_rows)
    premium_res = sum(float(r.get("monthly_bill") or 0) >= 8000 for r in residential_rows)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total homeowner leads", total_res)
    m2.metric("High priority", high_res)
    m3.metric("Medium priority", medium_res)
    m4.metric("?8,000+ bill segment", premium_res)

    districts = sorted({
        r.get("district") for r in residential_rows if r.get("district")
    })
    priorities = ["High", "Medium", "Low"]
    stages = sorted({
        r.get("stage") for r in residential_rows if r.get("stage")
    })

    f1, f2, f3 = st.columns(3)
    district_filter = f1.selectbox("Filter district", ["All"] + districts)
    priority_filter = f2.selectbox("Filter priority", ["All"] + priorities)
    stage_filter = f3.selectbox("Filter stage", ["All"] + stages)

    search_res = st.text_input("Search homeowner name, mobile or locality")

    filtered_res = list_residential_leads(
        district=None if district_filter == "All" else district_filter,
        priority=None if priority_filter == "All" else priority_filter,
        stage=None if stage_filter == "All" else stage_filter,
        search=search_res.strip()
    )

    if filtered_res:
        res_df = pd.DataFrame(filtered_res)
        display_cols = [
            "id", "customer_name", "phone", "locality", "district",
            "monthly_bill", "monthly_units", "property_type",
            "roof_status", "priority_score", "priority", "source",
            "stage", "next_followup"
        ]
        res_view = res_df[
            [c for c in display_cols if c in res_df.columns]
        ].rename(columns={
            "id": "Lead ID",
            "customer_name": "Customer",
            "phone": "Mobile",
            "locality": "Locality",
            "district": "District",
            "monthly_bill": "Monthly Bill (?)",
            "monthly_units": "Units",
            "property_type": "Property",
            "roof_status": "Roof",
            "priority_score": "Score",
            "priority": "Priority",
            "source": "Source",
            "stage": "Stage",
            "next_followup": "Next Follow-up"
        })

        st.dataframe(res_view, use_container_width=True, hide_index=True)

        st.download_button(
            "Export Residential Leads CSV",
            res_view.to_csv(index=False).encode("utf-8-sig"),
            "exdells_residential_leads.csv",
            "text/csv"
        )
    else:
        st.info("No homeowner enquiries match these filters yet.")


# ---------------- DASHBOARD ----------------

st.divider()
st.subheader("Lead dashboard")

all_rows = list_leads()
cats = sorted({r["category"] for r in all_rows})
places = localities()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total listings", len(all_rows))
c2.metric("Phone available", sum(bool(r["phone"]) for r in all_rows))
c3.metric(
    "Needs verification",
    sum(r["status"] == "Needs Verification" for r in all_rows)
)
c4.metric(
    "Interested",
    sum(r["lead_stage"] == "Interested" for r in all_rows)
)

with st.expander("Filters", expanded=True):
    f1, f2, f3, f4 = st.columns(4)

    chosen_cats = f1.multiselect("Categories", cats, default=cats)
    chosen_places = f2.multiselect("Places", places, default=places)
    chosen_statuses = f3.multiselect(
        "Record status", RECORD_STATUSES, default=RECORD_STATUSES
    )
    chosen_stages = f4.multiselect(
        "Lead stage", LEAD_STAGES, default=LEAD_STAGES
    )

    search = st.text_input("Search name, phone or address")

rows = list_leads(
    chosen_cats,
    chosen_places,
    chosen_statuses,
    chosen_stages,
    search
)

df = pd.DataFrame(rows)

if not df.empty:
    preferred = [
        "business_name", "owner_name", "phone", "category",
        "address", "locality", "district", "source", "source_url",
        "collected_at", "status", "lead_stage", "notes"
    ]

    view = df[[c for c in preferred if c in df.columns]].rename(
        columns={
            "business_name": "Business",
            "owner_name": "Public owner",
            "phone": "Phone",
            "category": "Category",
            "address": "Address",
            "locality": "Village / town",
            "district": "District",
            "source": "Source",
            "source_url": "Source URL",
            "collected_at": "Collected at",
            "status": "Record status",
            "lead_stage": "Lead stage",
            "notes": "Notes"
        }
    )

    st.dataframe(
        view,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Source URL": st.column_config.LinkColumn("Source URL")
        }
    )

    csv_data = view.to_csv(index=False).encode("utf-8-sig")

    excel = io.BytesIO()
    with pd.ExcelWriter(excel, engine="openpyxl") as writer:
        view.to_excel(writer, index=False, sheet_name="Leads")

    d1, d2 = st.columns(2)
    d1.download_button(
        "Export filtered CSV",
        csv_data,
        "exdells_leads.csv",
        "text/csv"
    )
    d2.download_button(
        "Export filtered XLSX",
        excel.getvalue(),
        "exdells_leads.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    st.subheader("Manage a lead")

    labels = {
        f"{r['business_name'] or 'Unnamed'} | "
        f"{r['phone'] or 'No phone'} | #{r['id']}": r
        for r in rows
    }

    selected = st.selectbox("Select listing", list(labels))
    rec = labels[selected]

    with st.form("lead_edit"):
        e1, e2 = st.columns(2)

        status = e1.selectbox(
            "Record status",
            RECORD_STATUSES,
            index=RECORD_STATUSES.index(rec["status"])
            if rec["status"] in RECORD_STATUSES else 0
        )

        stage = e2.selectbox(
            "Lead stage",
            LEAD_STAGES,
            index=LEAD_STAGES.index(rec["lead_stage"])
            if rec["lead_stage"] in LEAD_STAGES else 0
        )

        notes = st.text_area("Notes", rec["notes"])

        if st.form_submit_button("Save lead"):
            update_lead(rec["id"], status, stage, notes)
            st.success("Lead updated.")
            st.rerun()

else:
    st.info(
        "No matching records yet. Search public listings or import "
        "a permitted public directory CSV."
    )

st.caption(
    "OpenStreetMap data is © OpenStreetMap contributors. "
    "Use public business contact details only. Verify details and "
    "appropriate contact permissions before sales outreach."
)
