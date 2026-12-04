import sqlite3
from datetime import datetime, timezone

from config import DB_PATH, DATA_DIR


ALLOWED_TABLES = ("leads", "residential_leads")



def create_assignment_alert(con, lead_table, lead_id, salesperson=None, telecaller=None):
    lead = con.execute(
        f"SELECT * FROM {lead_table} WHERE id=?",
        (lead_id,)
    ).fetchone()

    if not lead:
        return

    if lead_table == "leads":
        lead_name = lead["business_name"] or "Unnamed business"
        location = lead["locality"] or lead["district"] or lead["address"]
    else:
        lead_name = lead["customer_name"] or "Residential customer"
        location = lead["locality"] or lead["district"]

    message = (
        f"New lead assigned: {lead_name}. "
        f"Location: {location or 'Not available'}. "
        f"Lead ID: {lead_id}. Please review and take action."
    )

    now = now_utc()
    recipients = []

    if salesperson:
        recipients.append(("Salesperson", salesperson))
    if telecaller:
        recipients.append(("Telecaller", telecaller))

    for role, name in recipients:
        con.execute(
            """
            INSERT INTO notifications (
                recipient_name, recipient_role, title, message,
                lead_table, lead_id, is_read, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                name, role, "New Lead Assigned", message,
                lead_table, lead_id, now
            )
        )


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def initialize_team():
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS team_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK(role IN ('Salesperson','Telecaller','Manager')),
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                UNIQUE(name, role)
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS lead_assignment_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_table TEXT NOT NULL,
                lead_id INTEGER NOT NULL,
                salesperson TEXT,
                telecaller TEXT,
                assigned_by TEXT DEFAULT 'System',
                assigned_at TEXT NOT NULL
            )
        """)

        con.execute('''
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipient_name TEXT NOT NULL,
                recipient_role TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                lead_table TEXT,
                lead_id INTEGER,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        ''')
        con.execute('''
            CREATE INDEX IF NOT EXISTS idx_notifications_recipient
            ON notifications(recipient_name, recipient_role, is_read)
        ''')

        # Team members are now managed manually through Admin Team Directory.



def list_team(role=None, active_only=True):
    with connect() as con:
        sql = "SELECT * FROM team_members WHERE 1=1"
        params = []

        if role:
            sql += " AND role=?"
            params.append(role)

        if active_only:
            sql += " AND active=1"

        sql += " ORDER BY role, name"
        return [dict(r) for r in con.execute(sql, params).fetchall()]


def rename_team_member(member_id, new_name):
    name = new_name.strip()
    if not name:
        raise ValueError("Name cannot be empty")

    with connect() as con:
        con.execute(
            "UPDATE team_members SET name=? WHERE id=?",
            (name, member_id)
        )


def set_team_member_active(member_id, active):
    with connect() as con:
        result = con.execute(
            "UPDATE team_members SET active=? WHERE id=?",
            (1 if active else 0, member_id)
        )
        if result.rowcount == 0:
            raise ValueError("Team member not found")


def _validate_member(con, name, role):
    member = con.execute("""
        SELECT id, name FROM team_members
        WHERE name=? AND role=? AND active=1
    """, (name, role)).fetchone()

    if not member:
        raise ValueError(f"Active {role} not found: {name}")

    return member



