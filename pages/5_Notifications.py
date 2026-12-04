import streamlit as st
import pandas as pd

from database.sales_assignment import (
    initialize_team,
    list_team,
    connect,
)

from database.notifications import (
    get_notifications,
    unread_notification_count,
    mark_notification_read,
    mark_all_notifications_read,
)

st.set_page_config(
    page_title="Exdells Notifications",
    page_icon="🔔",
    layout="wide"
)

from utils.auth import require_auth
require_auth("5_Notifications.py")


from utils.ui import apply_branding
apply_branding()

initialize_team()

st.title("🔔 Exdells Notification Center")
st.caption("Lead assignment alerts • Team notifications • Activity")

members = list_team(active_only=True)

if not members:
    st.warning("No active team members found.")
    st.stop()

# Temporary identity selector.
# Replace with authenticated login before production deployment.
st.warning(
    "Development mode: Team member is selected manually. "
    "This is not secure authentication. Production login will be added separately."
)

member_options = {
    f"{m['name']} ({m['role']})": m
    for m in members
}

selected_label = st.selectbox(
    "View notifications for",
    list(member_options.keys())
)

selected_member = member_options[selected_label]
member_name = selected_member["name"]
member_role = selected_member["role"]

# Notification summary
unread = unread_notification_count(member_name, member_role)
all_notifications = get_notifications(member_name, member_role)

c1, c2, c3 = st.columns(3)
c1.metric("Total Notifications", len(all_notifications))
c2.metric("Unread Notifications", unread)
c3.metric("Read Notifications", len(all_notifications) - unread)

st.divider()

# Actions
col1, col2 = st.columns([1, 3])

with col1:
    if st.button("Mark All as Read", disabled=(unread == 0)):
        mark_all_notifications_read(member_name, member_role)
        st.success("All notifications marked as read.")
        st.rerun()

with col2:
    show_unread = st.checkbox("Show unread only", value=False)

notifications = get_notifications(
    member_name,
    member_role,
    unread_only=show_unread
)

st.subheader(f"Notifications for {member_name}")

if not notifications:
    st.info("No notifications available.")
else:
    for notification in notifications:
        is_read = bool(notification["is_read"])

        with st.container(border=True):
            left, right = st.columns([5, 1])

            with left:
                st.markdown(
                    f"**{'✓' if is_read else '🔵'} "
                    f"{notification['title']}**"
                )
                st.write(notification["message"])

                st.caption(
                    f"Lead ID: {notification['lead_id']} • "
                    f"Category: {notification['lead_table']} • "
                    f"Time: {notification['created_at']}"
                )

                if notification["lead_table"] in (
                    "leads",
                    "residential_leads"
                ) and notification["lead_id"]:
                    with connect() as con:
                        row = con.execute(
                            f"SELECT * FROM {notification['lead_table']} WHERE id=?",
                            (notification["lead_id"],)
                        ).fetchone()

                    if row:
                        lead = dict(row)
                        lead_name = (
                            lead.get("business_name")
                            or lead.get("customer_name")
                            or "Unnamed lead"
                        )
                        phone = lead.get("phone") or "Not available"

                        st.write(f"**Lead:** {lead_name}")
                        st.write(f"**Phone:** {phone}")

            with right:
                if not is_read:
                    if st.button(
                        "Mark Read",
                        key=f"read_{notification['id']}"
                    ):
                        mark_notification_read(
                            notification["id"],
                            member_name
                        )
                        st.rerun()

# Manager overview
if member_role == "Manager":
    st.divider()
    st.subheader("Manager Notification Overview")

    with connect() as con:
        overview = con.execute("""
            SELECT recipient_name, recipient_role,
                   COUNT(*) AS total,
                   SUM(CASE WHEN is_read=0 THEN 1 ELSE 0 END) AS unread
            FROM notifications
            GROUP BY recipient_name, recipient_role
            ORDER BY recipient_role, recipient_name
        """).fetchall()

    if overview:
        st.dataframe(
            pd.DataFrame([dict(row) for row in overview]),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("No team notifications have been generated yet.")
