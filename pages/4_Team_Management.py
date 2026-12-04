import streamlit as st
import pandas as pd

from database.sales_assignment import (
    initialize_team,
    list_team,
    rename_team_member,
    set_team_member_active,
    add_team_member,
    update_team_member,
    delete_team_member,
    assign_lead,
    assignment_summary,
    get_team_workload,
    bulk_assign_round_robin,
    connect,
)

st.set_page_config(
    page_title="Exdells Team Management",
    page_icon="👥",
    layout="wide"
)

from utils.auth import require_auth
require_auth("4_Team_Management.py")


from utils.ui import apply_branding
apply_branding()

initialize_team()

st.title("Exdells | Sales Team Management")
st.caption("Team roster • Lead assignment • Workload • Assignment history")

# --------------------------------------------------
# 1. TEAM ROSTER
# --------------------------------------------------

st.header("1. Team Roster")

members = list_team(active_only=False)

for role in ["Salesperson", "Telecaller", "Manager"]:
    with st.expander(f"{role} Management", expanded=(role == "Salesperson")):
        role_members = [m for m in members if m["role"] == role]

        if not role_members:
            st.info(f"No {role.lower()} records found.")

        for member in role_members:
            c1, c2, c3, c4 = st.columns([1, 3, 1, 1])

            c1.write(f"ID: {member['id']}")

            new_name = c2.text_input(
                "Name",
                value=member["name"],
                key=f"team_name_{member['id']}"
            )

            c3.write("Active" if member["active"] else "Inactive")

            if c4.button("Save", key=f"save_team_{member['id']}"):
                try:
                    rename_team_member(member["id"], new_name)
                    st.success("Team member updated.")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

            active_value = st.checkbox(
                "Active member",
                value=bool(member["active"]),
                key=f"active_team_{member['id']}"
            )

            if active_value != bool(member["active"]):
                if st.button("Update Status", key=f"status_{member['id']}"):
                    try:
                        set_team_member_active(member["id"], active_value)
                        st.success("Member status updated.")
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))

# --------------------------------------------------
# 1A. ADMIN TEAM DIRECTORY
# --------------------------------------------------

st.divider()
st.header("1A. Admin Team Directory")
st.caption("Add members, update names and roles, deactivate or safely delete team records.")