def _deliver_assignment_sms(lead_table, lead_id, salesperson=None, telecaller=None):
    """Send post-commit SMS only to active team members with saved SMS consent."""
    import json
    from integrations.team_messaging import (
        normalize_indian_mobile,
        send_textbee_sms,
    )

    recipients = []
    if salesperson:
        recipients.append(("Salesperson", salesperson))
    if telecaller:
        recipients.append(("Telecaller", telecaller))

    if not recipients:
        return

    try:
        with connect() as con:
            lead = con.execute(
                f"SELECT * FROM {lead_table} WHERE id=?", (lead_id,)
            ).fetchone()
            if not lead:
                return

            if lead_table == "leads":
                lead_name = lead["business_name"] or "Business lead"
                location = lead["locality"] or lead["district"] or ""
            else:
                lead_name = lead["customer_name"] or "Residential lead"
                location = lead["locality"] or lead["district"] or ""

            for role, name in recipients:
                member = con.execute("""
                    SELECT phone FROM team_members
                    WHERE name=? AND role=? AND active=1 AND sms_opt_in=1
                """, (name, role)).fetchone()

                phone = normalize_indian_mobile(member["phone"]) if member else None
                if not phone:
                    continue

                message = (
                    f"Exdells CRM: New lead assigned. "
                    f"{lead_name}. Location: {location or 'Not available'}. "
                    f"Lead ID: {lead_id}. Please check CRM."
                )

                try:
                    result = send_textbee_sms(
                        phone, message, consent=True, confirm_send=True
                    )
                    status = "sent" if result.get("success") else "failed"
                    response = json.dumps({
                        "status_code": result.get("status_code"),
                        "response": result.get("response", "")[:1000],
                    })
                except Exception as exc:
                    status = "failed"
                    response = f"{type(exc).__name__}: {str(exc)[:1000]}"

                con.execute("""
                    INSERT INTO message_delivery_log
                    (recipient_name, recipient_phone, channel, message,
                     status, provider_response)
                    VALUES (?, ?, 'SMS', ?, ?, ?)
                """, (name, phone, message, status, response))

    except Exception as exc:
        # Never undo a saved lead assignment because messaging failed.
        print(f"Assignment SMS logging error: {type(exc).__name__}: {exc}")


