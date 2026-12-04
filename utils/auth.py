import sqlite3
import hashlib
import secrets
import hmac
from datetime import datetime, timezone

import streamlit as st
from config import DB_PATH

ROLES = [
    "Admin", "Manager", "Telecaller",
    "Sales Executive", "Site Engineer", "Accounts"
]

PAGE_ACCESS = {
    "app.py": ["Super Admin", "Admin", "Manager"],
    "1_CRM_Dashboard.py": [
        "Super Admin", "Admin", "Manager", "Telecaller",
        "Sales Executive", "Site Engineer", "Accounts"
    ],
    "2_Residential_Solar_CRM.py": [
        "Super Admin", "Admin", "Manager", "Telecaller",
        "Sales Executive", "Site Engineer"
    ],
    "3_Exdells_Local_Growth_AI.py": ["Super Admin", "Admin", "Manager"],
    "4_Team_Management.py": ["Super Admin", "Admin", "Manager"],
    "5_Notifications.py": [
        "Super Admin", "Admin", "Manager", "Telecaller",
        "Sales Executive", "Site Engineer", "Accounts"
    ],
    "6_Messaging_Setup.py": ["Super Admin", "Admin"],
    "7_Quotation_Studio.py": [
        "Super Admin", "Admin", "Manager", "Sales Executive", "Accounts"
    ],
}

def db():
    con = sqlite3.connect(str(DB_PATH), timeout=30)
    con.row_factory = sqlite3.Row
    return con

def init_auth():
    with db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS user_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Pending',
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            approved_at TEXT
        )
        """)

def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"),
        bytes.fromhex(salt), 310000
    ).hex()

def create_account(name, email, password, role, status):
    salt = secrets.token_hex(16)
    digest = hash_password(password, salt)
    with db() as con:
        con.execute("""
            INSERT INTO user_accounts
            (full_name,email,password_hash,salt,role,status,created_at,approved_at)
            VALUES (?,?,?,?,?,?,?,?)
        """, (
            name.strip(), email.strip().lower(), digest, salt,
            role, status, datetime.now(timezone.utc).isoformat(),
            datetime.now(timezone.utc).isoformat() if status == "active" else None
        ))

def account_count():
    with db() as con:
        return con.execute("SELECT COUNT(*) FROM user_accounts").fetchone()[0]

def login(email, password):
    with db() as con:
        user = con.execute(
            "SELECT * FROM user_accounts WHERE email=? COLLATE NOCASE",
            (email.strip(),)
        ).fetchone()
    if not user or user["status"] != "active":
        return None
    digest = hash_password(password, user["salt"])
    if not hmac.compare_digest(digest, user["password_hash"]):
        return None
    return {
        "id": user["id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
        "status": user["status"]
    }

def auth_screen():
    st.markdown("<h1 style='text-align:center'>?? EXDELLS CRM</h1>", unsafe_allow_html=True)
    st.caption("Secure Team Access")

    if account_count() == 0:
        st.subheader("Create Super Admin Account")
        st.info("First account will receive full Super Admin access.")
        with st.form("first_admin"):
            name = st.text_input("Full name")
            email = st.text_input("Email")
            password = st.text_input("Create password", type="password")
            confirm = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button("Create Super Admin", type="primary")
        if submitted:
            if not name.strip() or not email.strip() or "@" not in email:
                st.error("Enter a valid name and email.")
            elif len(password) < 12:
                st.error("Use a password with at least 12 characters.")
            elif password != confirm:
                st.error("Passwords do not match.")
            else:
                try:
                    create_account(name, email, password, "Super Admin", "active")
                    st.success("Super Admin created. Please sign in.")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("This email is already registered.")
        return

    login_tab, signup_tab = st.tabs(["Sign In", "Request Signup"])

    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            submitted = st.form_submit_button("Sign In", type="primary")
        if submitted:
            user = login(email, password)
            if user:
                st.session_state["exdells_user"] = user
                st.rerun()
            else:
                st.error("Invalid login or account pending approval.")

    with signup_tab:
        with st.form("signup_form"):
            name = st.text_input("Full name", key="signup_name")
            email = st.text_input("Work email", key="signup_email")
            password = st.text_input("Create password", type="password", key="signup_password")
            confirm = st.text_input("Confirm password", type="password", key="signup_confirm")
            submitted = st.form_submit_button("Request Account")
        if submitted:
            if not name.strip() or "@" not in email:
                st.error("Enter a valid name and email.")
            elif len(password) < 12:
                st.error("Password must contain at least 12 characters.")
            elif password != confirm:
                st.error("Passwords do not match.")
            else:
                try:
                    create_account(name, email, password, "Pending", "pending")
                    st.success("Signup request submitted. Admin approval is required.")
                except sqlite3.IntegrityError:
                    st.error("This email is already registered.")

def require_auth(page_name):
    init_auth()

    session_user = st.session_state.get("exdells_user")

    if not session_user or not session_user.get("id"):
        auth_screen()
        st.stop()

    # Re-check account status and role from the database on every page load.
    with db() as con:
        current = con.execute("""
            SELECT id, full_name, email, role, status
            FROM user_accounts
            WHERE id=?
        """, (session_user["id"],)).fetchone()

    if not current or current["status"] != "active":
        st.session_state.pop("exdells_user", None)
        st.warning("Your account is inactive or access has been revoked.")
        auth_screen()
        st.stop()

    user = dict(current)
    st.session_state["exdells_user"] = user

    # Deny access by default if a page has no explicit permission mapping.
    allowed = PAGE_ACCESS.get(page_name, [])
    if user["role"] not in allowed:
        st.error("Access denied. Your role does not have permission to open this module.")
        st.caption("Contact your Exdells Super Admin if you need access.")
        st.stop()

    st.sidebar.markdown("### Exdells Account")
    st.sidebar.write(user["full_name"])
    st.sidebar.caption(user["role"])

    if st.sidebar.button("Logout", key="exdells_logout"):
        st.session_state.pop("exdells_user", None)
        st.rerun()

    if user["role"] == "Super Admin":
        with st.sidebar.expander("Signup Approvals"):
            with db() as con:
                pending = con.execute("""
                    SELECT id, full_name, email
                    FROM user_accounts
                    WHERE status='pending'
                    ORDER BY id
                """).fetchall()

            if not pending:
                st.caption("No pending requests.")

            for item in pending:
                st.write(f"{item['full_name']} ? {item['email']}")
                role = st.selectbox(
                    "Assign role",
                    ROLES,
                    key=f"approve_role_{item['id']}"
                )

                if st.button("Approve", key=f"approve_{item['id']}"):
                    with db() as con:
                        con.execute("""
                            UPDATE user_accounts
                            SET role=?, status='active', approved_at=?
                            WHERE id=? AND status='pending'
                        """, (
                            role,
                            datetime.now(timezone.utc).isoformat(),
                            item["id"]
                        ))
                    st.success("Account approved.")
                    st.rerun()

                if st.button("Reject", key=f"reject_{item['id']}"):
                    with db() as con:
                        con.execute("""
                            DELETE FROM user_accounts
                            WHERE id=? AND status='pending'
                        """, (item["id"],))
                    st.rerun()

