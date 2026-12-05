import hashlib
import secrets
import hmac
import os
from datetime import datetime, timezone, timedelta

import extra_streamlit_components as stx
from dotenv import load_dotenv
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

import psycopg
import streamlit as st

from database.pg_compat import connect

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
        "Super Admin", "Admin", "Manager", "Telecaller",
        "Sales Executive", "Site Engineer", "Accounts"
    ],
}


def db():
    return connect()


def init_auth():
    # Existing user_accounts table and credentials are already migrated.
    return None


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"),
        bytes.fromhex(salt), 310000
    ).hex()


def create_account(name, email, password, role, status):
    salt = secrets.token_hex(16)
    digest = hash_password(password, salt)
    now = datetime.now(timezone.utc).isoformat()

    with db() as con:
        con.execute("""
            INSERT INTO user_accounts
            (full_name,email,password_hash,salt,role,status,created_at,approved_at)
            VALUES (?,?,?,?,?,?,?,?)
        """, (
            name.strip(), email.strip().lower(), digest, salt,
            role, status, now, now if status == "active" else None
        ))


def account_count():
    with db() as con:
        return con.execute(
            "SELECT COUNT(*) FROM user_accounts"
        ).fetchone()[0]


def login(email, password):
    with db() as con:
        user = con.execute(
            "SELECT * FROM user_accounts WHERE LOWER(email)=LOWER(?)",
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



AUTH_COOKIE_NAME = "exdells_auth"
AUTH_COOKIE_MAX_AGE = 30 * 24 * 60 * 60


def _serializer():
    load_dotenv(".env", override=True)
    secret = os.getenv("EXDELLS_AUTH_SECRET", "").strip()
    if len(secret) < 40:
        raise RuntimeError(
            "EXDELLS_AUTH_SECRET is missing or too short. "
            "Configure it in the local .env or Render environment."
        )
    return URLSafeTimedSerializer(secret, salt="exdells-crm-login-v1")


def _cookie_manager():
    return stx.CookieManager(key="exdells_cookie_manager")


def _cookie_is_secure():
    try:
        return str(st.context.url).lower().startswith("https://")
    except Exception:
        return os.getenv("RENDER", "").lower() == "true"


def _set_auth_cookie(user, manager):
    token = _serializer().dumps({"uid": user["id"]})
    manager.set(
        AUTH_COOKIE_NAME,
        token,
        key="exdells_auth_cookie_set",
        path="/",
        max_age=AUTH_COOKIE_MAX_AGE,
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        secure=_cookie_is_secure(),
        same_site="lax",
    )


def _delete_auth_cookie(manager):
    if AUTH_COOKIE_NAME in getattr(manager, "cookies", {}):
        manager.delete(AUTH_COOKIE_NAME, key="exdells_auth_cookie_delete")


def _read_auth_cookie(manager):
    cookies = manager.get_all(key="exdells_auth_cookie_read")
    token = cookies.get(AUTH_COOKIE_NAME) if isinstance(cookies, dict) else None

    if not token:
        return None

    try:
        payload = _serializer().loads(
            token,
            max_age=AUTH_COOKIE_MAX_AGE,
        )
        if not isinstance(payload, dict) or "uid" not in payload:
            raise BadSignature("Invalid login token")
        return payload["uid"]
    except (BadSignature, SignatureExpired, TypeError, ValueError):
        _delete_auth_cookie(manager)
        return None


def auth_screen(cookie_manager):
    st.markdown(
        "<h1 style='text-align:center'>EXDELLS CRM</h1>",
        unsafe_allow_html=True
    )
    st.caption("Secure Team Access")

    if account_count() == 0:
        st.subheader("Create Super Admin Account")
        st.info("First account will receive full Super Admin access.")

        with st.form("first_admin"):
            name = st.text_input("Full name")
            email = st.text_input("Email")
            password = st.text_input("Create password", type="password")
            confirm = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button(
                "Create Super Admin", type="primary"
            )

        if submitted:
            if not name.strip() or not email.strip() or "@" not in email:
                st.error("Enter a valid name and email.")
            elif len(password) < 12:
                st.error("Use a password with at least 12 characters.")
            elif password != confirm:
                st.error("Passwords do not match.")
            else:
                try:
                    create_account(
                        name, email, password, "Super Admin", "active"
                    )
                    st.success("Super Admin created. Please sign in.")
                    st.rerun()
                except psycopg.IntegrityError:
                    st.error("This email is already registered.")
        return

    login_tab, signup_tab = st.tabs(["Sign In", "Request Signup"])

    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input(
                "Password", type="password", key="login_password"
            )
            submitted = st.form_submit_button("Sign In", type="primary")

        if submitted:
            user = login(email, password)
            if user:
                _set_auth_cookie(user, cookie_manager)
                st.session_state["exdells_user"] = user
                st.rerun()
            else:
                st.error("Invalid login or account pending approval.")

    with signup_tab:
        with st.form("signup_form"):
            name = st.text_input("Full name", key="signup_name")
            email = st.text_input("Work email", key="signup_email")
            password = st.text_input(
                "Create password", type="password", key="signup_password"
            )
            confirm = st.text_input(
                "Confirm password", type="password", key="signup_confirm"
            )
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
                    create_account(
                        name, email, password, "Pending", "pending"
                    )
                    st.success(
                        "Signup request submitted. Admin approval is required."
                    )
                except psycopg.IntegrityError:
                    st.error("This email is already registered.")



def require_auth(page_name):
    init_auth()

    cookie_manager = _cookie_manager()
    session_user = st.session_state.get("exdells_user")

    user_id = session_user.get("id") if session_user else None

    if not user_id:
        user_id = _read_auth_cookie(cookie_manager)

    if not user_id:
        st.session_state.pop("exdells_user", None)
        auth_screen(cookie_manager)
        st.stop()

    with db() as con:
        current = con.execute("""
            SELECT id, full_name, email, role, status
            FROM user_accounts
            WHERE id=?
        """, (user_id,)).fetchone()

    if not current or current["status"] != "active":
        st.session_state.pop("exdells_user", None)
        _delete_auth_cookie(cookie_manager)
        st.warning("Your account is inactive or access has been revoked.")
        auth_screen(cookie_manager)
        st.stop()

    user = dict(current)
    st.session_state["exdells_user"] = user

    allowed = PAGE_ACCESS.get(page_name, [])
    if user["role"] not in allowed:
        st.error(
            "Access denied. Your role does not have permission to open this module."
        )
        st.caption("Contact your Exdells Super Admin if you need access.")
        st.stop()

    st.sidebar.markdown("### Exdells Account")
    st.sidebar.write(user["full_name"])
    st.sidebar.caption(user["role"])

    if st.sidebar.button("Logout", key="exdells_logout"):
        st.session_state.pop("exdells_user", None)
        _delete_auth_cookie(cookie_manager)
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
                st.write(f"{item['full_name']} - {item['email']}")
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