def assign_lead(
    lead_table,
    lead_id,
    salesperson=None,
    telecaller=None,
    assigned_by="Manager"
):
    if lead_table not in ALLOWED_TABLES:
        raise ValueError("Invalid lead table")

    if not salesperson and not telecaller:
        raise ValueError("Select at least one team member")

    now = now_utc()

    with connect() as con:
        if salesperson:
            _validate_member(con, salesperson, "Salesperson")

        if telecaller:
            _validate_member(con, telecaller, "Telecaller")

        lead = con.execute(
            f"SELECT id, assigned_salesperson, assigned_telecaller "
            f"FROM {lead_table} WHERE id=?",
            (lead_id,)
        ).fetchone()

        if not lead:
            raise ValueError("Lead not found")

        if (
            lead["assigned_salesperson"]
            and str(lead["assigned_salesperson"]).strip()
        ) or (
            lead["assigned_telecaller"]
            and str(lead["assigned_telecaller"]).strip()
        ):
            raise ValueError(
                "Lead is already assigned. Existing assignment cannot be overwritten."
            )

        if lead_table == "residential_leads":
            consent = con.execute(
                """
                SELECT consent_to_contact
                FROM residential_leads WHERE id=?
                """,
                (lead_id,)
            ).fetchone()

            if not consent or not consent["consent_to_contact"]:
                raise ValueError("Residential lead has no contact consent")

        con.execute(
            f"""
            UPDATE {lead_table}
            SET assigned_salesperson=?,
                assigned_telecaller=?,
                assigned_at=?
            WHERE id=?
            """,
            (salesperson, telecaller, now, lead_id)
        )

        con.execute(
            """
            INSERT INTO lead_assignment_history
            (lead_table, lead_id, salesperson, telecaller,
             assigned_by, assigned_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (lead_table, lead_id, salesperson, telecaller, assigned_by, now)
        )

        create_assignment_alert(
            con, lead_table, lead_id, salesperson, telecaller
        )

    # Send only after the assignment transaction has committed.
    _deliver_assignment_sms(lead_table, lead_id, salesperson, telecaller)


def assignment_summary():
    result = {}

    with connect() as con:
        for table in ALLOWED_TABLES:
            row = con.execute(f"""
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE
                        WHEN COALESCE(TRIM(assigned_salesperson), '') != ''
                          OR COALESCE(TRIM(assigned_telecaller), '') != ''
                        THEN 1 ELSE 0 END) AS assigned,
                    SUM(CASE
                        WHEN COALESCE(TRIM(assigned_salesperson), '') = ''
                         AND COALESCE(TRIM(assigned_telecaller), '') = ''
                        THEN 1 ELSE 0 END) AS unassigned,
                    SUM(CASE
                        WHEN COALESCE(TRIM(assigned_salesperson), '') != ''
                        THEN 1 ELSE 0 END) AS salesperson_assigned,
                    SUM(CASE
                        WHEN COALESCE(TRIM(assigned_telecaller), '') != ''
                        THEN 1 ELSE 0 END) AS telecaller_assigned
                FROM {table}
            """).fetchone()

            result[table] = dict(row)

    return result


def get_team_workload():
    workload = []

    with connect() as con:
        members = con.execute("""
            SELECT id, name, role
            FROM team_members
            WHERE active=1
            AND role IN ('Salesperson','Telecaller')
            ORDER BY role, name
        """).fetchall()

        for member in members:
            if member["role"] == "Salesperson":
                column = "assigned_salesperson"
            else:
                column = "assigned_telecaller"

            total = 0
            for table in ALLOWED_TABLES:
                count = con.execute(
                    f"""SELECT COUNT(*) FROM {table}
                        WHERE {column}=?""",
                    (member["name"],)
                ).fetchone()[0]
                total += count

            workload.append({
                "id": member["id"],
                "name": member["name"],
                "role": member["role"],
                "assigned_leads": total
            })

    return workload


def bulk_assign_round_robin(
    lead_tables,
    salespeople=None,
    telecallers=None,
    limit_per_table=500,
    assigned_by="Manager",
    require_phone=True
):
    tables = list(dict.fromkeys(lead_tables))
    if not tables or any(t not in ALLOWED_TABLES for t in tables):
        raise ValueError("Select valid lead tables")

    salespeople = list(dict.fromkeys(salespeople or []))
    telecallers = list(dict.fromkeys(telecallers or []))

    if not salespeople and not telecallers:
        raise ValueError("Select at least one salesperson or telecaller")

    if limit_per_table < 1:
        raise ValueError("Limit must be at least 1")

    if len(tables) * int(limit_per_table) > 10:
        raise ValueError(
            "Safety limit: maximum 10 leads per bulk assignment run. "
            "Reduce the per-category limit or select fewer categories."
        )

    results = {}
    sms_jobs = []
    now = now_utc()

    with connect() as con:
        for name in salespeople:
            _validate_member(con, name, "Salesperson")

        for name in telecallers:
            _validate_member(con, name, "Telecaller")

        sales_load = {}
        caller_load = {}

        for name in salespeople:
            sales_load[name] = sum(
                con.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE assigned_salesperson=?",
                    (name,)
                ).fetchone()[0]
                for table in ALLOWED_TABLES
            )

        for name in telecallers:
            caller_load[name] = sum(
                con.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE assigned_telecaller=?",
                    (name,)
                ).fetchone()[0]
                for table in ALLOWED_TABLES
            )

        for table in tables:
            where = """
                (assigned_salesperson IS NULL OR TRIM(assigned_salesperson)='')
                AND (assigned_telecaller IS NULL OR TRIM(assigned_telecaller)='')
            """

            if table == "residential_leads":
                where += " AND consent_to_contact=1"

            if require_phone:
                if table == "residential_leads":
                    where += " AND phone IS NOT NULL AND TRIM(phone) != ''"
                else:
                    where += """
                        AND (
                            (phone IS NOT NULL AND TRIM(phone) != '')
                            OR (phones IS NOT NULL AND TRIM(phones) != '')
                        )
                    """

            leads = con.execute(
                f"""
                SELECT id FROM {table}
                WHERE {where}
                ORDER BY id ASC
                LIMIT ?
                """,
                (int(limit_per_table),)
            ).fetchall()

            assigned_count = 0

            for lead in leads:
                salesperson = None
                telecaller = None

                if salespeople:
                    salesperson = min(
                        salespeople,
                        key=lambda name: (sales_load[name], name)
                    )

                if telecallers:
                    telecaller = min(
                        telecallers,
                        key=lambda name: (caller_load[name], name)
                    )

                lead_id = lead["id"]

                con.execute(
                    f"""
                    UPDATE {table}
                    SET assigned_salesperson=?,
                        assigned_telecaller=?,
                        assigned_at=?
                    WHERE id=?
                    """,
                    (salesperson, telecaller, now, lead_id)
                )

                con.execute(
                    """
                    INSERT INTO lead_assignment_history
                    (lead_table, lead_id, salesperson, telecaller,
                     assigned_by, assigned_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (table, lead_id, salesperson, telecaller, assigned_by, now)
                )

                create_assignment_alert(
                    con, table, lead_id, salesperson, telecaller
                )
                sms_jobs.append((table, lead_id, salesperson, telecaller))

                if salesperson:
                    sales_load[salesperson] += 1
                if telecaller:
                    caller_load[telecaller] += 1

                assigned_count += 1

            results[table] = {
                "assigned": assigned_count,
                "selected": len(leads)
            }

    # All bulk assignments commit before any SMS is attempted.
    for table, lead_id, salesperson, telecaller in sms_jobs:
        _deliver_assignment_sms(table, lead_id, salesperson, telecaller)

    return results


