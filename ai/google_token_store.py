import os

from cryptography.fernet import Fernet
from dotenv import load_dotenv

from database.pg_compat import connect


def _fernet():
    load_dotenv(".env", override=True)

    key = os.getenv("EXDELLS_GOOGLE_TOKEN_ENCRYPTION_KEY", "").strip()

    if not key:
        raise RuntimeError(
            "EXDELLS_GOOGLE_TOKEN_ENCRYPTION_KEY is missing."
        )

    return Fernet(key.encode("utf-8"))


def save_value(store_key, value):
    encrypted = _fernet().encrypt(value.encode("utf-8")).decode("utf-8")

    with connect() as con:
        con.execute(
            """
            INSERT INTO public.exdells_google_oauth_store
                (store_key, encrypted_value, updated_at)
            VALUES (?, ?, NOW())
            ON CONFLICT (store_key)
            DO UPDATE SET
                encrypted_value = EXCLUDED.encrypted_value,
                updated_at = NOW()
            """,
            (store_key, encrypted)
        )


def load_value(store_key):
    with connect() as con:
        row = con.execute(
            """
            SELECT encrypted_value
            FROM public.exdells_google_oauth_store
            WHERE store_key = ?
            """,
            (store_key,)
        ).fetchone()

    if not row:
        return None

    encrypted = row[0]
    return _fernet().decrypt(encrypted.encode("utf-8")).decode("utf-8")


def delete_value(store_key):
    with connect() as con:
        con.execute(
            """
            DELETE FROM public.exdells_google_oauth_store
            WHERE store_key = ?
            """,
            (store_key,)
        )
