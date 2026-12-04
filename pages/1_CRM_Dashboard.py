from pathlib import Path
from datetime import date
import sqlite3
import pandas as pd
import streamlit as st

from config import DB_PATH
from utils.ui import apply_branding

st.set_page_config(page_title="Exdells | Operations Command Center", page_icon="??", layout="wide")

from utils.auth import require_auth
require_auth("1_CRM_Dashboard.py")
apply_branding()


def load_data():
    db = Path(DB_PATH).resolve()
    if not db.exists():
        raise FileNotFoundError(f"Database not found: {db}")

    con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    def exists(table):
        return con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone() is not None

    def cols(table):
        if not exists(table):
            return set()
        return {r["name"] for r in con.execute(f'PRAGMA table_info("{table}")')}

    def count(table, condition="1=1"):
        if not exists(table):
            return 0
        return con.execute(f'SELECT COUNT(*) FROM "{table}" WHERE {condition}').fetchone()[0]

    def grouped(table, column, limit=15):
        if column not in cols(table):
            return []
        sql = f'''
            SELECT COALESCE(NULLIF(TRIM("{column}"), ''), 'Not specified') AS label,
                   COUNT(*) AS total
            FROM "{table}"
            GROUP BY label ORDER BY total DESC LIMIT ?
        '''
        return [dict(r) for r in con.execute(sql, (limit,))]

    try:
        bc, rc = cols("leads"), cols("residential_leads")
        leads_total = count("leads")
        excel_residential = count(
            "leads",
            "LOWER(TRIM(COALESCE(category,'')))='residential solar customer'"
        ) if "category" in bc else 0
        commercial = count(
            "leads",
            "LOWER(TRIM(COALESCE(category,'')))='commercial solar customer'"
        ) if "category" in bc else 0

        residential = excel_residential + count("residential_leads")
        prospects = max(0, leads_total - excel_residential - commercial)
        total = leads_total + count("residential_leads")
        team = count("team_members", "active=1" if "active" in cols("team_members") else "1=1")

        assigned = 0
        for table, fields in (("leads", bc), ("residential_leads", rc)):
            checks = [
                f'(NULLIF(TRIM("{x}"), "") IS NOT NULL)'
                for x in ("assigned_salesperson", "assigned_telecaller") if x in fields
            ]
            if checks:
                assigned += con.execute(
                    f'SELECT COUNT(*) FROM "{table}" WHERE ' + " OR ".join(checks)
                ).fetchone()[0]

        followup_values = []
        for table, fields in (("leads", bc), ("residential_leads", rc)):
            if "next_followup" in fields:
                followup_values.extend(r[0] for r in con.execute(
                    f'''SELECT next_followup FROM "{table}"
                        WHERE next_followup IS NOT NULL AND TRIM(next_followup) != '' '''
                ))

        parsed = pd.to_datetime(
            pd.Series(followup_values, dtype="string"),
            errors="coerce", dayfirst=True
        ).dropna()
        today = pd.Timestamp(date.today())
        if len(parsed):
            overdue = int((parsed.dt.normalize() < today).sum())
            upcoming = int((parsed.dt.normalize() >= today).sum())
        else:
            overdue = upcoming = 0

        direct_solar = count(
            "leads",
            "LOWER(TRIM(COALESCE(lead_segment,'')))='direct solar customers'"
        ) if "lead_segment" in bc else 0

        identified_solar = count(
            "leads",
            "LOWER(TRIM(COALESCE(category,''))) IN ('commercial solar customer','housing society solar')"
        ) if "category" in bc else 0

        name_col = next((x for x in ("business_name", "name", "company_name", "business") if x in bc), None)
        recent = []
        if name_col:
            fields = [name_col] + [
                x for x in ("phone", "category", "lead_stage", "district", "source", "assigned_salesperson")
                if x in bc and x != name_col
            ]
            sql = "SELECT " + ", ".join(f'"{x}"' for x in fields) + " FROM leads"
            if "id" in bc:
                sql += " ORDER BY id DESC"
            recent = [dict(r) for r in con.execute(sql + " LIMIT 10")]

        workload = {}
        for table, fields in (("leads", bc), ("residential_leads", rc)):
            if "assigned_salesperson" in fields:
                for r in con.execute(
                    f'''SELECT TRIM(assigned_salesperson) AS person, COUNT(*) AS total
                        FROM "{table}" WHERE assigned_salesperson IS NOT NULL
                        AND TRIM(assigned_salesperson) != '' GROUP BY TRIM(assigned_salesperson)'''
                ):
                    workload[r["person"]] = workload.get(r["person"], 0) + r["total"]

        return {
            "commercial": commercial, "residential": residential,
            "prospects": prospects, "total": total,
            "team": team, "assigned": assigned, "unassigned": max(0, total-assigned),
            "followups": len(followup_values), "overdue": overdue, "upcoming": upcoming,
            "stages": grouped("leads", "lead_stage"),
            "categories": grouped("leads", "category"),
            "districts": grouped("leads", "district"),
            "sources": grouped("leads", "source"),
            "segments": grouped("leads", "lead_segment", 10),
            "direct_solar": direct_solar, "identified_solar": identified_solar,
            "recent": recent,
            "workload": [{"Salesperson": k, "Assigned Leads": v}
                         for k, v in sorted(workload.items(), key=lambda x: x[1], reverse=True)]
        }
    finally:
        con.close()