# --------------------------------------------------
# ADMIN TEAM DIRECTORY CRUD
# --------------------------------------------------

VALID_TEAM_ROLES = ("Salesperson", "Telecaller", "Manager")


def add_team_member(name, role):
    name = name.strip()
    if not name:
        raise ValueError("Name cannot be empty")
    if role not in VALID_TEAM_ROLES:
        raise ValueError("Invalid team role")

    with connect() as con:
        exists = con.execute(
            "SELECT id FROM team_members WHERE LOWER(name)=LOWER(?)",
            (name,)
        ).fetchone()
        if exists:
            raise ValueError("A team member with this name already exists")

        con.execute("""
            INSERT INTO team_members (name, role, active, created_at)
            VALUES (?, ?, 1, ?)
        """, (name, role, now_utc()))


def update_team_member(member_id, new_name, new_role):
    new_name = new_name.strip()
    if not new_name:
        raise ValueError("Name cannot be empty")
    if new_role not in VALID_TEAM_ROLES:
        raise ValueError("Invalid team role")

    with connect() as con:
        member = con.execute(
            "SELECT * FROM team_members WHERE id=?",
            (member_id,)
        ).fetchone()
        if not member:
            raise ValueError("Team member not found")

        duplicate = con.execute("""
            SELECT id FROM team_members
            WHERE LOWER(name)=LOWER(?) AND id<>?
        """, (new_name, member_id)).fetchone()
        if duplicate:
            raise ValueError("Another team member already uses this name")

        old_name = member["name"]
        old_role = member["role"]

        if old_role != new_role:
            assigned_sales = sum(
                con.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE assigned_salesperson=?",
                    (old_name,)
                ).fetchone()[0]
                for table in ALLOWED_TABLES
            )
            assigned_caller = sum(
                con.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE assigned_telecaller=?",
                    (old_name,)
                ).fetchone()[0]
                for table in ALLOWED_TABLES
            )

            if assigned_sales or assigned_caller:
                raise ValueError(
                    "Role change blocked: this member has active lead assignments. "
                    "Reassign those leads first, then change the role."
                )

        con.execute("""
            UPDATE team_members SET name=?, role=? WHERE id=?
        """, (new_name, new_role, member_id))

        # Keep current lead ownership aligned when only the name changes.
        if old_name != new_name:
            for table in ALLOWED_TABLES:
                con.execute(
                    f"UPDATE {table} SET assigned_salesperson=? "
                    "WHERE assigned_salesperson=?",
                    (new_name, old_name)
                )
                con.execute(
                    f"UPDATE {table} SET assigned_telecaller=? "
                    "WHERE assigned_telecaller=?",
                    (new_name, old_name)
                )

            # Preserve unread notifications under the renamed recipient.
            con.execute("""
                UPDATE notifications SET recipient_name=?
                WHERE recipient_name=? AND is_read=0
            """, (new_name, old_name))


def delete_team_member(member_id):
    with connect() as con:
        member = con.execute(
            "SELECT * FROM team_members WHERE id=?",
            (member_id,)
        ).fetchone()
        if not member:
            raise ValueError("Team member not found")

        name = member["name"]

        assigned_sales = sum(
            con.execute(
                f"SELECT COUNT(*) FROM {table} WHERE assigned_salesperson=?",
                (name,)
            ).fetchone()[0]
            for table in ALLOWED_TABLES
        )
        assigned_caller = sum(
            con.execute(
                f"SELECT COUNT(*) FROM {table} WHERE assigned_telecaller=?",
                (name,)
            ).fetchone()[0]
            for table in ALLOWED_TABLES
        )

        if assigned_sales or assigned_caller:
            raise ValueError(
                "Cannot delete: this member still owns assigned leads. "
                "Reassign leads or deactivate this member instead."
            )

        con.execute("DELETE FROM team_members WHERE id=?", (member_id,))
