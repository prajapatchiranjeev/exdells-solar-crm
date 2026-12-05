import streamlit as st
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.pg_compat import connect

from integrations.team_messaging import (
    textbee_status,
    normalize_indian_mobile,
    send_textbee_sms,
)

st.set_page_config(page_title="Messaging Setup | Exdells", layout="wide")

from utils.auth import require_auth
require_auth("6_Messaging_Setup.py")

st.title("Messaging Setup")
st.caption("Team contact directory, SMS consent and manual SMS testing.")

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass


def get_members():
    con = connect()
    try:
        return con.execute("""
            SELECT id, name, role, active, phone,
                   sms_opt_in, whatsapp_opt_in
            FROM team_members
            ORDER BY active DESC, name
        """).fetchall()
    finally:
        con.close()

members = get_members()

status = textbee_status()
a, b = st.columns(2)
with a:
    st.metric("Team Members", len(members))
with b:
    st.metric("TextBee", "Configured" if status["configured"] else "Not configured")

st.subheader("Team Contact Directory")

if members:
    for member in members:
        mid = member["id"]
        name = member["name"]
        role = member["role"]
        active = member["active"]
        phone = member["phone"]
        sms = member["sms_opt_in"]
        wa = member["whatsapp_opt_in"]
        with st.expander(f"{name} ? {role}"):
            with st.form(f"member_{mid}"):
                new_phone = st.text_input(
                    "Mobile number (+91)",
                    value=phone or "",
                    key=f"phone_{mid}"
                )
                sms_consent = st.checkbox(
                    "Member has consented to SMS",
                    value=bool(sms),
                    key=f"sms_{mid}"
                )
                wa_consent = st.checkbox(
                    "Member has consented to WhatsApp",
                    value=bool(wa),
                    key=f"wa_{mid}"
                )
                save = st.form_submit_button("Save Contact & Consent")

                if save:
                    normalized = normalize_indian_mobile(new_phone)
                    if new_phone.strip() and not normalized:
                        st.error("Enter a valid Indian mobile number.")
                    else:
                        con = connect()
                        try:
                            con.execute("""
                                UPDATE team_members
                                SET phone=?, sms_opt_in=?, whatsapp_opt_in=?
                                WHERE id=?
                            """, (
                                normalized,
                                int(sms_consent),
                                int(wa_consent),
                                mid
                            ))
                            con.commit()
                        finally:
                            con.close()
                        st.success("Member contact saved.")
                        st.rerun()
else:
    st.info("No team members found.")

st.divider()
st.subheader("Manual SMS Test")

st.warning(
    "Sending is manual. A real SMS can incur carrier charges. "
    "Only test members who have consented to SMS."
)

if not status["configured"]:
    st.info("TextBee credentials are not configured. No SMS can be sent yet.")

eligible = [
    m for m in members
    if m[3] and m[4] and m[5] and normalize_indian_mobile(m[4])
]

if not eligible:
    st.info("Save a valid mobile number and SMS consent for an active member first.")
else:
    options = {f"{m[1]} ? {m[2]} ? {m[4]}": m for m in eligible}
    selected_label = st.selectbox("Test recipient", list(options.keys()))
    selected = options[selected_label]

    message = st.text_area(
        "Test message",
        value="Exdells CRM SMS test. Your team messaging integration is being configured.",
        max_chars=500
    )

    confirm = st.checkbox(
        "I confirm to send one real test SMS to the selected consenting member."
    )

    if st.button("Send Test SMS", type="primary", disabled=not status["configured"]):
        if not confirm:
            st.error("Please confirm before sending.")
        elif not message.strip():
            st.error("Message cannot be empty.")
        else:
            result = send_textbee_sms(
                selected[4],
                message,
                consent=bool(selected[5]),
                confirm_send=confirm,
            )

            con = connect()
            try:
                con.execute("""
                    INSERT INTO message_delivery_log
                    (recipient_name, recipient_phone, channel, message,
                     status, provider_response)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    selected[1],
                    result.get("phone", selected[4]),
                    "SMS",
                    message,
                    "sent" if result["success"] else "failed",
                    result.get("response", "")
                ))
                con.commit()
            finally:
                con.close()

            if result["success"]:
                st.success("Provider accepted the test SMS request.")
            else:
                st.error(f"SMS request failed: {result.get('status_code')}")

            st.write("Provider response status:", result.get("status_code"))
            st.caption("Provider acceptance does not guarantee handset delivery.")

st.divider()
st.subheader("Recent Delivery Log")

con = connect()
try:
    logs = con.execute("""
        SELECT created_at, recipient_name, recipient_phone,
               channel, status, provider_response
        FROM message_delivery_log
        ORDER BY id DESC LIMIT 30
    """).fetchall()
finally:
    con.close()

if logs:
    st.dataframe(
        [
            {
                "Date": row[0],
                "Member": row[1],
                "Phone": row[2],
                "Channel": row[3],
                "Status": row[4],
                "Response": row[5],
            }
            for row in logs
        ],
        use_container_width=True,
        hide_index=True
    )
else:
    st.caption("No messages recorded yet.")

st.divider()
st.subheader("WhatsApp ? Chatwoot")
st.info(
    "WhatsApp sending is not active yet. Chatwoot credentials and a connected "
    "WhatsApp inbox are required. Consent alone does not activate sending."
)

from integrations.team_messaging import chatwoot_status
cw = chatwoot_status()
st.write("Chatwoot configuration:", "Ready for connection" if cw["configured"] else "Not configured")