def show_chart(title, rows):
    st.subheader(title)
    if rows:
        frame = pd.DataFrame(rows).rename(columns={"label": "Category"})
        st.bar_chart(frame.set_index("Category")[["total"]], use_container_width=True)
    else:
        st.info("No data available yet.")


st.markdown('<div class="exdells-eyebrow">EXDELLS INDIA PRIVATE LIMITED ? OPERATIONS</div>', unsafe_allow_html=True)
st.title("Operations Command Center")
st.markdown('<div class="exdells-subtitle">Business overview ? Solar sales ? Lead intelligence ? Team operations</div>', unsafe_allow_html=True)

try:
    d = load_data()

    st.markdown('<div class="exdells-section-label">01 / BUSINESS OVERVIEW</div>', unsafe_allow_html=True)
    a, b, c, e, f = st.columns(5)
    a.metric("All Lead Records", f'{d["total"]:,}')
    b.metric("Residential Customers", f'{d["residential"]:,}')
    c.metric("Commercial Customers", f'{d["commercial"]:,}')
    e.metric("Business Prospects", f'{d["prospects"]:,}')
    f.metric("Active Team Members", f'{d["team"]:,}')
    st.caption("Live counts from the existing CRM database. Business prospects are kept separate from Residential and Commercial customers.")

    st.divider()
    st.markdown('<div class="exdells-section-label">02 / SOLAR OPPORTUNITY PIPELINE</div>', unsafe_allow_html=True)
    a, b, c, e = st.columns(4)
    a.metric("Direct Solar Segments", f'{d["direct_solar"]:,}')
    b.metric("Identified Solar Categories", f'{d["identified_solar"]:,}')
    c.metric("Assigned Records", f'{d["assigned"]:,}')
    e.metric("Unassigned Records", f'{d["unassigned"]:,}')
    st.caption("Identified solar categories include Commercial Solar Customer and Housing Society Solar; these are not all business prospects.")

    left, right = st.columns(2, gap="large")
    with left:
        show_chart("Lead Stage Distribution", d["stages"])
    with right:
        st.subheader("Follow-up Overview")
        x, y = st.columns(2)
        x.metric("Scheduled Follow-ups", f'{d["followups"]:,}')
        y.metric("Overdue Dates", f'{d["overdue"]:,}')
        st.metric("Today and Future Follow-ups", f'{d["upcoming"]:,}')
        st.caption("Records without follow-up dates are not counted.")

    st.divider()
    st.markdown('<div class="exdells-section-label">03 / SALES INTELLIGENCE</div>', unsafe_allow_html=True)
    tab1, tab2, tab3, tab4 = st.tabs(["Lead Categories", "District Coverage", "Lead Sources", "Lead Segments"])
    with tab1:
        show_chart("Business Lead Categories", d["categories"])
    with tab2:
        show_chart("District-wise Lead Records", d["districts"])
    with tab3:
        show_chart("Lead Source Distribution", d["sources"])
    with tab4:
        show_chart("Business Lead Segments", d["segments"])

    st.divider()
    st.markdown('<div class="exdells-section-label">04 / TEAM PERFORMANCE</div>', unsafe_allow_html=True)
    st.subheader("Salesperson Workload")
    if d["workload"]:
        st.dataframe(pd.DataFrame(d["workload"]), use_container_width=True, hide_index=True)
    else:
        st.info("No salesperson assignments recorded yet.")

    st.divider()
    st.markdown('<div class="exdells-section-label">05 / RECENT LEAD ACTIVITY</div>', unsafe_allow_html=True)
    st.subheader("Recently Added Business Leads")
    if d["recent"]:
        frame = pd.DataFrame(d["recent"])
        frame.columns = [str(x).replace("_", " ").title() for x in frame.columns]
        st.dataframe(frame, use_container_width=True, hide_index=True)
    else:
        st.info("No business lead records available.")

    st.divider()
    st.markdown('<div class="exdells-section-label">06 / CRM WORKSPACE</div>', unsafe_allow_html=True)
    st.subheader("Open CRM Modules")
    modules = [
        ("Residential Solar CRM", "Homeowner enquiries and residential pipeline", "pages/2_Residential_Solar_CRM.py"),
        ("Local Growth AI", "Google Business Profile and reputation operations", "pages/3_Exdells_Local_Growth_AI.py"),
        ("Team Management", "Team directory and lead assignments", "pages/4_Team_Management.py"),
        ("Notifications", "In-app alerts and team activity", "pages/5_Notifications.py"),
        ("Messaging Setup", "Team contacts and messaging delivery logs", "pages/6_Messaging_Setup.py"),
        ("Quotation Studio", "Solar customer quotations and pricing", "pages/7_Quotation_Studio.py")
    ]
    col1, col2 = st.columns(2, gap="medium")
    for i, (name, description, page) in enumerate(modules):
        with (col1 if i % 2 == 0 else col2):
            with st.container(border=True):
                st.markdown(f"**{name}**")
                st.caption(description)
                st.page_link(page, label="Open module ?")

    st.caption("Dashboard is read-only. It does not create, update or delete CRM records.")

except Exception as exc:
    st.error(f"Dashboard could not load: {exc}")
    st.caption("No database records were modified.")