with st.expander("? Add New Team Member", expanded=False):
    with st.form("admin_add_team_member"):
        add_name = st.text_input("Full name", key="admin_add_name")
        add_role = st.selectbox(
            "Role",
            ["Salesperson", "Telecaller", "Manager"],
            key="admin_add_role"
        )
        add_submit = st.form_submit_button("Add Team Member", type="primary")

    if add_submit:
        try:
            add_team_member(add_name, add_role)
            st.success(f"{add_name.strip()} added as {add_role}.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

current_members = list_team(active_only=False)

if current_members:
    member_lookup = {
        f"{m['name']} | {m['role']} | ID {m['id']}": m
        for m in current_members
    }

    with st.expander("?? Edit Team Member", expanded=False):
        edit_label = st.selectbox(
            "Select member to edit",
            list(member_lookup.keys()),
            key="admin_edit_member"
        )
        edit_member = member_lookup[edit_label]

        with st.form("admin_edit_team_member"):
            edit_name = st.text_input(
                "Member name",
                value=edit_member["name"]
            )
            edit_role = st.selectbox(
                "Member role",
                ["Salesperson", "Telecaller", "Manager"],
                index=["Salesperson", "Telecaller", "Manager"].index(
                    edit_member["role"]
                )
            )
            edit_submit = st.form_submit_button("Save Member Changes")

        if edit_submit:
            try:
                update_team_member(
                    edit_member["id"],
                    edit_name,
                    edit_role
                )
                st.success("Team member updated successfully.")
                st.rerun()
            except Exception as e:
                st.error(str(e))

    with st.expander("??? Delete Team Member", expanded=False):
        delete_label = st.selectbox(
            "Select member to delete",
            list(member_lookup.keys()),
            key="admin_delete_member"
        )
        delete_member = member_lookup[delete_label]

        st.warning(
            "Delete is permanent for the team roster record. "
            "Assignment history and notification records are retained. "
            "Members with currently assigned leads cannot be deleted."
        )

        confirm_delete = st.checkbox(
            f"I confirm deletion of {delete_member['name']}",
            key=f"confirm_delete_{delete_member['id']}"
        )

        if st.button(
            "Delete Selected Member",
            type="secondary",
            disabled=not confirm_delete,
            key="admin_delete_button"
        ):
            try:
                delete_team_member(delete_member["id"])
                st.success("Team member deleted.")
                st.rerun()
            except Exception as e:
                st.error(str(e))

# --------------------------------------------------
# 2. ASSIGNMENT SUMMARY
# --------------------------------------------------

st.divider()
st.header("2. Assignment Overview")

summary = assignment_summary()

st.caption(
    "Assigned = salesperson ya telecaller mein se kam-se-kam ek ko assigned leads."
)

for table, label in [
    ("leads", "Industrial / Business"),
    ("residential_leads", "Residential Solar"),
]:
    data = summary[table]
    st.subheader(label)

    cols = st.columns(5)
    cols[0].metric("Total Leads", data["total"] or 0)
    cols[1].metric("Assigned", data["assigned"] or 0)
    cols[2].metric("Salesperson", data["salesperson_assigned"] or 0)
    cols[3].metric("Telecaller", data["telecaller_assigned"] or 0)
    cols[4].metric("Unassigned", data["unassigned"] or 0)

# --------------------------------------------------
# 3. TEAM WORKLOAD
# --------------------------------------------------

st.divider()
st.header("3. Team Workload")

workload = get_team_workload()

if workload:
    workload_df = pd.DataFrame(workload)
    st.dataframe(
        workload_df,
        use_container_width=True,
        hide_index=True
    )
else:
    st.info("No active team members found.")

# --------------------------------------------------
# 4. BULK ROUND ROBIN ASSIGNMENT
# --------------------------------------------------

st.divider()
st.header("4. Bulk Lead Assignment")

st.warning(
    "Bulk assignment sirf button submit karne par chalega. "
    "Existing assigned leads overwrite nahi hongi."
)

salespeople = list_team(role="Salesperson")
telecallers = list_team(role="Telecaller")

with st.form("bulk_assignment_form"):
    selected_tables = st.multiselect(
        "Select lead categories",
        options=["leads", "residential_leads"],
        default=["leads"],
        format_func=lambda x: (
            "Industrial / Business Leads"
            if x == "leads"
            else "Residential Solar Leads"
        )
    )

    selected_salespeople = st.multiselect(
        "Select salespeople (optional)",
        options=[m["name"] for m in salespeople],
        default=[]
    )

    selected_telecallers = st.multiselect(
        "Select telecallers",
        options=[m["name"] for m in telecallers],
        default=[m["name"] for m in telecallers]
    )

    limit_per_table = st.number_input(
        "Maximum leads per category",
        min_value=1,
        max_value=10,
        value=5,
        step=1
    )

    require_phone = st.checkbox(
        "Only assign leads having a phone number",
        value=True
    )

    bulk_submit = st.form_submit_button(
        "Run Bulk Assignment",
        type="primary"
    )

if bulk_submit:
    if not selected_tables:
        st.error("Select at least one lead category.")
    elif not selected_salespeople and not selected_telecallers:
        st.error("Select at least one team member.")
    else:
        try:
            result = bulk_assign_round_robin(
                lead_tables=selected_tables,
                salespeople=selected_salespeople,
                telecallers=selected_telecallers,
                limit_per_table=int(limit_per_table),
                assigned_by="Manager",
                require_phone=require_phone
            )

            st.success("Bulk assignment completed.")

            for table, details in result.items():
                label = (
                    "Industrial Leads"
                    if table == "leads"
                    else "Residential Leads"
                )
                st.write(
                    f"**{label}:** {details['assigned']} leads assigned"
                )

            st.rerun()

        except Exception as e:
            st.error(f"Assignment failed: {e}")

# --------------------------------------------------
# 5. MANUAL ASSIGNMENT
# --------------------------------------------------
# --------------------------------------------------
# 5. MANUAL ASSIGNMENT
# --------------------------------------------------

st.divider()
st.header("5. Manual Lead Assignment")

lead_type = st.selectbox(
    "Select lead type",
    options=["leads", "residential_leads"],
    format_func=lambda x: (
        "Industrial / Business"
        if x == "leads"
        else "Residential Solar"
    )
)

with connect() as con:
    if lead_type == "leads":
        rows = con.execute("""
            SELECT id, business_name AS lead_name,
                   phone, district, locality,
                   assigned_salesperson, assigned_telecaller
            FROM leads
            WHERE (
                    (phone IS NOT NULL AND TRIM(phone) != '')
                    OR (phones IS NOT NULL AND TRIM(phones) != '')
                  )
              AND (assigned_salesperson IS NULL OR TRIM(assigned_salesperson) = '')
              AND (assigned_telecaller IS NULL OR TRIM(assigned_telecaller) = '')
            ORDER BY id DESC
            LIMIT 1000
        """).fetchall()
    else:
        rows = con.execute("""
            SELECT id, customer_name AS lead_name,
                   phone, district, locality,
                   assigned_salesperson, assigned_telecaller
            FROM residential_leads
            WHERE consent_to_contact=1
              AND phone IS NOT NULL
              AND TRIM(phone) != ''
              AND (assigned_salesperson IS NULL OR TRIM(assigned_salesperson) = '')
              AND (assigned_telecaller IS NULL OR TRIM(assigned_telecaller) = '')
            ORDER BY id DESC
            LIMIT 1000
        """).fetchall()

lead_rows = [dict(r) for r in rows]

if lead_rows:
    st.caption("Latest 1,000 eligible records are displayed.")

    st.dataframe(
        pd.DataFrame(lead_rows),
        use_container_width=True,
        hide_index=True
    )

    lead_options = {
        f"#{r['id']} | {r['lead_name'] or 'Unnamed'} | "
        f"{r['district'] or 'No district'} | {r['phone'] or 'No phone'}": r["id"]
        for r in lead_rows
    }

    if salespeople or telecallers:
        with st.form("manual_assignment_form"):
            selected_label = st.selectbox(
                "Select lead",
                options=list(lead_options.keys())
            )

            salesperson_options = ["Not assigned"] + [
                m["name"] for m in salespeople
            ]
            salesperson = st.selectbox(
                "Assign salesperson (optional)",
                options=salesperson_options
            )

            caller_options = ["Not assigned"] + [
                m["name"] for m in telecallers
            ]
            telecaller = st.selectbox(
                "Assign telecaller",
                options=caller_options,
                index=1 if telecallers else 0
            )

            manual_submit = st.form_submit_button("Save Assignment")

        if manual_submit:
            selected_salesperson = (
                None if salesperson == "Not assigned" else salesperson
            )
            selected_telecaller = (
                None if telecaller == "Not assigned" else telecaller
            )

            try:
                assign_lead(
                    lead_type,
                    lead_options[selected_label],
                    selected_salesperson,
                    selected_telecaller
                )
                st.success("Lead assigned successfully.")
                st.rerun()
            except Exception as e:
                st.error(str(e))
    else:
        st.warning("Add an active salesperson or telecaller in Admin Team Directory.")

else:
    st.info("No eligible leads found for this category.")

# --------------------------------------------------
# 6. ASSIGNMENT HISTORY
# --------------------------------------------------

st.divider()
st.header("6. Recent Assignment History")

with connect() as con:
    history = con.execute("""
        SELECT lead_table, lead_id, salesperson,
               telecaller, assigned_by, assigned_at
        FROM lead_assignment_history
        ORDER BY id DESC
        LIMIT 100
    """).fetchall()

if history:
    history_df = pd.DataFrame([dict(r) for r in history])
    st.dataframe(
        history_df,
        use_container_width=True,
        hide_index=True
    )
else:
    st.info("No assignment history available yet.")
