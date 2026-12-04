from datetime import datetime, timezone

from database.pg_compat import connect


def initialize_notifications():
    pass

def create_assignment_notification(
    recipient_name,
    recipient_role,
    lead_table,
    lead_id,
    lead_name,
    location
):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    category = (
        "Industrial / Business"
        if lead_table == "leads"
        else "Residential Solar"
    )

    message = (
        f"New {category} lead assigned: {lead_name}. "
        f"Location: {location or 'Not available'}. "
        f"Lead ID: {lead_id}. Please review and take action."
    )

    with connect() as con:
        con.execute("""
            INSERT INTO notifications (
                recipient_name, recipient_role, title, message,
                lead_table, lead_id, is_read, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
        """, (
            recipient_name,
            recipient_role,
            "New Lead Assigned",
            message,
            lead_table,
            lead_id,
            now
        ))


def get_notifications(recipient_name, recipient_role=None, unread_only=False):
    with connect() as con:
        sql = """
            SELECT * FROM notifications
            WHERE recipient_name=?
        """
        params = [recipient_name]

        if recipient_role:
            sql += " AND recipient_role=?"
            params.append(recipient_role)

        if unread_only:
            sql += " AND is_read=0"

        sql += " ORDER BY id DESC LIMIT 200"

        return [
            dict(row)
            for row in con.execute(sql, params).fetchall()
        ]


def unread_notification_count(recipient_name, recipient_role=None):
    with connect() as con:
        sql = """
            SELECT COUNT(*) FROM notifications
            WHERE recipient_name=? AND is_read=0
        """
        params = [recipient_name]

        if recipient_role:
            sql += " AND recipient_role=?"
            params.append(recipient_role)

        return con.execute(sql, params).fetchone()[0]


def mark_notification_read(notification_id, recipient_name):
    with connect() as con:
        con.execute("""
            UPDATE notifications
            SET is_read=1
            WHERE id=? AND recipient_name=?
        """, (notification_id, recipient_name))


def mark_all_notifications_read(recipient_name, recipient_role=None):
    with connect() as con:
        sql = """
            UPDATE notifications SET is_read=1
            WHERE recipient_name=? AND is_read=0
        """
        params = [recipient_name]

        if recipient_role:
            sql += " AND recipient_role=?"
            params.append(recipient_role)

        con.execute(sql, params)
